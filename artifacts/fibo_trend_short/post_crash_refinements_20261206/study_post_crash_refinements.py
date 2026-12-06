"""Pre-registered 6-year PIT study (2020-2025, ZERO 2026 data) following live VPS crash telemetry (2026-12-05..06).

Evaluates 3 concrete live-observed hypotheses against our deployed K3 baseline (A2 + C1 + C2):
- H1 (SL Cap Parity & Sensitivity): Live `detector.py` enforces `sl_within_cap` (<= 12%), whereas
  the locked 6Y PIT `m6_f4_sniper` cache contains ~30% candidates with SL > 12% sized down via
  0.5% NAV risk sizing. Test `sl_cap` in {12%, 15%, 18%, 25%, None} (global & Strong-Bear-only).
- H2 (Asymmetric G2 Funding Floor in Strong Bear): In strong selloffs, healthy altcoins often print
  mildly negative funding (-0.2 to -1.5 bps) while true short-squeezes print deep negative funding.
  Test Strong Bear funding floor in {0.0, -0.5, -1.0, -2.0, -3.0} bps (keeping >= 0 bps in normal).
- H3 (ATR Shock Pause Wave Consumption): When an entry is blocked by `btc_atr_shock_pause`, compare
  consuming the wave (`consume_on_atr_pause=True`, current) vs preserving the wave for later H1 bars
  once ATR cools (`consume_on_atr_pause=False`).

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

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
sys.path.insert(0, str(ROOT / "artifacts/fibo_trend_short/vps_improvements_20261201"))
sys.path.insert(0, str(ROOT / "artifacts/fibo_trend_short/year2023_diagnostic_20261201"))
sys.path.insert(0, str(ROOT / "artifacts/fibo_trend_short/bear_opportunity_20261205"))

import diagnose_2023 as diag  # noqa: E402
import study_bear_opportunity as bear  # noqa: E402
import study_p1_p2 as base  # noqa: E402


def run_k3_variant_year(
    candidates: list[dict[str, Any]],
    *,
    start: str,
    end: str,
    scenario: dict[str, float],
    funding: dict[str, Any],
    pit_meta: dict[str, dict[str, dict[str, Any]]],
    btc_feat: dict[str, np.ndarray],
    sl_cap_normal_pct: float | None = None,
    sl_cap_strong_bear_pct: float | None = None,
    funding_floor_normal_bps: float = 0.0,
    funding_floor_strong_bear_bps: float = 0.0,
    consume_on_atr_pause: bool = True,
) -> dict[str, Any]:
    start_ms = int(base.r.utc(start).timestamp() * 1000)
    end_ms = int(base.r.utc(end).timestamp() * 1000)
    assert end_ms <= int(base.r.LIMIT.timestamp() * 1000)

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

    # Pre-filter only by gate (sniper when btc_weak else elite_sniper); apply SL cap & funding inside loop
    # so regime-conditional checks use strictly causal PIT btc_feat at entry_ts.
    selected = sorted(
        (
            c
            for c in candidates
            if start_ms <= c["entry_ts"] * 1000 < end_ms - 5 * 86400000
            and (bool(base.r.passes(c, "sniper")) if bool(c.get("btc_weak")) else bool(base.r.passes(c, "elite_sniper")))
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

        bf = bear.lookup_btc_pit(btc_feat, t)
        btc_weak = bool(c.get("btc_weak"))
        ewmac_d1 = bf["ewmac_d1"]
        atr_r = bf["atr_r"]
        is_strong_bear = bool(btc_weak and ewmac_d1 is not None and ewmac_d1 <= -1.0)

        # H1: SL cap check (normal vs Strong Bear)
        sl_pct = (float(c["stop"]) - float(c["entry"])) / float(c["entry"]) * 100.0
        eff_sl_cap = sl_cap_strong_bear_pct if is_strong_bear else sl_cap_normal_pct
        if eff_sl_cap is not None and sl_pct > eff_sl_cap + 1e-9:
            rejected["sl_cap_exceeded"] += 1
            continue

        # H2: G2 Funding floor check (normal vs Strong Bear)
        fr = diag.pre_entry_funding(funding, c["symbol"], t)
        eff_fr_floor = funding_floor_strong_bear_bps if is_strong_bear else funding_floor_normal_bps
        if fr is not None and (fr * 10000.0) < eff_fr_floor - 1e-9:
            rejected["negative_funding_guard"] += 1
            continue

        # K3 A2: Asymmetric BTC ATR shock guard (2.2x normal / 3.0x Strong Bear)
        eff_atr_cap = 3.0 if is_strong_bear else 2.2
        if atr_r is not None and atr_r >= eff_atr_cap:
            rejected["btc_atr_shock_pause"] += 1
            if consume_on_atr_pause:
                waves.add(wave)
            continue

        tail = is_tail(c)
        risk_mult = 1.0
        if not btc_weak:
            risk_mult *= 0.5
        if tail:
            risk_mult *= 0.5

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
                current_risk += max(
                    0.0,
                    exit_at_stop["notional"] - p["qty"] * p["rem"] * min(p["entry"], p["mark"]) + exit_at_stop["fee"],
                )

        proposed_risk = qty * base.x.stop_loss_per_unit(c["entry"], c["stop"], scenario)
        # K3 C1 + C2 capacity rules
        max_risk_slots = 7 if is_strong_bear else 5
        max_total_slots = 10 if is_strong_bear else 8
        max_notional_mult = 1.8 if is_strong_bear else 1.4
        risk_cap = 0.03 if is_strong_bear else 0.02

        if (
            len(positions) >= max_total_slots
            or active_risk_positions >= max_risk_slots
            or current_notional + qty * c["entry"] > aftercost * max_notional_mult + 1e-9
            or current_risk + proposed_risk > aftercost * risk_cap + 1e-9
        ):
            rejected["portfolio_cap"] += 1
            waves.add(wave)
            continue

        reweighted = bear.reweight_ladder_trace(c, (0.5, 0.3, 0.2))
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
            "sl_pct": sl_pct,
            "fr_bps": fr * 10000.0 if fr is not None else None,
            "is_strong_bear": is_strong_bear,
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
    max_dd = float(np.max(1.0 - vals / np.maximum.accumulate(vals)) * 100.0) if len(vals) else 0.0
    duration_ms = end_ms - start_ms
    not_ms = sum(
        tr["entry"] * f["qty"] * (f["timestamp_ms"] - tr["entry_ts_ms"])
        for tr in ledger
        for f in tr["fills"][1:]
    )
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
    print("Loading 6Y PIT BTC features, funding & monthly membership (< 2026-01-01)...", flush=True)
    btc_feat = bear.load_btc_bear_pit_features()
    funding = base.replay.load_funding()
    pit_meta = base.load_monthly_pit_meta()
    base.x.r.block_ci = lambda _w: None

    variants: dict[str, dict[str, Any]] = {
        # Baselines: Live currently enforces sl_cap=12% in detector.py vs Backtest K3 had no sl_cap
        "K3_live_sl12": dict(sl_cap_normal_pct=12.0, sl_cap_strong_bear_pct=12.0),
        "K3_backtest_no_slcap": dict(sl_cap_normal_pct=None, sl_cap_strong_bear_pct=None),
        # H1: SL cap grid (global & Strong-Bear-only)
        "H1a_sl15_all": dict(sl_cap_normal_pct=15.0, sl_cap_strong_bear_pct=15.0),
        "H1b_sl18_all": dict(sl_cap_normal_pct=18.0, sl_cap_strong_bear_pct=18.0),
        "H1c_sl25_all": dict(sl_cap_normal_pct=25.0, sl_cap_strong_bear_pct=25.0),
        "H1d_sl12_norm_sl18_sb": dict(sl_cap_normal_pct=12.0, sl_cap_strong_bear_pct=18.0),
        "H1e_sl12_norm_nosl_sb": dict(sl_cap_normal_pct=12.0, sl_cap_strong_bear_pct=None),
        # H2: Asymmetric G2 Funding floor in Strong Bear (on BOTH K3_live_sl12 and K3_no_slcap)
        "H2a_sb_fr_m0.5_sl12": dict(sl_cap_normal_pct=12.0, sl_cap_strong_bear_pct=12.0, funding_floor_strong_bear_bps=-0.5),
        "H2b_sb_fr_m1.0_sl12": dict(sl_cap_normal_pct=12.0, sl_cap_strong_bear_pct=12.0, funding_floor_strong_bear_bps=-1.0),
        "H2c_sb_fr_m2.0_sl12": dict(sl_cap_normal_pct=12.0, sl_cap_strong_bear_pct=12.0, funding_floor_strong_bear_bps=-2.0),
        "H2d_sb_fr_m3.0_sl12": dict(sl_cap_normal_pct=12.0, sl_cap_strong_bear_pct=12.0, funding_floor_strong_bear_bps=-3.0),
        "H2e_sb_fr_m1.0_nosl": dict(sl_cap_normal_pct=None, sl_cap_strong_bear_pct=None, funding_floor_strong_bear_bps=-1.0),
        "H2f_sb_fr_m2.0_nosl": dict(sl_cap_normal_pct=None, sl_cap_strong_bear_pct=None, funding_floor_strong_bear_bps=-2.0),
        "H2g_sb_fr_m3.0_nosl": dict(sl_cap_normal_pct=None, sl_cap_strong_bear_pct=None, funding_floor_strong_bear_bps=-3.0),
        # H3: Wave consumption on ATR shock pause
        "H3a_no_consume_atr_sl12": dict(sl_cap_normal_pct=12.0, sl_cap_strong_bear_pct=12.0, consume_on_atr_pause=False),
        "H3b_no_consume_atr_nosl": dict(sl_cap_normal_pct=None, sl_cap_strong_bear_pct=None, consume_on_atr_pause=False),
    }

    scenarios = {
        "standard_vip6": {"fee_bps": 2.5, "slippage_bps": 10.0},
        "stress_regular": {"fee_bps": 5.0, "slippage_bps": 50.0},
    }

    yearly: dict[str, dict[str, dict[int, dict[str, Any]]]] = {
        v: {s: {} for s in scenarios} for v in variants
    }
    sl_buckets_ledger: list[dict[str, Any]] = []

    for y in base.ALL_YEARS:
        print(f"Streaming year {y}...", flush=True)
        yr_data = base.replay.load_year(y)
        cands_y = yr_data["full"]
        start = f"{y}-01-01"
        end = f"{y + 1}-01-01"
        for vname, kw in variants.items():
            for sname, scen in scenarios.items():
                res = run_k3_variant_year(
                    cands_y,
                    start=start,
                    end=end,
                    scenario=scen,
                    funding=funding,
                    pit_meta=pit_meta,
                    btc_feat=btc_feat,
                    **kw,
                )
                if vname == "K3_backtest_no_slcap" and sname == "standard_vip6":
                    sl_buckets_ledger.extend(res["ledger"])
                yearly[vname][sname][y] = {k: val for k, val in res.items() if k != "ledger"}
        del yr_data, cands_y
        gc.collect()

    # Diagnostic breakdown by SL% bucket inside K3_backtest_no_slcap (VIP6)
    sl_diag = {}
    for label, lo, hi in (
        ("SL <= 8%", 0.0, 8.0),
        ("SL (8%, 12%]", 8.0, 12.0),
        ("SL (12%, 15%]", 12.0, 15.0),
        ("SL (15%, 20%]", 15.0, 20.0),
        ("SL > 20%", 20.0, 999.0),
    ):
        sub = [tr for tr in sl_buckets_ledger if lo < tr["sl_pct"] <= hi]
        n = len(sub)
        wins = sum(1 for tr in sub if tr["pnl"] > 0)
        tot = sum(tr["pnl"] for tr in sub)
        sl_diag[label] = {
            "n": n,
            "win_rate_pct": round(100.0 * wins / n, 1) if n else 0.0,
            "sum_pnl_pct": round(tot, 2),
            "avg_pnl_pct": round(tot / n, 4) if n else 0.0,
        }

    print("\n=== SL% BUCKET DIAGNOSTIC (K3_backtest_no_slcap, 2020-2025 VIP6) ===")
    for k, v in sl_diag.items():
        print(f"  {k:16s}: n={v['n']:3d} | WR={v['win_rate_pct']:5.1f}% | sum={v['sum_pnl_pct']:+6.2f}% | avg={v['avg_pnl_pct']:+.4f}%")

    summary: dict[str, Any] = {"sl_bucket_diagnostic_vip6": sl_diag, "variants": {}}
    print("\n=== 6Y PIT REFINEMENTS (Train 20-23 | Val 24-25 | Full 20-25) ===")
    for vname in variants:
        summary["variants"][vname] = {}
        for sname in scenarios:
            ymap = yearly[vname][sname]
            summary["variants"][vname][sname] = {
                "train": base.chain_period([ymap[y] for y in base.TRAIN_YEARS]),
                "val": base.chain_period([ymap[y] for y in base.VAL_YEARS]),
                "full": base.chain_period([ymap[y] for y in base.ALL_YEARS]),
                "by_year": {str(y): {k: ymap[y][k] for k in ("return_pct", "max_dd_pct", "trades", "win_rate_pct")} for y in base.ALL_YEARS},
            }
        v6 = summary["variants"][vname]["standard_vip6"]
        st = summary["variants"][vname]["stress_regular"]
        print(
            f"  {vname:25s} | VIP6 Tr {v6['train']['total_return_pct']:+6.2f}% (R {v6['train']['r_calmar'] or 0:+.3f}) "
            f"| Val {v6['val']['total_return_pct']:+6.2f}% (R {v6['val']['r_calmar'] or 0:+.3f}) "
            f"| Full {v6['full']['total_return_pct']:+6.2f}% / DD {v6['full']['max_dd_pct']:4.2f}% (R {v6['full']['r_calmar'] or 0:+.3f}, n={v6['full']['trades']:3d}) "
            f"|| STR Tr {st['train']['total_return_pct']:+5.2f}% Val {st['val']['total_return_pct']:+5.2f}% Full {st['full']['total_return_pct']:+6.2f}% / DD {st['full']['max_dd_pct']:4.2f}% (R {st['full']['r_calmar'] or 0:+.3f})"
        )

    out_path = OUT / "RESULTS_PART_A_REFINEMENTS.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {out_path}", flush=True)


if __name__ == "__main__":
    main()
