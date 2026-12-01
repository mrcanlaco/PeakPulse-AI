from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest

from dao_vang.pump_microcap.shadow_ledger import (
    PumpMicrocapShadowStore,
    evaluate_shadow_entry_gate,
    update_pump_microcap_shadow,
)


def _cand(
    symbol: str = "HANAUSDT",
    *,
    price: float = 1.00,
    taker_buy_ratio_1h: float = 0.42,
    funding_rate_bps: float = 2.0,
    spread_bps: float = 6.0,
    bid_depth_usd_50bps: float = 50_000.0,
    stage: str = "WEAKNESS_OBSERVED",
    mcap_band: str = "IN_RANGE_10M_500M",
) -> dict:
    return {
        "symbol": symbol,
        "stage": stage,
        "market_cap_band": mcap_band,
        "market_cap_usd": 25_000_000.0,
        "pump_pct_5d": 80.0,
        "price": price,
        "taker_buy_ratio_1h": taker_buy_ratio_1h,
        "funding_rate_bps": funding_rate_bps,
        "spread_bps": spread_bps,
        "bid_depth_usd_50bps": bid_depth_usd_50bps,
    }


def test_shadow_entry_gates_block_squeeze_and_illiquid_traps() -> None:
    assert evaluate_shadow_entry_gate(_cand())[0] is True
    assert evaluate_shadow_entry_gate(_cand(taker_buy_ratio_1h=0.55)) == (
        False,
        "buyers_still_dominant",
    )
    assert evaluate_shadow_entry_gate(_cand(funding_rate_bps=-8.5)) == (
        False,
        "deep_negative_funding_carry",
    )
    assert evaluate_shadow_entry_gate(_cand(spread_bps=45.0)) == (
        False,
        "spread_too_wide",
    )
    assert evaluate_shadow_entry_gate(_cand(bid_depth_usd_50bps=2_500.0)) == (
        False,
        "insufficient_l2_depth",
    )


def test_shadow_ledger_tp1_be_ratchet_funding_and_cooldown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    t0 = datetime(2026, 12, 2, 0, 0, tzinfo=timezone.utc)
    # Cycle 1: admits HANAUSDT at $1.00 and rejects BADFRUSDT (deep negative funding)
    s1 = update_pump_microcap_shadow(
        tmp_path,
        items=[_cand("HANAUSDT", price=1.00), _cand("BADFRUSDT", funding_rate_bps=-12.0)],
        live_prices={"HANAUSDT": 1.00, "BADFRUSDT": 1.00},
        now=t0,
        fetch_funding=False,
    )
    assert len(s1["accounts"]) == 2
    vip6 = next(a for a in s1["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip6["open_positions_count"] == 1
    assert vip6["rejected"]["deep_negative_funding_carry"] == 1

    # Cycle 2 (+8h): real positive funding settlement (+5 bps) credited + price drops to TP1 ($0.895 <= $0.90)
    t8 = t0 + timedelta(hours=8)
    monkeypatch.setattr(
        "dao_vang.pump_microcap.shadow_ledger.fetch_funding_settlements",
        Mock(
            return_value=[
                {
                    "funding_time": int(t8.timestamp() * 1000),
                    "funding_rate": 0.0005,
                    "mark_price": 0.92,
                }
            ]
        ),
    )
    s2 = update_pump_microcap_shadow(
        tmp_path,
        items=[],
        live_prices={"HANAUSDT": 0.895},
        now=t8,
        fetch_funding=True,
    )
    vip6_2 = next(a for a in s2["accounts"] if a["scenario_id"] == "standard_vip6")
    pos2 = vip6_2["open_positions"][0]
    assert pos2["tp1_hit"] is True
    assert pos2["rem"] == pytest.approx(0.50)
    assert pos2["active_stop"] == pytest.approx(1.00)
    assert pos2["sl_ratchet_state"] == "BE_LOCKED"
    assert pos2["funding_events_count"] == 1
    assert vip6_2["funding_pct"] > 0.0

    # Cycle 3 (+10h): price bounces back to $1.01 -> closes remaining 50% at BE stop with net profit
    t10 = t0 + timedelta(hours=10)
    s3 = update_pump_microcap_shadow(
        tmp_path,
        items=[],
        live_prices={"HANAUSDT": 1.01},
        now=t10,
        fetch_funding=False,
    )
    vip6_3 = next(a for a in s3["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip6_3["open_positions_count"] == 0
    assert vip6_3["closed_trades_count"] == 1
    assert vip6_3["recent_closed_trades"][0]["exit_reason"] == "be_stop"
    assert vip6_3["net_return_pct"] > 0.0

    # Cycle 4 (+12h, inside 24h cooldown): same symbol blocked by cooldown_24h
    s4 = update_pump_microcap_shadow(
        tmp_path,
        items=[_cand("HANAUSDT", price=1.02)],
        live_prices={"HANAUSDT": 1.02},
        now=t0 + timedelta(hours=12),
        fetch_funding=False,
    )
    vip6_4 = next(a for a in s4["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip6_4["open_positions_count"] == 0
    assert vip6_4["rejected"]["cooldown_24h"] == 1
    assert PumpMicrocapShadowStore(tmp_path / "shadow_paper.sqlite3").read_summary() is not None


def test_shadow_ledger_hard_sl_and_horizon_48h(tmp_path: Path) -> None:
    t0 = datetime(2026, 12, 2, 0, 0, tzinfo=timezone.utc)
    update_pump_microcap_shadow(
        tmp_path,
        items=[_cand("SQZUSDT", price=1.00), _cand("FLATUSDT", price=1.00)],
        live_prices={"SQZUSDT": 1.00, "FLATUSDT": 1.00},
        now=t0,
        fetch_funding=False,
    )
    # SQZUSDT pumps +20% (exceeds +16% hard SL) -> stopped with capped ~0.8% NAV loss
    s_sl = update_pump_microcap_shadow(
        tmp_path,
        items=[],
        live_prices={"SQZUSDT": 1.20, "FLATUSDT": 0.97},
        now=t0 + timedelta(hours=4),
        fetch_funding=False,
    )
    vip6_sl = next(a for a in s_sl["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip6_sl["open_positions_count"] == 1
    assert vip6_sl["recent_closed_trades"][0]["exit_reason"] == "hard_sl"
    assert -1.0 < vip6_sl["recent_closed_trades"][0]["nav_pnl_pct"] < -0.7

    # After 48h -> FLATUSDT exits via horizon_48h
    s_hor = update_pump_microcap_shadow(
        tmp_path,
        items=[],
        live_prices={"FLATUSDT": 0.96},
        now=t0 + timedelta(hours=49),
        fetch_funding=False,
    )
    vip6_hor = next(a for a in s_hor["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip6_hor["open_positions_count"] == 0
    assert vip6_hor["recent_closed_trades"][-1]["exit_reason"] == "horizon_48h"
