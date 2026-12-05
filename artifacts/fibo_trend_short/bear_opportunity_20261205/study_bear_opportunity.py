"""Pre-registered 6-year PIT study (2020-2025, ZERO 2026 data):
Can we detect strong bear/selloff regimes and capture significantly more upside
without degrading Calmar R, MaxDD, or Stress 50bps resilience?

Baseline: v4.0.27 CLEAN_C_DEF_TIERED + G2 (funding >= 0) + G3 (BTC 1H ATR >= 2.2x pause).
Splits: Train (2020-2023) vs Validation (2024-2025) on both VIP6 (2.5+10bps) & Stress (5+50bps).
"""

from __future__ import annotations

import gc
import heapq
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
sys.path.insert(0, str(ROOT / "artifacts/fibo_trend_short/vps_improvements_20261201"))
sys.path.insert(0, str(ROOT / "artifacts/fibo_trend_short/year2023_diagnostic_20261201"))
import diagnose_2023 as diag  # noqa: E402
import study_p1_p2 as base  # noqa: E402

BTC_5M_PARQUET = Path("E:/Quant-trading/data_lake/klines/5m/BTCUSDT.parquet")


def load_btc_bear_pit_features() -> dict[str, np.ndarray]:
    """Load strictly causal BTC 1H + 1D regime features from 5m Parquet (< 2026-01-01)."""
    df5 = pd.read_parquet(
        BTC_5M_PARQUET,
        columns=["open_time", "open", "high", "low", "close"],
        filters=[
            ("open_time", ">=", pd.Timestamp("2019-09-01T00:00:00Z")),
            ("open_time", "<", pd.Timestamp("2026-01-01T00:00:00Z")),
        ],
    )
    df5["open_time"] = pd.to_datetime(df5["open_time"], utc=True)
    df5 = df5.sort_values("open_time").drop_duplicates("open_time")
    df5["hour"] = df5["open_time"].dt.floor("1h")
    g = df5.groupby("hour", sort=True)
    h1 = pd.DataFrame(
        {
            "open": g["open"].first(),
            "high": g["high"].max(),
            "low": g["low"].min(),
            "close": g["close"].last(),
            "cnt": g["close"].count(),
        }
    )
    h1 = h1[h1["cnt"] == 12].copy()
    close_ts_ms = (h1.index.astype("datetime64[ms, UTC]").astype("int64") + 3_600_000).to_numpy()
    closes = h1["close"].to_numpy(dtype=float)
    highs = h1["high"].to_numpy(dtype=float)
    lows = h1["low"].to_numpy(dtype=float)

    ret_4h = np.full(len(closes), np.nan, dtype=float)
    ret_24h = np.full(len(closes), np.nan, dtype=float)
    ret_72h = np.full(len(closes), np.nan, dtype=float)
    ret_4h[4:] = (closes[4:] / closes[:-4] - 1.0) * 100.0
    ret_24h[24:] = (closes[24:] / closes[:-24] - 1.0) * 100.0
    ret_72h[72:] = (closes[72:] / closes[:-72] - 1.0) * 100.0

    # Wilder ATR(14)% & rolling 720h (30d) median ratio (bit-for-bit same as G3)
    prev_c = np.concatenate([[closes[0]], closes[:-1]])
    tr = np.maximum(highs - lows, np.maximum(np.abs(highs - prev_c), np.abs(lows - prev_c)))
    atr14 = pd.Series(tr).ewm(alpha=1.0 / 14.0, adjust=False).mean().to_numpy(dtype=float)
    atr_pct = atr14 / np.maximum(closes, 1e-9) * 100.0
    med_30d = pd.Series(atr_pct).rolling(720, min_periods=168).median().to_numpy(dtype=float)
    atr_ratio = np.where(np.isfinite(med_30d) & (med_30d > 0), atr_pct / med_30d, np.nan)

    # Strictly causal 1D ewmac_16_64 computed on complete 1D bars (close_ts_ms = day + 86400s)
    df5["day"] = df5["open_time"].dt.floor("1D")
    gd = df5.groupby("day", sort=True)
    d1 = pd.DataFrame({"close": gd["close"].last(), "cnt": gd["close"].count()})
    d1 = d1[d1["cnt"] == 288].copy()
    d_close = d1["close"]
    ema16 = d_close.ewm(span=16, adjust=False).mean()
    ema64 = d_close.ewm(span=64, adjust=False).mean()
    vol32 = d_close.diff().rolling(32, min_periods=16).std()
    ewmac_d1 = ((ema16 - ema64) / vol32.replace(0, np.nan)).to_numpy(dtype=float)
    d_close_ts_ms = (d1.index.astype("datetime64[ms, UTC]").astype("int64") + 86_400_000).to_numpy()

    # Map each 1H close_ts_ms as-of to latest complete 1D bar
    d_idx = np.searchsorted(d_close_ts_ms, close_ts_ms, side="right") - 1
    ewmac_d1_asof = np.where(d_idx >= 0, ewmac_d1[np.maximum(d_idx, 0)], np.nan)

    return {
        "close_ts_ms": close_ts_ms,
        "ret_4h": ret_4h,
        "ret_24h": ret_24h,
        "ret_72h": ret_72h,
        "atr_ratio": atr_ratio,
        "ewmac_d1": ewmac_d1_asof,
    }


def lookup_btc_pit(btc_feat: dict[str, np.ndarray], ts_ms: int) -> dict[str, float | None]:
    idx = int(np.searchsorted(btc_feat["close_ts_ms"], ts_ms, side="right")) - 1
    if idx < 0:
        return {"r4": None, "r24": None, "r72": None, "atr_r": None, "ewmac_d1": None}
    out: dict[str, float | None] = {}
    for k, arr_k in (
        ("r4", "ret_4h"),
        ("r24", "ret_24h"),
        ("r72", "ret_72h"),
        ("atr_r", "atr_ratio"),
        ("ewmac_d1", "ewmac_d1"),
    ):
        val = btc_feat[arr_k][idx]
        out[k] = float(val) if np.isfinite(val) else None
    return out


def reweight_ladder_trace(
    c: dict[str, Any],
    weights: tuple[float, float, float],
) -> list[tuple[int, float, float, float, float, float, bool, float, float]]:
    """Re-weight a locked 5m ladder trace from (0.5, 0.3, 0.2) to arbitrary (w1, w2, w3).

    Returns list of `(t_ms, mark, before_new, after_new, active, delta_new, done, closed_new, exit_price)`
    matching exact 5m execution path with zero lookahead.
    """
    w1, w2, w3 = weights
    assert abs((w1 + w2 + w3) - 1.0) < 1e-9
    orig_trace = c["paths"]["ladder"]["trace"]
    entry = float(c["entry"])
    tp1, tp2, tp3 = [float(x) for x in c["targets"]]
    exit_reason = str(c["paths"]["ladder"]["exit_reason"])

    # Fast exact passthrough for canonical (0.5, 0.3, 0.2)
    is_default = abs(w1 - 0.5) < 1e-9 and abs(w2 - 0.3) < 1e-9 and abs(w3 - 0.2) < 1e-9
    if is_default:
        out = []
        for ts_s, mark, before, after, active, delta, done in orig_trace:
            closed = max(0.0, before - after)
            if closed <= 1e-10:
                exit_px = mark
            elif after > 1e-9:
                # TP1 (1.0->0.5) or TP2 (0.5->0.2) or both (1.0->0.2)
                if before > 0.75 and after < 0.35:
                    exit_px = (0.5 * tp1 + 0.3 * tp2) / 0.8
                elif before > 0.75:
                    exit_px = tp1
                else:
                    exit_px = tp2
            else:
                if exit_reason == "tp3":
                    if before > 0.75:
                        exit_px = 0.5 * tp1 + 0.3 * tp2 + 0.2 * tp3
                    elif before > 0.35:
                        exit_px = (0.3 * tp2 + 0.2 * tp3) / 0.5
                    else:
                        exit_px = tp3
                elif exit_reason in ("stop", "ratchet"):
                    exit_px = active
                else:
                    exit_px = mark
            out.append((ts_s * 1000, mark, before, after, active, delta, done, closed, exit_px))
        return out

    def _map_rem(orig_r: float) -> float:
        if orig_r > 0.75:
            return 1.0
        if orig_r > 0.35:
            return 1.0 - w1
        if orig_r > 0.05:
            return w3
        return 0.0

    out = []
    prev_mark = entry
    for ts_s, mark, before_o, after_o, active, _delta_o, done in orig_trace:
        b_new = _map_rem(before_o)
        a_new = _map_rem(after_o)
        closed_new = max(0.0, b_new - a_new)

        if closed_new <= 1e-10:
            # Pure mark-to-market step for SHORT position
            delta_new = b_new * (prev_mark - mark) / entry
            exit_px = mark
        else:
            # Compute exact weighted exit price across whatever legs closed on this 5m bar
            if not done:
                if before_o > 0.75 and after_o < 0.35:
                    # Both TP1 and TP2 hit on same 5m bar
                    exit_px = (w1 * tp1 + w2 * tp2) / (w1 + w2)
                elif before_o > 0.75:
                    exit_px = tp1
                else:
                    exit_px = tp2
            else:
                if exit_reason == "tp3":
                    if before_o > 0.75:
                        exit_px = w1 * tp1 + w2 * tp2 + w3 * tp3
                    elif before_o > 0.35:
                        exit_px = (w2 * tp2 + w3 * tp3) / (w2 + w3)
                    else:
                        exit_px = tp3
                elif exit_reason in ("stop", "ratchet"):
                    exit_px = active
                else:
                    exit_px = mark
            # Mark-to-market change for remaining portion + realized step on closed portion
            delta_new = (
                closed_new * (prev_mark - exit_px) / entry
                + a_new * (prev_mark - mark) / entry
            )
        out.append((ts_s * 1000, mark, b_new, a_new, active, delta_new, done, closed_new, exit_px))
        prev_mark = mark
    return out


def run_variant_year(
    candidates: list[dict[str, Any]],
    *,
    start: str,
    end: str,
    scenario: dict[str, float],
    funding: dict[str, Any],
    pit_meta: dict[str, dict[str, dict[str, Any]]],
    btc_feat: dict[str, np.ndarray],
    atr_cap_normal: float | None = 2.2,
    atr_cap_strong_bear: float | None = 2.2,
    allow_cascade_d1_half: bool = False,
    whipsaw_only_atr_guard: bool = False,
    strong_bear_boost_mult: float = 1.0,
    strong_bear_boost_d1_only: bool = False,
    risk_free_slot_release: bool = False,
    strong_bear_extra_slots: int = 0,
    risk_cap_normal: float = 0.02,
    risk_cap_strong_bear: float = 0.02,
    tp_weights_normal: tuple[float, float, float] = (0.5, 0.3, 0.2),
    tp_weights_btc_weak: tuple[float, float, float] = (0.5, 0.3, 0.2),
    tp_weights_strong_bear: tuple[float, float, float] = (0.5, 0.3, 0.2),
) -> dict[str, Any]:
    start_ms = int(base.r.utc(start).timestamp() * 1000)
    end_ms = int(base.r.utc(end).timestamp() * 1000)
    assert end_ms <= int(base.r.LIMIT.timestamp() * 1000)

    def candidate_passes(c: dict[str, Any]) -> bool:
        ok = bool(base.r.passes(c, "sniper")) if bool(c.get("btc_weak")) else bool(base.r.passes(c, "elite_sniper"))
        if not ok:
            return False
        # Baseline includes G2 (pre-entry funding >= 0 bps)
        fr = diag.pre_entry_funding(funding, c["symbol"], c["entry_ts"] * 1000)
        if fr is not None and fr * 10000.0 < 0.0:
            return False
        return True

    def is_tail(c: dict[str, Any]) -> bool:
        ym = datetime.fromtimestamp(c["entry_ts"], timezone.utc).strftime("%Y-%m")
        info = (pit_meta.get(ym) or {}).get(c["symbol"])
        if not info:
            return False
        return info["rank"] > 35 or info["wick_p90_pct"] >= 2.4

    def sort_key(c: dict[str, Any]) -> tuple:
        tf_ord = 0 if c["tf"] == "1d" else 1
        tier_ord = 1 if is_tail(c) else 0
        return (c["entry_ts"], tf_ord, tier_ord, -c["score"], c["symbol"], c["tf"])

    selected = sorted(
        (
            c
            for c in candidates
            if start_ms <= c["entry_ts"] * 1000 < end_ms - 5 * 86400000 and candidate_passes(c)
        ),
        key=sort_key,
    )

    equity = 100.0
    positions: dict[str, dict[str, Any]] = {}
    heap: list[tuple] = []
    ledger: list[dict[str, Any]] = []
    curve: list[tuple[int, float]] = [(start_ms, 100.0)]
    waves: set[tuple[str, str, str]] = set()
    cooldown: dict[tuple[str, str], int] = {}
    rejected: Counter[str] = Counter()
    serial = 0
    maker_scenario = {"fee_bps": 2.0, "slippage_bps": 0.0}

    def advance(target: int) -> None:
        nonlocal equity
        while heap and heap[0][0] <= target:
            stamp = heap[0][0]
            while heap and heap[0][0] == stamp:
                _, priority, _, cid, data = heapq.heappop(heap)
                p = positions[cid]
                if priority == 0:
                    ev = data
                    amt = p["qty"] * p["rem"] * ev["mark_price"] * ev["funding_rate"]
                    p["funding"] += amt
                    p["pnl"] += amt
                    equity += amt
                else:
                    t, mark, before, after, active, delta, done, closed, exit_price = data
                    change = p["reference_notional"] * delta
                    if closed > 1e-10:
                        use_maker = base.is_limit_tp_exit(closed, before, after, done, p["exit_reason"])
                        out = base.x.fill(
                            "BUY", exit_price, p["qty"] * closed, **(maker_scenario if use_maker else scenario)
                        )
                        out.update(timestamp_ms=t)
                        p["fills"].append(out)
                        change -= out["slippage_cost"] + out["fee"]
                        p["fees"] += out["fee"]
                        p["slippage"] += out["slippage_cost"]
                    equity += change
                    p["pnl"] += change
                    p.update(rem=after, mark=mark, active=active)
                    if done:
                        p["exit_ts_ms"] = stamp
                        ledger.append(p)
                        del positions[cid]
            curve.append((stamp, equity))

    for c in selected:
        t = c["entry_ts"] * 1000
        advance(t)
        key = (c["symbol"], c["tf"])
        wave = (*key, c["wave_key"])
        if wave in waves or t < cooldown.get(key, 0):
            rejected["wave_or_cooldown"] += 1
            continue
        if equity <= 0:
            rejected["insolvent"] += 1
            continue

        bf = lookup_btc_pit(btc_feat, t)
        btc_weak = bool(c.get("btc_weak"))
        tail = is_tail(c)
        ewmac_d1 = bf["ewmac_d1"]
        r4 = bf["r4"]
        r24 = bf["r24"]
        atr_r = bf["atr_r"]

        is_strong_bear = bool(btc_weak and ewmac_d1 is not None and ewmac_d1 <= -1.0)
        is_bear_cascade = bool(
            btc_weak
            and r24 is not None
            and r24 <= -5.0
            and (r4 is None or r4 <= 0.0)
        )

        # ATR Shock Guard evaluation (symmetric or asymmetric variants)
        eff_atr_cap = atr_cap_strong_bear if is_strong_bear else atr_cap_normal
        shock_mult = 1.0
        if eff_atr_cap is not None and atr_r is not None and atr_r >= eff_atr_cap:
            if whipsaw_only_atr_guard and is_bear_cascade:
                pass  # Allowed in downward bear cascade
            elif allow_cascade_d1_half and is_bear_cascade and c["tf"] == "1d" and not tail:
                shock_mult = 0.5
            else:
                rejected["btc_atr_shock_pause"] += 1
                waves.add(wave)
                continue

        # Regime-scaled risk sizing
        risk_mult = shock_mult
        if not btc_weak:
            risk_mult *= 0.5
        if tail:
            risk_mult *= 0.5
        if (
            is_strong_bear
            and not tail
            and strong_bear_boost_mult > 1.0
            and (not strong_bear_boost_d1_only or c["tf"] == "1d")
        ):
            risk_mult *= strong_bear_boost_mult

        qty = base.x.quantity(equity, c["entry"], c["stop"], "risk", scenario) * risk_mult
        entryfill = base.x.fill("SELL", c["entry"], qty, **scenario)
        entrycost = entryfill["fee"] + entryfill["slippage_cost"]
        aftercost = equity - entrycost

        current_notional = sum(p["qty"] * p["rem"] * max(p["entry"], p["mark"]) for p in positions.values())
        current_risk = 0.0
        active_risk_positions = 0
        for p in positions.values():
            is_risk_free = bool(p["active"] <= p["entry"] + 1e-12)
            if not is_risk_free:
                active_risk_positions += 1
            exit_at_stop = base.x.fill("BUY", p["active"], p["qty"] * p["rem"], **scenario)
            pos_risk = max(
                0.0,
                exit_at_stop["notional"] - p["qty"] * p["rem"] * min(p["entry"], p["mark"]) + exit_at_stop["fee"],
            )
            if not (risk_free_slot_release and is_risk_free):
                current_risk += pos_risk

        proposed_risk = qty * base.x.stop_loss_per_unit(c["entry"], c["stop"], scenario)
        max_risk_slots = 5 + (strong_bear_extra_slots if is_strong_bear else 0)
        max_total_slots = (8 if risk_free_slot_release else 5) + (strong_bear_extra_slots if is_strong_bear else 0)
        max_notional_mult = (1.4 if risk_free_slot_release else 1.0) + (0.4 if (is_strong_bear and strong_bear_extra_slots > 0) else 0.0)
        risk_cap = risk_cap_strong_bear if is_strong_bear else risk_cap_normal

        slot_blocked = (
            len(positions) >= max_total_slots
            or (active_risk_positions >= max_risk_slots if risk_free_slot_release else len(positions) >= max_risk_slots)
        )
        notional_blocked = current_notional + qty * c["entry"] > aftercost * max_notional_mult + 1e-9
        risk_blocked = current_risk + proposed_risk > aftercost * risk_cap + 1e-9
        if slot_blocked or notional_blocked or risk_blocked:
            rejected["portfolio_cap"] += 1
            if is_strong_bear:
                rejected["portfolio_cap_strong_bear"] += 1
            waves.add(wave)
            continue

        # Select staged TP weights by regime (strictly known at entry time!)
        if is_strong_bear:
            w = tp_weights_strong_bear
        elif btc_weak:
            w = tp_weights_btc_weak
        else:
            w = tp_weights_normal

        reweighted = reweight_ladder_trace(c, w)
        equity -= entrycost
        ref_notional = qty * c["entry"]
        cid = c["id"]
        pos = {
            "id": cid,
            "symbol": c["symbol"],
            "tf": c["tf"],
            "entry_ts_ms": t,
            "entry": c["entry"],
            "stop": c["stop"],
            "active": c["stop"],
            "qty": qty,
            "rem": 1.0,
            "mark": c["entry"],
            "reference_notional": ref_notional,
            "pnl": -entrycost,
            "fees": entryfill["fee"],
            "slippage": entryfill["slippage_cost"],
            "funding": 0.0,
            "fills": [{**entryfill, "timestamp_ms": t}],
            "exit_reason": c["paths"]["ladder"]["exit_reason"],
            "btc_weak": btc_weak,
            "is_strong_bear": is_strong_bear,
            "is_bear_cascade": is_bear_cascade,
            "atr_ratio": atr_r,
            "btc_r24": r24,
            "btc_ewmac_d1": ewmac_d1,
        }
        positions[cid] = pos
        waves.add(wave)
        exit_ts_ms = reweighted[-1][0]
        cooldown[key] = max(exit_ts_ms, t + 4 * 3_600_000)

        pack = funding[c["symbol"]]
        stamps = pack["times"]
        left = int(np.searchsorted(stamps, t, side="right"))
        right = int(np.searchsorted(stamps, exit_ts_ms, side="right"))
        for ev in pack["events"][left:right]:
            serial += 1
            heapq.heappush(heap, (ev["funding_ts_ms"], 0, serial, cid, ev))
        for step_row in reweighted:
            serial += 1
            heapq.heappush(heap, (step_row[0], 1, serial, cid, step_row))

    advance(end_ms)
    curve.append((end_ms, equity))
    vals = np.asarray([pt[1] for pt in curve], dtype=float)
    max_dd = float(np.max(1.0 - vals / np.maximum.accumulate(vals)) * 100.0)
    duration_ms = end_ms - start_ms
    not_ms = sum(tr["entry"] * f["qty"] * (f["timestamp_ms"] - tr["entry_ts_ms"]) for tr in ledger for f in tr["fills"][1:])
    wins = sum(1 for tr in ledger if tr["pnl"] > 0)
    return {
        "end": float(equity),
        "return_pct": float(equity - 100.0),
        "max_dd_pct": max_dd,
        "min": float(np.min(vals)),
        "max": float(np.max(vals)),
        "exposure_pct": float(not_ms / duration_ms),
        "trades": len(ledger),
        "wins": wins,
        "win_rate_pct": round(100.0 * wins / len(ledger), 2) if ledger else 0.0,
        "fees_pct": float(sum(tr["fees"] for tr in ledger)),
        "slippage_pct": float(sum(tr["slippage"] for tr in ledger)),
        "funding_pct": float(sum(tr["funding"] for tr in ledger)),
        "rejected": dict(rejected),
        "ledger": ledger,
    }


def main() -> None:
    print("Loading BTC 1H + 1D PIT features (< 2026-01-01)...", flush=True)
    btc_feat = load_btc_bear_pit_features()
    funding = base.replay.load_funding()
    pit_meta = base.load_monthly_pit_meta()
    base.x.r.block_ci = lambda _w: None

    # Pre-registered variants (ZERO post-hoc cherry-picking)
    variants: dict[str, dict[str, Any]] = {
        "D0_no_g3_diagnostic": dict(atr_cap_normal=None, atr_cap_strong_bear=None),
        "B0_baseline_g3": dict(atr_cap_normal=2.2, atr_cap_strong_bear=2.2),
        # Group 1: Strong Bear Risk Sizing Boost (Core Top-35 only)
        "M1_bear_boost_1.25x": dict(strong_bear_boost_mult=1.25, risk_cap_strong_bear=0.025),
        "M2_bear_boost_1.50x": dict(strong_bear_boost_mult=1.50, risk_cap_strong_bear=0.030),
        "M3_bear_boost_d1_1.50x": dict(
            strong_bear_boost_mult=1.50, strong_bear_boost_d1_only=True, risk_cap_strong_bear=0.030
        ),
        # Group 2: Capacity Expansion / Risk-Free Slot Release
        "C1_risk_free_slot_release": dict(risk_free_slot_release=True),
        "C2_bear_slots_7_cap3": dict(strong_bear_extra_slots=2, risk_cap_strong_bear=0.030),
        # Group 3: Asymmetric G3 (distinguish downward cascade vs whipsaw/bounce)
        "A1_asym_g3_cascade_d1_half": dict(allow_cascade_d1_half=True),
        "A2_asym_g3_bear_cap3.0": dict(atr_cap_normal=2.2, atr_cap_strong_bear=3.0),
        "A3_asym_g3_whipsaw_only": dict(whipsaw_only_atr_guard=True),
        # Group 4: Staged Maker TP Weight Shift (keep more runner for TP3)
        "E1_tp_35_35_30_all": dict(
            tp_weights_normal=(0.35, 0.35, 0.30),
            tp_weights_btc_weak=(0.35, 0.35, 0.30),
            tp_weights_strong_bear=(0.35, 0.35, 0.30),
        ),
        "E2_tp_30_30_40_bear": dict(
            tp_weights_normal=(0.50, 0.30, 0.20),
            tp_weights_btc_weak=(0.30, 0.30, 0.40),
            tp_weights_strong_bear=(0.30, 0.30, 0.40),
        ),
        "E3_tp_25_35_40_strong_bear": dict(
            tp_weights_normal=(0.50, 0.30, 0.20),
            tp_weights_btc_weak=(0.50, 0.30, 0.20),
            tp_weights_strong_bear=(0.25, 0.35, 0.40),
        ),
        # Group 5: Pre-registered Structural Combos
        "X1_c1_plus_e2": dict(
            risk_free_slot_release=True,
            tp_weights_normal=(0.50, 0.30, 0.20),
            tp_weights_btc_weak=(0.30, 0.30, 0.40),
            tp_weights_strong_bear=(0.30, 0.30, 0.40),
        ),
        "X2_c1_plus_m3_plus_e2": dict(
            risk_free_slot_release=True,
            strong_bear_boost_mult=1.50,
            strong_bear_boost_d1_only=True,
            risk_cap_strong_bear=0.030,
            tp_weights_normal=(0.50, 0.30, 0.20),
            tp_weights_btc_weak=(0.30, 0.30, 0.40),
            tp_weights_strong_bear=(0.30, 0.30, 0.40),
        ),
    }

    scenarios = {
        "standard_vip6": {"fee_bps": 2.5, "slippage_bps": 10.0},
        "stress_regular": {"fee_bps": 5.0, "slippage_bps": 50.0},
    }

    yearly_store: dict[str, dict[str, dict[int, dict[str, Any]]]] = {
        vname: {sname: {} for sname in scenarios} for vname in variants
    }
    diag_ledger_vip6: list[dict[str, Any]] = []
    cap_rejects_total = 0
    cap_rejects_strong_bear = 0

    for y in base.ALL_YEARS:
        print(f"Streaming year {y}...", flush=True)
        yr_data = base.replay.load_year(y)
        cands_y = yr_data["full"]
        start = f"{y}-01-01"
        end = f"{y + 1}-01-01"
        for vname, kw in variants.items():
            for sname, scen in scenarios.items():
                res = run_variant_year(
                    cands_y,
                    start=start,
                    end=end,
                    scenario=scen,
                    funding=funding,
                    pit_meta=pit_meta,
                    btc_feat=btc_feat,
                    **kw,
                )
                if vname == "D0_no_g3_diagnostic" and sname == "standard_vip6":
                    diag_ledger_vip6.extend(res["ledger"])
                if vname == "B0_baseline_g3" and sname == "standard_vip6":
                    cap_rejects_total += int(res["rejected"].get("portfolio_cap", 0))
                    cap_rejects_strong_bear += int(res["rejected"].get("portfolio_cap_strong_bear", 0))
                res_slim = {k: val for k, val in res.items() if k != "ledger"}
                yearly_store[vname][sname][y] = res_slim
        del yr_data, cands_y
        gc.collect()

    # Diagnostic breakdown of all trades in D0 (no G3) by market regime
    regime_buckets: dict[str, list[dict[str, Any]]] = {
        "CALM_BULL": [],
        "CALM_BEAR_MILD": [],
        "STRONG_BEAR_ORDERLY": [],
        "ATR_SPIKE_BEAR_CASCADE": [],
        "ATR_SPIKE_WHIPSAW_OR_BOUNCE": [],
    }
    for tr in diag_ledger_vip6:
        atr_r = tr.get("atr_ratio")
        is_spike = atr_r is not None and atr_r >= 2.2
        if is_spike:
            if tr.get("is_bear_cascade"):
                regime_buckets["ATR_SPIKE_BEAR_CASCADE"].append(tr)
            else:
                regime_buckets["ATR_SPIKE_WHIPSAW_OR_BOUNCE"].append(tr)
        else:
            if not tr.get("btc_weak"):
                regime_buckets["CALM_BULL"].append(tr)
            elif tr.get("is_strong_bear"):
                regime_buckets["STRONG_BEAR_ORDERLY"].append(tr)
            else:
                regime_buckets["CALM_BEAR_MILD"].append(tr)

    diag_summary = {}
    for bname, trs in regime_buckets.items():
        n = len(trs)
        wins = sum(1 for t in trs if t["pnl"] > 0)
        tp3_cnt = sum(1 for t in trs if t["exit_reason"] == "tp3")
        tot_pnl = sum(t["pnl"] for t in trs)
        diag_summary[bname] = {
            "n": n,
            "win_rate_pct": round(100.0 * wins / n, 1) if n else 0.0,
            "tp3_rate_pct": round(100.0 * tp3_cnt / n, 1) if n else 0.0,
            "sum_pnl_pct": round(tot_pnl, 2),
            "avg_pnl_pct": round(tot_pnl / n, 4) if n else 0.0,
        }

    # Aggregate Train / Val / Full metrics
    summary: dict[str, Any] = {
        "diagnostic_regime_breakdown_vip6": diag_summary,
        "baseline_g3_cap_rejects_vip6": {
            "total": cap_rejects_total,
            "in_strong_bear": cap_rejects_strong_bear,
        },
        "variants": {},
    }

    print("\n=== DIAGNOSTIC REGIME BREAKDOWN (D0 no-G3, 2020-2025 VIP6) ===")
    for k, v in diag_summary.items():
        print(f"  {k:30s}: n={v['n']:3d} | WR={v['win_rate_pct']:5.1f}% | TP3={v['tp3_rate_pct']:4.1f}% | sum={v['sum_pnl_pct']:+6.2f}% | avg={v['avg_pnl_pct']:+.4f}%")
    print(f"  Baseline G3 portfolio_cap rejects: total={cap_rejects_total}, in_strong_bear={cap_rejects_strong_bear}")

    print("\n=== 6-YEAR PIT VARIANTS SUMMARY (Train 20-23 | Val 24-25 | Full 20-25) ===")
    for vname in variants:
        summary["variants"][vname] = {}
        for sname in scenarios:
            ymap = yearly_store[vname][sname]
            tr_c = base.chain_period([ymap[y] for y in base.TRAIN_YEARS])
            va_c = base.chain_period([ymap[y] for y in base.VAL_YEARS])
            fu_c = base.chain_period([ymap[y] for y in base.ALL_YEARS])
            summary["variants"][vname][sname] = {
                "train": tr_c,
                "val": va_c,
                "full": fu_c,
                "by_year": {str(y): {k: ymap[y][k] for k in ("return_pct", "max_dd_pct", "trades", "win_rate_pct")} for y in base.ALL_YEARS},
            }
        v6 = summary["variants"][vname]["standard_vip6"]
        st = summary["variants"][vname]["stress_regular"]
        print(
            f"  {vname:27s} | VIP6 Tr {v6['train']['total_return_pct']:+6.2f}% (R {v6['train']['r_calmar'] or 0:+.3f}) "
            f"| Val {v6['val']['total_return_pct']:+6.2f}% (R {v6['val']['r_calmar'] or 0:+.3f}) "
            f"| Full {v6['full']['total_return_pct']:+6.2f}% / DD {v6['full']['max_dd_pct']:4.2f}% (R {v6['full']['r_calmar'] or 0:+.3f}, n={v6['full']['trades']}) "
            f"|| STR Full {st['full']['total_return_pct']:+6.2f}% / DD {st['full']['max_dd_pct']:4.2f}% (R {st['full']['r_calmar'] or 0:+.3f})"
        )

    out_json = OUT / "RESULTS_PART_A.json"
    out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {out_json}", flush=True)


if __name__ == "__main__":
    main()
