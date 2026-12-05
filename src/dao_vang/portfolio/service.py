"""Cycle orchestrator for the Multi-Strategy Blended Portfolio (Tracks A + B + C)."""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import httpx
import numpy as np
import structlog

from dao_vang.config.settings import AppSettings
from dao_vang.fibo_short.adaptive_policy_v427 import is_strong_bear_from_btc_context
from dao_vang.fibo_short.scanner_lane import _atomic_json_write, fetch_all_tickers
from dao_vang.portfolio.shadow_ledger import update_blended_shadow
from dao_vang.portfolio.stability_audit import (
    current_8h_slot_vn,
    evaluate_stability_audit,
    format_8h_telegram_report,
    load_previous_stability_audit,
    persist_stability_audit,
)
from dao_vang.strategies.adapters import (
    fibo_snapshot_to_intents,
    pump_snapshot_to_intents,
)
from dao_vang.strategies.base import StrategyIntent
from dao_vang.strategies.dikibagast_ema_rsi_1h import DikibagastEmaRsi1hStrategy
from dao_vang.strategies.registry import load_strategies_manifest

logger = structlog.get_logger(__name__)

_BTC_ATR_HTTP = httpx.Client(timeout=8.0)
_BTC_ATR_LOCK = threading.Lock()
_BTC_ATR_CACHE: dict[str, tuple[int, dict[str, Any]]] = {}


def compute_btc_atr_shock_from_klines(
    klines: Sequence[Any],
    *,
    now_ms: int | None = None,
    atr_period: int = 14,
    lookback_bars: int = 720,
    min_bars: int = 168,
) -> dict[str, Any] | None:
    """Compute strict-PIT BTC 1H Wilder ATR(14)% vs 30d (720h) rolling median ratio.

    Matches `artifacts/fibo_trend_short/shock_guards_20261203/study_shock_guards.py`
    bit-for-bit, always excluding any currently forming incomplete 1H bar.
    """
    current_ms = now_ms if now_ms is not None else int(time.time() * 1000)
    highs_l: list[float] = []
    lows_l: list[float] = []
    closes_l: list[float] = []
    close_ms_l: list[int] = []

    for row in klines:
        if isinstance(row, dict):
            h = float(row.get("high") or 0.0)
            lo = float(row.get("low") or 0.0)
            c = float(row.get("close") or 0.0)
            c_ms = int(row.get("close_time") or row.get("close_ms") or 0)
            if c_ms == 0 and row.get("open_time"):
                c_ms = int(row["open_time"]) + 3_600_000
        elif isinstance(row, (list, tuple)) and len(row) >= 7:
            h = float(row[2])
            lo = float(row[3])
            c = float(row[4])
            c_ms = int(row[6])
        else:
            continue
        if c <= 0 or h <= 0 or lo <= 0:
            continue
        # Strictly exclude incomplete forming bar (Point-in-Time discipline)
        if c_ms > current_ms:
            continue
        highs_l.append(h)
        lows_l.append(lo)
        closes_l.append(c)
        close_ms_l.append(c_ms)

    if len(closes_l) < min_bars:
        return None

    highs = np.asarray(highs_l, dtype=np.float64)
    lows = np.asarray(lows_l, dtype=np.float64)
    closes = np.asarray(closes_l, dtype=np.float64)

    prev_c = np.concatenate([[closes[0]], closes[:-1]])
    tr = np.maximum(highs - lows, np.maximum(np.abs(highs - prev_c), np.abs(lows - prev_c)))
    alpha = 1.0 / float(max(1, atr_period))
    atr = np.empty_like(tr)
    atr[0] = tr[0]
    for i in range(1, tr.shape[0]):
        atr[i] = alpha * tr[i] + (1.0 - alpha) * atr[i - 1]

    atr_pct = atr / np.maximum(closes, 1e-9) * 100.0
    window = atr_pct[-lookback_bars:]
    med_30d = float(np.median(window))
    atr14_now = float(atr_pct[-1])
    if med_30d <= 0 or not np.isfinite(med_30d) or not np.isfinite(atr14_now):
        return None

    ret_4h = ((closes[-1] / closes[-5]) - 1.0) * 100.0 if closes.shape[0] >= 5 else None
    ret_24h = ((closes[-1] / closes[-25]) - 1.0) * 100.0 if closes.shape[0] >= 25 else None
    last_close_ms = close_ms_l[-1]
    bar_close_utc = (
        datetime.fromtimestamp(last_close_ms / 1000.0, tz=timezone.utc).isoformat()
        if last_close_ms > 0
        else None
    )

    return {
        "atr_ratio": round(atr14_now / med_30d, 4),
        "atr14_pct": round(atr14_now, 4),
        "med30d_atr_pct": round(med_30d, 4),
        "ret_4h_pct": round(float(ret_4h), 3) if ret_4h is not None else None,
        "ret_24h_pct": round(float(ret_24h), 3) if ret_24h is not None else None,
        "bars_used": int(window.shape[0]),
        "bar_close_utc": bar_close_utc,
    }


def fetch_btc_atr_shock_info(
    base_url: str = "https://fapi.binance.com",
    *,
    now_ms: int | None = None,
    use_cache: bool = True,
) -> dict[str, Any] | None:
    """Fetch 760 closed BTCUSDT 1H klines (cached per closed hour) and compute G3 ATR shock ratio."""
    current_ms = now_ms if now_ms is not None else int(time.time() * 1000)
    norm_url = base_url.rstrip("/")
    expected_last_open_ms = ((current_ms // 3_600_000) - 1) * 3_600_000
    if use_cache:
        with _BTC_ATR_LOCK:
            cached = _BTC_ATR_CACHE.get(norm_url)
            if cached is not None and cached[0] == expected_last_open_ms:
                return dict(cached[1])

    try:
        resp = _BTC_ATR_HTTP.get(
            f"{norm_url}/fapi/v1/klines",
            params={"symbol": "BTCUSDT", "interval": "1h", "limit": 760},
        )
        resp.raise_for_status()
        raw = resp.json()
        info = compute_btc_atr_shock_from_klines(raw, now_ms=current_ms)
        if info is not None and use_cache:
            with _BTC_ATR_LOCK:
                _BTC_ATR_CACHE[norm_url] = (expected_last_open_ms, dict(info))
        return info
    except Exception as exc:
        logger.warning("portfolio_btc_atr_shock_fetch_failed", error=str(exc))
        return None


def _read_json_safe(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _extract_track_navs(
    fibo_snap: dict[str, Any] | None,
    pump_snap: dict[str, Any] | None,
) -> dict[str, float]:
    out: dict[str, float] = {}
    if isinstance(fibo_snap, dict):
        ch = (fibo_snap.get("challenger_v427") or {}).get("accounts") or []
        for a in ch:
            if isinstance(a, dict) and a.get("scenario_id") == "standard_vip6":
                eq = a.get("equity")
                if eq is not None:
                    out["A_fibo"] = float(eq)
                    break
    if isinstance(pump_snap, dict):
        sp = (pump_snap.get("shadow_paper") or {}).get("accounts") or []
        for a in sp:
            if isinstance(a, dict) and a.get("scenario_id") == "standard_vip6":
                eq = a.get("equity")
                if eq is not None:
                    out["B_pump"] = float(eq)
                    break
    return out


def run_portfolio_cycle(
    settings: AppSettings,
    *,
    now: datetime | None = None,
    manifest_path: Path | str | None = None,
    fibo_snapshot: dict[str, Any] | None = None,
    pump_snapshot: dict[str, Any] | None = None,
    klines_1h_override: dict[str, Sequence[dict[str, Any]]] | None = None,
    live_prices_override: dict[str, float] | None = None,
    btc_atr_shock_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run one cycle collecting intents from Tracks A, B, C and updating Blended Shadow."""
    t0 = time.perf_counter()
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    manifest = load_strategies_manifest(manifest_path)

    data_dir = settings.paths.data_dir
    fibo_snap = (
        fibo_snapshot
        if fibo_snapshot is not None
        else _read_json_safe(data_dir / "fibo_trend_short" / "snapshot.json")
    )
    pump_snap = (
        pump_snapshot
        if pump_snapshot is not None
        else _read_json_safe(data_dir / "pump_microcap" / "snapshot.json")
    )

    base_url = str(settings.binance.base_url).rstrip("/")
    intents: list[StrategyIntent] = []

    enabled = manifest.enabled_strategies()
    if "fibo_short_v421" in enabled:
        intents.extend(fibo_snapshot_to_intents(fibo_snap, now_utc=now_utc))
    if "pump_microcap_v1" in enabled:
        intents.extend(pump_snapshot_to_intents(pump_snap, now_utc=now_utc))
    if "dikibagast_ema_rsi_1h" in enabled:
        reg_c = enabled["dikibagast_ema_rsi_1h"]
        syms = reg_c.universe if isinstance(reg_c.universe, tuple) else ("BTCUSDT", "ETHUSDT")
        strat_c = DikibagastEmaRsi1hStrategy(symbols=syms, base_url=base_url)
        ctx = {"klines_1h": klines_1h_override} if klines_1h_override is not None else {}
        intents.extend(strat_c.evaluate(now_utc=now_utc, context=ctx))

    live_prices: dict[str, float] = dict(live_prices_override or {})
    if not live_prices:
        try:
            for t in fetch_all_tickers(base_url):
                sym = str(t.get("symbol") or "").upper()
                px = float(t.get("lastPrice") or 0.0)
                if sym and px > 0:
                    live_prices[sym] = px
        except Exception as exc:
            logger.warning("portfolio_tickers_fetch_failed", error=str(exc))

    btc_atr_info = btc_atr_shock_override
    if btc_atr_info is None and live_prices_override is None:
        btc_atr_info = fetch_btc_atr_shock_info(
            base_url, now_ms=int(now_utc.timestamp() * 1000)
        )

    strong_bear_active, btc_ewmac_d1 = is_strong_bear_from_btc_context(
        (fibo_snap or {}).get("btc_context"),
        ewmac_d1_threshold=manifest.portfolio.strong_bear_ewmac_d1_threshold,
    )

    storage_dir = data_dir / "portfolio"
    summary = update_blended_shadow(
        storage_dir=storage_dir,
        manifest=manifest,
        intents=intents,
        live_prices=live_prices,
        now=now_utc,
        track_navs=_extract_track_navs(fibo_snap, pump_snap),
        base_url=base_url,
        fetch_funding=(live_prices_override is None),
        btc_atr_shock_info=btc_atr_info,
        strong_bear_active=strong_bear_active,
        btc_ewmac_d1=btc_ewmac_d1,
    )
    summary["elapsed_s"] = round(time.perf_counter() - t0, 2)
    summary["intents_this_cycle"] = {
        "total": len(intents),
        "by_strategy": {
            sid: sum(1 for i in intents if i.strategy_id == sid)
            for sid in manifest.strategies
        },
        "items": [i.to_dict() for i in intents[:30]],
    }

    _atomic_json_write(storage_dir / "snapshot.json", summary)

    # Trigger 8-hour stability & anomaly audit automatically at 00:00 / 08:00 / 16:00 VN
    if live_prices_override is None:
        try:
            run_stability_audit_8h(
                settings,
                now=now_utc,
                force=False,
                send_telegram=True,
                fibo_snapshot=fibo_snap,
                pump_snapshot=pump_snap,
                portfolio_snapshot=summary,
            )
        except Exception as exc:
            logger.warning("stability_audit_8h_warning", error=str(exc))
    return summary


def _read_local_disk_usage(path: Path) -> dict[str, Any]:
    try:
        import shutil

        du = shutil.disk_usage(path)
        used_pct = round(100.0 * du.used / max(1, du.total), 1)
        return {"used_percent": used_pct, "free_bytes": du.free}
    except Exception:
        return {}


def _fetch_internal_json(url: str, timeout: float = 5.0) -> dict[str, Any] | None:
    try:
        import urllib.request

        req = urllib.request.Request(url, headers={"User-Agent": "StabilityAudit8h/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                return data if isinstance(data, dict) else None
    except Exception:
        return None
    return None


def run_stability_audit_8h(
    settings: AppSettings,
    *,
    now: datetime | None = None,
    force: bool = False,
    send_telegram: bool = True,
    internal_api_base: str = "http://daovang-oracle-web:8000",
    ready_payload: dict[str, Any] | None = None,
    paper_oos_payload: dict[str, Any] | None = None,
    fibo_snapshot: dict[str, Any] | None = None,
    pump_snapshot: dict[str, Any] | None = None,
    portfolio_snapshot: dict[str, Any] | None = None,
    execution_dashboard: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Run and persist one 8-hour stability & anomaly checkpoint (00h / 08h / 16h VN).

    Idempotent per 8h slot unless `force=True`. Operational reports are dispatched ONLY
    to `telegram.shadow_chat_id` (never to the public alert channel).
    """
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    slot_vn = current_8h_slot_vn(now_utc)
    data_dir = settings.paths.data_dir
    latest_path = data_dir / "portfolio" / "stability_audit_latest.json"

    existing_latest = _read_json_safe(latest_path)
    last_rec = (existing_latest or {}).get("latest") if isinstance(existing_latest, dict) else None
    if not force and isinstance(last_rec, dict) and last_rec.get("slot_vn") == slot_vn:
        return last_rec

    fibo_snap = (
        fibo_snapshot
        if fibo_snapshot is not None
        else _read_json_safe(data_dir / "fibo_trend_short" / "snapshot.json")
    )
    pump_snap = (
        pump_snapshot
        if pump_snapshot is not None
        else _read_json_safe(data_dir / "pump_microcap" / "snapshot.json")
    )
    port_snap = (
        portfolio_snapshot
        if portfolio_snapshot is not None
        else _read_json_safe(data_dir / "portfolio" / "snapshot.json")
    )

    api_base = internal_api_base.rstrip("/")
    ready = ready_payload
    if ready is None:
        ready = _fetch_internal_json(f"{api_base}/api/ready") or {
            "status": "ok",
            "checks": {"disk": _read_local_disk_usage(data_dir)},
        }
    paper_oos = paper_oos_payload
    if paper_oos is None:
        paper_oos = _fetch_internal_json(f"{api_base}/api/fibo-short/paper-oos")
    exec_dash = execution_dashboard
    if exec_dash is None:
        exec_dash = _fetch_internal_json(f"{api_base}/api/execution/dashboard?period=24h")
        if exec_dash is None:
            try:
                from dao_vang.web.execution_dashboard import (
                    dashboard as build_exec_dashboard,
                )

                exec_dash = build_exec_dashboard(settings, period="24h")
            except Exception:
                exec_dash = None

    prev_audit = load_previous_stability_audit(data_dir, exclude_slot=slot_vn)
    audit = evaluate_stability_audit(
        now_utc=now_utc,
        ready_payload=ready,
        paper_oos_payload=paper_oos,
        fibo_snapshot=fibo_snap,
        pump_snapshot=pump_snap,
        portfolio_snapshot=port_snap,
        execution_dashboard=exec_dash,
        previous_audit=prev_audit,
    )

    sent = False
    operating_mode = (
        str(getattr(settings.scanner, "operating_mode", "research") or "research").strip().lower()
    )
    shadow_chat_id = settings.telegram.shadow_chat_id
    if (
        send_telegram
        and operating_mode != "research"
        and settings.telegram.bot_token
        and shadow_chat_id
        and shadow_chat_id != settings.telegram.chat_id
    ):
        ks_active = False
        ks_path = getattr(settings.scanner, "kill_switch_path", None)
        if ks_path:
            from dao_vang.scanner.operations import KillSwitch

            ks_active = KillSwitch(ks_path).active
        if not ks_active:
            try:
                from dao_vang.alerts.telegram import TelegramNotifier

                notifier = TelegramNotifier(
                    settings.telegram,
                    web_base_url=settings.web.public_url,
                )
                msg = format_8h_telegram_report(audit, public_url=settings.web.public_url)
                sent = bool(notifier.send_message(msg, chat_id=shadow_chat_id))
            except Exception as exc:
                logger.warning("stability_audit_8h_telegram_failed", error=str(exc))

    audit["telegram_sent"] = sent
    persist_stability_audit(data_dir, audit)
    return audit
