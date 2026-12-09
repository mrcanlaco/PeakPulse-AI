"""Independent real-time Shadow Challenger ledger for v4.0.27 (`CLEAN_C_DEF_TIERED`).

Maintains two separate forward-observing paper accounts in its own SQLite file
(`challenger_v427_shadow.sqlite3`), completely isolated from the SHA-256 frozen
12-account `paper_oos_v1` daemon:
  - `v427_def_tiered__standard_vip6` (2.5 bps fee + 10 bps slip on market legs; 2.0 bps + 0 slip on Limit TP1/TP2/TP3)
  - `v427_def_tiered__stress_regular` (5.0 bps fee + 50 bps slip on market legs; 2.0 bps + 0 slip on Limit TP1/TP2/TP3)

Uses identical risk sizing (`0.5% NAV`, max 20% notional/trade, max 5 positions,
2% aggregate stop-risk cap), 50/30/20 staged TP + BE/TP1 ratchet, and the PIT-validated
`adaptive_policy_v427` rules so live performance can be compared apples-to-apples
against `sniper_risk` and `elite_sniper_risk` in `paper_oos_v1`.
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from dao_vang.fibo_short.adaptive_policy_v427 import (
    AdaptivePolicyConfig,
    evaluate_adaptive_signal,
    is_strong_bear_from_btc_context,
    priority_sort_key,
    resolve_risk_sized_policies,
)

CHALLENGER_SCENARIOS: dict[str, dict[str, float]] = {
    "standard_vip6": {"fee_bps": 2.5, "slippage_bps": 10.0},
    "stress_regular": {"fee_bps": 5.0, "slippage_bps": 50.0},
}
MAKER_TP_SCENARIO: dict[str, float] = {"fee_bps": 2.0, "slippage_bps": 0.0}
BASE_EQUITY = 10_000.0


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
    else:
        state["base_equity"] = BASE_EQUITY
    return state


def _fill(direction: str, reference: float, qty: float, fee_bps: float, slippage_bps: float) -> dict[str, float]:
    price = reference * (1.0 + (-1.0 if direction == "SELL" else 1.0) * slippage_bps / 10000.0)
    notional = qty * price
    fee = notional * fee_bps / 10000.0
    slip = qty * abs(price - reference)
    return {
        "execution_price": price,
        "notional": notional,
        "fee": fee,
        "slippage": slip,
    }


def _stop_loss_per_unit(entry: float, stop: float, scen: dict[str, float]) -> float:
    ent = _fill("SELL", entry, 1.0, **scen)
    ex = _fill("BUY", stop, 1.0, **scen)
    return ex["execution_price"] - ent["execution_price"] + ent["fee"] + ex["fee"]


def _init_account(account_id: str, scenario_id: str, started_at: str) -> dict[str, Any]:
    return {
        "account_id": account_id,
        "policy_id": "v427_def_tiered",
        "scenario_id": scenario_id,
        "started_at_utc": started_at,
        "equity": BASE_EQUITY,
        "peak_equity": BASE_EQUITY,
        "max_dd_pct": 0.0,
        "fees_pct": 0.0,
        "slippage_pct": 0.0,
        "positions": {},
        "closed_trades": [],
        "consumed_waves": [],
        "cooldown_until_ms": {},
        "rejected": {},
    }


class ChallengerV427ShadowStore:
    """Self-contained SQLite store for the v4.0.27 real-time shadow challenger."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS challenger_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    updated_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def load(self, now_iso: str) -> dict[str, Any]:
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            row = conn.execute("SELECT payload FROM challenger_state WHERE id = 1").fetchone()
        if row and row[0]:
            try:
                data = json.loads(row[0])
                if isinstance(data, dict) and isinstance(data.get("accounts"), dict):
                    return _ensure_base_equity_migrated(data)
            except json.JSONDecodeError:
                pass
        return {
            "version": "v4.0.27_shadow_challenger",
            "base_equity": BASE_EQUITY,
            "started_at_utc": now_iso,
            "updated_at_utc": now_iso,
            "accounts": {
                f"v427_def_tiered__{sid}": _init_account(f"v427_def_tiered__{sid}", sid, now_iso)
                for sid in CHALLENGER_SCENARIOS
            },
        }

    def save(self, state: dict[str, Any], now_iso: str) -> None:
        state["updated_at_utc"] = now_iso
        payload = json.dumps(state, ensure_ascii=False)
        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as conn:
            conn.execute(
                """
                INSERT INTO challenger_state (id, updated_at, payload)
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
            row = conn.execute("SELECT payload FROM challenger_state WHERE id = 1").fetchone()
        if not row or not row[0]:
            return None
        try:
            state = _ensure_base_equity_migrated(json.loads(row[0]))
        except json.JSONDecodeError:
            return None
        return build_challenger_summary(state)


def _update_peak_dd(acc: dict[str, Any], mark_equity: float) -> None:
    acc["peak_equity"] = max(float(acc.get("peak_equity", BASE_EQUITY)), mark_equity)
    if acc["peak_equity"] > 0:
        dd = (1.0 - mark_equity / acc["peak_equity"]) * 100.0
        acc["max_dd_pct"] = max(float(acc.get("max_dd_pct", 0.0)), dd)


def _mark_and_exit_positions(
    acc: dict[str, Any],
    live_prices: dict[str, float],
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
        entry = float(pos["entry_price"])
        qty = float(pos["qty"])
        rem = float(pos["rem"])
        active_sl = float(pos["active_stop"])
        exit_reason: str | None = None

        # Conservative stop-first check
        if px >= active_sl:
            out = _fill("BUY", active_sl, qty * rem, **scen)
            gross_delta = qty * rem * (entry - active_sl)
            net_delta = gross_delta - out["fee"] - out["slippage"]
            acc["equity"] += net_delta
            acc["fees_pct"] += _pct_of_base(out["fee"])
            acc["slippage_pct"] += _pct_of_base(out["slippage"])
            pos["realized_pnl"] += net_delta
            pos["fees"] += out["fee"]
            pos["slippage"] += out["slippage"]
            pos["rem"] = 0.0
            exit_reason = "ratchet" if active_sl <= entry + 1e-12 else "stop"
        else:
            # Staged Maker Limit TP1 (50%) -> BE lock, TP2 (30%) -> TP1 lock, TP3 (20%)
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
            if rem > 1e-9 and not pos["tp2_hit"] and px <= float(pos["tp2"]):
                take = min(rem, 0.30)
                out = _fill("BUY", float(pos["tp2"]), qty * take, **MAKER_TP_SCENARIO)
                net_delta = qty * take * (entry - float(pos["tp2"])) - out["fee"]
                acc["equity"] += net_delta
                acc["fees_pct"] += _pct_of_base(out["fee"])
                pos["realized_pnl"] += net_delta
                pos["fees"] += out["fee"]
                rem = max(0.0, rem - take)
                pos["rem"] = rem
                pos["tp2_hit"] = True
                pos["active_stop"] = float(pos["tp1"])
                pos["sl_ratchet_state"] = "TP1_LOCKED"
            if rem > 1e-9 and px <= float(pos["tp3"]):
                out = _fill("BUY", float(pos["tp3"]), qty * rem, **MAKER_TP_SCENARIO)
                net_delta = qty * rem * (entry - float(pos["tp3"])) - out["fee"]
                acc["equity"] += net_delta
                acc["fees_pct"] += _pct_of_base(out["fee"])
                pos["realized_pnl"] += net_delta
                pos["fees"] += out["fee"]
                pos["rem"] = 0.0
                pos["tp3_hit"] = True
                exit_reason = "tp3"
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
                exit_reason = "horizon"

        if exit_reason is not None:
            closed_rec = {
                "id": pid,
                "symbol": sym,
                "tf": pos["tf"],
                "entry_utc": pos["entry_utc"],
                "exit_utc": now_iso,
                "entry_price": entry,
                "exit_price": px,
                "pnl_usd": round(float(pos["realized_pnl"]), 2),
                "nav_pnl_pct": round(_pct_of_base(float(pos["realized_pnl"])), 4),
                "fees_pct": round(_pct_of_base(float(pos["fees"])), 4),
                "slippage_pct": round(_pct_of_base(float(pos["slippage"])), 4),
                "risk_multiplier": pos["risk_multiplier"],
                "tier": pos["tier"],
                "btc_weak": pos["btc_weak"],
                "exit_reason": exit_reason,
            }
            acc["closed_trades"].append(closed_rec)
            if len(acc["closed_trades"]) > 500:
                acc["closed_trades"] = acc["closed_trades"][-500:]
            cd_key = f"{sym}|{pos['tf']}"
            acc["cooldown_until_ms"][cd_key] = max(now_ms, int(pos["entry_ts_ms"]) + 4 * 3600000)
            del positions[pid]

    unrealized = sum(
        float(p["qty"]) * float(p["rem"]) * (float(p["entry_price"]) - float(p["mark_price"]))
        for p in positions.values()
    )
    _update_peak_dd(acc, float(acc["equity"]) + unrealized)


def _is_challenger_pos_risk_free(pos: dict[str, Any]) -> bool:
    """Return True when SL has ratcheted to breakeven or better (C1 risk-free slot release)."""
    st = str(pos.get("sl_ratchet_state") or "").upper()
    if st in ("BE_LOCKED", "TP1_LOCKED"):
        return True
    entry = float(pos.get("entry_price") or 0.0)
    active_sl = float(pos.get("active_stop") or 0.0)
    return entry > 0 and active_sl > 0 and active_sl <= entry + 1e-12


def _admit_candidates(
    acc: dict[str, Any],
    candidates: Sequence[Any],
    now_ms: int,
    now_iso: str,
    scen: dict[str, float],
    cfg: AdaptivePolicyConfig,
    *,
    is_strong_bear: bool = False,
    btc_atr_ratio: float | None = None,
) -> None:
    consumed = set(acc.get("consumed_waves") or [])
    rejected = Counter(acc.get("rejected") or {})
    positions = acc["positions"]
    open_symbols = {str(p.get("symbol") or "").upper() for p in positions.values()}
    eff_atr_cap = (
        cfg.btc_atr_shock_cap_strong_bear
        if is_strong_bear
        else cfg.btc_atr_shock_cap_normal
    )
    atr_shock_blocked = btc_atr_ratio is not None and btc_atr_ratio >= eff_atr_cap

    for cand in candidates:
        ts = cand.trade_setup
        entry = float(ts.entry_price)
        stop = float(ts.sl_m6)
        tp1, tp2, tp3 = float(ts.tp1), float(ts.tp2), float(ts.tp3)
        matched = resolve_risk_sized_policies(
            getattr(cand, "matched_policies", None),
            getattr(cand, "eligible_milestones", None),
            entry_price=entry,
            stop_loss=stop,
            max_sl_pct=cfg.max_sl_pct_risk_sized,
        )
        if "sniper_risk" not in matched and "elite_sniper_risk" not in matched:
            continue
        sl_pct = ((stop - entry) / entry * 100.0) if entry > 0 else 999.0
        if not (stop > entry > tp1 > tp2 > tp3 > 0 and sl_pct <= cfg.max_sl_pct_risk_sized + 1e-9):
            rejected["invalid_ladder"] += 1
            continue

        tf = str(cand.higher_timeframe).lower()
        wave_key = f"{cand.symbol}|{tf}|{cand.wave.swing_high_time}|{cand.wave.impulse_low_time}"
        cd_key = f"{cand.symbol}|{tf}"
        if wave_key in consumed or now_ms < int(acc["cooldown_until_ms"].get(cd_key, 0)):
            rejected["wave_or_cooldown"] += 1
            continue
        if str(cand.symbol).upper() in open_symbols:
            rejected["duplicate_symbol"] += 1
            continue

        al = cand.alpha_layers or {}
        decision = evaluate_adaptive_signal(
            btc_weak=al.get("btc_weak"),
            matched_policies=list(matched),
            pit_rank=al.get("pit_top50_rank"),
            pit_wick_p90_pct=al.get("wick_p90_pct"),
            funding_rate=al.get("funding_rate"),
            wave_key=wave_key,
            attempted_waves=consumed,
            config=cfg,
        )
        if not decision.allowed:
            rejected[decision.reason or "policy_rejected"] += 1
            continue

        # A2: Asymmetric BTC ATR Shock Guard (2.2x normal / 3.0x Strong Bear)
        if atr_shock_blocked:
            rejected["btc_atr_shock_pause"] += 1
            if cfg.first_attempt_only_wave:
                consumed.add(wave_key)
            continue

        equity = float(acc["equity"])
        if equity <= 0:
            rejected["insolvent"] += 1
            continue

        sl_unit = _stop_loss_per_unit(entry, stop, scen)
        if sl_unit <= 0:
            rejected["invalid_sl"] += 1
            continue
        base_qty = min(0.20 * equity / entry, 0.005 * equity / sl_unit)
        qty = base_qty * decision.risk_multiplier
        entry_fill = _fill("SELL", entry, qty, **scen)
        entry_cost = entry_fill["fee"] + entry_fill["slippage"]
        after_cost = equity - entry_cost

        cur_notional = sum(
            float(p["qty"]) * float(p["rem"]) * max(float(p["entry_price"]), float(p["mark_price"]))
            for p in positions.values()
        )
        active_risk_positions = 0
        cur_risk = 0.0
        for p in positions.values():
            if cfg.risk_free_slot_release and _is_challenger_pos_risk_free(p):
                continue
            active_risk_positions += 1
            ex_stop = _fill("BUY", float(p["active_stop"]), float(p["qty"]) * float(p["rem"]), **scen)
            cur_risk += max(
                0.0,
                ex_stop["notional"]
                - float(p["qty"]) * float(p["rem"]) * min(float(p["entry_price"]), float(p["mark_price"]))
                + ex_stop["fee"],
            )
        prop_risk = qty * sl_unit

        # C1 + C2: Risk-free BE slot release + Strong Bear capacity expansion (5 -> 7 slots, 2% -> 3% risk cap)
        max_risk_slots = 5 + (cfg.strong_bear_extra_slots if is_strong_bear else 0)
        max_total_slots = max_risk_slots + (3 if cfg.risk_free_slot_release else 0)
        max_notional_mult = 1.8 if is_strong_bear else (1.4 if cfg.risk_free_slot_release else 1.0)
        risk_cap = 0.03 if is_strong_bear else 0.02

        if (
            active_risk_positions >= max_risk_slots
            or len(positions) >= max_total_slots
            or cur_notional + qty * entry > after_cost * max_notional_mult + 1e-9
            or cur_risk + prop_risk > after_cost * risk_cap + 1e-9
        ):
            rejected["portfolio_cap"] += 1
            if cfg.first_attempt_only_wave:
                consumed.add(wave_key)
            continue

        horizon_h = 120 if tf == "1d" else 72
        pid = f"{cand.symbol}:{tf}:{now_ms}"
        acc["equity"] = after_cost
        acc["fees_pct"] += _pct_of_base(entry_fill["fee"])
        acc["slippage_pct"] += _pct_of_base(entry_fill["slippage"])
        positions[pid] = {
            "id": pid,
            "symbol": cand.symbol,
            "tf": tf,
            "wave_key": wave_key,
            "entry_ts_ms": now_ms,
            "entry_utc": now_iso,
            "deadline_ms": now_ms + horizon_h * 3600000,
            "entry_price": entry,
            "mark_price": entry,
            "initial_stop": stop,
            "active_stop": stop,
            "sl_ratchet_state": "INITIAL_SL",
            "tp1": tp1,
            "tp2": tp2,
            "tp3": tp3,
            "tp1_hit": False,
            "tp2_hit": False,
            "tp3_hit": False,
            "qty": qty,
            "rem": 1.0,
            "realized_pnl": -entry_cost,
            "fees": entry_fill["fee"],
            "slippage": entry_fill["slippage"],
            "risk_multiplier": decision.risk_multiplier,
            "tier": decision.tier,
            "btc_weak": al.get("btc_weak"),
            "funding_rate_bps": al.get("funding_rate_bps"),
        }
        consumed.add(wave_key)
        open_symbols.add(str(cand.symbol).upper())

    consumed_list = list(consumed)
    if len(consumed_list) > 2000:
        consumed_list = consumed_list[-2000:]
    acc["consumed_waves"] = consumed_list
    acc["rejected"] = dict(rejected)


class _SignalSortProxy:
    def __init__(self, sig: Any) -> None:
        al = sig.alpha_layers or {}
        self.higher_timeframe = sig.higher_timeframe
        self.pit_rank = al.get("pit_top50_rank")
        self.pit_wick_p90_pct = al.get("wick_p90_pct")
        self.score = sig.score
        self.symbol = sig.symbol


def build_challenger_summary(state: dict[str, Any]) -> dict[str, Any]:
    state = _ensure_base_equity_migrated(state)
    accounts_out = []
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
                "policy_id": acc.get("policy_id", "v427_def_tiered"),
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
                "rejected": acc.get("rejected") or {},
                "open_positions": enriched_positions,
                "recent_closed_trades": closed[-50:],
            }
        )
    return {
        "version": state.get("version", "v4.0.27_shadow_challenger"),
        "base_equity": BASE_EQUITY,
        "started_at_utc": state.get("started_at_utc"),
        "updated_at_utc": state.get("updated_at_utc"),
        "market_regime": state.get("market_regime"),
        "accounts": accounts_out,
    }


def update_challenger_v427_shadow(
    storage_dir: Path,
    signals: Sequence[Any],
    live_prices: dict[str, float],
    now: datetime,
    *,
    btc_context: dict[str, Any] | None = None,
    btc_atr_ratio: float | None = None,
) -> dict[str, Any]:
    """Advance both v4.0.27 shadow challenger accounts safely on each scan cycle."""
    now_utc = now.astimezone(timezone.utc)
    now_iso = now_utc.isoformat()
    now_ms = int(now_utc.timestamp() * 1000)
    store = ChallengerV427ShadowStore(Path(storage_dir) / "challenger_v427_shadow.sqlite3")
    state = store.load(now_iso)
    cfg = AdaptivePolicyConfig()
    is_strong_bear, btc_ewmac_d1 = is_strong_bear_from_btc_context(
        btc_context, ewmac_d1_threshold=cfg.strong_bear_ewmac_d1_threshold
    )
    eff_atr_cap = (
        cfg.btc_atr_shock_cap_strong_bear
        if is_strong_bear
        else cfg.btc_atr_shock_cap_normal
    )
    state["market_regime"] = {
        "mode": "STRONG_BEAR_K3" if is_strong_bear else "NORMAL",
        "strong_bear_active": is_strong_bear,
        "btc_ewmac_d1": round(float(btc_ewmac_d1), 4) if btc_ewmac_d1 is not None else None,
        "btc_atr_ratio": round(float(btc_atr_ratio), 3) if btc_atr_ratio is not None else None,
        "btc_atr_shock_cap": eff_atr_cap,
        "atr_shock_active": bool(btc_atr_ratio is not None and btc_atr_ratio >= eff_atr_cap),
        "max_risk_slots": 5 + (cfg.strong_bear_extra_slots if is_strong_bear else 0),
        "risk_free_slot_release": cfg.risk_free_slot_release,
    }

    fired = [
        s
        for s in signals
        if getattr(s, "stage", None) == "FIRED_CONFIRMED_SHORT"
        and getattr(getattr(s, "h1_confirmation", None), "confirmed", False)
    ]
    fired.sort(key=lambda s: priority_sort_key(_SignalSortProxy(s), cfg))

    for sid, scen in CHALLENGER_SCENARIOS.items():
        acc_id = f"v427_def_tiered__{sid}"
        acc = state["accounts"].setdefault(acc_id, _init_account(acc_id, sid, now_iso))
        _mark_and_exit_positions(acc, live_prices, now_ms, now_iso, scen)
        _admit_candidates(
            acc,
            fired,
            now_ms,
            now_iso,
            scen,
            cfg,
            is_strong_bear=is_strong_bear,
            btc_atr_ratio=btc_atr_ratio,
        )

    store.save(state, now_iso)
    return build_challenger_summary(state)
