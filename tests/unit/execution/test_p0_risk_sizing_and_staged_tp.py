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
from dao_vang.execution.sources import fibo_paper_manifest
from dao_vang.web.execution_api import execution_store
from dao_vang.web.execution_dashboard import dashboard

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


def _make_engine(
    tmp_path: Path,
    *,
    risk_based_sizing: bool = True,
    enable_staged_tp: bool = True,
    enable_trailing_tp: bool = False,
) -> tuple[ExecutionEngine, PaperBroker]:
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
        max_open_positions=5,
        tp_min_usdt=5.0,
        tp_max_usdt=250.0,
        enable_stop_loss=True,
        sl_max_loss_usdt=50.0,
        sl_atr_multiplier=3.0,
        stop_loss_pct=0.12,
        risk_based_sizing=risk_based_sizing,
        enable_staged_tp=enable_staged_tp,
        enable_trailing_tp=enable_trailing_tp,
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
        model_id="fibo_test",
        label_version="v4_0_21",
        threshold=0.5,
        files={"test": "hash"},
        policy=policy_contract(settings.execution),
    )
    return engine, broker


def test_atr_risk_based_sizing_scales_down_high_atr_notional(tmp_path: Path) -> None:
    engine, broker = _make_engine(tmp_path, risk_based_sizing=True, enable_staged_tp=False)
    now = utc_now()
    # Low/medium ATR (1.5%): 3*ATR = 4.5%, budget = 50 / 0.046 > 1000 -> capped at 1000 USD
    low_atr_sig = TradeSignal(
        event_id="low_atr",
        source_id="low_atr",
        symbol="NEARUSDT",
        manifest_id=engine.manifest.identity,
        observed_at=now - timedelta(seconds=1),
        expires_at=now + timedelta(minutes=5),
        reference_price=100.0,
        atr=1.5,
        eligible=True,
    )
    assert engine._enter(low_atr_sig, broker.account()) == "submitted"
    engine.reconcile()
    near_trade = next(t for t in engine.store.trades() if t["symbol"] == "NEARUSDT")
    assert near_trade["filled_qty"] * 100.0 == pytest.approx(998.0, abs=5.0)

    # High ATR (3.0%): 3*ATR = 9.0%, budget = 50 / (0.09 + 0.001) ~= 549.45 USD -> scaled down
    high_atr_sig = TradeSignal(
        event_id="high_atr",
        source_id="high_atr",
        symbol="VVVUSDT",
        manifest_id=engine.manifest.identity,
        observed_at=now - timedelta(seconds=1),
        expires_at=now + timedelta(minutes=5),
        reference_price=100.0,
        atr=3.0,
        eligible=True,
    )
    assert engine._enter(high_atr_sig, broker.account()) == "submitted"
    engine.reconcile()
    vvv_trade = next(t for t in engine.store.trades() if t["symbol"] == "VVVUSDT")
    notional = vvv_trade["filled_qty"] * 100.0
    assert 530.0 <= notional <= 560.0
    # At +5.5% adverse move (< 3*ATR = 9%), loss is ~$30 < $50 so SL must NOT prematurely stop out.
    broker.data["positions"]["VVVUSDT"]["markPrice"] = 105.5
    engine.reconcile()
    vvv_after = next(t for t in engine.store.trades(False) if t["symbol"] == "VVVUSDT")
    assert vvv_after["status"] == "open"


def test_staged_limit_tp_50_30_20_and_be_tp1_ratchet(tmp_path: Path) -> None:
    engine, broker = _make_engine(tmp_path, risk_based_sizing=True, enable_staged_tp=True)
    now = utc_now()
    sig = TradeSignal(
        event_id="staged_1",
        source_id="staged_1",
        symbol="FETUSDT",
        manifest_id=engine.manifest.identity,
        observed_at=now - timedelta(seconds=1),
        expires_at=now + timedelta(minutes=5),
        reference_price=100.0,
        atr=1.5,
        stop_loss=105.0,
        tp1=95.0,
        tp2=90.0,
        tp3=85.0,
        eligible=True,
    )
    assert engine._enter(sig, broker.account()) == "submitted"
    engine.reconcile()

    tr = engine.store.trades()[0]
    assert tr["tp_stage"] == 0
    assert tr["tp_price"] == pytest.approx(95.0)
    assert tr["sl_ratchet_state"] == "INITIAL_SL"
    tp1_order = broker.order("FETUSDT", tr["tp_id"])
    assert tp1_order is not None
    assert float(tp1_order["origQty"]) == pytest.approx(tr["filled_qty"] * 0.50, abs=0.01)

    # Simulate TP1 Limit fill (50%)
    broker._fill(tp1_order, 95.0)
    broker.data["positions"]["FETUSDT"]["markPrice"] = 95.0
    engine.reconcile()

    tr = engine.store.trades()[0]
    assert tr["tp_stage"] == 1
    assert tr["sl_ratchet_state"] == "BE_LOCKED"
    assert tr["sl_ratchet_price"] == pytest.approx(100.0)
    assert tr["tp_price"] == pytest.approx(90.0)

    # Simulate TP2 Limit fill (30%)
    tp2_order = broker.order("FETUSDT", tr["tp_id"])
    assert tp2_order is not None
    broker._fill(tp2_order, 90.0)
    broker.data["positions"]["FETUSDT"]["markPrice"] = 90.0
    engine.reconcile()

    tr = engine.store.trades()[0]
    assert tr["tp_stage"] == 2
    assert tr["sl_ratchet_state"] == "TP1_LOCKED"
    assert tr["sl_ratchet_price"] == pytest.approx(95.0)
    assert tr["tp_price"] == pytest.approx(85.0)

    # Price rebounds to TP1 (95.0) -> ratchet_tp1_stop closes final 20% in profit!
    broker.data["positions"]["FETUSDT"]["markPrice"] = 95.1
    broker.quote.return_value = {
        "bid": 95.0,
        "ask": 95.1,
        "bids": [[95.0, 1000.0]],
        "asks": [[95.1, 1000.0]],
    }
    engine.reconcile()  # cancels TP3 and sets auto_close_pending
    engine.reconcile()  # submits market close
    engine.reconcile()  # reconciles closed trade

    closed = engine.store.trades(False)[0]
    assert closed["status"] == "closed"
    assert closed["auto_close_reason"] == "ratchet_tp1_stop"
    assert closed["net_pnl"] > 50.0


def test_staged_tp_prevents_premature_trailing_tp_exit(tmp_path: Path) -> None:
    engine, broker = _make_engine(
        tmp_path,
        risk_based_sizing=True,
        enable_staged_tp=True,
        enable_trailing_tp=True,  # even if flag left True, staged TP suppresses 1.5/1.0 ATR callback
    )
    now = utc_now()
    sig = TradeSignal(
        event_id="staged_no_trail",
        source_id="staged_no_trail",
        symbol="AAVEUSDT",
        manifest_id=engine.manifest.identity,
        observed_at=now - timedelta(seconds=1),
        expires_at=now + timedelta(minutes=5),
        reference_price=100.0,
        atr=1.5,
        stop_loss=105.0,
        tp1=94.0,
        tp2=90.0,
        tp3=85.0,
        eligible=True,
    )
    assert engine._enter(sig, broker.account()) == "submitted"
    engine.reconcile()

    # Drop 2.0 ATR (-3.0 to 97.0) then bounce +1.2 ATR (to 98.8): old trailing_tp would exit early.
    broker.data["positions"]["AAVEUSDT"]["markPrice"] = 97.0
    engine.reconcile()
    broker.data["positions"]["AAVEUSDT"]["markPrice"] = 98.8
    engine.reconcile()

    tr = engine.store.trades(False)[0]
    assert tr["status"] == "open"
    assert not tr.get("auto_close_reason")


def test_execution_dashboard_loads_fibo_paper_manifest_progress(tmp_path: Path) -> None:
    settings = AppSettings(_env_file=None)
    settings.paths.data_dir = tmp_path
    settings.execution = ExecutionConfig(
        enabled=True,
        environment="simulation",
        signal_source="fibo_short",
        manifest_path=None,
    )
    store = execution_store(settings)
    root = Path(__file__).resolve().parents[3]
    manifest = fibo_paper_manifest(root, settings)
    store.set("manifest_id", manifest.identity)

    now = utc_now()
    start = now - timedelta(days=10)
    for at, eq in ((start, 10000.0), (now, 10500.0)):
        val = {
            "at": at.isoformat(),
            "wallet": eq,
            "equity": eq,
            "available": eq,
            "unrealized": 0.0,
            "peak": max(10000.0, eq),
            "drawdown": 0.0,
        }
        store.set("account", val)
        store.record("equity", val)
    store.signal(
        TradeSignal(
            source_id="sig_1",
            event_id="sig_1",
            manifest_id=manifest.identity,
            symbol="FETUSDT",
            observed_at=start + timedelta(hours=2),
            expires_at=start + timedelta(hours=2, minutes=10),
            reference_price=1.0,
            atr=0.02,
            eligible=True,
        )
    )

    result = dashboard(settings, "30d")
    assert result["progress"]["manifest_loaded"] is True
    assert result["progress"]["observed_days"] == pytest.approx(10.0, abs=0.2)
    assert result["progress"]["independent_events"] == 1
    assert result["setup"]["manifest_loaded"] is True
