"""Pre-registered P1 & P2 ablation study on locked 2020-2025 PIT data (v4.0.21).

Strictly reproduces the frozen v4.0.21 baseline before testing each VPS-derived
hypothesis independently on Train (2020-2023) and Validation (2024-2025).
Never touches 2026 observations.
"""

from __future__ import annotations

import hashlib
import heapq
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
sys.path.insert(0, str(ROOT / "scripts/fibo_research"))

replay = import_module("evaluate_capacity_20261123")
v = replay.v
x = v.x
r = v.r

TRAIN_YEARS = (2020, 2021, 2022, 2023)
VAL_YEARS = (2024, 2025)
ALL_YEARS = TRAIN_YEARS + VAL_YEARS


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_monthly_pit_meta() -> dict[str, dict[str, dict[str, Any]]]:
    raw = r.read(v.previous.b.ART / "MEMBERSHIP.json")
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for month, rows in raw.items():
        m: dict[str, dict[str, Any]] = {}
        for idx, row in enumerate(rows, 1):
            sym = row["symbol"]
            wick = row.get("wick_p90_pct")
            if wick is None:
                wick = row.get("wick_p90")
            if wick is not None and float(wick) < 0.5:
                wick = float(wick) * 100.0
            m[sym] = {
                "rank": int(row.get("rank") or idx),
                "wick_p90_pct": float(wick) if wick is not None else 0.0,
            }
        out[month] = m
    return out


def is_limit_tp_exit(
    closed: float,
    before: float,
    after: float,
    done: bool,
    exit_reason: str,
) -> bool:
    """True only for planned Reduce-Only Limit TP fills (TP1, TP2, TP3)."""
    if closed <= 1e-10:
        return False
    # Partial closes (before -> after > 0) are TP1 or TP2 limit fills.
    if after > 1e-9:
        return True
    # Final close is a Limit TP fill only when the path terminated at TP3.
    return bool(done and exit_reason == "tp3")


def run_portfolio_variant(
    candidates: list[dict[str, Any]],
    *,
    base_gate: str,
    start: str,
    end: str,
    scenario: dict[str, float],
    funding: dict[str, Any],
    pit_meta: dict[str, dict[str, dict[str, Any]]],
    risk_free_slot_release: bool = False,
    d1_priority: bool = False,
    max_4h_positions: int | None = None,
    maker_limit_tp: bool = False,
    first_attempt_only: bool = False,
    regime_switch: str | None = None,  # None | "switch" | "defensive"
    tiered_sizing: bool = False,
) -> dict[str, Any]:
    start_ms = int(r.utc(start).timestamp() * 1000)
    end_ms = int(r.utc(end).timestamp() * 1000)
    assert end_ms <= int(r.LIMIT.timestamp() * 1000)

    def candidate_passes(c: dict[str, Any]) -> bool:
        if regime_switch is not None:
            if bool(c.get("btc_weak")):
                return bool(r.passes(c, "sniper"))
            return bool(r.passes(c, "elite_sniper"))
        return bool(r.passes(c, base_gate))

    def is_tail_symbol(c: dict[str, Any]) -> bool:
        ym = datetime.fromtimestamp(c["entry_ts"], timezone.utc).strftime("%Y-%m")
        info = (pit_meta.get(ym) or {}).get(c["symbol"])
        if not info:
            return False
        return info["rank"] > 35 or info["wick_p90_pct"] >= 2.4

    def sort_key(c: dict[str, Any]) -> tuple:
        tf_ord = 0 if (d1_priority and c["tf"] == "1d") else (1 if d1_priority else 0)
        tier_ord = 1 if (tiered_sizing and is_tail_symbol(c)) else 0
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

    riskcap = 0.02
    max_risk_slots = 5
    max_total_slots = 8 if risk_free_slot_release else 5
    max_total_notional_mult = 1.4 if risk_free_slot_release else 1.0
    maker_scenario = {"fee_bps": 2.0, "slippage_bps": 0.0}

    def advance(target: int) -> None:
        nonlocal equity
        while heap and heap[0][0] <= target:
            stamp = heap[0][0]
            while heap and heap[0][0] == stamp:
                _, priority, _, cid, data = heapq.heappop(heap)
                p = positions[cid]
                if priority == 0:
                    event = data
                    amount = p["qty"] * p["rem"] * event["mark_price"] * event["funding_rate"]
                    p["funding"] += amount
                    p["pnl"] += amount
                    equity += amount
                else:
                    t, mark, before, after, active, delta, done, closed, exit_price = data
                    change = p["reference_notional"] * delta
                    if closed > 1e-10:
                        use_maker = maker_limit_tp and is_limit_tp_exit(
                            closed, before, after, done, p["exit_reason"]
                        )
                        exit_scen = maker_scenario if use_maker else scenario
                        out = x.fill("BUY", exit_price, p["qty"] * closed, **exit_scen)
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

        # Determine risk multiplier (default 1.0 -> 0.5% NAV risk)
        risk_mult = 1.0
        if regime_switch == "defensive" and not bool(c.get("btc_weak")):
            risk_mult *= 0.5
        if tiered_sizing and is_tail_symbol(c):
            risk_mult *= 0.5

        base_qty = x.quantity(equity, c["entry"], c["stop"], "risk", scenario)
        qty = base_qty * risk_mult

        entryfill = x.fill("SELL", c["entry"], qty, **scenario)
        entrycost = entryfill["fee"] + entryfill["slippage_cost"]
        aftercost = equity - entrycost
        current_notional = sum(
            p["qty"] * p["rem"] * max(p["entry"], p["mark"]) for p in positions.values()
        )
        current_risk = 0.0
        active_risk_positions = 0
        active_4h_positions = 0
        for p in positions.values():
            is_risk_free = bool(p["active"] <= p["entry"] + 1e-12)
            if not is_risk_free:
                active_risk_positions += 1
            if p["tf"] == "4h" and (not risk_free_slot_release or not is_risk_free):
                active_4h_positions += 1
            exit_at_stop = x.fill("BUY", p["active"], p["qty"] * p["rem"], **scenario)
            pos_risk = max(
                0.0,
                exit_at_stop["notional"]
                - p["qty"] * p["rem"] * min(p["entry"], p["mark"])
                + exit_at_stop["fee"],
            )
            if not (risk_free_slot_release and is_risk_free):
                current_risk += pos_risk

        proposed_risk = qty * x.stop_loss_per_unit(c["entry"], c["stop"], scenario)
        slot_blocked = (
            len(positions) >= max_total_slots
            or (active_risk_positions >= max_risk_slots if risk_free_slot_release else len(positions) >= 5)
            or (max_4h_positions is not None and c["tf"] == "4h" and active_4h_positions >= max_4h_positions)
        )
        notional_blocked = current_notional + qty * c["entry"] > aftercost * max_total_notional_mult + 1e-9
        risk_blocked = current_risk + proposed_risk > aftercost * riskcap + 1e-9

        if slot_blocked or notional_blocked or risk_blocked:
            rejected["portfolio_cap"] += 1
            if first_attempt_only:
                waves.add(wave)
            continue

        path = c["paths"]["ladder"]
        exit_ms = path["exit_ts"] * 1000
        assert exit_ms <= end_ms
        steps = x.execution_steps(c)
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
        for event in pack["events"][left:right]:
            serial += 1
            heapq.heappush(heap, (event["funding_ts_ms"], 0, serial, c["id"], event))
        waves.add(wave)
        cooldown[key] = max(exit_ms, t + 4 * 3600000)

    advance(end_ms)
    assert not positions
    curve.append((end_ms, equity))

    values = np.asarray([pt[1] for pt in curve], dtype=float)
    peaks = np.maximum.accumulate(values)
    dd = float(np.max(1.0 - values / peaks) * 100.0)
    duration_ms = end_ms - start_ms
    notional_ms = 0.0
    for tr in ledger:
        for f in tr["fills"][1:]:
            notional_ms += tr["entry"] * f["qty"] * (f["timestamp_ms"] - tr["entry_ts_ms"])
    exposure_pct = notional_ms / duration_ms

    return {
        "end": float(equity),
        "min": float(np.min(values)),
        "max": float(np.max(values)),
        "return_pct": float(equity - 100.0),
        "max_dd_pct": dd,
        "trades": len(ledger),
        "win_rate_pct": (
            100.0 * sum(1 for tr in ledger if tr["pnl"] > 0) / len(ledger)
            if ledger
            else 0.0
        ),
        "exposure_pct": float(exposure_pct),
        "fees_pct": float(sum(tr["fees"] for tr in ledger)),
        "slippage_pct": float(sum(tr["slippage"] for tr in ledger)),
        "funding_pct": float(sum(tr["funding"] for tr in ledger)),
        "rejected": dict(rejected),
    }


def chain_period(annual_list: list[dict[str, Any]]) -> dict[str, Any]:
    nav = 100.0
    peak = 100.0
    dd = 0.0
    for a in annual_list:
        dd = max(dd, a["max_dd_pct"], 100.0 * (1.0 - nav * a["min"] / (100.0 * peak)))
        peak = max(peak, nav * a["max"] / 100.0)
        nav *= a["end"] / 100.0
    n_years = len(annual_list)
    total_ret = nav - 100.0
    cagr = 100.0 * ((nav / 100.0) ** (1.0 / n_years) - 1.0)
    avg_exp = float(np.mean([a["exposure_pct"] for a in annual_list]))
    return {
        "total_return_pct": round(total_ret, 3),
        "cagr_pct": round(cagr, 3),
        "max_dd_pct": round(dd, 3),
        "r_calmar": round(cagr / dd, 4) if dd > 1e-9 else None,
        "trades": int(sum(a["trades"] for a in annual_list)),
        "avg_exposure_pct": round(avg_exp, 3),
        "fees_pct": round(sum(a["fees_pct"] for a in annual_list), 2),
        "slippage_pct": round(sum(a["slippage_pct"] for a in annual_list), 2),
        "funding_pct": round(sum(a["funding_pct"] for a in annual_list), 2),
    }


VARIANTS: list[tuple[str, dict[str, Any]]] = [
    ("BASE_sniper_risk", {"base_gate": "sniper"}),
    ("BASE_elite_sniper_risk", {"base_gate": "elite_sniper"}),
    ("P1.1a_slot_release", {"base_gate": "sniper", "risk_free_slot_release": True}),
    ("P1.1b_d1_priority", {"base_gate": "sniper", "d1_priority": True}),
    ("P1.1c_d1_prio_cap4h2", {"base_gate": "sniper", "d1_priority": True, "max_4h_positions": 2}),
    ("P1.2_maker_limit_tp", {"base_gate": "sniper", "maker_limit_tp": True}),
    ("P1.2_maker_tp_on_elite", {"base_gate": "elite_sniper", "maker_limit_tp": True}),
    ("P1.3_first_attempt_only", {"base_gate": "sniper", "first_attempt_only": True}),
    ("P2.1a_regime_switch", {"base_gate": "sniper", "regime_switch": "switch"}),
    ("P2.1b_regime_defensive", {"base_gate": "sniper", "regime_switch": "defensive"}),
    ("P2.2_tiered_top35_wick", {"base_gate": "sniper", "tiered_sizing": True}),
]


def main() -> None:
    if OUT.drive.upper() != "E:":
        raise RuntimeError("Research outputs must reside on E:")
    history = r.read(v.ART / "RESULTS.json")["annual"]
    pit_meta = load_monthly_pit_meta()
    funding = replay.load_funding()
    x.r.block_ci = lambda _w: None

    # Verify byte-accurate baseline reproduction on 2020..2025 for sniper_risk & elite_sniper_risk
    by_year: dict[int, list[dict[str, Any]]] = {}
    for year in ALL_YEARS:
        print(f"Loading locked PIT year {year}...", flush=True)
        by_year[year] = replay.load_year(year)["full"]

    annual_results: dict[str, dict[str, dict[int, dict[str, Any]]]] = {
        name: {sid: {} for sid in v.SCENARIOS} for name, _ in VARIANTS
    }

    for year in ALL_YEARS:
        rows = by_year[year]
        start_s, end_s = f"{year}-01-01", f"{year+1}-01-01"
        for sid, scenario in v.SCENARIOS.items():
            for name, kwargs in VARIANTS:
                res = run_portfolio_variant(
                    rows,
                    start=start_s,
                    end=end_s,
                    scenario=scenario,
                    funding=funding,
                    pit_meta=pit_meta,
                    **kwargs,
                )
                # Strict baseline audit against frozen v4.0.21 RESULTS.json
                if name == "BASE_sniper_risk":
                    exp = history[str(year)]["sniper_risk"][sid]
                    for k in ("return_pct", "max_dd_pct", "trades", "fees_pct", "slippage_pct", "funding_pct"):
                        assert abs(res[k] - exp[k]) < 1e-6, (year, name, sid, k, res[k], exp[k])
                elif name == "BASE_elite_sniper_risk":
                    exp = history[str(year)]["elite_sniper_risk"][sid]
                    for k in ("return_pct", "max_dd_pct", "trades", "fees_pct", "slippage_pct", "funding_pct"):
                        assert abs(res[k] - exp[k]) < 1e-6, (year, name, sid, k, res[k], exp[k])
                annual_results[name][sid][year] = res
        print(f"Completed year {year} (baselines verified exact).", flush=True)

    # Identify P1/P2 winners on Train (2020-2023) and test clean combination
    summary: dict[str, Any] = {}
    for name, _ in VARIANTS:
        summary[name] = {}
        for sid in v.SCENARIOS:
            summary[name][sid] = {
                "train_2020_2023": chain_period([annual_results[name][sid][y] for y in TRAIN_YEARS]),
                "val_2024_2025": chain_period([annual_results[name][sid][y] for y in VAL_YEARS]),
                "full_2020_2025": chain_period([annual_results[name][sid][y] for y in ALL_YEARS]),
                "by_year": {
                    str(y): {
                        "ret": round(annual_results[name][sid][y]["return_pct"], 2),
                        "dd": round(annual_results[name][sid][y]["max_dd_pct"], 2),
                        "tr": annual_results[name][sid][y]["trades"],
                    }
                    for y in ALL_YEARS
                },
            }

    # Test principled combination of strictly Train-improving mechanisms
    base_tr_vip = summary["BASE_sniper_risk"]["standard_vip6"]["train_2020_2023"]["r_calmar"]
    base_tr_str = summary["BASE_sniper_risk"]["stress_regular"]["train_2020_2023"]["r_calmar"]
    passing_flags: dict[str, Any] = {"base_gate": "sniper"}
    passing_names: list[str] = []
    for name, kwargs in VARIANTS:
        if name.startswith("BASE_") or name == "P1.2_maker_tp_on_elite":
            continue
        r_vip = summary[name]["standard_vip6"]["train_2020_2023"]["r_calmar"]
        r_str = summary[name]["stress_regular"]["train_2020_2023"]["r_calmar"]
        if r_vip > base_tr_vip and r_str > base_tr_str:
            passing_names.append(name)
            for k, val in kwargs.items():
                if k != "base_gate":
                    # Avoid conflicting variants (e.g. P2.1a vs P2.1b -> pick higher train R)
                    if k == "regime_switch" and "regime_switch" in passing_flags:
                        prev_name = next(n for n in passing_names[:-1] if "regime" in n)
                        if r_vip <= summary[prev_name]["standard_vip6"]["train_2020_2023"]["r_calmar"]:
                            continue
                    passing_flags[k] = val

    combo_name = "COMBO_train_winners"
    summary[combo_name] = {"selected_components": passing_names, "flags": passing_flags}
    for sid, scenario in v.SCENARIOS.items():
        combo_ann = {}
        for year in ALL_YEARS:
            combo_ann[year] = run_portfolio_variant(
                by_year[year],
                start=f"{year}-01-01",
                end=f"{year+1}-01-01",
                scenario=scenario,
                funding=funding,
                pit_meta=pit_meta,
                **passing_flags,
            )
        summary[combo_name][sid] = {
            "train_2020_2023": chain_period([combo_ann[y] for y in TRAIN_YEARS]),
            "val_2024_2025": chain_period([combo_ann[y] for y in VAL_YEARS]),
            "full_2020_2025": chain_period([combo_ann[y] for y in ALL_YEARS]),
            "by_year": {
                str(y): {
                    "ret": round(combo_ann[y]["return_pct"], 2),
                    "dd": round(combo_ann[y]["max_dd_pct"], 2),
                    "tr": combo_ann[y]["trades"],
                }
                for y in ALL_YEARS
            },
        }

    out_payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol_sha256": sha(OUT / "PROTOCOL.md"),
        "study_sha256": sha(OUT / "study_p1_p2.py"),
        "source_results_sha256": sha(v.ART / "RESULTS.json"),
        "summary": summary,
    }
    (OUT / "RESULTS.json").write_text(
        json.dumps(out_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Print clean summary tables
    for sid in ("standard_vip6", "stress_regular"):
        print(f"\n================ {sid.upper()} ================")
        hdr = f"{'Variant':<26} | {'Train 20-23 (Ret/DD/R/Tr)':<30} | {'Val 24-25 (Ret/DD/R/Tr)':<28} | {'Full 20-25 (Ret/DD/R)':<24}"
        print(hdr)
        print("-" * len(hdr))
        for name in [n for n, _ in VARIANTS] + [combo_name]:
            t = summary[name][sid]["train_2020_2023"]
            va = summary[name][sid]["val_2024_2025"]
            fu = summary[name][sid]["full_2020_2025"]
            ts = f"{t['total_return_pct']:+6.2f}% / {t['max_dd_pct']:5.2f}% / {t['r_calmar']:+.3f} / {t['trades']:>3}"
            vs = f"{va['total_return_pct']:+6.2f}% / {va['max_dd_pct']:5.2f}% / {va['r_calmar']:+.3f} / {va['trades']:>3}"
            fs = f"{fu['total_return_pct']:+6.2f}% / {fu['max_dd_pct']:5.2f}% / {fu['r_calmar']:+.3f}"
            print(f"{name:<26} | {ts:<30} | {vs:<28} | {fs:<24}")
    print("\nTrain winners combined:", passing_names, "flags:", passing_flags)


if __name__ == "__main__":
    main()
