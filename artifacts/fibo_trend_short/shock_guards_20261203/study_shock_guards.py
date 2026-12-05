"""Pre-registered 6-year PIT backtest (2020-2025, NO 2026 data) for:
1) BTC Volatility Shock & Anti-Chasing / Squeeze Guards (S1-S5)
2) Rolling 24h Loss Circuit Breakers (L1-L3)
Baseline: v4.0.27 CLEAN_C_DEF_TIERED + G2 (funding >= 0 bps).
"""

from __future__ import annotations

import heapq
import json
import sys
from collections import Counter, deque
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


def load_btc_1h_pit_features() -> dict[str, np.ndarray]:
    """Load BTCUSDT 5m -> complete 1H bars strictly before 2026-01-01 with zero lookahead."""
    df5 = pd.read_parquet(
        BTC_5M_PARQUET,
        columns=["open_time", "open", "high", "low", "close"],
        filters=[
            ("open_time", ">=", pd.Timestamp("2019-11-15T00:00:00Z")),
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
    # Close timestamp of each complete 1H bar = open_time + 3600s (in ms)
    close_ts_ms = (h1.index.astype("datetime64[ms, UTC]").astype("int64") + 3_600_000).to_numpy()
    closes = h1["close"].to_numpy(dtype=float)
    highs = h1["high"].to_numpy(dtype=float)
    lows = h1["low"].to_numpy(dtype=float)

    ret_4h = np.full(len(closes), np.nan, dtype=float)
    ret_24h = np.full(len(closes), np.nan, dtype=float)
    ret_4h[4:] = (closes[4:] / closes[:-4] - 1.0) * 100.0
    ret_24h[24:] = (closes[24:] / closes[:-24] - 1.0) * 100.0

    # Wilder ATR(14) & rolling 720h (30d) median ATR ratio (strictly causal)
    prev_c = np.concatenate([[closes[0]], closes[:-1]])
    tr = np.maximum(highs - lows, np.maximum(np.abs(highs - prev_c), np.abs(lows - prev_c)))
    atr14 = pd.Series(tr).ewm(alpha=1.0 / 14.0, adjust=False).mean().to_numpy(dtype=float)
    atr_pct = atr14 / np.maximum(closes, 1e-9) * 100.0
    med_30d = pd.Series(atr_pct).rolling(720, min_periods=168).median().to_numpy(dtype=float)
    atr_ratio = np.where(np.isfinite(med_30d) & (med_30d > 0), atr_pct / med_30d, np.nan)

    return {
        "close_ts_ms": close_ts_ms,
        "ret_4h": ret_4h,
        "ret_24h": ret_24h,
        "atr_ratio": atr_ratio,
    }


def lookup_btc_pit(btc_feat: dict[str, np.ndarray], ts_ms: int) -> tuple[float | None, float | None, float | None]:
    """As-of lookup of the latest complete 1H BTC bar with close_ts_ms <= ts_ms."""
    idx = int(np.searchsorted(btc_feat["close_ts_ms"], ts_ms, side="right")) - 1
    if idx < 0:
        return None, None, None
    r4 = btc_feat["ret_4h"][idx]
    r24 = btc_feat["ret_24h"][idx]
    ar = btc_feat["atr_ratio"][idx]
    return (
        float(r4) if np.isfinite(r4) else None,
        float(r24) if np.isfinite(r24) else None,
        float(ar) if np.isfinite(ar) else None,
    )


def run_variant_year(
    candidates: list[dict[str, Any]],
    *,
    start: str,
    end: str,
    scenario: dict[str, float],
    funding: dict[str, Any],
    pit_meta: dict[str, dict[str, dict[str, Any]]],
    btc_feat: dict[str, np.ndarray],
    shock_mode: str = "none",  # none | both_pause | both_half | squeeze_pause | crash_pause | atr_half
    daily_loss_pause_pct: float | None = None,
    daily_loss_cooldown_h: int = 12,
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
        return bool(info and (info["rank"] > 35 or info["wick_p90_pct"] >= 2.4))

    def sort_key(c: dict[str, Any]) -> tuple:
        return (c["entry_ts"], 0 if c["tf"] == "1d" else 1, 1 if is_tail(c) else 0, -c["score"], c["symbol"], c["tf"])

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
    eq_window_24h: deque[tuple[int, float]] = deque([(start_ms, 100.0)])
    loss_pause_until_ms = 0
    waves: set[tuple[str, str, str]] = set()
    cooldown: dict[tuple[str, str], int] = {}
    rejected: Counter[str] = Counter()
    serial = 0
    maker_scenario = {"fee_bps": 2.0, "slippage_bps": 0.0}

    def _record_eq_point(stamp: int, eq_val: float) -> None:
        nonlocal loss_pause_until_ms
        curve.append((stamp, eq_val))
        eq_window_24h.append((stamp, eq_val))
        cutoff = stamp - 24 * 3_600_000
        while len(eq_window_24h) > 1 and eq_window_24h[0][0] < cutoff:
            eq_window_24h.popleft()
        if daily_loss_pause_pct is not None and eq_window_24h:
            peak_24h = max(v for _, v in eq_window_24h)
            if peak_24h > 0:
                loss_24h_pct = (1.0 - eq_val / peak_24h) * 100.0
                if loss_24h_pct >= daily_loss_pause_pct:
                    loss_pause_until_ms = max(loss_pause_until_ms, stamp + daily_loss_cooldown_h * 3_600_000)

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
            _record_eq_point(stamp, equity)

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

        # 1. Rolling 24h Loss Circuit Breaker
        if daily_loss_pause_pct is not None and t < loss_pause_until_ms:
            rejected["daily_loss_circuit_breaker"] += 1
            waves.add(wave)
            continue

        # 2. BTC Volatility Shock / Anti-Chasing / Squeeze Guard (strict PIT)
        r4, r24, atr_r = lookup_btc_pit(btc_feat, t)
        shock_mult = 1.0
        is_crash = (r4 is not None and r4 <= -5.0) or (r24 is not None and r24 <= -10.0)
        is_squeeze = (r4 is not None and r4 >= 4.0) or (r24 is not None and r24 >= 8.0)
        is_both = (r4 is not None and abs(r4) >= 5.0) or (r24 is not None and abs(r24) >= 10.0)
        is_atr_spike = atr_r is not None and atr_r >= 2.2

        if shock_mode == "both_pause" and is_both:
            rejected["btc_shock_pause"] += 1
            waves.add(wave)
            continue
        if shock_mode == "both_half" and is_both:
            shock_mult = 0.5
        elif shock_mode == "squeeze_pause" and is_squeeze:
            rejected["btc_squeeze_pause"] += 1
            waves.add(wave)
            continue
        elif shock_mode == "crash_pause" and is_crash:
            rejected["btc_crash_pause"] += 1
            waves.add(wave)
            continue
        elif shock_mode == "atr_half" and is_atr_spike:
            shock_mult = 0.5
        elif shock_mode == "atr_pause" and is_atr_spike:
            rejected["btc_atr_spike_pause"] += 1
            waves.add(wave)
            continue

        risk_mult = shock_mult
        if not bool(c.get("btc_weak")):
            risk_mult *= 0.5
        if is_tail(c):
            risk_mult *= 0.5

        qty = base.x.quantity(equity, c["entry"], c["stop"], "risk", scenario) * risk_mult
        entryfill = base.x.fill("SELL", c["entry"], qty, **scenario)
        entrycost = entryfill["fee"] + entryfill["slippage_cost"]
        aftercost = equity - entrycost
        current_notional = sum(p["qty"] * p["rem"] * max(p["entry"], p["mark"]) for p in positions.values())
        current_risk = 0.0
        for p in positions.values():
            ex_stop = base.x.fill("BUY", p["active"], p["qty"] * p["rem"], **scenario)
            current_risk += max(
                0.0,
                ex_stop["notional"] - p["qty"] * p["rem"] * min(p["entry"], p["mark"]) + ex_stop["fee"],
            )
        proposed_risk = qty * base.x.stop_loss_per_unit(c["entry"], c["stop"], scenario)
        if (
            len(positions) >= 5
            or current_notional + qty * c["entry"] > aftercost + 1e-9
            or current_risk + proposed_risk > aftercost * 0.02 + 1e-9
        ):
            rejected["portfolio_cap"] += 1
            waves.add(wave)
            continue

        path = c["paths"]["ladder"]
        exit_ms = path["exit_ts"] * 1000
        steps = base.x.execution_steps(c)
        entryfill.update(timestamp_ms=t)
        p = {
            "id": c["id"],
            "symbol": c["symbol"],
            "tf": c["tf"],
            "entry_ts_ms": t,
            "entry": c["entry"],
            "stop": c["stop"],
            "qty": qty,
            "reference_notional": qty * c["entry"],
            "rem": 1.0,
            "mark": c["entry"],
            "active": c["stop"],
            "pnl": -entrycost,
            "fees": entryfill["fee"],
            "slippage": entryfill["slippage_cost"],
            "funding": 0.0,
            "fills": [entryfill],
            "exit_reason": path["exit_reason"],
            "btc_r4": r4,
            "btc_r24": r24,
            "btc_atr_ratio": atr_r,
        }
        equity = aftercost
        positions[c["id"]] = p
        _record_eq_point(t, equity)
        for step in steps:
            serial += 1
            heapq.heappush(heap, (step[0], 1, serial, c["id"], step))
        pack = funding[c["symbol"]]
        stamps = pack["times"]
        left = int(np.searchsorted(stamps, t, side="right"))
        right = int(np.searchsorted(stamps, exit_ms, side="right"))
        for ev in pack["events"][left:right]:
            serial += 1
            heapq.heappush(heap, (ev["funding_ts_ms"], 0, serial, c["id"], ev))
        waves.add(wave)
        cooldown[key] = max(exit_ms, t + 4 * 3600000)

    advance(end_ms)
    curve.append((end_ms, equity))
    vals = np.asarray([pt[1] for pt in curve], dtype=float)
    dd = float(np.max(1.0 - vals / np.maximum.accumulate(vals)) * 100.0)
    duration_ms = end_ms - start_ms
    not_ms = sum(tr["entry"] * f["qty"] * (f["timestamp_ms"] - tr["entry_ts_ms"]) for tr in ledger for f in tr["fills"][1:])
    return {
        "end": float(equity),
        "min": float(np.min(vals)),
        "max": float(np.max(vals)),
        "return_pct": float(equity - 100.0),
        "max_dd_pct": dd,
        "trades": len(ledger),
        "exposure_pct": float(not_ms / duration_ms),
        "fees_pct": float(sum(tr["fees"] for tr in ledger)),
        "slippage_pct": float(sum(tr["slippage"] for tr in ledger)),
        "funding_pct": float(sum(tr["funding"] for tr in ledger)),
        "rejected": dict(rejected),
        "ledger": ledger,
    }


def main() -> None:
    import gc

    pit_meta = base.load_monthly_pit_meta()
    funding = base.replay.load_funding()
    btc_feat = load_btc_1h_pit_features()
    base.x.r.block_ci = lambda _w: None

    # Pre-registered guard matrix
    variants: list[tuple[str, dict[str, Any]]] = [
        ("BASE_V427_G2", {}),
        ("S1_shock_both_pause", {"shock_mode": "both_pause"}),
        ("S2_shock_both_half", {"shock_mode": "both_half"}),
        ("S3_squeeze_pause", {"shock_mode": "squeeze_pause"}),
        ("S4_crash_pause", {"shock_mode": "crash_pause"}),
        ("S5_atr_spike_half", {"shock_mode": "atr_half"}),
        ("S6_atr_spike_pause", {"shock_mode": "atr_pause"}),
        ("L1_loss24h_1.5pct", {"daily_loss_pause_pct": 1.5, "daily_loss_cooldown_h": 12}),
        ("L2_loss24h_2.0pct", {"daily_loss_pause_pct": 2.0, "daily_loss_cooldown_h": 12}),
        ("L3_loss24h_2.5pct", {"daily_loss_pause_pct": 2.5, "daily_loss_cooldown_h": 12}),
        ("C1_S3_squeeze+L2_2.0", {"shock_mode": "squeeze_pause", "daily_loss_pause_pct": 2.0, "daily_loss_cooldown_h": 12}),
        ("C2_S2_half+L2_2.0", {"shock_mode": "both_half", "daily_loss_pause_pct": 2.0, "daily_loss_cooldown_h": 12}),
        ("C3_S5_atr+L2_2.0", {"shock_mode": "atr_half", "daily_loss_pause_pct": 2.0, "daily_loss_cooldown_h": 12}),
        ("C4_S6_atrP+L2_2.0", {"shock_mode": "atr_pause", "daily_loss_pause_pct": 2.0, "daily_loss_cooldown_h": 12}),
    ]

    # Stream one year at a time to keep RAM footprint minimal
    base_trades: list[dict[str, Any]] = []
    ann_by_var: dict[str, dict[str, dict[int, dict[str, Any]]]] = {
        vname: {sid: {} for sid in base.v.SCENARIOS} for vname, _ in variants
    }
    blocked_by_var: dict[str, dict[str, int]] = {
        vname: {sid: 0 for sid in base.v.SCENARIOS} for vname, _ in variants
    }

    for y in base.ALL_YEARS:
        cands_y = base.replay.load_year(y)["full"]
        for vname, vkwargs in variants:
            for sid, scen in base.v.SCENARIOS.items():
                r_y = run_variant_year(
                    cands_y,
                    start=f"{y}-01-01",
                    end=f"{y+1}-01-01",
                    scenario=scen,
                    funding=funding,
                    pit_meta=pit_meta,
                    btc_feat=btc_feat,
                    **vkwargs,
                )
                if vname == "BASE_V427_G2" and sid == "standard_vip6":
                    base_trades.extend(r_y["ledger"])
                blocked_by_var[vname][sid] += sum(
                    v
                    for k, v in r_y["rejected"].items()
                    if "shock" in k or "squeeze" in k or "crash" in k or "atr" in k or "daily_loss" in k
                )
                ann_by_var[vname][sid][y] = {k: v for k, v in r_y.items() if k != "ledger"}
        del cands_y
        gc.collect()
        print(f"  [done year {y}]", flush=True)

    print(f"\n=== BASELINE v4.0.27+G2 SHOCK REGIME BREAKDOWN (2020-2025, n={len(base_trades)}) ===")
    buckets = {
        "BTC_SQUEEZE (r4>=+4% or r24>=+8%)": lambda t: (t["btc_r4"] is not None and t["btc_r4"] >= 4.0) or (t["btc_r24"] is not None and t["btc_r24"] >= 8.0),
        "BTC_CRASH   (r4<=-5% or r24<=-10%)": lambda t: (t["btc_r4"] is not None and t["btc_r4"] <= -5.0) or (t["btc_r24"] is not None and t["btc_r24"] <= -10.0),
        "BTC_ATR_SPIKE (atr_ratio >= 2.2x)": lambda t: t["btc_atr_ratio"] is not None and t["btc_atr_ratio"] >= 2.2,
        "NORMAL_REGIME (none of above)": lambda t: not ((t["btc_r4"] is not None and (t["btc_r4"] >= 4.0 or t["btc_r4"] <= -5.0)) or (t["btc_r24"] is not None and (t["btc_r24"] >= 8.0 or t["btc_r24"] <= -10.0))),
    }
    regime_stats: dict[str, Any] = {}
    for label, pred in buckets.items():
        arr = [t["pnl"] for t in base_trades if pred(t)]
        wr = 100.0 * sum(1 for x in arr if x > 0) / len(arr) if arr else 0.0
        tot = sum(arr)
        avg = tot / len(arr) if arr else 0.0
        regime_stats[label] = {"n": len(arr), "wr_pct": round(wr, 2), "sum_pct": round(tot, 2), "avg_pct": round(avg, 4)}
        print(f"  {label:<38} n={len(arr):>4} WR={wr:5.1f}% sum={tot:+7.2f}% avg={avg:+.4f}%")

    out_results: dict[str, Any] = {"regime_breakdown": regime_stats, "variants": {}}
    for vname, _ in variants:
        out_results["variants"][vname] = {}
        for sid in base.v.SCENARIOS:
            ann = ann_by_var[vname][sid]
            out_results["variants"][vname][sid] = {
                "train_20_23": base.chain_period([ann[y] for y in base.TRAIN_YEARS]),
                "val_24_25": base.chain_period([ann[y] for y in base.VAL_YEARS]),
                "full_20_25": base.chain_period([ann[y] for y in base.ALL_YEARS]),
                "blocked_entries": blocked_by_var[vname][sid],
                "by_year": {str(y): {"ret": round(ann[y]["return_pct"], 2), "dd": round(ann[y]["max_dd_pct"], 2), "n": ann[y]["trades"]} for y in base.ALL_YEARS},
            }

    (OUT / "RESULTS.json").write_text(json.dumps(out_results, indent=2), encoding="utf-8")
    for sid in ("standard_vip6", "stress_regular"):
        print(f"\n=== 6-YEAR PIT SHOCK & DAILY LOSS GUARDS ({sid.upper()}) ===")
        print(f"{'Variant':<22} | {'Blk':>4} | {'Train 20-23 (Ret/DD/R)':<24} | {'Val 24-25 (Ret/DD/R)':<24} | {'Full 20-25 (Ret/DD/R/N)':<28}")
        print("-" * 116)
        for vname, _ in variants:
            d = out_results["variants"][vname][sid]
            t, va, fu = d["train_20_23"], d["val_24_25"], d["full_20_25"]
            print(
                f"{vname:<22} | {d['blocked_entries']:>4} | "
                f"{t['total_return_pct']:+6.2f}%/{t['max_dd_pct']:5.2f}%/{t['r_calmar']:+.3f} | "
                f"{va['total_return_pct']:+6.2f}%/{va['max_dd_pct']:5.2f}%/{va['r_calmar']:+.3f} | "
                f"{fu['total_return_pct']:+6.2f}%/{fu['max_dd_pct']:5.2f}%/{fu['r_calmar']:+.3f} ({fu['trades']})"
            )


if __name__ == "__main__":
    main()
