"""Pre-registered 6-year PIT study (Part B, 2020-2025, ZERO 2026 data):
Standalone Satellite Strategy — Bear Breakdown Continuation Short.

Tests honestly whether entering momentum breakdowns on PIT Top-35 liquid altcoins
during strong BTC selloffs (when coins do not bounce back to Fibo retracements)
creates genuine OOS alpha on BOTH Train (2020-2023) & Validation (2024-2025)
across VIP6 (2.5+10bps) & Stress (5+50bps), or whether chasing breakdowns is a trap.
"""

from __future__ import annotations

import gc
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
sys.path.insert(0, str(OUT))
import diagnose_2023 as diag  # noqa: E402
import study_bear_opportunity as part_a  # noqa: E402
import study_p1_p2 as base  # noqa: E402

DATA_LAKE_5M = Path("E:/Quant-trading/data_lake/klines/5m")


def load_symbol_1h_pit(sym: str) -> pd.DataFrame | None:
    p = DATA_LAKE_5M / f"{sym}.parquet"
    if not p.is_file():
        return None
    df5 = pd.read_parquet(
        p,
        columns=["open_time", "open", "high", "low", "close", "volume"],
        filters=[
            ("open_time", ">=", pd.Timestamp("2019-12-15T00:00:00Z")),
            ("open_time", "<", pd.Timestamp("2026-01-01T00:00:00Z")),
        ],
    )
    if df5.empty:
        return None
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
            "volume": g["volume"].sum(),
            "cnt": g["close"].count(),
        }
    )
    h1 = h1[h1["cnt"] == 12].drop(columns=["cnt"])
    if len(h1) < 80:
        return None
    return h1


def generate_candidates_for_symbol(
    sym: str,
    h1: pd.DataFrame,
    active_months: set[str],
    btc_feat: dict[str, np.ndarray],
    funding: dict[str, Any],
) -> list[dict[str, Any]]:
    """Generate strictly causal 1H breakdown events (evaluated on closed bar i, entered at open of i+1)."""
    closes = h1["close"].to_numpy(dtype=float)
    opens = h1["open"].to_numpy(dtype=float)
    highs = h1["high"].to_numpy(dtype=float)
    lows = h1["low"].to_numpy(dtype=float)
    vols = h1["volume"].to_numpy(dtype=float)
    open_ts_ms = h1.index.astype("datetime64[ms, UTC]").astype("int64").to_numpy()
    close_ts_ms = open_ts_ms + 3_600_000
    ym_arr = h1.index.strftime("%Y-%m").to_numpy()

    prev_c = np.concatenate([[closes[0]], closes[:-1]])
    tr = np.maximum(highs - lows, np.maximum(np.abs(highs - prev_c), np.abs(lows - prev_c)))
    atr14 = pd.Series(tr).ewm(alpha=1.0 / 14.0, adjust=False).mean().to_numpy(dtype=float)

    # Strictly causal prior rolling lows (shifted by 1 bar!) & volume median
    low24 = pd.Series(lows).shift(1).rolling(24, min_periods=24).min().to_numpy(dtype=float)
    low48 = pd.Series(lows).shift(1).rolling(48, min_periods=48).min().to_numpy(dtype=float)
    med_vol24 = pd.Series(vols).shift(1).rolling(24, min_periods=24).median().to_numpy(dtype=float)
    ret24 = np.full(len(closes), np.nan, dtype=float)
    ret24[24:] = (closes[24:] / closes[:-24] - 1.0) * 100.0

    # Align BTC features as-of bar close_ts_ms (strict PIT)
    b_idx = np.searchsorted(btc_feat["close_ts_ms"], close_ts_ms, side="right") - 1
    valid_b = b_idx >= 0
    b_r24 = np.where(valid_b, btc_feat["ret_24h"][np.maximum(b_idx, 0)], np.nan)
    b_r72 = np.where(valid_b, btc_feat["ret_72h"][np.maximum(b_idx, 0)], np.nan)
    b_ew = np.where(valid_b, btc_feat["ewmac_d1"][np.maximum(b_idx, 0)], np.nan)
    b_atr_r = np.where(valid_b, btc_feat["atr_ratio"][np.maximum(b_idx, 0)], np.nan)

    # Pre-filter candidate bar indices vectorized
    cond_base = (
        np.isfinite(low24)
        & np.isfinite(atr14)
        & (atr14 > 0)
        & np.isfinite(med_vol24)
        & (med_vol24 > 0)
        & (closes < opens)
        & (closes < low24)
        & (vols >= 1.5 * med_vol24)
        & (ret24 > -18.0)  # Anti-capitulation bottom chase
        & np.isfinite(b_ew)
        & (b_ew <= 0.0)
        & ((b_r24 <= -4.0) | (b_r72 <= -6.0))
    )

    idxs = np.flatnonzero(cond_base)
    events: list[dict[str, Any]] = []
    n = len(closes)
    for i in idxs:
        if i + 2 >= n:
            continue
        # Ensure consecutive next hour bar (no data gap)
        if open_ts_ms[i + 1] != close_ts_ms[i]:
            continue
        if ym_arr[i + 1] not in active_months:
            continue
        entry_ts = int(open_ts_ms[i + 1])
        # G2 pre-entry funding >= 0 bps
        fr = diag.pre_entry_funding(funding, sym, entry_ts) if sym in funding else None
        if fr is not None and fr * 10000.0 < 0.0:
            continue

        entry_px = float(opens[i + 1])
        atr_val = float(atr14[i])
        if entry_px <= 0 or atr_val <= 0:
            continue
        # Pre-slice forward 48 hours of OHLC for fast deterministic simulation
        end_i = min(n, i + 1 + 48)
        fwd_ts = close_ts_ms[i + 1 : end_i].tolist()
        fwd_h = highs[i + 1 : end_i].tolist()
        fwd_l = lows[i + 1 : end_i].tolist()
        fwd_c = closes[i + 1 : end_i].tolist()
        fwd_atr = atr14[i + 1 : end_i].tolist()

        events.append(
            {
                "symbol": sym,
                "entry_ts_ms": entry_ts,
                "year": int(datetime.fromtimestamp(entry_ts / 1000.0, tz=timezone.utc).year),
                "entry": entry_px,
                "atr": atr_val,
                "vol_ratio": float(vols[i] / med_vol24[i]),
                "break_48h": bool(np.isfinite(low48[i]) and closes[i] < low48[i]),
                "btc_r24": float(b_r24[i]) if np.isfinite(b_r24[i]) else 0.0,
                "btc_r72": float(b_r72[i]) if np.isfinite(b_r72[i]) else 0.0,
                "btc_atr_r": float(b_atr_r[i]) if np.isfinite(b_atr_r[i]) else 1.0,
                "fwd_ts": fwd_ts,
                "fwd_h": fwd_h,
                "fwd_l": fwd_l,
                "fwd_c": fwd_c,
                "fwd_atr": fwd_atr,
            }
        )
    return events


def simulate_breakdown_trade(
    ev: dict[str, Any],
    *,
    exit_mode: str,  # "fixed_rr" | "atr_trail"
    sl_atr_mult: float = 2.5,
) -> tuple[int, list[tuple[int, float, float, bool]], str]:
    """Simulate conservative 1H OHLC SHORT path (stop checked BEFORE target on same bar)."""
    entry = ev["entry"]
    atr = ev["atr"]
    stop_dist = sl_atr_mult * atr
    active_sl = entry + stop_dist
    tp1 = entry - 1.5 * stop_dist
    tp2 = entry - 3.0 * stop_dist
    rem = 1.0
    tp1_hit = False
    min_low = entry
    # fills: list of (ts_ms, fraction_closed, exit_px, is_maker_tp)
    exits: list[tuple[int, float, float, bool]] = []
    reason = "horizon"
    last_ts = ev["entry_ts_ms"]

    for ts, h, lo, c, bar_atr in zip(ev["fwd_ts"], ev["fwd_h"], ev["fwd_l"], ev["fwd_c"], ev["fwd_atr"]):
        last_ts = ts
        # 1. Conservative stop check first
        if h >= active_sl:
            exits.append((ts, rem, active_sl, False))
            reason = "trail_stop" if (exit_mode == "atr_trail" and active_sl < entry) else ("be_stop" if tp1_hit else "stop")
            rem = 0.0
            break
        if exit_mode == "fixed_rr":
            if not tp1_hit and lo <= tp1:
                exits.append((ts, 0.5, tp1, True))
                rem = 0.5
                tp1_hit = True
                active_sl = entry  # Move SL to breakeven
            if tp1_hit and rem > 0 and lo <= tp2:
                exits.append((ts, rem, tp2, True))
                rem = 0.0
                reason = "tp2"
                break
        else:
            # ATR trailing stop runner (activates once favorable move >= 1.0 * stop_dist)
            if lo < min_low:
                min_low = lo
            if (entry - min_low) >= stop_dist:
                cand_sl = min_low + sl_atr_mult * bar_atr
                if cand_sl < active_sl:
                    active_sl = cand_sl
    if rem > 1e-9:
        exits.append((last_ts, rem, float(ev["fwd_c"][-1]), False))
        reason = "horizon"
    return last_ts, exits, reason


def run_satellite_portfolio(
    all_events: list[dict[str, Any]],
    *,
    scenario: dict[str, float],
    funding: dict[str, Any],
    require_48h_low: bool = False,
    exit_mode: str = "fixed_rr",
    btc_r24_max: float | None = None,
    btc_atr_cap: float | None = None,
) -> dict[str, Any]:
    maker_scen = {"fee_bps": 2.0, "slippage_bps": 0.0}
    filtered = []
    for ev in all_events:
        if require_48h_low and not ev["break_48h"]:
            continue
        if btc_r24_max is not None and ev["btc_r24"] > btc_r24_max:
            continue
        if btc_atr_cap is not None and ev["btc_atr_r"] >= btc_atr_cap:
            continue
        filtered.append(ev)

    filtered.sort(key=lambda e: (e["entry_ts_ms"], -e["vol_ratio"], e["symbol"]))

    by_year: dict[int, dict[str, Any]] = {}
    for y in base.ALL_YEARS:
        y_evs = [e for e in filtered if e["year"] == y]
        equity = 100.0
        peak = 100.0
        max_dd = 0.0
        open_pos: list[dict[str, Any]] = []  # sorted by exit_ts_ms
        cooldown: dict[str, int] = {}
        trades_pnl: list[float] = []
        reasons: Counter[str] = Counter()

        def settle_until(ts_ms: int) -> None:
            nonlocal equity, peak, max_dd, open_pos
            still_open = []
            for p in open_pos:
                if p["exit_ts_ms"] <= ts_ms:
                    equity += p["net_pnl"]
                    peak = max(peak, equity)
                    if peak > 0:
                        max_dd = max(max_dd, (1.0 - equity / peak) * 100.0)
                    trades_pnl.append(p["net_pnl"])
                    reasons[p["reason"]] += 1
                else:
                    still_open.append(p)
            open_pos = still_open

        for ev in y_evs:
            t = ev["entry_ts_ms"]
            settle_until(t)
            sym = ev["symbol"]
            if t < cooldown.get(sym, 0):
                continue
            if any(p["symbol"] == sym for p in open_pos) or len(open_pos) >= 4:
                continue

            entry = ev["entry"]
            stop = entry + 2.5 * ev["atr"]
            # Size at 0.5% NAV stop-risk, capped at 20% NAV notional
            qty = base.x.quantity(equity, entry, stop, "risk", scenario)
            if qty <= 0:
                continue
            ef = base.x.fill("SELL", entry, qty, **scenario)
            exit_ts, exits, reason = simulate_breakdown_trade(ev, exit_mode=exit_mode)
            gross = 0.0
            costs = ef["fee"] + ef["slippage_cost"]
            for _, frac, xpx, is_maker in exits:
                xf = base.x.fill("BUY", xpx, qty * frac, **(maker_scen if is_maker else scenario))
                gross += qty * frac * (entry - xpx)
                costs += xf["fee"] + xf["slippage_cost"]

            # Apply real 8h funding settlements if available
            fund = 0.0
            if sym in funding:
                pack = funding[sym]
                left = int(np.searchsorted(pack["times"], t, side="right"))
                right = int(np.searchsorted(pack["times"], exit_ts, side="right"))
                for fev in pack["events"][left:right]:
                    fund += qty * 0.75 * fev["mark_price"] * fev["funding_rate"]

            net_pnl = gross - costs + fund
            open_pos.append({"symbol": sym, "exit_ts_ms": exit_ts, "net_pnl": net_pnl, "reason": reason})
            cooldown[sym] = max(exit_ts, t + 24 * 3_600_000)

        settle_until(10**18)
        wins = sum(1 for x in trades_pnl if x > 0)
        by_year[y] = {
            "end": equity,
            "return_pct": equity - 100.0,
            "max_dd_pct": max_dd,
            "min": 100.0 - max_dd,
            "max": max(100.0, equity),
            "exposure_pct": 0.0,
            "fees_pct": 0.0,
            "slippage_pct": 0.0,
            "funding_pct": 0.0,
            "trades": len(trades_pnl),
            "win_rate_pct": round(100.0 * wins / len(trades_pnl), 1) if trades_pnl else 0.0,
            "reasons": dict(reasons),
        }

    return {
        "train": base.chain_period([by_year[y] for y in base.TRAIN_YEARS]),
        "val": base.chain_period([by_year[y] for y in base.VAL_YEARS]),
        "full": base.chain_period([by_year[y] for y in base.ALL_YEARS]),
        "by_year": {str(y): by_year[y] for y in base.ALL_YEARS},
    }


def main() -> None:
    print("Loading BTC PIT features, funding, and monthly Top-35 Core PIT membership...", flush=True)
    btc_feat = part_a.load_btc_bear_pit_features()
    funding = base.replay.load_funding()
    pit_meta = base.load_monthly_pit_meta()

    # Map each Core Top-35 symbol -> active months (strict PIT, no survivorship bias)
    sym_months: dict[str, set[str]] = {}
    for ym, members in pit_meta.items():
        if ym >= "2026-01":
            continue
        for sym, info in members.items():
            if info["rank"] <= 35:
                sym_months.setdefault(sym, set()).add(ym)

    print(f"Scanning {len(sym_months)} PIT Core Top-35 symbols from 5m Data Lake (2020-2025)...", flush=True)
    all_events: list[dict[str, Any]] = []
    loaded_syms = 0
    for sym in sorted(sym_months):
        h1 = load_symbol_1h_pit(sym)
        if h1 is None:
            continue
        loaded_syms += 1
        all_events.extend(generate_candidates_for_symbol(sym, h1, sym_months[sym], btc_feat, funding))
        del h1
    gc.collect()
    print(f"Loaded {loaded_syms} symbols -> {len(all_events)} causal 1H breakdown candidates.", flush=True)

    variants = {
        "BD1_low24h_fixed_rr": dict(require_48h_low=False, exit_mode="fixed_rr"),
        "BD2_low48h_fixed_rr": dict(require_48h_low=True, exit_mode="fixed_rr"),
        "BD3_low48h_atr_trail": dict(require_48h_low=True, exit_mode="atr_trail"),
        "BD4_low48h_trail_calm_g3": dict(require_48h_low=True, exit_mode="atr_trail", btc_atr_cap=2.2),
        "BD5_low48h_crash_only_trail": dict(require_48h_low=True, exit_mode="atr_trail", btc_r24_max=-5.0),
    }
    scenarios = {
        "standard_vip6": {"fee_bps": 2.5, "slippage_bps": 10.0},
        "stress_regular": {"fee_bps": 5.0, "slippage_bps": 50.0},
    }

    results: dict[str, Any] = {"symbols_loaded": loaded_syms, "candidates_total": len(all_events), "variants": {}}
    print("\n=== PART B: STANDALONE BEAR BREAKDOWN SATELLITE (2020-2025 PIT) ===")
    for vname, kw in variants.items():
        results["variants"][vname] = {}
        for sname, scen in scenarios.items():
            results["variants"][vname][sname] = run_satellite_portfolio(
                all_events, scenario=scen, funding=funding, **kw
            )
        v6 = results["variants"][vname]["standard_vip6"]
        st = results["variants"][vname]["stress_regular"]
        print(
            f"  {vname:28s} | VIP6 Tr {v6['train']['total_return_pct']:+6.2f}% (DD {v6['train']['max_dd_pct']:4.2f}%) "
            f"| Val {v6['val']['total_return_pct']:+6.2f}% (DD {v6['val']['max_dd_pct']:4.2f}%) "
            f"| Full {v6['full']['total_return_pct']:+6.2f}% / DD {v6['full']['max_dd_pct']:4.2f}% (R {v6['full']['r_calmar'] or 0:+.3f}, n={v6['full']['trades']}) "
            f"|| STR Full {st['full']['total_return_pct']:+6.2f}% / DD {st['full']['max_dd_pct']:4.2f}%"
        )

    out_json = OUT / "RESULTS_PART_B.json"
    out_json.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {out_json}", flush=True)


if __name__ == "__main__":
    main()
