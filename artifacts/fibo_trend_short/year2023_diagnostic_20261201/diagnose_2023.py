"""Diagnostic breakdown of 2023 losses in CLEAN_C_DEF_TIERED and pre-registered guard tests."""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
sys.path.insert(0, str(ROOT / "artifacts/fibo_trend_short/vps_improvements_20261201"))
import study_p1_p2 as base  # noqa: E402


def pre_entry_funding(funding: dict[str, Any], symbol: str, entry_ts_ms: int) -> float | None:
    pack = funding.get(symbol)
    if not pack:
        return None
    stamps = pack["times"]
    idx = int(np.searchsorted(stamps, entry_ts_ms, side="right")) - 1
    if idx < 0:
        return None
    return float(pack["events"][idx]["funding_rate"])


def run_with_ledger(
    candidates: list[dict[str, Any]],
    *,
    start: str,
    end: str,
    scenario: dict[str, float],
    funding: dict[str, Any],
    pit_meta: dict[str, dict[str, dict[str, Any]]],
    min_pre_funding_bps: float | None = None,
    min_score: float | None = None,
    max_sl_pct: float | None = None,
    d1_only_when_btc_strong: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    import heapq
    from collections import Counter

    start_ms = int(base.r.utc(start).timestamp() * 1000)
    end_ms = int(base.r.utc(end).timestamp() * 1000)
    assert end_ms <= int(base.r.LIMIT.timestamp() * 1000)

    def candidate_passes(c: dict[str, Any]) -> bool:
        if bool(c.get("btc_weak")):
            ok = bool(base.r.passes(c, "sniper"))
        else:
            ok = bool(base.r.passes(c, "elite_sniper"))
            if ok and d1_only_when_btc_strong and c["tf"] != "1d":
                return False
        if not ok:
            return False
        if min_score is not None and float(c["score"]) < min_score:
            return False
        if max_sl_pct is not None and (c["stop"] / c["entry"] - 1.0) > max_sl_pct:
            return False
        if min_pre_funding_bps is not None:
            fr = pre_entry_funding(funding, c["symbol"], c["entry_ts"] * 1000)
            if fr is not None and fr * 10000.0 < min_pre_funding_bps:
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
            if start_ms <= c["entry_ts"] * 1000 < end_ms - 5 * 86400000
            and candidate_passes(c)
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
                        out = base.x.fill("BUY", exit_price, p["qty"] * closed, **(maker_scenario if use_maker else scenario))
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
        risk_mult = 1.0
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
            current_risk += max(0.0, ex_stop["notional"] - p["qty"] * p["rem"] * min(p["entry"], p["mark"]) + ex_stop["fee"])
        proposed_risk = qty * base.x.stop_loss_per_unit(c["entry"], c["stop"], scenario)
        if len(positions) >= 5 or current_notional + qty * c["entry"] > aftercost + 1e-9 or current_risk + proposed_risk > aftercost * 0.02 + 1e-9:
            rejected["portfolio_cap"] += 1
            waves.add(wave)
            continue
        path = c["paths"]["ladder"]
        exit_ms = path["exit_ts"] * 1000
        steps = base.x.execution_steps(c)
        entryfill.update(timestamp_ms=t)
        pre_fr = pre_entry_funding(funding, c["symbol"], t)
        p = {
            "id": c["id"], "symbol": c["symbol"], "tf": c["tf"], "entry_ts_ms": t,
            "entry": c["entry"], "stop": c["stop"], "qty": qty, "reference_notional": qty * c["entry"],
            "rem": 1.0, "mark": c["entry"], "active": c["stop"], "pnl": -entrycost,
            "fees": entryfill["fee"], "slippage": entryfill["slippage_cost"], "funding": 0.0,
            "fills": [entryfill], "exit_reason": path["exit_reason"],
            "btc_weak": bool(c.get("btc_weak")), "score": float(c["score"]),
            "rr1": float(c["rr1"]), "sl_pct": (c["stop"] / c["entry"] - 1.0) * 100.0,
            "tail": is_tail(c), "pre_funding_bps": pre_fr * 10000.0 if pre_fr is not None else None,
        }
        equity = aftercost
        positions[c["id"]] = p
        curve.append((t, equity))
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
    summary = {
        "end": float(equity), "min": float(np.min(vals)), "max": float(np.max(vals)),
        "return_pct": float(equity - 100.0), "max_dd_pct": dd, "trades": len(ledger),
        "exposure_pct": float(not_ms / duration_ms),
        "fees_pct": float(sum(tr["fees"] for tr in ledger)),
        "slippage_pct": float(sum(tr["slippage"] for tr in ledger)),
        "funding_pct": float(sum(tr["funding"] for tr in ledger)),
    }
    return summary, ledger


def main() -> None:
    pit_meta = base.load_monthly_pit_meta()
    funding = base.replay.load_funding()
    base.x.r.block_ci = lambda _w: None
    by_year = {y: base.replay.load_year(y)["full"] for y in base.ALL_YEARS}

    # 1. Diagnose 2023 CLEAN_C_DEF_TIERED ledger in detail
    s23, led23 = run_with_ledger(
        by_year[2023], start="2023-01-01", end="2024-01-01",
        scenario=base.v.SCENARIOS["standard_vip6"], funding=funding, pit_meta=pit_meta,
    )
    print(f"=== 2023 CLEAN_C_DEF_TIERED DIAGNOSTIC (n={len(led23)}, ret={s23['return_pct']:+.2f}%, dd={s23['max_dd_pct']:.2f}%) ===")
    def grp(label, key_fn):
        b = defaultdict(list)
        for t in led23:
            b[key_fn(t)].append(t["pnl"])
        print(f"  By {label}:")
        for k in sorted(b.keys(), key=str):
            arr = b[k]
            w = sum(1 for x in arr if x > 0)
            print(f"    {str(k):<18} n={len(arr):>3} WR={100*w/len(arr):5.1f}% sum={sum(arr):+6.2f}% avg={statistics.mean(arr):+.3f}%")

    grp("Month", lambda t: datetime.fromtimestamp(t["entry_ts_ms"]/1000, tz=timezone.utc).strftime("%Y-%m"))
    grp("Timeframe", lambda t: t["tf"])
    grp("btc_weak", lambda t: t["btc_weak"])
    grp("ExitReason", lambda t: t["exit_reason"])
    grp("Tier(tail)", lambda t: "tail" if t["tail"] else "core")
    grp("PreFunding(bps)", lambda t: "none" if t["pre_funding_bps"] is None else ("<-2bps" if t["pre_funding_bps"] < -2 else ("-2..0bps" if t["pre_funding_bps"] < 0 else ("0..+1bps" if t["pre_funding_bps"] <= 1 else ">+1bps"))))
    grp("Score", lambda t: "<65" if t["score"] < 65 else ("65-75" if t["score"] < 75 else ">=75"))
    grp("SL%", lambda t: "<4%" if t["sl_pct"] < 4 else ("4-7%" if t["sl_pct"] < 7 else ">=7%"))

    # 2. Test 4 pre-registered clean anti-whipsaw guards across ALL 6 YEARS (Train 20-23 vs Val 24-25)
    guards = [
        ("BASE_CLEAN_C", {}),
        ("G1_funding_ge_-2bps", {"min_pre_funding_bps": -2.0}),
        ("G2_funding_ge_0bps", {"min_pre_funding_bps": 0.0}),
        ("G3_d1_only_btc_strong", {"d1_only_when_btc_strong": True}),
        ("G4_score_ge_65", {"min_score": 65.0}),
    ]
    results: dict[str, Any] = {}
    for gname, gkwargs in guards:
        results[gname] = {}
        for sid, scen in base.v.SCENARIOS.items():
            ann = {
                y: run_with_ledger(
                    by_year[y], start=f"{y}-01-01", end=f"{y+1}-01-01",
                    scenario=scen, funding=funding, pit_meta=pit_meta, **gkwargs
                )[0]
                for y in base.ALL_YEARS
            }
            results[gname][sid] = {
                "train_20_23": base.chain_period([ann[y] for y in base.TRAIN_YEARS]),
                "val_24_25": base.chain_period([ann[y] for y in base.VAL_YEARS]),
                "full_20_25": base.chain_period([ann[y] for y in base.ALL_YEARS]),
                "y2023": round(ann[2023]["return_pct"], 2),
                "by_year": {str(y): round(ann[y]["return_pct"], 2) for y in base.ALL_YEARS},
            }

    (OUT / "DIAGNOSTIC_2023.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    for sid in ("standard_vip6", "stress_regular"):
        print(f"\n=== ANTI-WHIPSAW GUARDS ({sid.upper()}) ===")
        print(f"{'Guard':<24} | {'2023':>7} | {'Train 20-23 (Ret/DD/R)':<24} | {'Val 24-25 (Ret/DD/R)':<24} | {'Full 20-25 (Ret/DD/R)':<24}")
        print("-" * 112)
        for gname, _ in guards:
            d = results[gname][sid]
            t, va, fu = d["train_20_23"], d["val_24_25"], d["full_20_25"]
            print(
                f"{gname:<24} | {d['y2023']:+6.2f}% | "
                f"{t['total_return_pct']:+6.2f}%/{t['max_dd_pct']:5.2f}%/{t['r_calmar']:+.3f} | "
                f"{va['total_return_pct']:+6.2f}%/{va['max_dd_pct']:5.2f}%/{va['r_calmar']:+.3f} | "
                f"{fu['total_return_pct']:+6.2f}%/{fu['max_dd_pct']:5.2f}%/{fu['r_calmar']:+.3f}"
            )


if __name__ == "__main__":
    main()
