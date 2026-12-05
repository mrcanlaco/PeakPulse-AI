"""Isolated SQLite Shadow Ledger for the Blended Multi-Strategy Portfolio (A+B+C).

Maintains:
- Two blended shadow accounts (`blended__standard_vip6` and `blended__stress_regular`)
  with real 8h funding settlements, per-strategy PnL attribution, conflict audit log,
  and daily NAV snapshots.
- A standalone Track C (`DikibagastEmaRsi1h`) shadow sub-ledger so Track C performance
  can be compared apples-to-apples alongside Track A, Track B, and the Blended Portfolio.
- Pearson 3x3 daily return correlation matrix (only populated once >= 14 overlapping
  daily observations exist; never fabricates numbers).
"""

from __future__ import annotations

import json
import math
import sqlite3
import time
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import httpx

from dao_vang.portfolio.mixer import mix_strategy_intents
from dao_vang.portfolio.models import ApprovedAllocation
from dao_vang.pump_microcap.shadow_ledger import fetch_funding_settlements
from dao_vang.strategies.base import StrategyIntent
from dao_vang.strategies.registry import StrategiesManifest

BLENDED_SCENARIOS: dict[str, dict[str, float]] = {
    "standard_vip6": {"fee_bps": 2.5, "slippage_bps": 10.0},
    "stress_regular": {"fee_bps": 5.0, "slippage_bps": 50.0},
}
MAKER_TP_SCENARIO: dict[str, float] = {"fee_bps": 2.0, "slippage_bps": 0.0}
BASE_EQUITY = 10_000.0
MIN_CORR_DAYS = 14
_DEPTH_HTTP = httpx.Client(timeout=3.0)


def _median(vals: Sequence[float]) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)
    mid = n // 2
    return round(s[mid] if n % 2 == 1 else (s[mid - 1] + s[mid]) / 2.0, 3)


def _percentile(vals: Sequence[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(math.ceil(q * len(s))) - 1))
    return round(s[idx], 3)


def compute_l2_orderbook_impact(
    bids: Sequence[Sequence[Any]],
    asks: Sequence[Sequence[Any]],
    *,
    side: str,
    notional_10k_usd: float,
    notional_50k_usd: float | None = None,
    quote_latency_ms: float = 0.0,
) -> dict[str, Any] | None:
    """Compute real L1 spread and L2 VWAP market impact for both $10k and $50k order sizes."""
    parsed_bids = [(float(lv[0]), float(lv[1])) for lv in bids if len(lv) >= 2 and float(lv[0]) > 0 and float(lv[1]) > 0]
    parsed_asks = [(float(lv[0]), float(lv[1])) for lv in asks if len(lv) >= 2 and float(lv[0]) > 0 and float(lv[1]) > 0]
    if not parsed_bids or not parsed_asks:
        return None

    best_bid = parsed_bids[0][0]
    best_ask = parsed_asks[0][0]
    mid = (best_bid + best_ask) / 2.0
    if best_bid <= 0 or best_ask <= 0 or mid <= 0:
        return None

    spread_bps = (best_ask - best_bid) / mid * 10_000.0
    side_u = side.upper()
    book = parsed_asks if side_u == "LONG" else parsed_bids
    top_px = best_ask if side_u == "LONG" else best_bid

    if side_u == "LONG":
        max_px = best_ask * 1.005
        depth_50bps_usd = sum(px * qty for px, qty in parsed_asks if px <= max_px)
    else:
        min_px = best_bid * 0.995
        depth_50bps_usd = sum(px * qty for px, qty in parsed_bids if px >= min_px)

    def _walk(target_usd: float) -> tuple[float, bool]:
        if target_usd <= 0:
            return 0.0, False
        rem_usd = target_usd
        total_qty = 0.0
        total_cost = 0.0
        for px, qty in book:
            lvl_usd = px * qty
            take_usd = min(rem_usd, lvl_usd)
            total_qty += take_usd / px
            total_cost += take_usd
            rem_usd -= take_usd
            if rem_usd <= 1e-9:
                break
        exhausted = rem_usd > 1e-6
        if exhausted and book:
            last_px = book[-1][0]
            total_qty += rem_usd / last_px
            total_cost += rem_usd
        vwap = total_cost / total_qty if total_qty > 0 else top_px
        impact = ((vwap - top_px) / top_px * 10_000.0) if side_u == "LONG" else ((top_px - vwap) / top_px * 10_000.0)
        return max(0.0, impact), exhausted

    n10 = max(1.0, float(notional_10k_usd))
    n50 = max(n10, float(notional_50k_usd if notional_50k_usd is not None else n10 * 5.0))
    imp10, _ = _walk(n10)
    imp50, exhausted50 = _walk(n50)

    return {
        "best_bid": best_bid,
        "best_ask": best_ask,
        "spread_bps": round(spread_bps, 3),
        "notional_10k_usd": round(n10, 2),
        "notional_50k_usd": round(n50, 2),
        "l2_impact_10k_bps": round(imp10, 3),
        "l2_impact_50k_bps": round(imp50, 3),
        "depth_50bps_usd": round(depth_50bps_usd, 2),
        "depth_exhausted_50k": exhausted50,
        "quote_latency_ms": round(max(0.0, float(quote_latency_ms)), 1),
    }


def fetch_l1_l2_execution_probe(
    symbol: str,
    side: str,
    notional_10k_usd: float,
    *,
    base_url: str = "https://fapi.binance.com",
) -> dict[str, Any] | None:
    """Fetch live Binance Futures L2 orderbook (top 20 levels) for real slippage telemetry."""
    url = f"{base_url.rstrip('/')}/fapi/v1/depth"
    t0 = time.perf_counter()
    try:
        resp = _DEPTH_HTTP.get(url, params={"symbol": symbol.upper(), "limit": 20})
        if resp.status_code != 200:
            return None
        data = resp.json()
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return compute_l2_orderbook_impact(
            data.get("bids") or [],
            data.get("asks") or [],
            side=side,
            notional_10k_usd=notional_10k_usd,
            notional_50k_usd=notional_10k_usd * 5.0,
            quote_latency_ms=latency_ms,
        )
    except Exception:
        return None


def _pct_of_base(amount_usd: float) -> float:
    return (float(amount_usd) / BASE_EQUITY) * 100.0


def _migrate_account_base_equity(acc: dict[str, Any], scale: float) -> None:
    acc["equity"] = float(acc.get("equity", 100.0)) * scale
    acc["peak_equity"] = float(acc.get("peak_equity", 100.0)) * scale
    if isinstance(acc.get("equity_24h_points"), list):
        acc["equity_24h_points"] = [
            [int(p[0]), round(float(p[1]) * scale, 4)]
            for p in acc["equity_24h_points"]
            if isinstance(p, (list, tuple)) and len(p) >= 2
        ]
    for pos in (acc.get("positions") or {}).values():
        if not isinstance(pos, dict):
            continue
        pos["qty"] = float(pos.get("qty", 0.0)) * scale
        pos["realized_pnl"] = float(pos.get("realized_pnl", 0.0)) * scale
        pos["fees"] = float(pos.get("fees", 0.0)) * scale
        pos["slippage"] = float(pos.get("slippage", 0.0)) * scale
        pos["funding"] = float(pos.get("funding", 0.0)) * scale
    for tr in acc.get("closed_trades") or []:
        if isinstance(tr, dict) and "pnl_usd" not in tr:
            tr["pnl_usd"] = round(float(tr.get("nav_pnl_pct", 0.0)) * BASE_EQUITY / 100.0, 2)


def _ensure_base_equity_migrated(state: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Idempotently migrate legacy 100-NAV state to 10,000 USD base without altering returns or DD."""
    old_base = float(state.get("base_equity") or 100.0)
    migrated = False
    if abs(old_base - BASE_EQUITY) > 1e-6 and old_base > 0:
        scale = BASE_EQUITY / old_base
        for grp_key in ("accounts", "track_c_standalone"):
            for acc in (state.get(grp_key) or {}).values():
                if isinstance(acc, dict):
                    _migrate_account_base_equity(acc, scale)
        migrated = True
    state["base_equity"] = BASE_EQUITY
    return state, migrated


def _fill(side_action: str, reference: float, qty: float, fee_bps: float, slippage_bps: float) -> dict[str, float]:
    """`side_action` is `'BUY'` or `'SELL'`."""
    price = reference * (1.0 + (1.0 if side_action == "BUY" else -1.0) * slippage_bps / 10_000.0)
    notional = qty * price
    fee = notional * fee_bps / 10_000.0
    slip = qty * abs(price - reference)
    return {"execution_price": price, "notional": notional, "fee": fee, "slippage": slip}


def _init_account(account_id: str, scenario_id: str, started_at: str) -> dict[str, Any]:
    return {
        "account_id": account_id,
        "scenario_id": scenario_id,
        "started_at_utc": started_at,
        "equity": BASE_EQUITY,
        "peak_equity": BASE_EQUITY,
        "max_dd_pct": 0.0,
        "fees_pct": 0.0,
        "slippage_pct": 0.0,
        "funding_pct": 0.0,
        "positions": {},
        "closed_trades": [],
        "consumed_intents": [],
        "cooldown_until_ms": {},
        "equity_24h_points": [],
        "daily_loss_pause_until_ms": 0,
        "daily_loss_reset_ms": 0,
        "last_loss_24h_pct": 0.0,
        "rejected": {},
        "attribution_pnl": {},  # strategy_id -> cumulative realized nav_pnl_pct
        "conflicts": [],
    }


class BlendedShadowStore:
    """Self-contained SQLite persistence for Blended Multi-Strategy Shadow OOS."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS blended_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    updated_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_nav_series (
                    date_utc TEXT NOT NULL,
                    series_id TEXT NOT NULL,
                    nav REAL NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (date_utc, series_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS blended_l1_l2_samples (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    recorded_at_utc TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    tracks TEXT NOT NULL,
                    notional_10k_usd REAL NOT NULL,
                    spread_bps REAL NOT NULL,
                    l2_impact_10k_bps REAL NOT NULL,
                    l2_impact_50k_bps REAL NOT NULL,
                    depth_50bps_usd REAL NOT NULL,
                    quote_latency_ms REAL NOT NULL,
                    depth_exhausted_50k INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.commit()

    def load(self, now_iso: str) -> dict[str, Any]:
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            row = conn.execute("SELECT payload FROM blended_state WHERE id = 1").fetchone()
        if row and row[0]:
            try:
                data = json.loads(row[0])
                if isinstance(data, dict) and isinstance(data.get("accounts"), dict):
                    data, migrated = _ensure_base_equity_migrated(data)
                    if migrated:
                        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
                            conn.execute(
                                "UPDATE daily_nav_series SET nav = nav * ? WHERE nav < 1000.0",
                                (BASE_EQUITY / 100.0,),
                            )
                            conn.commit()
                    return data
            except json.JSONDecodeError:
                pass
        return {
            "version": "blended_portfolio_shadow_v1",
            "base_equity": BASE_EQUITY,
            "orders_allowed": False,
            "started_at_utc": now_iso,
            "updated_at_utc": now_iso,
            "accounts": {
                f"blended__{sid}": _init_account(f"blended__{sid}", sid, now_iso)
                for sid in BLENDED_SCENARIOS
            },
            "track_c_standalone": {
                f"dikibagast__{sid}": _init_account(f"dikibagast__{sid}", sid, now_iso)
                for sid in BLENDED_SCENARIOS
            },
        }

    def save(self, state: dict[str, Any], now_iso: str) -> None:
        state["updated_at_utc"] = now_iso
        state["orders_allowed"] = False
        payload = json.dumps(state, ensure_ascii=False)
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            conn.execute(
                """
                INSERT INTO blended_state (id, updated_at, payload)
                VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET updated_at = excluded.updated_at, payload = excluded.payload
                """,
                (now_iso, payload),
            )
            conn.commit()

    def record_daily_nav(self, date_utc: str, nav_map: dict[str, float], now_iso: str) -> None:
        if not nav_map:
            return
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            for sid, nav in nav_map.items():
                if math.isfinite(nav) and nav > 0:
                    conn.execute(
                        """
                        INSERT INTO daily_nav_series (date_utc, series_id, nav, updated_at)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(date_utc, series_id) DO UPDATE SET nav = excluded.nav, updated_at = excluded.updated_at
                        """,
                        (date_utc, sid, float(nav), now_iso),
                    )
            conn.commit()

    def record_l1_l2_sample(
        self,
        *,
        recorded_at_utc: str,
        symbol: str,
        side: str,
        tracks: str,
        probe: dict[str, Any],
    ) -> None:
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            conn.execute(
                """
                INSERT INTO blended_l1_l2_samples (
                    recorded_at_utc, symbol, side, tracks, notional_10k_usd,
                    spread_bps, l2_impact_10k_bps, l2_impact_50k_bps,
                    depth_50bps_usd, quote_latency_ms, depth_exhausted_50k
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    recorded_at_utc,
                    symbol.upper(),
                    side.upper(),
                    tracks,
                    float(probe["notional_10k_usd"]),
                    float(probe["spread_bps"]),
                    float(probe["l2_impact_10k_bps"]),
                    float(probe["l2_impact_50k_bps"]),
                    float(probe["depth_50bps_usd"]),
                    float(probe["quote_latency_ms"]),
                    1 if probe.get("depth_exhausted_50k") else 0,
                ),
            )
            conn.commit()

    def summarize_microstructure(self) -> dict[str, Any]:
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            rows = conn.execute(
                """
                SELECT recorded_at_utc, symbol, side, tracks, notional_10k_usd,
                       spread_bps, l2_impact_10k_bps, l2_impact_50k_bps,
                       depth_50bps_usd, quote_latency_ms, depth_exhausted_50k
                FROM blended_l1_l2_samples
                ORDER BY id DESC
                LIMIT 500
                """
            ).fetchall()

        if not rows:
            return {
                "samples": 0,
                "median_spread_bps": None,
                "median_l2_impact_10k_bps": None,
                "median_l2_impact_50k_bps": None,
                "p95_l2_impact_50k_bps": None,
                "median_depth_50bps_usd": None,
                "median_quote_latency_ms": None,
                "depth_exhausted_50k_count": 0,
                "latest": None,
            }

        spreads = [float(r[5]) for r in rows]
        imp10 = [float(r[6]) for r in rows]
        imp50 = [float(r[7]) for r in rows]
        depths = [float(r[8]) for r in rows]
        lats = [float(r[9]) for r in rows]
        exhausted = sum(int(r[10]) for r in rows)
        r0 = rows[0]
        return {
            "samples": len(rows),
            "median_spread_bps": _median(spreads),
            "median_l2_impact_10k_bps": _median(imp10),
            "median_l2_impact_50k_bps": _median(imp50),
            "p95_l2_impact_50k_bps": _percentile(imp50, 0.95),
            "median_depth_50bps_usd": _median(depths),
            "median_quote_latency_ms": _median(lats),
            "depth_exhausted_50k_count": exhausted,
            "latest": {
                "recorded_at_utc": r0[0],
                "symbol": r0[1],
                "side": r0[2],
                "tracks": r0[3],
                "notional_10k_usd": round(float(r0[4]), 2),
                "spread_bps": round(float(r0[5]), 3),
                "l2_impact_10k_bps": round(float(r0[6]), 3),
                "l2_impact_50k_bps": round(float(r0[7]), 3),
                "depth_50bps_usd": round(float(r0[8]), 2),
                "quote_latency_ms": round(float(r0[9]), 1),
                "depth_exhausted_50k": bool(r0[10]),
            },
        }

    def compute_correlation_matrix(
        self,
        series_ids: Sequence[str] = ("A_fibo", "B_pump", "C_dikibagast", "BLENDED"),
    ) -> dict[str, Any]:
        """Compute Pearson daily return correlation matrix (returns `null` cells if < MIN_CORR_DAYS)."""
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            rows = conn.execute(
                "SELECT date_utc, series_id, nav FROM daily_nav_series ORDER BY date_utc ASC"
            ).fetchall()

        by_series: dict[str, list[tuple[str, float]]] = {}
        for d_utc, sid, nav in rows:
            by_series.setdefault(str(sid), []).append((str(d_utc), float(nav)))

        daily_returns: dict[str, dict[str, float]] = {}
        for sid, pts in by_series.items():
            rets: dict[str, float] = {}
            for i in range(1, len(pts)):
                prev_nav = pts[i - 1][1]
                cur_date, cur_nav = pts[i]
                if prev_nav > 0:
                    rets[cur_date] = (cur_nav - prev_nav) / prev_nav
            daily_returns[sid] = rets

        matrix: dict[str, dict[str, float | None]] = {}
        min_overlap = 999_999
        for s1 in series_ids:
            matrix[s1] = {}
            r1 = daily_returns.get(s1, {})
            for s2 in series_ids:
                if s1 == s2:
                    matrix[s1][s2] = 1.0 if len(r1) >= MIN_CORR_DAYS else None
                    continue
                r2 = daily_returns.get(s2, {})
                common = sorted(set(r1.keys()) & set(r2.keys()))
                min_overlap = min(min_overlap, len(common))
                if len(common) < MIN_CORR_DAYS:
                    matrix[s1][s2] = None
                    continue
                xs = [r1[d] for d in common]
                ys = [r2[d] for d in common]
                mx = sum(xs) / len(xs)
                my = sum(ys) / len(ys)
                cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
                vx = sum((x - mx) ** 2 for x in xs)
                vy = sum((y - my) ** 2 for y in ys)
                denom = math.sqrt(vx * vy)
                matrix[s1][s2] = round(cov / denom, 4) if denom > 1e-12 else 0.0

        observed_days = max((len(v) for v in daily_returns.values()), default=0)
        return {
            "series": list(series_ids),
            "min_days_required": MIN_CORR_DAYS,
            "observed_return_days": observed_days,
            "ready": observed_days >= MIN_CORR_DAYS,
            "matrix": matrix,
        }

    def build_nav_comparison(
        self,
        series_ids: Sequence[str] = ("A_fibo", "B_pump", "C_dikibagast", "BLENDED"),
        weights: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        """Build 4-series daily NAV overlay curve and diversification benefit metrics."""
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            rows = conn.execute(
                "SELECT date_utc, series_id, nav FROM daily_nav_series ORDER BY date_utc ASC"
            ).fetchall()

        by_date: dict[str, dict[str, float]] = {}
        by_series: dict[str, list[tuple[str, float]]] = {}
        for d_utc, sid, nav in rows:
            s = str(sid)
            val = float(nav)
            if not math.isfinite(val) or val <= 0:
                continue
            by_date.setdefault(str(d_utc), {})[s] = val
            by_series.setdefault(s, []).append((str(d_utc), val))

        dates = sorted(by_date.keys())
        nav_curve: list[dict[str, Any]] = []
        for d in dates:
            point: dict[str, Any] = {"date_utc": d}
            for sid in series_ids:
                val = by_date[d].get(sid)
                if val is not None:
                    point[f"{sid}_usd"] = round(val, 2)
                    point[f"{sid}_pct"] = round((val / BASE_EQUITY - 1.0) * 100.0, 4)
                else:
                    point[f"{sid}_usd"] = None
                    point[f"{sid}_pct"] = None
            nav_curve.append(point)

        # Compute per-series return, max_dd, and daily volatility
        series_stats: dict[str, dict[str, Any]] = {}
        daily_rets_by_series: dict[str, dict[str, float]] = {}
        for sid in series_ids:
            pts = by_series.get(sid) or []
            if not pts:
                series_stats[sid] = {
                    "days": 0,
                    "latest_equity_10k": BASE_EQUITY,
                    "return_pct": 0.0,
                    "max_dd_pct": 0.0,
                    "return_to_dd": None,
                    "daily_vol_pct": None,
                }
                daily_rets_by_series[sid] = {}
                continue

            peak = BASE_EQUITY
            max_dd = 0.0
            rets: dict[str, float] = {}
            for i, (d_utc, nav) in enumerate(pts):
                peak = max(peak, nav)
                if peak > 0:
                    max_dd = max(max_dd, (1.0 - nav / peak) * 100.0)
                if i > 0 and pts[i - 1][1] > 0:
                    rets[d_utc] = (nav - pts[i - 1][1]) / pts[i - 1][1]
            daily_rets_by_series[sid] = rets
            latest_nav = pts[-1][1]
            ret_pct = (latest_nav / BASE_EQUITY - 1.0) * 100.0
            vol_pct: float | None = None
            if len(rets) >= 2:
                vals = list(rets.values())
                mean = sum(vals) / len(vals)
                var = sum((x - mean) ** 2 for x in vals) / (len(vals) - 1)
                vol_pct = round(math.sqrt(var) * 100.0, 4)

            series_stats[sid] = {
                "days": len(pts),
                "latest_equity_10k": round(latest_nav, 2),
                "return_pct": round(ret_pct, 4),
                "max_dd_pct": round(max_dd, 4),
                "return_to_dd": round(ret_pct / max_dd, 3) if max_dd > 1e-6 else None,
                "daily_vol_pct": vol_pct,
            }

        # Diversification Ratio = (sum w_i * sigma_i) / sigma_blended (only when >= MIN_CORR_DAYS)
        default_w = weights or {"A_fibo": 0.50, "B_pump": 0.20, "C_dikibagast": 0.30}
        div_ratio: float | None = None
        blended_rets = daily_rets_by_series.get("BLENDED") or {}
        if len(blended_rets) >= MIN_CORR_DAYS:
            b_vol = series_stats["BLENDED"].get("daily_vol_pct")
            weighted_vol_sum = 0.0
            all_have_vol = True
            for comp_sid, w in default_w.items():
                v = (series_stats.get(comp_sid) or {}).get("daily_vol_pct")
                if v is None:
                    all_have_vol = False
                    break
                weighted_vol_sum += w * float(v)
            if all_have_vol and b_vol is not None and float(b_vol) > 1e-9:
                div_ratio = round(weighted_vol_sum / float(b_vol), 3)

        return {
            "nav_curve": nav_curve,
            "diversification": {
                "observed_days": len(dates),
                "min_days_for_ratio": MIN_CORR_DAYS,
                "diversification_ratio": div_ratio,
                "series_stats": series_stats,
            },
        }


def _unrealized_pnl(pos: dict[str, Any]) -> float:
    qty = float(pos["qty"])
    rem = float(pos["rem"])
    entry = float(pos["entry_price"])
    mark = float(pos["mark_price"])
    sign = 1.0 if pos["side"] == "LONG" else -1.0
    return sign * qty * rem * (mark - entry)


def _update_peak_dd(acc: dict[str, Any]) -> float:
    unreal = sum(_unrealized_pnl(p) for p in (acc.get("positions") or {}).values())
    mark_eq = float(acc.get("equity", BASE_EQUITY)) + unreal
    acc["peak_equity"] = max(float(acc.get("peak_equity", BASE_EQUITY)), mark_eq)
    if acc["peak_equity"] > 0:
        dd = (1.0 - mark_eq / acc["peak_equity"]) * 100.0
        acc["max_dd_pct"] = max(float(acc.get("max_dd_pct", 0.0)), dd)
    return mark_eq


def _iso_to_ms(raw: Any) -> int:
    if not isinstance(raw, str) or not raw.strip():
        return 0
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    except ValueError:
        return 0


def _mark_equity_with_prices(acc: dict[str, Any], live_prices: dict[str, float]) -> float:
    unreal = 0.0
    for pos in (acc.get("positions") or {}).values():
        sym = str(pos.get("symbol") or "").upper()
        px = float(live_prices.get(sym) or pos.get("mark_price") or pos["entry_price"])
        sign = 1.0 if pos.get("side") == "LONG" else -1.0
        unreal += sign * float(pos["qty"]) * float(pos["rem"]) * (px - float(pos["entry_price"]))
    return float(acc.get("equity", BASE_EQUITY)) + unreal


def _update_rolling_24h_loss(
    acc: dict[str, Any],
    mark_eq: float,
    now_ms: int,
    *,
    pause_pct: float,
    cooldown_hours: int,
) -> tuple[float, bool]:
    """Track rolling 24h peak equity and enforce 24h loss circuit breaker with clean cooldown reset."""
    cutoff_24h = now_ms - 86_400_000
    pts: list[list[float | int]] = [
        [int(p[0]), float(p[1])]
        for p in (acc.get("equity_24h_points") or [])
        if isinstance(p, (list, tuple)) and len(p) >= 2 and int(p[0]) >= cutoff_24h
    ]
    if (
        not pts
        or (now_ms - int(pts[-1][0]) >= 300_000)
        or mark_eq > float(pts[-1][1])
        or abs(mark_eq - float(pts[-1][1])) >= 1.0
    ):
        if pts and int(pts[-1][0]) == now_ms:
            pts[-1] = [now_ms, round(mark_eq, 4)]
        else:
            pts.append([now_ms, round(mark_eq, 4)])
    if len(pts) > 500:
        pts = pts[-500:]
    acc["equity_24h_points"] = pts

    peak_24h = max([mark_eq, *(float(p[1]) for p in pts)])
    loss_24h_pct = max(0.0, (1.0 - mark_eq / peak_24h) * 100.0) if peak_24h > 0 else 0.0

    pause_until_ms = int(acc.get("daily_loss_pause_until_ms") or 0)
    if now_ms < pause_until_ms:
        return round(loss_24h_pct, 4), True

    # Evaluate fresh breach only since the later of (now - 24h) or last cooldown expiry
    reset_ms = int(acc.get("daily_loss_reset_ms") or 0)
    active_pts = [float(p[1]) for p in pts if int(p[0]) >= reset_ms]
    active_peak = max([mark_eq, *active_pts]) if active_pts else mark_eq
    active_loss_pct = max(0.0, (1.0 - mark_eq / active_peak) * 100.0) if active_peak > 0 else 0.0

    if pause_pct > 0 and active_loss_pct >= pause_pct:
        new_until = now_ms + int(cooldown_hours) * 3_600_000
        acc["daily_loss_pause_until_ms"] = new_until
        acc["daily_loss_reset_ms"] = new_until
        return round(loss_24h_pct, 4), True

    return round(loss_24h_pct, 4), False


def _close_position(
    acc: dict[str, Any],
    pid: str,
    pos: dict[str, Any],
    *,
    exit_price: float,
    exit_reason: str,
    now_iso: str,
    scen: dict[str, float],
    maker: bool = False,
    now_ms: int | None = None,
) -> None:
    qty = float(pos["qty"])
    rem = float(pos["rem"])
    entry = float(pos["entry_price"])
    side = pos["side"]
    close_action = "SELL" if side == "LONG" else "BUY"
    fill_cfg = MAKER_TP_SCENARIO if maker else scen
    out = _fill(close_action, exit_price, qty * rem, **fill_cfg)
    sign = 1.0 if side == "LONG" else -1.0
    gross = sign * qty * rem * (exit_price - entry)
    net = gross - out["fee"] - out["slippage"]
    acc["equity"] += net
    acc["fees_pct"] += _pct_of_base(out["fee"])
    acc["slippage_pct"] += _pct_of_base(out["slippage"])
    pos["realized_pnl"] += net
    pos["fees"] += out["fee"]
    pos["slippage"] += out["slippage"]
    pos["rem"] = 0.0

    # Attribute realized PnL (% NAV) across contributing strategies
    realized_pct = _pct_of_base(float(pos["realized_pnl"]))
    attr_map = acc.setdefault("attribution_pnl", {})
    for leg in pos.get("attributions") or []:
        sid = str(leg.get("strategy_id") or "")
        share = float(leg.get("share") or 0.0)
        if sid and share > 0:
            attr_map[sid] = round(float(attr_map.get(sid, 0.0)) + realized_pct * share, 4)

    closed_rec = {
        "id": pid,
        "symbol": pos["symbol"],
        "side": side,
        "entry_utc": pos["entry_utc"],
        "exit_utc": now_iso,
        "entry_price": entry,
        "exit_price": exit_price,
        "pnl_usd": round(float(pos["realized_pnl"]), 2),
        "nav_pnl_pct": round(realized_pct, 4),
        "fees_pct": round(_pct_of_base(float(pos["fees"])), 4),
        "slippage_pct": round(_pct_of_base(float(pos["slippage"])), 4),
        "funding_pct": round(_pct_of_base(float(pos.get("funding", 0.0))), 4),
        "exit_reason": exit_reason,
        "attributions": pos.get("attributions") or [],
    }
    acc["closed_trades"].append(closed_rec)
    if len(acc["closed_trades"]) > 500:
        acc["closed_trades"] = acc["closed_trades"][-500:]
    # Per-(strategy, symbol) cooldown to prevent immediate stop-loss whipsaw re-entries
    if now_ms is not None:
        cd_hours = 12 if exit_reason == "stop_loss" else 4
        cd_map = acc.setdefault("cooldown_until_ms", {})
        sym_u = str(pos.get("symbol") or "").upper()
        for leg in pos.get("attributions") or []:
            sid = str(leg.get("strategy_id") or "")
            if sid and sym_u:
                cd_map[f"{sid}|{sym_u}"] = max(
                    int(cd_map.get(f"{sid}|{sym_u}", 0)),
                    now_ms + cd_hours * 3_600_000,
                )
    del acc["positions"][pid]


def _mark_and_manage_positions(
    acc: dict[str, Any],
    live_prices: dict[str, float],
    funding_by_symbol: dict[str, list[dict[str, Any]]],
    exit_intents: Sequence[StrategyIntent],
    now_ms: int,
    now_iso: str,
    scen: dict[str, float],
) -> None:
    positions = acc["positions"]
    exit_keys = {(e.strategy_id, e.symbol.upper(), e.side) for e in exit_intents}

    for pid, pos in list(positions.items()):
        sym = pos["symbol"]
        side = pos["side"]
        px = float(live_prices.get(sym) or pos.get("mark_price") or pos["entry_price"])
        if px <= 0:
            continue
        pos["mark_price"] = px

        # Apply real Binance 8h funding settlements (SHORT receives +, LONG pays +)
        last_ft = int(pos.get("last_funding_ms") or pos["entry_ts_ms"])
        for f_ev in funding_by_symbol.get(sym) or []:
            ft = int(f_ev.get("funding_time") or f_ev.get("fundingTime") or 0)
            if ft > last_ft and ft <= now_ms:
                rate = float(f_ev.get("funding_rate") if "funding_rate" in f_ev else f_ev.get("fundingRate", 0.0))
                notional = float(pos["qty"]) * float(pos["rem"]) * px
                delta_f = (-notional * rate) if side == "LONG" else (notional * rate)
                acc["equity"] += delta_f
                acc["funding_pct"] += _pct_of_base(delta_f)
                pos["realized_pnl"] += delta_f
                pos["funding"] = float(pos.get("funding", 0.0)) + delta_f
                pos["funding_events_count"] = int(pos.get("funding_events_count", 0)) + 1
                last_ft = ft
        pos["last_funding_ms"] = last_ft

        entry = float(pos["entry_price"])
        active_sl = float(pos["active_stop"])

        # 1. Stop-loss check first (conservative)
        sl_hit = (px <= active_sl) if side == "LONG" else (px >= active_sl)
        if sl_hit:
            is_ratchet = (active_sl >= entry - 1e-12) if side == "LONG" else (active_sl <= entry + 1e-12)
            _close_position(
                acc,
                pid,
                pos,
                exit_price=active_sl,
                exit_reason="ratchet_be" if is_ratchet else "stop_loss",
                now_iso=now_iso,
                scen=scen,
                now_ms=now_ms,
            )
            continue

        # 2. Signal-exit check (e.g., DikibagastEmaRsi1h exit_long / exit_short)
        if pos.get("exit_mode") == "signal_exit":
            should_exit = any(
                (str(leg.get("strategy_id") or ""), sym, side) in exit_keys
                for leg in (pos.get("attributions") or [])
            )
            if should_exit:
                _close_position(
                    acc,
                    pid,
                    pos,
                    exit_price=px,
                    exit_reason="signal_exit",
                    now_iso=now_iso,
                    scen=scen,
                    now_ms=now_ms,
                )
                continue

        # 3. Price-ladder staged Maker TP legs
        tp_legs = pos.get("tp_legs") or []
        for leg in tp_legs:
            if leg.get("hit") or float(pos["rem"]) <= 1e-9:
                continue
            tp_px = float(leg["price"])
            hit = (px >= tp_px) if side == "LONG" else (px <= tp_px)
            if hit:
                take = min(float(pos["rem"]), float(leg["fraction"]))
                close_action = "SELL" if side == "LONG" else "BUY"
                out = _fill(close_action, tp_px, float(pos["qty"]) * take, **MAKER_TP_SCENARIO)
                sign = 1.0 if side == "LONG" else -1.0
                net = sign * float(pos["qty"]) * take * (tp_px - entry) - out["fee"]
                acc["equity"] += net
                acc["fees_pct"] += _pct_of_base(out["fee"])
                pos["realized_pnl"] += net
                pos["fees"] += out["fee"]
                pos["rem"] = max(0.0, float(pos["rem"]) - take)
                leg["hit"] = True
                if leg.get("ratchet_sl_to") is not None:
                    pos["active_stop"] = float(leg["ratchet_sl_to"])
                    pos["sl_ratchet_state"] = "RATCHETED"

        if float(pos["rem"]) <= 1e-9:
            # All TP legs filled
            _close_position(
                acc,
                pid,
                pos,
                exit_price=px,
                exit_reason="tp_complete",
                now_iso=now_iso,
                scen=scen,
                maker=True,
                now_ms=now_ms,
            )
            continue

        # 4. Horizon timeout
        deadline_ms = pos.get("deadline_ms")
        if deadline_ms is not None and now_ms >= int(deadline_ms):
            _close_position(
                acc,
                pid,
                pos,
                exit_price=px,
                exit_reason="horizon",
                now_iso=now_iso,
                scen=scen,
                now_ms=now_ms,
            )

    _update_peak_dd(acc)


def _open_allocations(
    acc: dict[str, Any],
    allocations: Sequence[ApprovedAllocation],
    now_ms: int,
    now_iso: str,
    scen: dict[str, float],
    *,
    probe_cache: dict[tuple[str, str], dict[str, Any] | None] | None = None,
    probe_fn: Any = None,
    on_probe: Any = None,
) -> None:
    consumed = set(acc.get("consumed_intents") or [])
    cooldowns = acc.setdefault("cooldown_until_ms", {})
    rejected = Counter(acc.get("rejected") or {})
    positions = acc["positions"]
    for alloc in allocations:
        if any(iid in consumed for iid in alloc.source_intent_ids):
            continue
        sym_u = str(alloc.symbol).upper()
        if any(
            now_ms < int(cooldowns.get(f"{leg.strategy_id}|{sym_u}", 0))
            for leg in alloc.attributions
        ):
            rejected["symbol_cooldown_after_exit"] += 1
            continue
        entry = float(alloc.reference_price)
        if entry <= 0:
            continue
        notional_usd_eq = max(0.0, float(acc["equity"]) * (alloc.total_notional_pct / 100.0))
        qty = notional_usd_eq / entry
        if qty <= 0:
            continue
        open_action = "BUY" if alloc.side == "LONG" else "SELL"
        entry_fill = _fill(open_action, entry, qty, **scen)
        entry_cost = entry_fill["fee"] + entry_fill["slippage"]
        acc["equity"] -= entry_cost
        acc["fees_pct"] += _pct_of_base(entry_fill["fee"])
        acc["slippage_pct"] += _pct_of_base(entry_fill["slippage"])

        # Capture real L1/L2 orderbook telemetry once per opened symbol/side
        probe_res: dict[str, Any] | None = None
        if probe_fn is not None:
            cache_key = (alloc.symbol.upper(), alloc.side.upper())
            if probe_cache is not None and cache_key in probe_cache:
                probe_res = probe_cache[cache_key]
            else:
                probe_res = probe_fn(alloc.symbol, alloc.side, notional_usd_eq)
                if probe_cache is not None:
                    probe_cache[cache_key] = probe_res
                if probe_res is not None and on_probe is not None:
                    tracks_str = "+".join(sorted({a.track_code for a in alloc.attributions}))
                    on_probe(alloc.symbol, alloc.side, tracks_str, probe_res)

        pid = f"blend_{alloc.symbol}_{alloc.side}_{now_ms}"
        deadline_ms = (now_ms + int(alloc.horizon_hours) * 3_600_000) if alloc.horizon_hours else None
        positions[pid] = {
            "id": pid,
            "symbol": alloc.symbol,
            "side": alloc.side,
            "timeframe": alloc.timeframe,
            "entry_utc": now_iso,
            "entry_ts_ms": now_ms,
            "last_funding_ms": now_ms,
            "deadline_ms": deadline_ms,
            "entry_price": entry,
            "execution_price": entry_fill["execution_price"],
            "mark_price": entry,
            "initial_stop": alloc.stop_loss,
            "active_stop": alloc.stop_loss,
            "sl_ratchet_state": "INITIAL_SL",
            "exit_mode": alloc.exit_mode,
            "tp_legs": [{**leg.to_dict(), "hit": False} for leg in alloc.tp_legs],
            "qty": qty,
            "rem": 1.0,
            "notional_pct": round(alloc.total_notional_pct, 4),
            "stop_risk_pct": round(alloc.total_risk_pct, 4),
            "realized_pnl": -entry_cost,
            "fees": entry_fill["fee"],
            "slippage": entry_fill["slippage"],
            "funding": 0.0,
            "funding_events_count": 0,
            "conflict_resolution": alloc.conflict_resolution,
            "attributions": [a.to_dict() for a in alloc.attributions],
            "entry_microstructure": probe_res,
        }
        consumed.update(alloc.source_intent_ids)

    consumed_list = list(consumed)
    if len(consumed_list) > 3000:
        consumed_list = consumed_list[-3000:]
    acc["consumed_intents"] = consumed_list
    acc["rejected"] = dict(rejected)
    _update_peak_dd(acc)


def build_blended_summary(
    state: dict[str, Any],
    *,
    manifest: StrategiesManifest,
    correlation: dict[str, Any],
    nav_comparison: dict[str, Any] | None = None,
    microstructure_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    state, _ = _ensure_base_equity_migrated(state)

    def _summarize_group(group: dict[str, Any]) -> list[dict[str, Any]]:
        out = []
        for acc_id, acc in group.items():
            positions = list((acc.get("positions") or {}).values())
            closed = acc.get("closed_trades") or []
            unreal = sum(_unrealized_pnl(p) for p in positions)
            mark_eq = float(acc.get("equity", BASE_EQUITY)) + unreal
            wins = sum(1 for t in closed if float(t.get("nav_pnl_pct", 0.0)) > 0)
            attr_pct = acc.get("attribution_pnl") or {}
            attr_usd = {
                str(sid): round(float(pct) * BASE_EQUITY / 100.0, 2)
                for sid, pct in attr_pct.items()
            }
            out.append(
                {
                    "account_id": acc_id,
                    "scenario_id": acc.get("scenario_id"),
                    "started_at_utc": acc.get("started_at_utc"),
                    "initial_equity": BASE_EQUITY,
                    "equity": round(mark_eq, 2),
                    "pnl_usd": round(mark_eq - BASE_EQUITY, 2),
                    "net_return_pct": round((mark_eq / BASE_EQUITY - 1.0) * 100.0, 4),
                    "max_dd_pct": round(float(acc.get("max_dd_pct", 0.0)), 4),
                    "open_positions_count": len(positions),
                    "closed_trades_count": len(closed),
                    "win_rate_pct": round(100.0 * wins / len(closed), 2) if closed else None,
                    "fees_pct": round(float(acc.get("fees_pct", 0.0)), 4),
                    "slippage_pct": round(float(acc.get("slippage_pct", 0.0)), 4),
                    "funding_pct": round(float(acc.get("funding_pct", 0.0)), 4),
                    "attribution_pnl": attr_pct,
                    "attribution_pnl_usd": attr_usd,
                    "rejected": acc.get("rejected") or {},
                    "conflicts_count": len(acc.get("conflicts") or []),
                    "recent_conflicts": (acc.get("conflicts") or [])[-20:],
                    "open_positions": [
                        {
                            **p,
                            "notional_usd": round(float(p["qty"]) * float(p["rem"]) * float(p["mark_price"]), 2),
                            "unrealized_pnl_usd": round(_unrealized_pnl(p), 2),
                            "unrealized_pnl_pct": round(_pct_of_base(_unrealized_pnl(p)), 4),
                            "nav_pnl_usd": round(float(p.get("realized_pnl", 0.0)) + _unrealized_pnl(p), 2),
                            "nav_pnl_pct": round(_pct_of_base(float(p.get("realized_pnl", 0.0)) + _unrealized_pnl(p)), 4),
                        }
                        for p in positions
                    ],
                    "recent_closed_trades": closed[-30:],
                }
            )
        return out

    comp = nav_comparison or {"nav_curve": [], "diversification": {"observed_days": 0, "min_days_for_ratio": MIN_CORR_DAYS, "diversification_ratio": None, "series_stats": {}}}
    port_cfg = manifest.portfolio
    atr_info = state.get("btc_atr_shock") if isinstance(state.get("btc_atr_shock"), dict) else {}
    now_ms_state = _iso_to_ms(state.get("updated_at_utc"))
    raw_ratio = atr_info.get("atr_ratio")
    bar_ms = _iso_to_ms(atr_info.get("bar_close_utc"))
    atr_fresh = raw_ratio is not None and (bar_ms == 0 or now_ms_state == 0 or (now_ms_state - bar_ms) <= 3 * 3_600_000)
    btc_atr_ratio = round(float(raw_ratio), 3) if atr_fresh else None
    strong_bear = bool(state.get("strong_bear_active", False))
    raw_ewmac_d1 = state.get("btc_ewmac_d1")
    btc_ewmac_d1 = round(float(raw_ewmac_d1), 4) if raw_ewmac_d1 is not None else None
    eff_atr_cap = (
        port_cfg.btc_atr_shock_ratio_cap_strong_bear
        if strong_bear
        else port_cfg.btc_atr_shock_ratio_cap
    )
    atr_shock_active = bool(btc_atr_ratio is not None and btc_atr_ratio >= eff_atr_cap)

    vip_acc = (state.get("accounts") or {}).get("blended__standard_vip6") or {}
    loss_24h_pct = round(float(vip_acc.get("last_loss_24h_pct") or 0.0), 3)
    pause_until_ms = int(vip_acc.get("daily_loss_pause_until_ms") or 0)
    daily_loss_pause_active = bool(pause_until_ms > 0 and now_ms_state > 0 and now_ms_state < pause_until_ms)

    market_guards = {
        "btc_atr_ratio": btc_atr_ratio,
        "btc_atr14_pct": atr_info.get("atr14_pct") if atr_fresh else None,
        "btc_med30d_atr_pct": atr_info.get("med30d_atr_pct") if atr_fresh else None,
        "btc_ret_4h_pct": atr_info.get("ret_4h_pct") if atr_fresh else None,
        "btc_ret_24h_pct": atr_info.get("ret_24h_pct") if atr_fresh else None,
        "btc_bar_close_utc": atr_info.get("bar_close_utc") if atr_fresh else None,
        "strong_bear_active": strong_bear,
        "btc_ewmac_d1": btc_ewmac_d1,
        "strong_bear_ewmac_d1_threshold": port_cfg.strong_bear_ewmac_d1_threshold,
        "btc_atr_shock_cap": eff_atr_cap,
        "btc_atr_shock_cap_normal": port_cfg.btc_atr_shock_ratio_cap,
        "btc_atr_shock_cap_strong_bear": port_cfg.btc_atr_shock_ratio_cap_strong_bear,
        "effective_max_positions": port_cfg.max_open_positions
        + (port_cfg.strong_bear_extra_positions if strong_bear else 0),
        "risk_free_slot_release": port_cfg.risk_free_slot_release,
        "atr_shock_active": atr_shock_active,
        "daily_loss_pause_pct": port_cfg.daily_loss_pause_pct,
        "daily_loss_cooldown_hours": port_cfg.daily_loss_cooldown_hours,
        "daily_loss_24h_pct": loss_24h_pct,
        "daily_loss_pause_active": daily_loss_pause_active,
        "daily_loss_pause_until_utc": (
            datetime.fromtimestamp(pause_until_ms / 1000.0, tz=timezone.utc).isoformat()
            if daily_loss_pause_active
            else None
        ),
    }

    return {
        "status": "ok",
        "version": state.get("version", "blended_portfolio_shadow_v1"),
        "base_equity": BASE_EQUITY,
        "orders_allowed": False,
        "started_at_utc": state.get("started_at_utc"),
        "updated_at_utc": state.get("updated_at_utc"),
        "manifest": manifest.to_dict(),
        "market_guards": market_guards,
        "accounts": _summarize_group(state.get("accounts") or {}),
        "track_c_standalone": _summarize_group(state.get("track_c_standalone") or {}),
        "correlation": correlation,
        "nav_curve": comp.get("nav_curve") or [],
        "diversification": comp.get("diversification") or {},
        "microstructure_summary": microstructure_summary or {
            "samples": 0,
            "median_spread_bps": None,
            "median_l2_impact_10k_bps": None,
            "median_l2_impact_50k_bps": None,
            "p95_l2_impact_50k_bps": None,
            "median_depth_50bps_usd": None,
            "median_quote_latency_ms": None,
            "depth_exhausted_50k_count": 0,
            "latest": None,
        },
    }


def update_blended_shadow(
    *,
    storage_dir: Path,
    manifest: StrategiesManifest,
    intents: Sequence[StrategyIntent],
    live_prices: dict[str, float],
    now: datetime,
    track_navs: dict[str, float] | None = None,
    base_url: str = "https://fapi.binance.com",
    fetch_funding: bool = True,
    probe_l1_l2: bool = True,
    btc_atr_shock_info: dict[str, Any] | None = None,
    strong_bear_active: bool = False,
    btc_ewmac_d1: float | None = None,
) -> dict[str, Any]:
    """Advance Blended Shadow accounts & standalone Track C shadow on each scan cycle."""
    now_utc = now.astimezone(timezone.utc)
    now_iso = now_utc.isoformat()
    now_ms = int(now_utc.timestamp() * 1000)
    store = BlendedShadowStore(Path(storage_dir) / "blended_shadow.sqlite3")
    state = store.load(now_iso)

    state["strong_bear_active"] = bool(strong_bear_active)
    state["btc_ewmac_d1"] = round(float(btc_ewmac_d1), 4) if btc_ewmac_d1 is not None else None
    if isinstance(btc_atr_shock_info, dict):
        state["btc_atr_shock"] = dict(btc_atr_shock_info)
    atr_info = state.get("btc_atr_shock") if isinstance(state.get("btc_atr_shock"), dict) else None
    btc_atr_ratio: float | None = None
    if atr_info and atr_info.get("atr_ratio") is not None:
        bar_ms = _iso_to_ms(atr_info.get("bar_close_utc"))
        if bar_ms == 0 or (now_ms - bar_ms) <= 3 * 3_600_000:
            btc_atr_ratio = float(atr_info["atr_ratio"])

    # Fetch real funding settlements once per open symbol across blended + track C accounts
    funding_by_symbol: dict[str, list[dict[str, Any]]] = {}
    if fetch_funding:
        earliest: dict[str, int] = {}
        for grp_key in ("accounts", "track_c_standalone"):
            for acc in (state.get(grp_key) or {}).values():
                for pos in (acc.get("positions") or {}).values():
                    sym = pos["symbol"]
                    last_ft = int(pos.get("last_funding_ms") or pos["entry_ts_ms"])
                    if sym not in earliest or last_ft < earliest[sym]:
                        earliest[sym] = last_ft
        for sym, start_ms in earliest.items():
            if now_ms - start_ms >= 3_600_000:
                funding_by_symbol[sym] = fetch_funding_settlements(
                    sym, start_ms, now_ms, base_url=base_url
                )

    # 1. Advance Blended Portfolio accounts (A + B + C)
    probe_cache: dict[tuple[str, str], dict[str, Any] | None] = {}
    probe_fn = (
        (lambda sym, side, not10k: fetch_l1_l2_execution_probe(sym, side, not10k, base_url=base_url))
        if (probe_l1_l2 and fetch_funding)
        else None
    )

    def _record_probe(sym: str, side: str, tracks_str: str, probe_res: dict[str, Any]) -> None:
        store.record_l1_l2_sample(
            recorded_at_utc=now_iso,
            symbol=sym,
            side=side,
            tracks=tracks_str,
            probe=probe_res,
        )

    for sid, scen in BLENDED_SCENARIOS.items():
        acc_id = f"blended__{sid}"
        acc = state["accounts"].setdefault(acc_id, _init_account(acc_id, sid, now_iso))
        dd_now = float(acc.get("max_dd_pct", 0.0))
        mark_eq_live = _mark_equity_with_prices(acc, live_prices)
        peak_eq = max(float(acc.get("peak_equity", BASE_EQUITY)), mark_eq_live)
        cur_dd = (1.0 - mark_eq_live / peak_eq) * 100.0 if peak_eq > 0 else dd_now
        loss_24h_pct, daily_loss_paused = _update_rolling_24h_loss(
            acc,
            mark_eq_live,
            now_ms,
            pause_pct=manifest.portfolio.daily_loss_pause_pct,
            cooldown_hours=manifest.portfolio.daily_loss_cooldown_hours,
        )
        acc["last_loss_24h_pct"] = loss_24h_pct

        mix_res = mix_strategy_intents(
            intents,
            manifest=manifest,
            current_open_positions=acc["positions"],
            current_drawdown_pct=cur_dd,
            now_utc=now_utc,
            btc_atr_shock_ratio=btc_atr_ratio,
            daily_loss_paused=daily_loss_paused,
            strong_bear_active=bool(strong_bear_active),
        )
        _mark_and_manage_positions(
            acc, live_prices, funding_by_symbol, mix_res.exit_intents, now_ms, now_iso, scen
        )
        _open_allocations(
            acc,
            mix_res.approved_entries,
            now_ms,
            now_iso,
            scen,
            probe_cache=probe_cache,
            probe_fn=probe_fn,
            on_probe=_record_probe if sid == "standard_vip6" else None,
        )
        post_eq = _update_peak_dd(acc)
        post_loss_24h, _ = _update_rolling_24h_loss(
            acc,
            post_eq,
            now_ms,
            pause_pct=manifest.portfolio.daily_loss_pause_pct,
            cooldown_hours=manifest.portfolio.daily_loss_cooldown_hours,
        )
        acc["last_loss_24h_pct"] = post_loss_24h

        rej = Counter(acc.get("rejected") or {})
        rej.update(mix_res.rejected_counts)
        acc["rejected"] = dict(rej)
        if mix_res.conflicts:
            acc.setdefault("conflicts", []).extend(c.to_dict() for c in mix_res.conflicts)
            acc["conflicts"] = acc["conflicts"][-200:]

    # 2. Advance Standalone Track C (`DikibagastEmaRsi1h`) shadow accounts
    track_c_intents = [i for i in intents if i.strategy_id == "dikibagast_ema_rsi_1h"]
    track_c_manifest = StrategiesManifest(
        version=manifest.version,
        portfolio=manifest.portfolio,
        strategies={
            k: v
            for k, v in manifest.strategies.items()
            if k == "dikibagast_ema_rsi_1h"
        },
    )
    if track_c_manifest.strategies:
        for sid, scen in BLENDED_SCENARIOS.items():
            acc_id = f"dikibagast__{sid}"
            acc = state.setdefault("track_c_standalone", {}).setdefault(
                acc_id, _init_account(acc_id, sid, now_iso)
            )
            mix_c = mix_strategy_intents(
                track_c_intents,
                manifest=track_c_manifest,
                current_open_positions=acc["positions"],
                current_drawdown_pct=0.0,
                now_utc=now_utc,
            )
            _mark_and_manage_positions(
                acc, live_prices, funding_by_symbol, mix_c.exit_intents, now_ms, now_iso, scen
            )
            _open_allocations(acc, mix_c.approved_entries, now_ms, now_iso, scen)

    store.save(state, now_iso)

    # Record daily NAV points for correlation tracking
    nav_points: dict[str, float] = dict(track_navs or {})
    blended_vip = (state.get("accounts") or {}).get("blended__standard_vip6")
    if blended_vip:
        nav_points["BLENDED"] = _update_peak_dd(blended_vip)
    c_vip = (state.get("track_c_standalone") or {}).get("dikibagast__standard_vip6")
    if c_vip:
        nav_points["C_dikibagast"] = _update_peak_dd(c_vip)
    store.record_daily_nav(now_utc.strftime("%Y-%m-%d"), nav_points, now_iso)

    corr = store.compute_correlation_matrix()
    track_weights = {
        "A_fibo": manifest.strategies["fibo_short_v421"].weight if "fibo_short_v421" in manifest.strategies else 0.50,
        "B_pump": manifest.strategies["pump_microcap_v1"].weight if "pump_microcap_v1" in manifest.strategies else 0.20,
        "C_dikibagast": manifest.strategies["dikibagast_ema_rsi_1h"].weight if "dikibagast_ema_rsi_1h" in manifest.strategies else 0.30,
    }
    nav_comp = store.build_nav_comparison(weights=track_weights)
    micro_sum = store.summarize_microstructure()
    return build_blended_summary(
        state,
        manifest=manifest,
        correlation=corr,
        nav_comparison=nav_comp,
        microstructure_summary=micro_sum,
    )
