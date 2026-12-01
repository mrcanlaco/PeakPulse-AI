"""Independent Pump-Dump Micro-Cap ($10M-$500M) PIT Scanner & Snapshot Recorder.

Implements Phase 1 of Independent Track B:
1. Screens Binance USD-M Futures gainers (>= 12% 24h, >= $3M 24h volume, excluding majors/stables).
2. Verifies circulating market cap & FDV against Binance Futures unit price (eliminates
   same-ticker impersonator errors such as mapping micro-caps to $17B tokens).
3. Captures clean point-in-time market & microstructure fields per candidate (zero fabrication):
   - Circulating Market Cap, FDV, Market Cap Band (`IN_RANGE_10M_500M`, `UNDER_10M`, `OVER_500M`, `UNKNOWN_MCAP`)
   - 5-day pump magnitude, peak price H, drawdown from peak H
   - Closed 1H return (Condition A), failed bounce below peak (H2), taker buy ratio (H1)
   - Contract-quantity Open Interest & 1H quantity change (`oi_qty_change_1h_pct`, decoupled from USD price)
   - Live L1/L2 spread_bps & bid depth within 50 bps (`bid_depth_usd_50bps`)
   - Live perpetual funding rate & severe negative-carry warning (`funding_rate_bps < -5.0`)
4. Persists hourly-deduplicated PIT snapshots in `data_live/pump_microcap/pit_snapshots.sqlite3`
   and writes `data_live/pump_microcap/snapshot.json` atomically.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from dao_vang.config.settings import AppSettings
from dao_vang.data.collectors.binance_agent_os import (
    fetch_market_cap as fetch_agent_os_market_cap,
)
from dao_vang.data.collectors.coinmarketcap import (
    CoinMarketCapData,
    batch_fetch_market_data,
)
from dao_vang.fibo_short.scanner_lane import (
    DEFAULT_BLACKLIST_SYMBOLS,
    fetch_all_funding_rates,
)
from dao_vang.logging import get_logger
from dao_vang.scanner.watchlist import fetch_all_tickers

logger = get_logger(__name__)

MIN_TARGET_MCAP_USD = 10_000_000.0
MAX_TARGET_MCAP_USD = 500_000_000.0
DEFAULT_MIN_24H_CHANGE_PCT = 12.0
DEFAULT_MIN_24H_VOLUME_USD = 3_000_000.0
DEFAULT_MAX_CANDIDATES = 20

_HTTP_CLIENT = httpx.Client(
    timeout=6.0,
    limits=httpx.Limits(max_keepalive_connections=8, max_connections=12),
)


def _atomic_json_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    os.replace(tmp, path)


def classify_market_cap_band(market_cap_usd: float | None) -> str:
    """Classify circulating market cap relative to the [$10M, $500M] target band."""
    if market_cap_usd is None or market_cap_usd <= 0:
        return "UNKNOWN_MCAP"
    if market_cap_usd < MIN_TARGET_MCAP_USD:
        return "UNDER_10M"
    if market_cap_usd <= MAX_TARGET_MCAP_USD:
        return "IN_RANGE_10M_500M"
    return "OVER_500M"


def _fetch_closed_klines_raw(
    symbol: str,
    interval: str,
    base_url: str,
    limit: int,
    now_ms: int,
) -> list[dict[str, float]]:
    """Fetch closed Binance USD-M klines including taker_buy_base_vol (col 9)."""
    try:
        resp = _HTTP_CLIENT.get(
            f"{base_url.rstrip('/')}/fapi/v1/klines",
            params={"symbol": symbol, "interval": interval, "limit": limit + 2},
        )
        resp.raise_for_status()
        raw = resp.json()
    except Exception:
        return []
    bars: list[dict[str, float]] = []
    for row in raw:
        if not isinstance(row, list) or len(row) < 10:
            continue
        close_ms = int(row[6])
        if close_ms > now_ms:
            continue
        bars.append(
            {
                "open_time": float(row[0]),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
                "close_time": float(close_ms),
                "taker_buy_vol": float(row[9]),
            }
        )
    return bars[-limit:]


def _fetch_oi_qty_change_1h(symbol: str, base_url: str) -> tuple[float | None, float | None]:
    """Fetch contract-quantity OI (`sumOpenInterest`) and 1H % change (decoupled from USD price)."""
    try:
        resp = _HTTP_CLIENT.get(
            f"{base_url.rstrip('/')}/futures/data/openInterestHist",
            params={"symbol": symbol, "period": "1h", "limit": 2},
        )
        resp.raise_for_status()
        rows = resp.json()
    except Exception:
        return None, None
    if not isinstance(rows, list) or not rows:
        return None, None
    try:
        cur_qty = float(rows[-1].get("sumOpenInterest") or 0.0)
    except (TypeError, ValueError):
        return None, None
    if cur_qty <= 0:
        return None, None
    if len(rows) >= 2:
        try:
            prev_qty = float(rows[-2].get("sumOpenInterest") or 0.0)
            if prev_qty > 0:
                return cur_qty, round((cur_qty / prev_qty - 1.0) * 100.0, 3)
        except (TypeError, ValueError):
            pass
    return cur_qty, None


def _fetch_orderbook_micro(symbol: str, base_url: str) -> tuple[float | None, float | None]:
    """Fetch live L1 spread (bps) and bid-side USD depth within 50 bps of best bid."""
    try:
        resp = _HTTP_CLIENT.get(
            f"{base_url.rstrip('/')}/fapi/v1/depth",
            params={"symbol": symbol, "limit": 20},
        )
        resp.raise_for_status()
        book = resp.json()
    except Exception:
        return None, None
    bids = book.get("bids") or []
    asks = book.get("asks") or []
    if not bids or not asks:
        return None, None
    try:
        best_bid = float(bids[0][0])
        best_ask = float(asks[0][0])
    except (TypeError, ValueError, IndexError):
        return None, None
    if best_bid <= 0 or best_ask < best_bid:
        return None, None
    spread_bps = round((best_ask - best_bid) / best_bid * 10000.0, 3)
    min_px = best_bid * (1.0 - 50.0 / 10000.0)
    depth_usd = 0.0
    for lvl in bids:
        try:
            px, sz = float(lvl[0]), float(lvl[1])
        except (TypeError, ValueError, IndexError):
            continue
        if px >= min_px:
            depth_usd += px * sz
    return spread_bps, round(depth_usd, 2)


def _evaluate_candidate(
    ticker: dict[str, Any],
    base_url: str,
    now_ms: int,
    cmc_entry: CoinMarketCapData | None,
    agent_os_cfg: Any,
    funding_rate: float | None,
) -> dict[str, Any]:
    """Collect clean PIT features and classify one pump-dump candidate."""
    symbol = str(ticker["symbol"]).upper()
    last_price = float(ticker.get("lastPrice") or 0.0)
    change_24h_pct = float(ticker.get("priceChangePercent") or 0.0)
    vol_24h_usd = float(ticker.get("quoteVolume") or 0.0)

    # Price-verified market cap (CMC first, price-verified Agent OS fallback; never fabricate)
    mcap_usd: float | None = None
    fdv_usd: float | None = None
    circ_supply: float | None = None
    mcap_source = "unavailable"
    token_name = symbol.replace("USDT", "")
    cmc_url: str | None = None
    if cmc_entry is not None:
        token_name = cmc_entry.name or token_name
        cmc_url = cmc_entry.cmc_url
        fdv_usd = cmc_entry.fdv_usd
        circ_supply = cmc_entry.circulating_supply
        if cmc_entry.market_cap_usd and cmc_entry.market_cap_usd > 0:
            mcap_usd = cmc_entry.market_cap_usd
            mcap_source = "coinmarketcap"
    if mcap_usd is None and agent_os_cfg is not None and getattr(agent_os_cfg, "enabled", False):
        fallback_cap = fetch_agent_os_market_cap(
            symbol, agent_os_cfg, reference_price=last_price if last_price > 0 else None
        )
        if fallback_cap is not None and fallback_cap > 0:
            mcap_usd = fallback_cap
            mcap_source = "binance_agent_os"

    mcap_band = classify_market_cap_band(mcap_usd)

    # Closed 1D bars (5d pump & peak H) and closed 1H bars (Condition A + H1 + H2)
    d1_bars = _fetch_closed_klines_raw(symbol, "1d", base_url, 6, now_ms)
    h1_bars = _fetch_closed_klines_raw(symbol, "1h", base_url, 6, now_ms)

    pump_pct_5d: float | None = None
    peak_price_5d: float | None = None
    drawdown_from_peak_pct: float | None = None
    if d1_bars:
        min_open = min(b["open"] for b in d1_bars if b["open"] > 0)
        max_high = max(b["high"] for b in d1_bars if b["high"] > 0)
        if h1_bars:
            max_high = max(max_high, max(b["high"] for b in h1_bars))
        if last_price > 0:
            max_high = max(max_high, last_price)
        if min_open > 0 and max_high > 0:
            pump_pct_5d = round((max_high / min_open - 1.0) * 100.0, 2)
            peak_price_5d = max_high
            if last_price > 0:
                drawdown_from_peak_pct = round(max(0.0, (1.0 - last_price / max_high) * 100.0), 2)

    h1_return_pct: float | None = None
    taker_buy_ratio_1h: float | None = None
    failed_bounce_below_peak: bool | None = None
    if h1_bars:
        last_h1 = h1_bars[-1]
        if last_h1["open"] > 0:
            h1_return_pct = round((last_h1["close"] / last_h1["open"] - 1.0) * 100.0, 3)
        if last_h1["volume"] > 0:
            taker_buy_ratio_1h = round(last_h1["taker_buy_vol"] / last_h1["volume"], 4)
        if len(h1_bars) >= 4:
            peak_idx = max(range(len(h1_bars)), key=lambda idx: h1_bars[idx]["high"])
            peak_h = h1_bars[peak_idx]["high"]
            # H2 observational check: peak occurred before the last 2 bars and latest close failed below peak H
            failed_bounce_below_peak = bool(
                peak_idx <= len(h1_bars) - 3
                and last_h1["close"] < last_h1["open"]
                and last_h1["high"] < peak_h
            )

    oi_qty, oi_qty_change_1h_pct = _fetch_oi_qty_change_1h(symbol, base_url)
    spread_bps, bid_depth_usd_50bps = _fetch_orderbook_micro(symbol, base_url)

    funding_bps = round(funding_rate * 10000.0, 3) if funding_rate is not None else None
    funding_carry_warning = bool(funding_bps is not None and funding_bps < -5.0)
    strong_pump = bool(
        (pump_pct_5d is not None and pump_pct_5d >= 25.0) or change_24h_pct >= 15.0
    )

    if mcap_band != "IN_RANGE_10M_500M":
        stage = "WATCH_OUT_OF_BAND"
    elif (
        strong_pump
        and drawdown_from_peak_pct is not None
        and drawdown_from_peak_pct >= 3.0
        and h1_return_pct is not None
        and h1_return_pct < 0.0
    ):
        stage = "WEAKNESS_OBSERVED"
    else:
        stage = "OVERHEATED_PUMP"

    return {
        "symbol": symbol,
        "name": token_name,
        "cmc_url": cmc_url,
        "stage": stage,
        "price": last_price,
        "price_change_24h_pct": round(change_24h_pct, 2),
        "volume_24h_usd": round(vol_24h_usd, 2),
        "market_cap_usd": round(mcap_usd, 2) if mcap_usd is not None else None,
        "fdv_usd": round(fdv_usd, 2) if fdv_usd is not None else None,
        "circulating_supply": circ_supply,
        "market_cap_band": mcap_band,
        "market_cap_source": mcap_source,
        "pump_pct_5d": pump_pct_5d,
        "peak_price_5d": peak_price_5d,
        "drawdown_from_peak_pct": drawdown_from_peak_pct,
        "h1_return_pct": h1_return_pct,
        "failed_bounce_below_peak": failed_bounce_below_peak,
        "taker_buy_ratio_1h": taker_buy_ratio_1h,
        "oi_qty": oi_qty,
        "oi_qty_change_1h_pct": oi_qty_change_1h_pct,
        "spread_bps": spread_bps,
        "bid_depth_usd_50bps": bid_depth_usd_50bps,
        "funding_rate": funding_rate,
        "funding_rate_bps": funding_bps,
        "funding_carry_warning": funding_carry_warning,
    }


class PumpMicrocapPitStore:
    """Isolated SQLite store recording clean hourly PIT snapshots for Track B."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pit_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    observed_at_utc TEXT NOT NULL,
                    hour_bucket_utc TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    market_cap_band TEXT NOT NULL,
                    market_cap_usd REAL,
                    fdv_usd REAL,
                    price REAL,
                    price_change_24h_pct REAL,
                    pump_pct_5d REAL,
                    drawdown_from_peak_pct REAL,
                    h1_return_pct REAL,
                    funding_rate_bps REAL,
                    oi_qty REAL,
                    oi_qty_change_1h_pct REAL,
                    spread_bps REAL,
                    bid_depth_usd_50bps REAL,
                    payload_json TEXT NOT NULL,
                    UNIQUE(symbol, hour_bucket_utc)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_pit_observed ON pit_snapshots(observed_at_utc)"
            )
            conn.commit()

    def record_items(self, items: list[dict[str, Any]], now_utc: datetime) -> dict[str, int]:
        now_iso = now_utc.isoformat()
        hour_bucket = now_utc.strftime("%Y-%m-%dT%H:00Z")
        inserted = 0
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            for item in items:
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO pit_snapshots (
                        observed_at_utc, hour_bucket_utc, symbol, stage, market_cap_band,
                        market_cap_usd, fdv_usd, price, price_change_24h_pct, pump_pct_5d,
                        drawdown_from_peak_pct, h1_return_pct, funding_rate_bps,
                        oi_qty, oi_qty_change_1h_pct, spread_bps, bid_depth_usd_50bps,
                        payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        now_iso,
                        hour_bucket,
                        item["symbol"],
                        item["stage"],
                        item["market_cap_band"],
                        item["market_cap_usd"],
                        item["fdv_usd"],
                        item["price"],
                        item["price_change_24h_pct"],
                        item["pump_pct_5d"],
                        item["drawdown_from_peak_pct"],
                        item["h1_return_pct"],
                        item["funding_rate_bps"],
                        item["oi_qty"],
                        item["oi_qty_change_1h_pct"],
                        item["spread_bps"],
                        item["bid_depth_usd_50bps"],
                        json.dumps(item, ensure_ascii=False),
                    ),
                )
                if cur.rowcount > 0:
                    inserted += 1
            conn.commit()
        stats = self.summary_stats()
        stats["inserted_this_cycle"] = inserted
        return stats

    def summary_stats(self) -> dict[str, int]:
        if not self.db_path.is_file():
            return {
                "total_pit_records": 0,
                "in_band_pit_records": 0,
                "weakness_pit_records": 0,
                "unique_symbols": 0,
            }
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN market_cap_band = 'IN_RANGE_10M_500M' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN stage = 'WEAKNESS_OBSERVED' THEN 1 ELSE 0 END),
                    COUNT(DISTINCT symbol)
                FROM pit_snapshots
                """
            ).fetchone()
        return {
            "total_pit_records": int(row[0] or 0),
            "in_band_pit_records": int(row[1] or 0),
            "weakness_pit_records": int(row[2] or 0),
            "unique_symbols": int(row[3] or 0),
        }


def run_cycle(
    settings: AppSettings,
    *,
    now: datetime | None = None,
    tickers_override: list[dict[str, Any]] | None = None,
    max_candidates: int = DEFAULT_MAX_CANDIDATES,
) -> dict[str, Any]:
    """Execute one clean PIT scan cycle for Independent Track B (Pump-Dump $10M-$500M)."""
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    now_ms = int(now_utc.timestamp() * 1000)
    storage_dir = settings.paths.data_dir / "pump_microcap"
    snapshot_path = storage_dir / "snapshot.json"
    store = PumpMicrocapPitStore(storage_dir / "pit_snapshots.sqlite3")
    base_url = str(settings.binance.base_url).rstrip("/")

    t0 = time.perf_counter()
    tickers = (
        list(tickers_override)
        if tickers_override is not None
        else fetch_all_tickers(base_url)
    )
    gainers = [
        t
        for t in tickers
        if str(t.get("symbol", "")).upper().endswith("USDT")
        and str(t.get("symbol", "")).upper() not in DEFAULT_BLACKLIST_SYMBOLS
        and float(t.get("priceChangePercent") or 0.0) >= DEFAULT_MIN_24H_CHANGE_PCT
        and float(t.get("quoteVolume") or 0.0) >= DEFAULT_MIN_24H_VOLUME_USD
    ]
    gainers.sort(key=lambda t: float(t.get("priceChangePercent") or 0.0), reverse=True)
    selected = gainers[:max_candidates]

    symbols = [str(t["symbol"]).upper() for t in selected]
    ref_prices = {
        str(t["symbol"]).upper(): float(t.get("lastPrice") or 0.0)
        for t in selected
        if float(t.get("lastPrice") or 0.0) > 0
    }
    funding_map = fetch_all_funding_rates(base_url) if symbols else {}

    cmc_map: dict[str, CoinMarketCapData] = {}
    cmc_cfg = getattr(settings, "coinmarketcap", None)
    if symbols and cmc_cfg is not None and getattr(cmc_cfg, "enabled", False):
        try:
            cmc_map = batch_fetch_market_data(
                symbols, cmc_cfg, reference_prices=ref_prices
            )
        except Exception as exc:
            logger.warning("pump_microcap_cmc_batch_failed", error=str(exc))

    agent_os_cfg = getattr(settings, "binance_agent_os", None)
    items: list[dict[str, Any]] = []
    if selected:
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [
                pool.submit(
                    _evaluate_candidate,
                    t,
                    base_url,
                    now_ms,
                    cmc_map.get(str(t["symbol"]).upper()),
                    agent_os_cfg,
                    funding_map.get(str(t["symbol"]).upper()),
                )
                for t in selected
            ]
            for fut in as_completed(futs):
                try:
                    items.append(fut.result())
                except Exception as exc:
                    logger.warning("pump_microcap_candidate_error", error=str(exc))

    stage_order = {
        "WEAKNESS_OBSERVED": 0,
        "OVERHEATED_PUMP": 1,
        "WATCH_OUT_OF_BAND": 2,
    }
    items.sort(
        key=lambda x: (
            stage_order.get(x["stage"], 9),
            -(x.get("pump_pct_5d") or x.get("price_change_24h_pct") or 0.0),
        )
    )

    pit_stats = store.record_items(items, now_utc)
    live_prices: dict[str, float] = {}
    for t in tickers:
        sym_t = str(t.get("symbol") or "").upper()
        px_t = float(t.get("lastPrice") or 0.0)
        if sym_t and px_t > 0:
            live_prices[sym_t] = px_t

    shadow_paper: dict[str, Any] | None = None
    try:
        from dao_vang.pump_microcap.shadow_ledger import update_pump_microcap_shadow

        shadow_paper = update_pump_microcap_shadow(
            storage_dir=storage_dir,
            items=items,
            live_prices=live_prices,
            now=now_utc,
            base_url=base_url,
            fetch_funding=(tickers_override is None),
        )
    except Exception as exc:
        logger.warning("pump_microcap_shadow_update_failed", error=str(exc))

    in_band_count = sum(1 for x in items if x["market_cap_band"] == "IN_RANGE_10M_500M")
    weakness_count = sum(1 for x in items if x["stage"] == "WEAKNESS_OBSERVED")

    payload = {
        "status": "ok",
        "track": "pump_microcap",
        "track_label": "Pump-Dump Micro-Cap ($10M-$500M · Independent Track B)",
        "mode": "research_pit_and_shadow_paper",
        "orders_allowed": False,
        "telegram_enabled": False,
        "updated_at": now_utc.isoformat(),
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "target_mcap_band_usd": [MIN_TARGET_MCAP_USD, MAX_TARGET_MCAP_USD],
        "counts": {
            "gainers_scanned": len(selected),
            "in_band_10m_500m": in_band_count,
            "weakness_observed": weakness_count,
            "unknown_mcap": sum(1 for x in items if x["market_cap_band"] == "UNKNOWN_MCAP"),
        },
        "pit_ledger": pit_stats,
        "shadow_paper": shadow_paper,
        "items": items,
    }
    _atomic_json_write(snapshot_path, payload)
    return payload
