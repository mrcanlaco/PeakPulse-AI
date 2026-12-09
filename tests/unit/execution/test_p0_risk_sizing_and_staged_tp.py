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


def test_staged_tp_50_30_20_leaves_zero_dust_on_ieee754_edge_quantities(tmp_path: Path) -> None:
    """Reproduces exact VPS AAVEUSDT (7.6, step=0.1) and BCHUSDT (3.347, step=0.001) cases."""
    from dao_vang.execution.binance_api import format_to_step
    from dao_vang.execution.contracts import floor_step

    # IEEE-754 floor_step tolerance snaps 1.5999999999999996 -> 1.6 while keeping true floor 1.599 -> 1.5
    assert floor_step(7.6 - 3.8 - 2.2, "0.1") == 1.6
    assert format_to_step(7.6 - 3.8 - 2.2, "0.1") == "1.6"
    assert floor_step(3.347 - 1.673 - 1.004, "0.001") == 0.67
    assert format_to_step(3.347 - 1.673 - 1.004, "0.001") == "0.670"
    assert floor_step(1.599, "0.1") == 1.5

    engine, broker = _make_engine(tmp_path, risk_based_sizing=True, enable_staged_tp=True)
    aave_rules = {**RULES, "step_size": "0.1", "market_step": "0.1", "min_qty": 0.1, "market_min_qty": 0.1}
    broker.get_symbol_rules = Mock(return_value=aave_rules)
    broker.quote = Mock(return_value={"bid": 93.06, "ask": 93.07, "bids": [[93.06, 1000.0]], "asks": [[93.07, 1000.0]]})

    now = utc_now()
    sig = TradeSignal(
        event_id="aave_dust_test",
        source_id="aave_dust_test",
        symbol="AAVEUSDT",
        manifest_id=engine.manifest.identity,
        observed_at=now - timedelta(seconds=1),
        expires_at=now + timedelta(minutes=5),
        reference_price=92.9,
        atr=2.15285714,
        stop_loss=98.0865,
        tp1=85.10,
        tp2=81.27,
        tp3=76.41,
        eligible=True,
    )
    assert engine._enter(sig, broker.account()) == "submitted"
    engine.reconcile()
    tr0 = engine.store.trades(False)[0]
    plan = tr0["staged_tp_plan"]
    assert len(plan) == 3
    # Exact sum of TP1 + TP2 + TP3 MUST equal filled_qty with zero dust
    assert sum(leg["qty"] for leg in plan) == pytest.approx(tr0["filled_qty"], abs=1e-12)

    # Walk price through TP1 -> TP2 -> TP3 and confirm trade closes cleanly without pause
    for px in (85.0, 81.2, 76.3):
        broker.quote = Mock(return_value={"bid": px, "ask": px, "bids": [[px, 1000.0]], "asks": [[px, 1000.0]]})
        for o in list(broker.data["orders"].values()):
            if o["status"] == "NEW" and float(o["price"]) >= px:
                broker._fill(o, float(o["price"]))
        broker.save()
        engine.reconcile()

    tr_final = engine.store.trades(False)[0]
    assert tr_final["status"] == "closed"
    assert broker.data["positions"] == {}
    assert not engine.store.get("pause", {}).get("paused")


def test_legacy_final_tp_dust_self_heals_while_real_mismatch_still_pauses(tmp_path: Path) -> None:
    engine, broker = _make_engine(tmp_path, risk_based_sizing=True, enable_staged_tp=True)
    aave_rules = {**RULES, "step_size": "0.1", "market_step": "0.1", "min_qty": 0.1, "market_min_qty": 0.1}
    broker.get_symbol_rules = Mock(return_value=aave_rules)
    broker.quote = Mock(return_value={"bid": 75.5, "ask": 75.5, "bids": [[75.5, 1000.0]], "asks": [[75.5, 1000.0]]})

    # Seed legacy stuck trade: entry 7.6 filled, TP1(3.8)+TP2(2.2)+TP3(1.5)=7.5 filled, 0.1 dust remains
    broker.data["orders"]["dv-e-legacy"] = {
        "symbol": "AAVEUSDT",
        "clientOrderId": "dv-e-legacy",
        "orderId": "dv-e-legacy",
        "status": "FILLED",
        "side": "SELL",
        "origQty": "7.6",
        "executedQty": "7.6",
        "price": "93.06",
        "reduceOnly": False,
    }
    broker.data["fills"]["dv-e-legacy"] = [{"id": "dv-e-legacy", "qty": "7.6", "price": "93.06", "commission": "0.35", "commissionAsset": "USDT", "time": 1_796_342_537_954}]
    broker.data["positions"]["AAVEUSDT"] = {
        "symbol": "AAVEUSDT",
        "positionAmt": -0.09999999999999964,
        "entryPrice": 93.06,
        "markPrice": 75.5,
        "opened_at": 1_796_342_537_954,
        "positionSide": "BOTH",
    }
    broker.data["orders"]["dv-t-legacy-3"] = {
        "symbol": "AAVEUSDT",
        "clientOrderId": "dv-t-legacy-3",
        "orderId": "dv-t-legacy-3",
        "status": "FILLED",
        "side": "BUY",
        "origQty": "1.5",
        "executedQty": "1.5",
        "price": "76.41",
        "reduceOnly": True,
    }
    broker.data["fills"]["dv-t-legacy-3"] = [{"id": "dv-t-legacy-3", "qty": "1.5", "price": "76.41", "commission": "0.05", "commissionAsset": "USDT", "time": 1_796_424_509_727}]
    broker.save()
    engine.store.trade(
        {
            "id": "legacy_aave_trade_000001",
            "symbol": "AAVEUSDT",
            "status": "open",
            "entry_id": "dv-e-legacy",
            "entry_price": 93.06,
            "entry_time_ms": 1_796_342_537_954,
            "filled_qty": 7.6,
            "requested_qty": 7.6,
            "entry_fee": 0.35,
            "exit_fee": 0.30,
            "exit_fills": {
                "dv-t-legacy-1": {"id": "dv-t-legacy-1", "qty": "3.8", "price": "85.10", "commission": "0.16", "time": 1_796_415_853_370},
                "dv-t-legacy-2": {"id": "dv-t-legacy-2", "qty": "2.2", "price": "81.27", "commission": "0.09", "time": 1_796_424_399_649},
            },
            "funding": 0.0,
            "target": 30.0,
            "rules": aave_rules,
            "signal": {"atr": 2.15, "tp1": 85.1, "tp2": 81.27, "tp3": 76.41},
            "staged_tp_plan": [
                {"name": "tp1", "price": 85.1, "qty": 3.8},
                {"name": "tp2", "price": 81.27, "qty": 2.2},
                {"name": "tp3", "price": 76.41, "qty": 1.5},
            ],
            "tp_stage": 2,
            "tp_id": "dv-t-legacy-3",
            "tp_price": 76.41,
            "tp_revision": 3,
        }
    )

    engine.reconcile()
    engine.reconcile()
    tr = engine.store.trades(False)[0]
    assert tr["status"] == "closed"
    assert tr["auto_close_reason"] == "staged_tp_dust_cleanup"
    assert broker.data["positions"] == {}
    assert not engine.store.get("pause", {}).get("paused")

    # Non-dust remainder (1.0 >> 1.5 * 0.1) MUST still fail closed with reconciliation_required
    broker.data["orders"]["dv-e-bad"] = {**broker.data["orders"]["dv-e-legacy"], "symbol": "SOLUSDT", "clientOrderId": "dv-e-bad", "orderId": "dv-e-bad", "origQty": "5.0", "executedQty": "5.0"}
    broker.data["fills"]["dv-e-bad"] = [{"id": "dv-e-bad", "qty": "5.0", "price": "100.0", "commission": "0.2", "commissionAsset": "USDT", "time": 1_796_342_537_954}]
    broker.data["positions"]["SOLUSDT"] = {"symbol": "SOLUSDT", "positionAmt": -1.0, "entryPrice": 100.0, "markPrice": 90.0, "opened_at": 1_796_342_537_954, "positionSide": "BOTH"}
    broker.data["orders"]["dv-t-bad-3"] = {**broker.data["orders"]["dv-t-legacy-3"], "symbol": "SOLUSDT", "clientOrderId": "dv-t-bad-3", "orderId": "dv-t-bad-3", "origQty": "1.0", "executedQty": "1.0"}
    broker.data["fills"]["dv-t-bad-3"] = [{"id": "dv-t-bad-3", "qty": "1.0", "price": "85.0", "commission": "0.04", "commissionAsset": "USDT", "time": 1_796_424_509_727}]
    broker.save()
    engine.store.trade(
        {
            "id": "bad_sol_trade_000002",
            "symbol": "SOLUSDT",
            "status": "open",
            "entry_id": "dv-e-bad",
            "entry_price": 100.0,
            "entry_time_ms": 1_796_342_537_954,
            "filled_qty": 5.0,
            "requested_qty": 5.0,
            "entry_fee": 0.2,
            "exit_fee": 0.1,
            "exit_fills": {
                "dv-t-bad-1": {"id": "dv-t-bad-1", "qty": "2.0", "price": "95.0", "commission": "0.05", "time": 1_796_415_853_370},
                "dv-t-bad-2": {"id": "dv-t-bad-2", "qty": "1.0", "price": "90.0", "commission": "0.05", "time": 1_796_424_399_649},
            },
            "funding": 0.0,
            "target": 30.0,
            "rules": aave_rules,
            "signal": {"atr": 2.0, "tp1": 95.0, "tp2": 90.0, "tp3": 85.0},
            "staged_tp_plan": [{"name": "tp1", "price": 95.0, "qty": 2.0}, {"name": "tp2", "price": 90.0, "qty": 1.0}, {"name": "tp3", "price": 85.0, "qty": 1.0}],
            "tp_stage": 2,
            "tp_id": "dv-t-bad-3",
            "tp_price": 85.0,
            "tp_revision": 3,
        }
    )
    engine.reconcile()
    assert engine.store.get("pause", {}).get("paused") is True
    assert engine.store.get("pause", {}).get("reason") == "reconciliation_required"


def test_k3_strong_bear_mode_a2_c1_c2_in_execution_engine(tmp_path: Path) -> None:
    engine, broker = _make_engine(tmp_path, risk_based_sizing=True, enable_staged_tp=True)
    engine.settings.adaptive_regime_sizing = True
    engine.settings.max_open_positions = 5
    now = utc_now()

    def _sig(
        sym: str,
        *,
        btc_weak: bool = True,
        ewmac_d1: float | None = -0.2,
        atr_ratio: float | None = None,
    ) -> TradeSignal:
        return TradeSignal(
            event_id=f"k3_{sym}_{ewmac_d1}_{atr_ratio}",
            source_id=f"k3_{sym}",
            symbol=sym,
            manifest_id=engine.manifest.identity,
            observed_at=now - timedelta(seconds=1),
            expires_at=now + timedelta(minutes=5),
            reference_price=100.0,
            atr=1.5,
            stop_loss=106.0,
            tp1=92.0,
            tp2=88.0,
            tp3=84.0,
            btc_weak=btc_weak,
            btc_ewmac_d1=ewmac_d1,
            btc_atr_ratio=atr_ratio,
            matched_policies=["sniper_risk", "elite_sniper_risk"],
            eligible=True,
        )

    # A2: 2.5x ATR blocked in Normal (ewmac_d1=-0.2), ALLOWED in Strong Bear (ewmac_d1=-1.8), 3.2x still blocked
    assert engine._enter(_sig("SOLUSDT", ewmac_d1=-0.2, atr_ratio=2.5), broker.account()) == "btc_atr_shock_pause"
    assert engine._enter(_sig("SOLUSDT", ewmac_d1=-1.8, atr_ratio=3.2), broker.account()) == "btc_atr_shock_pause"
    assert engine._enter(_sig("SOLUSDT", ewmac_d1=-1.8, atr_ratio=2.5), broker.account()) == "submitted"

    # Seed 4 more open at-risk positions (total 5 at-risk)
    for sym in ("ADAUSDT", "AVAXUSDT", "SUIUSDT", "LINKUSDT"):
        assert engine._enter(_sig(sym, ewmac_d1=-0.2, atr_ratio=1.5), broker.account()) == "submitted"
    assert len(engine.store.trades()) == 5

    # Normal regime with 5 at-risk: 6th MUST be blocked by position_limit
    assert engine._enter(_sig("DOTUSDT", ewmac_d1=-0.2, atr_ratio=1.5), broker.account()) == "position_limit"

    # C2: Strong Bear (+2 slots -> 7 at-risk) admits 6th and 7th, then blocks 8th
    assert engine._enter(_sig("DOTUSDT", ewmac_d1=-2.0, atr_ratio=2.5), broker.account()) == "submitted"
    assert engine._enter(_sig("NEARUSDT", ewmac_d1=-2.0, atr_ratio=2.5), broker.account()) == "submitted"
    assert engine._enter(_sig("APTUSDT", ewmac_d1=-2.0, atr_ratio=2.5), broker.account()) == "position_limit"

    # C1: Lock one open trade at breakeven (sl_ratchet_price == entry_price) -> releases 1 risk slot -> APTUSDT enters!
    t0 = engine.store.trades()[0]
    t0["entry_price"] = 100.0
    t0["sl_ratchet_price"] = 100.0
    t0["sl_ratchet_state"] = "BE_LOCKED"
    engine.store.trade(t0)
    assert engine._enter(_sig("APTUSDT", ewmac_d1=-2.0, atr_ratio=2.5), broker.account()) == "submitted"
    assert len(engine.store.trades()) == 8


def test_fibo_short_signals_candle_source_id_and_h1c_sl25_parity(tmp_path: Path) -> None:
    """Verifies Fix #1 (LTCUSDT re-evaluation on next H1 candle when funding turns >= 0) & H1c SL<=25%."""
    import json
    from datetime import datetime, timezone

    from dao_vang.execution.sources import fibo_short_signals

    engine, broker = _make_engine(tmp_path, risk_based_sizing=True, enable_staged_tp=True)
    engine.settings.adaptive_regime_sizing = True
    engine.settings.require_nonnegative_funding = True
    engine.settings.signal_ttl_seconds = 900
    engine.app_settings.fibo_trend_short.telegram_allowed_policies = ["sniper_risk", "elite_sniper_risk"]

    snap_dir = tmp_path / "fibo_trend_short"
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap_path = snap_dir / "snapshot.json"

    def _write_snap(candle_vn: str, now_utc, *, fr: float, sl_m6: float, sl_within_cap: bool, policies: list[str]) -> None:
        payload = {
            "status": "ok",
            "updated_at": now_utc.isoformat(),
            "btc_context": {"by_tf": {"1d": {"ewmac_16_64": -4.5, "btc_weak": True}, "4h": {"ewmac_16_64": -3.0, "btc_weak": True}}},
            "btc_atr_shock": {"atr_ratio": 2.65},
            "items": [
                {
                    "id": "fibo_d60cf96661d3",
                    "symbol": "LTCUSDT",
                    "higher_timeframe": "4h",
                    "stage": "FIRED_CONFIRMED_SHORT",
                    "score": 68.0,
                    "signal_time": candle_vn,
                    "current_price": 100.0,
                    "eligible_milestones": ["m1_f1a_pump50", "m6_f4_expanded", "m6_f4_sniper", "m6_f4_elite_sniper"],
                    "matched_policies": policies,
                    "wave": {
                        "prior_pump_pct": 0.25,
                        "impulse_drop_pct": 0.10,
                        "impulse_ker": 0.70,
                        "swing_high_time": "2026-12-05 11:00",
                        "impulse_low_time": "2026-12-05 19:00",
                        "btc_weak": True,
                    },
                    "h1_confirmation": {
                        "confirmed": True,
                        "candle_time": candle_vn,
                        "no_gain_1h": True,
                        "cond2_break_prev_low": True,
                        "max_pullback_fibo_ratio": 0.618,
                    },
                    "trade_setup": {
                        "entry_price": 100.0,
                        "sl_m6": sl_m6,
                        "tp1": 86.0,
                        "tp2": 78.0,
                        "tp3": 70.0,
                        "atr_1h": 1.8,
                        "sl_within_cap": sl_within_cap,
                    },
                    "alpha_layers": {
                        "btc_weak": True,
                        "pit_top50_rank": 25,
                        "wick_p90_pct": 0.9,
                        "funding_rate": fr,
                    },
                }
            ],
        }
        snap_path.write_text(json.dumps(payload), encoding="utf-8")

    # 1. First H1 candle (11:00 VN -> closes 12:00 VN = 05:00 UTC) has negative funding -> rejected
    t1 = utc_now().replace(minute=0, second=0, microsecond=0) - timedelta(hours=3)
    candle1_vn = (t1 - timedelta(hours=1) + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M")
    _write_snap(candle1_vn, t1 + timedelta(minutes=2), fr=-0.00012, sl_m6=116.0, sl_within_cap=False, policies=[])
    sigs1 = list(fibo_short_signals(tmp_path, engine.manifest, engine.app_settings, now=t1 + timedelta(minutes=2)))
    assert len(sigs1) == 1
    assert sigs1[0].eligible is True  # H1c admitted 16% SL from eligible_milestones
    engine.store.signal(sigs1[0])
    # Mark rejected by G2 negative funding (just like live VPS at 05:00 UTC)
    engine.store.finish_signal(sigs1[0].source_id, "negative_funding_short_squeeze_guard")

    # 2. Next H1 candle (now): funding turned positive -> MUST get a fresh source_id and ENTER!
    t2 = utc_now()
    obs2 = t2.replace(minute=0, second=0, microsecond=0)
    if (t2 - obs2).total_seconds() >= 840:
        obs2 = t2 - timedelta(seconds=10)
    candle2_vn = (obs2 - timedelta(hours=1) + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M")
    # Recompute exact observed_at for candle2_vn
    obs2_exact = datetime.strptime(candle2_vn, "%Y-%m-%d %H:%M").replace(tzinfo=timezone(timedelta(hours=7))).astimezone(timezone.utc) + timedelta(hours=1)
    _write_snap(candle2_vn, obs2_exact + timedelta(seconds=30), fr=0.000025, sl_m6=116.0, sl_within_cap=False, policies=[])
    sigs2 = list(fibo_short_signals(tmp_path, engine.manifest, engine.app_settings, now=obs2_exact + timedelta(seconds=30)))
    assert len(sigs2) == 1
    assert sigs2[0].source_id != sigs1[0].source_id
    assert sigs2[0].event_id == sigs1[0].event_id == "fibo_d60cf96661d3"
    engine.store.signal(sigs2[0])
    pending = engine.store.pending()
    assert len(pending) == 1

    # Verify ExecutionEngine scales notional down for 16% SL (~$50 / 16.1% ~= $310)
    sig2_live = TradeSignal.model_validate(
        {**pending[0], "observed_at": (utc_now() - timedelta(seconds=5)).isoformat(), "expires_at": (utc_now() + timedelta(minutes=5)).isoformat()}
    )
    assert engine._enter(sig2_live, broker.account()) == "submitted"
    tr = engine.store.trades()[0]
    assert tr["requested_qty"] * 100.0 < 350.0  # Risk-sized down to ~$310 so 16% SL = ~$50 (0.5% NAV)

    # 3. Same wave on a 3rd H1 candle MUST be blocked by event_already_attempted (never enters twice!)
    sig3_live = sig2_live.model_copy(update={"source_id": f"{sig2_live.event_id}:9999999999"})
    assert engine._enter(sig3_live, broker.account()) == "event_already_attempted"

    # 4. Extreme SL = 28% (> 25% cap) MUST remain ineligible
    _write_snap(candle2_vn, obs2_exact + timedelta(seconds=30), fr=0.0001, sl_m6=128.0, sl_within_cap=False, policies=[])
    sigs_28 = list(fibo_short_signals(tmp_path, engine.manifest, engine.app_settings, now=obs2_exact + timedelta(seconds=30)))
    assert len(sigs_28) == 1 and sigs_28[0].eligible is False
    assert "invalid_sl_tp_ladder" in sigs_28[0].reasons


def test_fibo_sl_not_cut_early_by_legacy_atr_stop(tmp_path: Path) -> None:
    """Fibo trades carrying signal.stop_loss (Fibo 0.886) must not be prematurely cut by legacy 3x 1H ATR."""
    engine, broker = _make_engine(tmp_path, risk_based_sizing=True, enable_staged_tp=True)
    base_trade = {
        "id": "t_fibo_sl_guard",
        "symbol": "SUIUSDT",
        "status": "open",
        "entry_price": 100.0,
        "entry_time_ms": int(utc_now().timestamp() * 1000),
        "effective_sl_max_loss_usdt": 50.0,
        "rules": dict(RULES),
        "signal": {"atr": 1.0, "stop_loss": 108.0},
    }
    # Price moves +3.5% (> 3 * ATR = 3.0) with loss $21 < $50, still well below Fibo SL 108.0 -> MUST stay open
    assert engine._check_risk_exits(dict(base_trade), {"markPrice": 103.5}, None, 6.0) is False

    # Price crosses Fibo SL 108.0 -> MUST close with stop_loss_fibo_*
    trade_hit = dict(base_trade)
    assert engine._check_risk_exits(trade_hit, {"markPrice": 108.1}, None, 6.0) is True
    assert str(trade_hit.get("auto_close_reason") or "").startswith("stop_loss_fibo_")

    # Legacy trade WITHOUT signal.stop_loss -> fallback 3x ATR stop MUST still trigger at +3.5%
    legacy_trade = {**base_trade, "id": "t_legacy_atr", "signal": {"atr": 1.0}}
    assert engine._check_risk_exits(legacy_trade, {"markPrice": 103.5}, None, 6.0) is True
    assert str(legacy_trade.get("auto_close_reason") or "").startswith("stop_loss_atr_")
