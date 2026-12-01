from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest

from dao_vang.config.settings import AppSettings, ExecutionConfig
from dao_vang.execution.contracts import (
    StrategyManifest,
    TradeSignal,
    policy_contract,
    utc_now,
)
from dao_vang.execution.engine import ExecutionEngine
from dao_vang.execution.paper import PaperBroker
from dao_vang.fibo_short.adaptive_policy_v427 import (
    AdaptivePolicyConfig,
    evaluate_adaptive_signal,
    priority_sort_key,
)

RULES = {
    "step_size": "0.001",
    "market_step": "0.001",
    "tick_size": "0.01",
    "min_qty": 0.001,
    "max_qty": 100000,
    "market_min_qty": 0.001,
    "market_max_qty": 100000,
    "min_notional": 5.0,
}


def _make_adaptive_engine(tmp_path: Path, max_positions: int = 5) -> tuple[ExecutionEngine, PaperBroker]:
    settings = AppSettings(_env_file=None)
    settings.paths.data_dir = tmp_path
    settings.execution = ExecutionConfig(
        enabled=True,
        environment="simulation",
        signal_source="fibo_short",
        initial_equity=10_000.0,
        margin_per_position=200.0,
        leverage=5,
        max_position_usd=1_000.0,
        max_open_positions=max_positions,
        tp_min_usdt=1.0,
        tp_max_usdt=250.0,
        enable_stop_loss=True,
        sl_max_loss_usdt=50.0,
        sl_atr_multiplier=3.0,
        stop_loss_pct=0.12,
        risk_based_sizing=True,
        enable_staged_tp=True,
        prioritize_d1=True,
        first_attempt_only_wave=True,
        adaptive_regime_sizing=True,
        tiered_pit_sizing=True,
        enable_trailing_tp=False,
    )
    engine = ExecutionEngine(settings, tmp_path / "scanner.duckdb")
    broker = PaperBroker(settings.execution, engine.store)
    broker.quote = Mock(
        return_value={
            "bid": 100.0,
            "ask": 100.01,
            "bids": [[100.0, 1000.0]],
            "asks": [[100.01, 1000.0]],
        }
    )
    broker.get_symbol_rules = Mock(return_value=dict(RULES))
    broker.submit = Mock(wraps=broker.submit)
    engine._api_client = broker
    engine.manifest = StrategyManifest(
        frozen_at=utc_now() - timedelta(days=1),
        model_id="fibo_v427_test",
        label_version="v4_0_27",
        threshold=0.5,
        files={"test": "hash"},
        policy=policy_contract(settings.execution),
    )
    return engine, broker


def _sig(
    engine: ExecutionEngine,
    *,
    event_id: str,
    symbol: str,
    tf: str = "1d",
    score: float = 80.0,
    wave_key: str | None = None,
    btc_weak: bool = True,
    pit_rank: int = 10,
    pit_wick_p90_pct: float = 1.6,
    matched_policies: list[str] | None = None,
) -> TradeSignal:
    now = utc_now()
    return TradeSignal(
        event_id=event_id,
        source_id=event_id,
        symbol=symbol,
        manifest_id=engine.manifest.identity,
        observed_at=now - timedelta(seconds=1),
        expires_at=now + timedelta(minutes=5),
        reference_price=100.0,
        atr=1.5,
        stop_loss=104.5,
        tp1=95.0,
        tp2=90.0,
        tp3=85.0,
        higher_timeframe=tf,
        score=score,
        wave_key=wave_key or f"{symbol}:{tf}:w1",
        btc_weak=btc_weak,
        pit_rank=pit_rank,
        pit_wick_p90_pct=pit_wick_p90_pct,
        matched_policies=matched_policies or ["sniper_risk", "elite_sniper_risk"],
        eligible=True,
    )


def test_p1_d1_and_core_tier_priority_ordering(tmp_path: Path) -> None:
    engine, _ = _make_adaptive_engine(tmp_path)
    s_4h_high = _sig(engine, event_id="e1", symbol="AAAUSDT", tf="4h", score=95.0, pit_rank=5)
    s_1d_tail = _sig(engine, event_id="e2", symbol="VVVUSDT", tf="1d", score=90.0, pit_rank=41, pit_wick_p90_pct=2.51)
    s_1d_core = _sig(engine, event_id="e3", symbol="NEARUSDT", tf="1d", score=72.0, pit_rank=5, pit_wick_p90_pct=1.7)

    ordered = sorted([s_4h_high, s_1d_tail, s_1d_core], key=lambda s: priority_sort_key(s, AdaptivePolicyConfig()))
    assert [s.symbol for s in ordered] == ["NEARUSDT", "VVVUSDT", "AAAUSDT"]


def test_p1_first_attempt_only_wave_blocks_late_reentry(tmp_path: Path) -> None:
    engine, broker = _make_adaptive_engine(tmp_path, max_positions=1)
    # Fill the single slot with NEARUSDT
    assert engine._enter(_sig(engine, event_id="e1", symbol="NEARUSDT"), broker.account()) == "submitted"
    engine.reconcile()

    # First attempt of FETUSDT wave_1 hits position_limit -> recorded in attempted_waves
    s_first = _sig(engine, event_id="e2", symbol="FETUSDT", wave_key="FETUSDT:1d:wave1")
    assert engine._enter(s_first, broker.account()) == "position_limit"

    # Free slot by closing NEARUSDT
    for tr in engine.store.trades():
        tr["status"] = "closed"
        engine.store.trade(tr)

    # Late re-attempt of the SAME wave must be rejected by P1.3
    s_late = _sig(engine, event_id="e3", symbol="FETUSDT", wave_key="FETUSDT:1d:wave1")
    assert engine._enter(s_late, broker.account()) == "wave_first_attempt_missed"

    # A genuinely NEW wave on FETUSDT is allowed
    s_new = _sig(engine, event_id="e4", symbol="FETUSDT", wave_key="FETUSDT:1d:wave2")
    assert engine._enter(s_new, broker.account()) == "submitted"


def test_p2_regime_adaptive_requires_elite_and_applies_defensive_half_risk(tmp_path: Path) -> None:
    engine, broker = _make_adaptive_engine(tmp_path, max_positions=5)

    # Non-bearish BTC + only sniper_risk (no Carver PST elite_sniper_risk) -> rejected
    s_non_elite = _sig(
        engine,
        event_id="e1",
        symbol="OPUSDT",
        btc_weak=False,
        matched_policies=["sniper_risk"],
    )
    assert engine._enter(s_non_elite, broker.account()) == "regime_requires_elite_sniper"

    # Non-bearish BTC + elite_sniper_risk -> accepted at 0.5x defensive risk ($500 cap, $25 max loss)
    s_elite = _sig(
        engine,
        event_id="e2",
        symbol="AAVEUSDT",
        btc_weak=False,
        pit_rank=20,
        pit_wick_p90_pct=1.6,
        matched_policies=["sniper_risk", "elite_sniper_risk"],
    )
    assert engine._enter(s_elite, broker.account()) == "submitted"
    engine.reconcile()
    tr = engine.store.trades()[0]
    assert tr["risk_multiplier"] == pytest.approx(0.50)
    assert tr["effective_sl_max_loss_usdt"] == pytest.approx(25.0)
    assert tr["filled_qty"] * 100.0 <= 505.0


def test_p2_tiered_pit_tail_sizing_halves_risk_and_compounds(tmp_path: Path) -> None:
    dec_bear_tail = evaluate_adaptive_signal(
        btc_weak=True,
        matched_policies=["sniper_risk"],
        pit_rank=41,
        pit_wick_p90_pct=2.51,
        config=AdaptivePolicyConfig(),
    )
    assert dec_bear_tail.allowed is True
    assert dec_bear_tail.tier == "tail"
    assert dec_bear_tail.risk_multiplier == pytest.approx(0.50)

    dec_bull_tail = evaluate_adaptive_signal(
        btc_weak=False,
        matched_policies=["elite_sniper_risk"],
        pit_rank=46,
        pit_wick_p90_pct=2.18,
        config=AdaptivePolicyConfig(),
    )
    assert dec_bull_tail.allowed is True
    assert dec_bull_tail.tier == "tail"
    assert dec_bull_tail.risk_multiplier == pytest.approx(0.25)

    engine, broker = _make_adaptive_engine(tmp_path, max_positions=5)
    s_tail = _sig(
        engine,
        event_id="e_tail",
        symbol="VVVUSDT",
        btc_weak=True,
        pit_rank=41,
        pit_wick_p90_pct=2.51,
    )
    assert engine._enter(s_tail, broker.account()) == "submitted"
    engine.reconcile()
    tr = engine.store.trades()[0]
    assert tr["adaptive_tier"] == "tail"
    assert tr["risk_multiplier"] == pytest.approx(0.50)
    assert tr["filled_qty"] * 100.0 <= 505.0
