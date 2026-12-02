"""Independent Shadow Paper Ledger for Strategy Track B (Pump-Dump Micro-Cap $10M-$500M).

Strictly isolated from Track A (`paper_oos_v1`, `challenger_v427`, `ExecutionEngine`) in its
own SQLite database (`data_live/pump_microcap/shadow_paper.sqlite3`).

Pre-registered survival & execution rules grounded in `research_reversal_20261013` and
the 3-month VPS historical audit (`1,025` independent episodes):
- Entry filter:
  1. `stage == "WEAKNESS_OBSERVED"` (price-verified MCap in [$10M, $500M], pump >= 25% 5d
     or >= 15% 24h, >= 3% off peak H, closed 1H candle red `h1_return_pct < 0`).
  2. Active selling pressure: `taker_buy_ratio_1h <= 0.48` (equivalent to taker sell >= 52%,
     which cut p90 MAE from 45.1% to 28.7% across 1,025 VPS episodes).
  3. Funding carry guard: `funding_rate_bps >= -5.0` (avoid deep negative-carry traps).
  4. Liquidity gate: `spread_bps <= 30.0` and `bid_depth_usd_50bps >= 10_000.0` (when available).
  5. 24-hour per-symbol cooldown after exit.
- Risk & survival sizing (prevents AKE-style margin blowups):
  - Fixed conservative notional = 5.0% NAV per position (max 4 concurrent positions = 20% NAV).
  - Hard Stop-Loss at +16.0% above entry (max ~0.80% NAV stop risk per trade).
  - 2-stage Maker Limit Take-Profit (2 bps fee + 0 slip):
    - TP1 (50% size) at -10.0% -> ratchets active stop to entry price (`BE_LOCKED`).
    - TP2 (50% size) at -20.0%.
  - Hard time-exit at 48 hours from entry.
  - Real signed perpetual funding settlements fetched from Binance `/fapi/v1/fundingRate`.
- Two cost scenarios tracked in parallel:
  - `pump_microcap_v1__standard_vip6`: 2.5 bps fee + 15 bps micro-cap market slip.
  - `pump_microcap_v1__stress_regular`: 5.0 bps fee + 50 bps stress market slip.
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import httpx

from dao_vang.logging import get_logger

logger = get_logger(__name__)

BASE_EQUITY = 10_000.0
NOTIONAL_PCT_PER_TRADE = 5.0
MAX_OPEN_POSITIONS = 4
HARD_SL_PCT = 0.16
TP1_DROP_PCT = 0.10
TP2_DROP_PCT = 0.20
HORIZON_HOURS = 48
COOLDOWN_HOURS = 24
MAX_TAKER_BUY_RATIO = 0.48
MIN_FUNDING_BPS = -5.0
MAX_SPREAD_BPS = 30.0
MIN_BID_DEPTH_USD_50BPS = 10_000.0


def _pct_of_base(amount_usd: float) -> float:
    return (float(amount_usd) / BASE_EQUITY) * 100.0


def _migrate_account_base_equity(acc: dict[str, Any], scale: float) -> None:
    acc["equity"] = float(acc.get("equity", 100.0)) * scale
    acc["peak_equity"] = float(acc.get("peak_equity", 100.0)) * scale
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


def _ensure_base_equity_migrated(state: dict[str, Any]) -> dict[str, Any]:
    """Idempotently migrate legacy 100-NAV state to 10,000 USD base without altering returns or DD."""
    old_base = float(state.get("base_equity") or 100.0)
    if abs(old_base - BASE_EQUITY) > 1e-6 and old_base > 0:
        scale = BASE_EQUITY / old_base
        for acc in (state.get("accounts") or {}).values():
            if isinstance(acc, dict):
                _migrate_account_base_equity(acc, scale)
    state["base_equity"] = BASE_EQUITY
    return state

SHADOW_SCENARIOS: dict[str, dict[str, float]] = {
    "standard_vip6": {"fee_bps": 2.5, "slippage_bps": 15.0},
    "stress_regular": {"fee_bps": 5.0, "slippage_bps": 50.0},
}
MAKER_TP_SCENARIO: dict[str, float] = {"fee_bps": 2.0, "slippage_bps": 0.0}

_FUNDING_HTTP = httpx.Client(timeout=5.0)


def _fill(
    direction: str,
    reference: float,
    qty: float,
    fee_bps: float,
    slippage_bps: float,
) -> dict[str, float]:
    price = reference * (
        1.0 + (-1.0 if direction == "SELL" else 1.0) * slippage_bps / 10000.0
    )
    notional = qty * price
    fee = notional * fee_bps / 10000.0
    slip = qty * abs(price - reference)
    return {
        "execution_price": price,
        "notional": notional,
        "fee": fee,
        "slippage": slip,
    }


def fetch_funding_settlements(
    symbol: str,
    start_ms: int,
    end_ms: int,
    base_url: str = "https://fapi.binance.com",
) -> list[dict[str, Any]]:
    """Fetch real Binance USD-M funding settlement events in (start_ms, end_ms]."""
    if end_ms <= start_ms:
        return []
    try:
        resp = _FUNDING_HTTP.get(
            f"{base_url.rstrip('/')}/fapi/v1/fundingRate",
            params={
                "symbol": symbol,
                "startTime": start_ms + 1,
                "endTime": end_ms,
                "limit": 100,
            },
        )
        resp.raise_for_status()
        raw = resp.json()
    except Exception as exc:
        logger.warning("pump_shadow_funding_fetch_failed", symbol=symbol, error=str(exc))
        return []
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        try:
            ft = int(row["fundingTime"])
            fr = float(row["fundingRate"])
            mp = float(row.get("markPrice") or 0.0)
        except (KeyError, TypeError, ValueError):
            continue
        if start_ms < ft <= end_ms:
            out.append({"funding_time": ft, "funding_rate": fr, "mark_price": mp})
    out.sort(key=lambda x: x["funding_time"])
    return out


def _init_account(account_id: str, scenario_id: str, started_at: str) -> dict[str, Any]:
    return {
        "account_id": account_id,
        "strategy_id": "pump_microcap_v1",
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
        "cooldown_until_ms": {},
        "rejected": {},
    }


class PumpMicrocapShadowStore:
    """Self-contained SQLite store for Track B real-time Shadow Paper accounts."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS shadow_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    updated_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def load(self, now_iso: str) -> dict[str, Any]:
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            row = conn.execute("SELECT payload FROM shadow_state WHERE id = 1").fetchone()
        if row and row[0]:
            try:
                data = json.loads(row[0])
                if isinstance(data, dict) and isinstance(data.get("accounts"), dict):
                    return _ensure_base_equity_migrated(data)
            except json.JSONDecodeError:
                pass
        return {
            "version": "pump_microcap_shadow_v1",
            "base_equity": BASE_EQUITY,
            "orders_allowed": False,
            "started_at_utc": now_iso,
            "updated_at_utc": now_iso,
            "accounts": {
                f"pump_microcap_v1__{sid}": _init_account(
                    f"pump_microcap_v1__{sid}", sid, now_iso
                )
                for sid in SHADOW_SCENARIOS
            },
        }

    def save(self, state: dict[str, Any], now_iso: str) -> None:
        state["updated_at_utc"] = now_iso
        payload = json.dumps(state, ensure_ascii=False)
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            conn.execute(
                """
                INSERT INTO shadow_state (id, updated_at, payload)
                VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET updated_at = excluded.updated_at, payload = excluded.payload
                """,
                (now_iso, payload),
            )
            conn.commit()

    def read_summary(self) -> dict[str, Any] | None:
        if not self.db_path.is_file():
            return None
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            row = conn.execute("SELECT payload FROM shadow_state WHERE id = 1").fetchone()
        if not row or not row[0]:
            return None
        try:
            state = _ensure_base_equity_migrated(json.loads(row[0]))
        except json.JSONDecodeError:
            return None
        return build_shadow_summary(state)


def _update_peak_dd(acc: dict[str, Any], mark_equity: float) -> None:
    acc["peak_equity"] = max(float(acc.get("peak_equity", BASE_EQUITY)), mark_equity)
    if acc["peak_equity"] > 0:
        dd = (1.0 - mark_equity / acc["peak_equity"]) * 100.0
        acc["max_dd_pct"] = max(float(acc.get("max_dd_pct", 0.0)), dd)


def _apply_funding_to_position(
    acc: dict[str, Any],
    pos: dict[str, Any],
    events: Sequence[dict[str, Any]],
) -> None:
    last_ft = int(pos.get("last_funding_ms") or pos["entry_ts_ms"])
    for ev in events:
        ft = int(ev["funding_time"])
        if ft <= last_ft:
            continue
        mark_px = float(ev["mark_price"] or pos.get("mark_price") or pos["entry_price"])
        # For SHORT position: positive funding_rate = receive cash (+), negative = pay (-)
        cash = float(pos["qty"]) * float(pos["rem"]) * mark_px * float(ev["funding_rate"])
        acc["equity"] += cash
        acc["funding_pct"] = float(acc.get("funding_pct", 0.0)) + _pct_of_base(cash)
        pos["funding"] = float(pos.get("funding", 0.0)) + cash
        pos["realized_pnl"] = float(pos.get("realized_pnl", 0.0)) + cash
        pos["funding_events_count"] = int(pos.get("funding_events_count", 0)) + 1
        last_ft = ft
    pos["last_funding_ms"] = last_ft


def _mark_and_exit_positions(
    acc: dict[str, Any],
    live_prices: dict[str, float],
    funding_by_symbol: dict[str, list[dict[str, Any]]],
    now_ms: int,
    now_iso: str,
    scen: dict[str, float],
) -> None:
    positions = acc["positions"]
    for pid, pos in list(positions.items()):
        sym = pos["symbol"]
        px = float(live_prices.get(sym) or pos.get("mark_price") or pos["entry_price"])
        if px <= 0:
            continue
        pos["mark_price"] = px
        _apply_funding_to_position(acc, pos, funding_by_symbol.get(sym) or [])

        entry = float(pos["entry_price"])
        qty = float(pos["qty"])
        rem = float(pos["rem"])
        active_sl = float(pos["active_stop"])
        exit_reason: str | None = None

        # Conservative stop-first check
        if px >= active_sl:
            out = _fill("BUY", active_sl, qty * rem, **scen)
            net_delta = qty * rem * (entry - active_sl) - out["fee"] - out["slippage"]
            acc["equity"] += net_delta
            acc["fees_pct"] += _pct_of_base(out["fee"])
            acc["slippage_pct"] += _pct_of_base(out["slippage"])
            pos["realized_pnl"] += net_delta
            pos["fees"] += out["fee"]
            pos["slippage"] += out["slippage"]
            pos["rem"] = 0.0
            exit_reason = "be_stop" if active_sl <= entry + 1e-12 else "hard_sl"
        else:
            # 2-stage Maker Limit TP: 50% at -10% (locks BE), 50% at -20%
            if not pos["tp1_hit"] and px <= float(pos["tp1"]):
                take = min(rem, 0.50)
                out = _fill("BUY", float(pos["tp1"]), qty * take, **MAKER_TP_SCENARIO)
                net_delta = qty * take * (entry - float(pos["tp1"])) - out["fee"]
                acc["equity"] += net_delta
                acc["fees_pct"] += _pct_of_base(out["fee"])
                pos["realized_pnl"] += net_delta
                pos["fees"] += out["fee"]
                rem = max(0.0, rem - take)
                pos["rem"] = rem
                pos["tp1_hit"] = True
                pos["active_stop"] = entry
                pos["sl_ratchet_state"] = "BE_LOCKED"
            if rem > 1e-9 and px <= float(pos["tp2"]):
                out = _fill("BUY", float(pos["tp2"]), qty * rem, **MAKER_TP_SCENARIO)
                net_delta = qty * rem * (entry - float(pos["tp2"])) - out["fee"]
                acc["equity"] += net_delta
                acc["fees_pct"] += _pct_of_base(out["fee"])
                pos["realized_pnl"] += net_delta
                pos["fees"] += out["fee"]
                pos["rem"] = 0.0
                pos["tp2_hit"] = True
                exit_reason = "tp2"
            elif pos["rem"] > 1e-9 and now_ms >= int(pos["deadline_ms"]):
                out = _fill("BUY", px, qty * pos["rem"], **scen)
                net_delta = qty * pos["rem"] * (entry - px) - out["fee"] - out["slippage"]
                acc["equity"] += net_delta
                acc["fees_pct"] += _pct_of_base(out["fee"])
                acc["slippage_pct"] += _pct_of_base(out["slippage"])
                pos["realized_pnl"] += net_delta
                pos["fees"] += out["fee"]
                pos["slippage"] += out["slippage"]
                pos["rem"] = 0.0
                exit_reason = "horizon_48h"

        if exit_reason is not None:
            closed_rec = {
                "id": pid,
                "symbol": sym,
                "entry_utc": pos["entry_utc"],
                "exit_utc": now_iso,
                "entry_price": entry,
                "exit_price": px,
                "market_cap_usd": pos.get("market_cap_usd"),
                "pump_pct_5d": pos.get("pump_pct_5d"),
                "pnl_usd": round(float(pos["realized_pnl"]), 2),
                "nav_pnl_pct": round(_pct_of_base(float(pos["realized_pnl"])), 4),
                "fees_pct": round(_pct_of_base(float(pos["fees"])), 4),
                "slippage_pct": round(_pct_of_base(float(pos["slippage"])), 4),
                "funding_pct": round(_pct_of_base(float(pos.get("funding", 0.0))), 4),
                "funding_events_count": int(pos.get("funding_events_count", 0)),
                "exit_reason": exit_reason,
            }
            acc["closed_trades"].append(closed_rec)
            if len(acc["closed_trades"]) > 500:
                acc["closed_trades"] = acc["closed_trades"][-500:]
            acc["cooldown_until_ms"][sym] = now_ms + COOLDOWN_HOURS * 3_600_000
            del positions[pid]

    unrealized = sum(
        float(p["qty"]) * float(p["rem"]) * (float(p["entry_price"]) - float(p["mark_price"]))
        for p in positions.values()
    )
    _update_peak_dd(acc, float(acc["equity"]) + unrealized)


def evaluate_shadow_entry_gate(item: dict[str, Any]) -> tuple[bool, str | None]:
    """Check pre-registered Phase 2 admission rules for one Pump-Dump candidate."""
    if item.get("stage") != "WEAKNESS_OBSERVED":
        return False, "not_weakness_observed"
    if item.get("market_cap_band") != "IN_RANGE_10M_500M":
        return False, "outside_mcap_band"
    price = float(item.get("price") or 0.0)
    if price <= 0:
        return False, "invalid_price"
    taker_buy = item.get("taker_buy_ratio_1h")
    if taker_buy is None or float(taker_buy) > MAX_TAKER_BUY_RATIO:
        return False, "buyers_still_dominant"
    fr_bps = item.get("funding_rate_bps")
    if fr_bps is not None and float(fr_bps) < MIN_FUNDING_BPS:
        return False, "deep_negative_funding_carry"
    spread_bps = item.get("spread_bps")
    if spread_bps is not None and float(spread_bps) > MAX_SPREAD_BPS:
        return False, "spread_too_wide"
    bid_depth = item.get("bid_depth_usd_50bps")
    if bid_depth is not None and float(bid_depth) < MIN_BID_DEPTH_USD_50BPS:
        return False, "insufficient_l2_depth"
    return True, None


def _admit_candidates(
    acc: dict[str, Any],
    items: Sequence[dict[str, Any]],
    now_ms: int,
    now_iso: str,
    scen: dict[str, float],
) -> None:
    rejected = Counter(acc.get("rejected") or {})
    positions = acc["positions"]
    active_syms = {p["symbol"] for p in positions.values()}

    for item in items:
        if item.get("stage") != "WEAKNESS_OBSERVED":
            continue
        sym = str(item.get("symbol") or "").upper()
        if not sym or sym in active_syms:
            continue
        if now_ms < int((acc.get("cooldown_until_ms") or {}).get(sym, 0)):
            rejected["cooldown_24h"] += 1
            continue

        ok, reason = evaluate_shadow_entry_gate(item)
        if not ok:
            rejected[reason or "gate_rejected"] += 1
            continue

        if len(positions) >= MAX_OPEN_POSITIONS:
            rejected["max_positions_cap"] += 1
            continue

        equity = float(acc["equity"])
        if equity <= 0:
            rejected["insolvent"] += 1
            continue

        entry = float(item["price"])
        notional = equity * (NOTIONAL_PCT_PER_TRADE / 100.0)
        qty = notional / entry
        entry_fill = _fill("SELL", entry, qty, **scen)
        entry_cost = entry_fill["fee"] + entry_fill["slippage"]
        acc["equity"] = equity - entry_cost
        acc["fees_pct"] += _pct_of_base(entry_fill["fee"])
        acc["slippage_pct"] += _pct_of_base(entry_fill["slippage"])

        pid = f"{sym}:{now_ms}"
        stop = entry * (1.0 + HARD_SL_PCT)
        tp1 = entry * (1.0 - TP1_DROP_PCT)
        tp2 = entry * (1.0 - TP2_DROP_PCT)
        positions[pid] = {
            "id": pid,
            "symbol": sym,
            "entry_ts_ms": now_ms,
            "last_funding_ms": now_ms,
            "entry_utc": now_iso,
            "deadline_ms": now_ms + HORIZON_HOURS * 3_600_000,
            "entry_price": entry,
            "mark_price": entry,
            "initial_stop": stop,
            "active_stop": stop,
            "sl_ratchet_state": "INITIAL_SL",
            "tp1": tp1,
            "tp2": tp2,
            "tp1_hit": False,
            "tp2_hit": False,
            "qty": qty,
            "rem": 1.0,
            "notional_pct": NOTIONAL_PCT_PER_TRADE,
            "realized_pnl": -entry_cost,
            "fees": entry_fill["fee"],
            "slippage": entry_fill["slippage"],
            "funding": 0.0,
            "funding_events_count": 0,
            "market_cap_usd": item.get("market_cap_usd"),
            "pump_pct_5d": item.get("pump_pct_5d"),
            "entry_funding_bps": item.get("funding_rate_bps"),
            "entry_taker_buy_ratio": item.get("taker_buy_ratio_1h"),
            "entry_spread_bps": item.get("spread_bps"),
        }
        active_syms.add(sym)

    acc["rejected"] = dict(rejected)


def build_shadow_summary(state: dict[str, Any]) -> dict[str, Any]:
    state = _ensure_base_equity_migrated(state)
    accounts_out: list[dict[str, Any]] = []
    for acc_id, acc in (state.get("accounts") or {}).items():
        closed = acc.get("closed_trades") or []
        positions = list((acc.get("positions") or {}).values())
        unrealized = sum(
            float(p["qty"]) * float(p["rem"]) * (float(p["entry_price"]) - float(p["mark_price"]))
            for p in positions
        )
        mark_equity = float(acc.get("equity", BASE_EQUITY)) + unrealized
        wins = sum(1 for t in closed if float(t.get("nav_pnl_pct", 0.0)) > 0)
        enriched_positions = []
        for p in positions:
            p_unreal = float(p["qty"]) * float(p["rem"]) * (float(p["entry_price"]) - float(p["mark_price"]))
            p_total = float(p.get("realized_pnl", 0.0)) + p_unreal
            enriched_positions.append(
                {
                    **p,
                    "notional_usd": round(float(p["qty"]) * float(p["rem"]) * float(p["mark_price"]), 2),
                    "unrealized_pnl_usd": round(p_unreal, 2),
                    "nav_pnl_usd": round(p_total, 2),
                    "nav_pnl_pct": round(_pct_of_base(p_total), 4),
                }
            )
        accounts_out.append(
            {
                "account_id": acc_id,
                "strategy_id": acc.get("strategy_id", "pump_microcap_v1"),
                "scenario_id": acc.get("scenario_id"),
                "started_at_utc": acc.get("started_at_utc"),
                "initial_equity": BASE_EQUITY,
                "equity": round(mark_equity, 2),
                "pnl_usd": round(mark_equity - BASE_EQUITY, 2),
                "net_return_pct": round((mark_equity / BASE_EQUITY - 1.0) * 100.0, 4),
                "max_dd_pct": round(float(acc.get("max_dd_pct", 0.0)), 4),
                "open_positions_count": len(positions),
                "closed_trades_count": len(closed),
                "win_rate_pct": round(100.0 * wins / len(closed), 2) if closed else None,
                "fees_pct": round(float(acc.get("fees_pct", 0.0)), 4),
                "slippage_pct": round(float(acc.get("slippage_pct", 0.0)), 4),
                "funding_pct": round(float(acc.get("funding_pct", 0.0)), 4),
                "rejected": acc.get("rejected") or {},
                "open_positions": enriched_positions,
                "recent_closed_trades": closed[-30:],
            }
        )
    return {
        "version": state.get("version", "pump_microcap_shadow_v1"),
        "base_equity": BASE_EQUITY,
        "orders_allowed": False,
        "rules": {
            "notional_pct_per_trade": NOTIONAL_PCT_PER_TRADE,
            "max_open_positions": MAX_OPEN_POSITIONS,
            "hard_sl_pct": round(HARD_SL_PCT * 100.0, 1),
            "tp1_pct": round(TP1_DROP_PCT * 100.0, 1),
            "tp2_pct": round(TP2_DROP_PCT * 100.0, 1),
            "horizon_hours": HORIZON_HOURS,
            "max_taker_buy_ratio_1h": MAX_TAKER_BUY_RATIO,
            "min_funding_bps": MIN_FUNDING_BPS,
        },
        "started_at_utc": state.get("started_at_utc"),
        "updated_at_utc": state.get("updated_at_utc"),
        "accounts": accounts_out,
    }


def update_pump_microcap_shadow(
    storage_dir: Path,
    items: Sequence[dict[str, Any]],
    live_prices: dict[str, float],
    now: datetime,
    *,
    base_url: str = "https://fapi.binance.com",
    fetch_funding: bool = True,
) -> dict[str, Any]:
    """Advance both Track B shadow paper accounts safely on each scan cycle."""
    now_utc = now.astimezone(timezone.utc)
    now_iso = now_utc.isoformat()
    now_ms = int(now_utc.timestamp() * 1000)
    store = PumpMicrocapShadowStore(Path(storage_dir) / "shadow_paper.sqlite3")
    state = store.load(now_iso)

    # Fetch real Binance funding settlements once per unique open symbol
    funding_by_symbol: dict[str, list[dict[str, Any]]] = {}
    if fetch_funding:
        earliest_by_sym: dict[str, int] = {}
        for acc in (state.get("accounts") or {}).values():
            for pos in (acc.get("positions") or {}).values():
                sym = pos["symbol"]
                last_ft = int(pos.get("last_funding_ms") or pos["entry_ts_ms"])
                if sym not in earliest_by_sym or last_ft < earliest_by_sym[sym]:
                    earliest_by_sym[sym] = last_ft
        for sym, start_ms in earliest_by_sym.items():
            # Only query Binance when at least 1 hour has elapsed since last_funding_ms
            if now_ms - start_ms >= 3_600_000:
                funding_by_symbol[sym] = fetch_funding_settlements(
                    sym, start_ms, now_ms, base_url=base_url
                )

    for sid, scen in SHADOW_SCENARIOS.items():
        acc_id = f"pump_microcap_v1__{sid}"
        acc = state["accounts"].setdefault(
            acc_id, _init_account(acc_id, sid, now_iso)
        )
        _mark_and_exit_positions(
            acc, live_prices, funding_by_symbol, now_ms, now_iso, scen
        )
        _admit_candidates(acc, items, now_ms, now_iso, scen)

    store.save(state, now_iso)
    return build_shadow_summary(state)
