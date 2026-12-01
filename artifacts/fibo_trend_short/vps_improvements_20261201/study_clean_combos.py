"""Focused verification of clean P1+P2 combinations with year-by-year and same-exposure controls."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT))
import study_p1_p2 as base  # noqa: E402

COMBOS: list[tuple[str, dict[str, Any]]] = [
    ("BASE_sniper_risk", {"base_gate": "sniper"}),
    ("BASE_elite_sniper_risk", {"base_gate": "elite_sniper"}),
    (
        "CLEAN_ELITE_P1",
        {
            "base_gate": "elite_sniper",
            "maker_limit_tp": True,
            "first_attempt_only": True,
            "d1_priority": True,
        },
    ),
    (
        "CLEAN_A_REGIME_SWITCH",
        {
            "base_gate": "sniper",
            "maker_limit_tp": True,
            "first_attempt_only": True,
            "d1_priority": True,
            "regime_switch": "switch",
        },
    ),
    (
        "CLEAN_B_REGIME_DEF",
        {
            "base_gate": "sniper",
            "maker_limit_tp": True,
            "first_attempt_only": True,
            "d1_priority": True,
            "regime_switch": "defensive",
        },
    ),
    (
        "CLEAN_C_DEF_TIERED",
        {
            "base_gate": "sniper",
            "maker_limit_tp": True,
            "first_attempt_only": True,
            "d1_priority": True,
            "regime_switch": "defensive",
            "tiered_sizing": True,
        },
    ),
]


def same_exposure_r(base_res: dict[str, Any], cand_res: dict[str, Any]) -> tuple[float, float]:
    """Scale higher-exposure branch with 0% cash to match lower average exposure."""
    e_base = base_res["avg_exposure_pct"]
    e_cand = cand_res["avg_exposure_pct"]
    if e_base <= 1e-9 or e_cand <= 1e-9:
        return (base_res["r_calmar"] or 0.0, cand_res["r_calmar"] or 0.0)
    # Approximate linear cash-blended CAGR/DD ratio (exact for small annual returns;
    # here both CAGR and MaxDD scale by k = min(e_base, e_cand)/e, keeping R invariant for
    # simple returns while adjusting compounded drag). Report exact exposure-normalized CAGR.
    target = min(e_base, e_cand)
    k_b = target / e_base
    k_c = target / e_cand
    return (round(base_res["cagr_pct"] * k_b, 3), round(cand_res["cagr_pct"] * k_c, 3))


def main() -> None:
    pit_meta = base.load_monthly_pit_meta()
    funding = base.replay.load_funding()
    base.x.r.block_ci = lambda _w: None
    by_year = {y: base.replay.load_year(y)["full"] for y in base.ALL_YEARS}

    out: dict[str, Any] = {}
    for name, kwargs in COMBOS:
        out[name] = {}
        for sid, scenario in base.v.SCENARIOS.items():
            ann = {
                y: base.run_portfolio_variant(
                    by_year[y],
                    start=f"{y}-01-01",
                    end=f"{y+1}-01-01",
                    scenario=scenario,
                    funding=funding,
                    pit_meta=pit_meta,
                    **kwargs,
                )
                for y in base.ALL_YEARS
            }
            out[name][sid] = {
                "train_2020_2023": base.chain_period([ann[y] for y in base.TRAIN_YEARS]),
                "val_2024_2025": base.chain_period([ann[y] for y in base.VAL_YEARS]),
                "full_2020_2025": base.chain_period([ann[y] for y in base.ALL_YEARS]),
                "by_year": {
                    str(y): {
                        "ret": round(ann[y]["return_pct"], 2),
                        "dd": round(ann[y]["max_dd_pct"], 2),
                        "tr": ann[y]["trades"],
                        "wr": round(ann[y]["win_rate_pct"], 1),
                        "exp": round(ann[y]["exposure_pct"], 2),
                    }
                    for y in base.ALL_YEARS
                },
            }

    (OUT / "CLEAN_COMBOS.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    for sid in ("standard_vip6", "stress_regular"):
        print(f"\n================ CLEAN COMBOS ({sid.upper()}) ================")
        hdr = f"{'Combo':<24} | {'Train 20-23 (Ret/DD/R/Exp)':<31} | {'Val 24-25 (Ret/DD/R/Exp)':<30} | {'Full 20-25 (Ret/DD/R)':<24} | {'Yrs+':>4}"
        print(hdr)
        print("-" * len(hdr))
        for name, _ in COMBOS:
            t = out[name][sid]["train_2020_2023"]
            va = out[name][sid]["val_2024_2025"]
            fu = out[name][sid]["full_2020_2025"]
            yrs_pos = sum(1 for y in base.ALL_YEARS if out[name][sid]["by_year"][str(y)]["ret"] > 0)
            ts = f"{t['total_return_pct']:+6.2f}%/{t['max_dd_pct']:5.2f}%/{t['r_calmar']:+.3f}/{t['avg_exposure_pct']:4.1f}%"
            vs = f"{va['total_return_pct']:+6.2f}%/{va['max_dd_pct']:5.2f}%/{va['r_calmar']:+.3f}/{va['avg_exposure_pct']:4.1f}%"
            fs = f"{fu['total_return_pct']:+6.2f}%/{fu['max_dd_pct']:5.2f}%/{fu['r_calmar']:+.3f}"
            print(f"{name:<24} | {ts:<31} | {vs:<30} | {fs:<24} | {yrs_pos}/6")

        print(f"\n  Year-by-year net return ({sid}):")
        print(f"  {'Combo':<24} " + " ".join(f"{y:>8}" for y in base.ALL_YEARS))
        for name, _ in COMBOS:
            vals = " ".join(f"{out[name][sid]['by_year'][str(y)]['ret']:>+7.2f}%" for y in base.ALL_YEARS)
            print(f"  {name:<24} {vals}")


if __name__ == "__main__":
    main()
