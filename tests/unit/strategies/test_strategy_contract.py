"""Unit tests for StrategyIntent fail-closed validation, registry, and A/B adapters."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from dao_vang.strategies.adapters import (
    fibo_snapshot_to_intents,
    pump_snapshot_to_intents,
)
from dao_vang.strategies.base import StrategyIntent, TakeProfitLeg, validate_intent
from dao_vang.strategies.registry import load_strategies_manifest


def test_load_default_strategies_manifest_has_three_tracks_and_orders_locked() -> None:
    manifest = load_strategies_manifest()
    assert manifest.portfolio.orders_allowed is False
    assert manifest.portfolio.conflict_policy == "net_exposure"
    enabled = manifest.enabled_strategies()
    assert set(enabled.keys()) == {
        "fibo_short_v421",
        "pump_microcap_v1",
        "dikibagast_ema_rsi_1h",
    }
    total_w = sum(s.weight for s in enabled.values())
    assert abs(total_w - 1.0) < 1e-9


def test_validate_intent_fail_closed_checks() -> None:
    now = datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc)
    valid_short = StrategyIntent(
        intent_id="test|BTCUSDT|1",
        strategy_id="fibo_short_v421",
        symbol="BTCUSDT",
        side="SHORT",
        action="ENTER",
        signal_time_utc=now - timedelta(minutes=5),
        reference_price=100.0,
        conviction=0.75,
        stop_loss=105.0,
        exit_mode="price_ladder",
        tp_legs=(
            TakeProfitLeg(price=95.0, fraction=0.5, ratchet_sl_to=100.0),
            TakeProfitLeg(price=90.0, fraction=0.5),
        ),
    )
    ok, reason = validate_intent(valid_short, now_utc=now)
    assert ok is True and reason is None

    # Wrong SL side for SHORT
    bad_sl = StrategyIntent(
        **{**valid_short.__dict__, "stop_loss": 99.0}
    )
    ok, reason = validate_intent(bad_sl, now_utc=now)
    assert ok is False and reason == "short_stop_not_above_entry"

    # Future timestamp (lookahead guard)
    future_sig = StrategyIntent(
        **{**valid_short.__dict__, "signal_time_utc": now + timedelta(minutes=10)}
    )
    ok, reason = validate_intent(future_sig, now_utc=now)
    assert ok is False and reason == "future_signal_timestamp"

    # Naive timestamp rejected
    naive_sig = StrategyIntent(
        **{**valid_short.__dict__, "signal_time_utc": datetime(2026, 12, 2, 7, 55)}
    )
    ok, reason = validate_intent(naive_sig, now_utc=now)
    assert ok is False and reason == "naive_signal_timestamp"


def test_fibo_adapter_parses_naive_vietnam_signal_time_as_utc_not_future() -> None:
    """Regression test: Track A formats naive `signal_time` in UTC+7 (`Asia/Ho_Chi_Minh`)."""
    # 17:15 Vietnam time = 10:15 UTC; signal_time '2026-12-03 16:00' VN = 09:00 UTC (75 min ago)
    now_utc = datetime(2026, 12, 3, 10, 15, tzinfo=timezone.utc)
    fibo_snap = {
        "items": [
            {
                "symbol": "NEARUSDT",
                "higher_timeframe": "1d",
                "stage": "FIRED_CONFIRMED_SHORT",
                "score": 82.0,
                "signal_time": "2026-12-03 16:00",
                "current_price": 5.0,
                "matched_policies": ["sniper_risk", "elite_sniper_risk"],
                "primary_policy": "elite_sniper_risk",
                "h1_confirmation": {"confirmed": True},
                "wave": {"swing_high_time": "2026-11-19 07:00", "impulse_low_time": "2026-11-28 07:00"},
                "trade_setup": {
                    "entry_price": 5.0,
                    "sl_m6": 5.25,
                    "tp1": 4.75,
                    "tp2": 4.50,
                    "tp3": 4.25,
                    "sl_within_cap": True,
                },
                "alpha_layers": {
                    "btc_weak": True,
                    "pit_top50_rank": 15,
                    "wick_p90_pct": 1.9,
                    "funding_rate": 0.0001,
                    "funding_rate_bps": 1.0,
                },
            }
        ]
    }
    intents = fibo_snapshot_to_intents(fibo_snap, now_utc=now_utc)
    assert len(intents) == 1
    assert intents[0].signal_time_utc == datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
    ok, reason = validate_intent(intents[0], now_utc=now_utc)
    assert ok is True and reason is None


def test_fibo_and_pump_adapters_emit_valid_intents_and_respect_gates() -> None:
    now = datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc)

    fibo_snap = {
        "items": [
            {
                "symbol": "SOLUSDT",
                "higher_timeframe": "1d",
                "stage": "FIRED_CONFIRMED_SHORT",
                "score": 78.0,
                "signal_time": (now - timedelta(minutes=10)).isoformat(),
                "current_price": 200.0,
                "matched_policies": ["sniper_risk", "elite_sniper_risk"],
                "primary_policy": "elite_sniper_risk",
                "h1_confirmation": {"confirmed": True},
                "wave": {"swing_high_time": "t1", "impulse_low_time": "t2"},
                "trade_setup": {
                    "entry_price": 200.0,
                    "sl_m6": 210.0,
                    "tp1": 190.0,
                    "tp2": 180.0,
                    "tp3": 170.0,
                    "sl_within_cap": True,
                },
                "alpha_layers": {
                    "btc_weak": True,
                    "pit_top50_rank": 10,
                    "wick_p90_pct": 1.8,
                    "funding_rate": 0.0001,
                    "funding_rate_bps": 1.0,
                },
            },
            {
                # Negative funding MUST be blocked by G2 guard
                "symbol": "DOGEUSDT",
                "higher_timeframe": "4h",
                "stage": "FIRED_CONFIRMED_SHORT",
                "score": 80.0,
                "signal_time": (now - timedelta(minutes=10)).isoformat(),
                "current_price": 0.20,
                "matched_policies": ["sniper_risk"],
                "h1_confirmation": {"confirmed": True},
                "wave": {"swing_high_time": "t1", "impulse_low_time": "t2"},
                "trade_setup": {
                    "entry_price": 0.20,
                    "sl_m6": 0.21,
                    "tp1": 0.19,
                    "tp2": 0.18,
                    "tp3": 0.17,
                    "sl_within_cap": True,
                },
                "alpha_layers": {
                    "btc_weak": True,
                    "funding_rate": -0.0005,
                },
            },
        ]
    }
    fibo_intents = fibo_snapshot_to_intents(fibo_snap, now_utc=now)
    assert len(fibo_intents) == 1
    assert fibo_intents[0].symbol == "SOLUSDT"
    assert validate_intent(fibo_intents[0], now_utc=now) == (True, None)

    # Verify Fix #2 (reject stale >2h H1 signals after ATR shock cooldown) & H1c (SL <= 25% parity)
    fibo_h1c_snap = {
        "items": [
            {
                "symbol": "PUMPUSDT",
                "higher_timeframe": "4h",
                "stage": "FIRED_CONFIRMED_SHORT",
                "score": 72.0,
                "signal_time": (now - timedelta(hours=11)).isoformat(),
                "current_price": 0.0022,
                "matched_policies": ["sniper_risk"],
                "h1_confirmation": {"confirmed": True, "candle_time": (now - timedelta(hours=12)).isoformat()},
                "wave": {"swing_high_time": "t1", "impulse_low_time": "t2"},
                "trade_setup": {"entry_price": 0.0022, "sl_m6": 0.00235, "tp1": 0.0020, "tp2": 0.0019, "tp3": 0.0018, "sl_within_cap": True},
                "alpha_layers": {"btc_weak": True, "funding_rate": 0.0001},
            },
            {
                "symbol": "APTUSDT",
                "higher_timeframe": "4h",
                "stage": "FIRED_CONFIRMED_SHORT",
                "score": 75.0,
                "signal_time": (now - timedelta(minutes=20)).isoformat(),
                "current_price": 100.0,
                "eligible_milestones": ["m6_f4_sniper", "m6_f4_elite_sniper"],
                "matched_policies": [],
                "h1_confirmation": {"confirmed": True, "candle_time": (now - timedelta(hours=1, minutes=15)).isoformat()},
                "wave": {"swing_high_time": "t1", "impulse_low_time": "t2"},
                "trade_setup": {"entry_price": 100.0, "sl_m6": 116.0, "tp1": 86.0, "tp2": 78.0, "tp3": 70.0, "sl_within_cap": False},
                "alpha_layers": {"btc_weak": True, "funding_rate": 0.0001},
            },
            {
                "symbol": "PEPEUSDT",
                "higher_timeframe": "1d",
                "stage": "FIRED_CONFIRMED_SHORT",
                "score": 70.0,
                "signal_time": (now - timedelta(minutes=20)).isoformat(),
                "current_price": 100.0,
                "eligible_milestones": ["m6_f4_sniper"],
                "matched_policies": [],
                "h1_confirmation": {"confirmed": True, "candle_time": (now - timedelta(hours=1, minutes=15)).isoformat()},
                "wave": {"swing_high_time": "t1", "impulse_low_time": "t2"},
                "trade_setup": {"entry_price": 100.0, "sl_m6": 128.0, "tp1": 80.0, "tp2": 70.0, "tp3": 60.0, "sl_within_cap": False},
                "alpha_layers": {"btc_weak": True, "funding_rate": 0.0001},
            },
        ]
    }
    h1c_intents = fibo_snapshot_to_intents(fibo_h1c_snap, now_utc=now)
    assert [i.symbol for i in h1c_intents] == ["APTUSDT"]

    # Verify same-symbol 4h + 1d deduplication (P1.1b: keep 1d, never emit duplicate Track A intents)
    dup_tf_snap = {
        "items": [
            {
                "symbol": "XMRUSDT",
                "higher_timeframe": "4h",
                "stage": "FIRED_CONFIRMED_SHORT",
                "score": 82.0,
                "signal_time": (now - timedelta(minutes=15)).isoformat(),
                "current_price": 150.0,
                "matched_policies": ["sniper_risk", "elite_sniper_risk"],
                "h1_confirmation": {"confirmed": True, "candle_time": (now - timedelta(hours=1, minutes=10)).isoformat()},
                "wave": {"swing_high_time": "t1", "impulse_low_time": "t2"},
                "trade_setup": {"entry_price": 150.0, "sl_m6": 159.0, "tp1": 140.0, "tp2": 135.0, "tp3": 130.0, "sl_within_cap": True},
                "alpha_layers": {"btc_weak": True, "funding_rate": 0.0001},
            },
            {
                "symbol": "XMRUSDT",
                "higher_timeframe": "1d",
                "stage": "FIRED_CONFIRMED_SHORT",
                "score": 74.0,
                "signal_time": (now - timedelta(minutes=15)).isoformat(),
                "current_price": 150.0,
                "matched_policies": ["sniper_risk", "elite_sniper_risk"],
                "h1_confirmation": {"confirmed": True, "candle_time": (now - timedelta(hours=1, minutes=10)).isoformat()},
                "wave": {"swing_high_time": "t1d", "impulse_low_time": "t2d"},
                "trade_setup": {"entry_price": 150.0, "sl_m6": 162.0, "tp1": 136.0, "tp2": 128.0, "tp3": 120.0, "sl_within_cap": True},
                "alpha_layers": {"btc_weak": True, "funding_rate": 0.0001},
            },
        ]
    }
    dedup_intents = fibo_snapshot_to_intents(dup_tf_snap, now_utc=now)
    assert len(dedup_intents) == 1
    assert dedup_intents[0].symbol == "XMRUSDT"
    assert dedup_intents[0].timeframe == "1d"

    pump_snap = {
        "items": [
            {
                "symbol": "AGTUSDT",
                "stage": "WEAKNESS_OBSERVED",
                "market_cap_band": "IN_RANGE_10M_500M",
                "price": 0.015,
                "taker_buy_ratio_1h": 0.42,
                "funding_rate_bps": 0.5,
                "spread_bps": 8.0,
                "bid_depth_usd_50bps": 25_000.0,
            },
            {
                # Taker buy > 0.48 MUST be rejected by Track B survival gate
                "symbol": "TRAPUSDT",
                "stage": "WEAKNESS_OBSERVED",
                "market_cap_band": "IN_RANGE_10M_500M",
                "price": 0.50,
                "taker_buy_ratio_1h": 0.61,
                "funding_rate_bps": 0.5,
                "spread_bps": 8.0,
                "bid_depth_usd_50bps": 25_000.0,
            },
        ]
    }
    pump_intents = pump_snapshot_to_intents(pump_snap, now_utc=now)
    assert len(pump_intents) == 1
    assert pump_intents[0].symbol == "AGTUSDT"
    assert validate_intent(pump_intents[0], now_utc=now) == (True, None)
