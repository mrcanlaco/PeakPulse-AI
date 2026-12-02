"""Unit tests for BlendedShadowStore: signal_exit, price_ladder, attribution, correlation, and service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from dao_vang.config.settings import AppSettings
from dao_vang.portfolio.service import run_portfolio_cycle
from dao_vang.portfolio.shadow_ledger import BlendedShadowStore, update_blended_shadow
from dao_vang.strategies.base import StrategyIntent, TakeProfitLeg
from dao_vang.strategies.registry import load_strategies_manifest


def test_blended_shadow_lifecycle_signal_exit_and_attribution(tmp_path: Path) -> None:
    manifest = load_strategies_manifest()
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)

    # Open Track C LONG on BTCUSDT at 100.0
    enter_c = StrategyIntent(
        intent_id="dikibagast_ema_rsi_1h|BTCUSDT|ENTER_LONG|2026120110",
        strategy_id="dikibagast_ema_rsi_1h",
        symbol="BTCUSDT",
        side="LONG",
        action="ENTER",
        signal_time_utc=t0,
        reference_price=100.0,
        conviction=0.75,
        stop_loss=75.0,
        exit_mode="signal_exit",
        max_notional_pct=20.0,
    )
    # Open Track A SHORT on SOLUSDT at 200.0 with TP1=190, TP2=180
    enter_a = StrategyIntent(
        intent_id="fibo_short_v421|SOLUSDT|1",
        strategy_id="fibo_short_v421",
        symbol="SOLUSDT",
        side="SHORT",
        action="ENTER",
        signal_time_utc=t0,
        reference_price=200.0,
        conviction=0.80,
        stop_loss=210.0,
        exit_mode="price_ladder",
        tp_legs=(
            TakeProfitLeg(price=190.0, fraction=0.50, ratchet_sl_to=200.0),
            TakeProfitLeg(price=180.0, fraction=0.50),
        ),
        horizon_hours=72,
    )

    s1 = update_blended_shadow(
        storage_dir=tmp_path,
        manifest=manifest,
        intents=[enter_c, enter_a],
        live_prices={"BTCUSDT": 100.0, "SOLUSDT": 200.0},
        now=t0,
        fetch_funding=False,
    )
    assert s1["orders_allowed"] is False
    vip1 = next(a for a in s1["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip1["open_positions_count"] == 2

    # Next hour: BTC rallies to 110 (+10%) with Track C EXIT_LONG; SOL drops to 179 (hits TP1 + TP2)
    t1 = t0 + timedelta(hours=1)
    exit_c = StrategyIntent(
        intent_id="dikibagast_ema_rsi_1h|BTCUSDT|EXIT_LONG|2026120111",
        strategy_id="dikibagast_ema_rsi_1h",
        symbol="BTCUSDT",
        side="LONG",
        action="EXIT",
        signal_time_utc=t1,
        reference_price=110.0,
        conviction=1.0,
        stop_loss=None,
        exit_mode="signal_exit",
    )
    s2 = update_blended_shadow(
        storage_dir=tmp_path,
        manifest=manifest,
        intents=[exit_c],
        live_prices={"BTCUSDT": 110.0, "SOLUSDT": 179.0},
        now=t1,
        fetch_funding=False,
    )
    vip2 = next(a for a in s2["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip2["open_positions_count"] == 0
    assert vip2["closed_trades_count"] == 2
    assert vip2["net_return_pct"] > 0.0
    assert vip2["attribution_pnl"]["dikibagast_ema_rsi_1h"] > 0.0
    assert vip2["attribution_pnl"]["fibo_short_v421"] > 0.0


def test_correlation_matrix_requires_min_14_days_then_computes_pearson(tmp_path: Path) -> None:
    store = BlendedShadowStore(tmp_path / "blended_shadow.sqlite3")
    base = datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc)

    # Fewer than 14 return days -> ready=False, cells are None
    for d in range(10):
        day = (base + timedelta(days=d)).strftime("%Y-%m-%d")
        store.record_daily_nav(day, {"A_fibo": 100.0 + d, "C_dikibagast": 100.0 - 0.5 * d}, base.isoformat())
    c_early = store.compute_correlation_matrix()
    assert c_early["ready"] is False
    assert c_early["matrix"]["A_fibo"]["C_dikibagast"] is None

    # 16 days with opposite daily moves -> Pearson correlation close to -1.0
    nav_a = 100.0
    nav_c = 100.0
    deltas = [0.01, -0.005, 0.02, -0.01, 0.015, -0.008, 0.012, -0.004, 0.018, -0.012, 0.009, -0.006, 0.014, -0.007, 0.011, -0.003]
    for i, dl in enumerate(deltas):
        day = (base + timedelta(days=i)).strftime("%Y-%m-%d")
        nav_a *= 1.0 + dl
        nav_c *= 1.0 - dl
        store.record_daily_nav(day, {"A_fibo": nav_a, "C_dikibagast": nav_c}, base.isoformat())

    c_ready = store.compute_correlation_matrix()
    assert c_ready["ready"] is True
    assert c_ready["matrix"]["A_fibo"]["C_dikibagast"] is not None
    assert c_ready["matrix"]["A_fibo"]["C_dikibagast"] < -0.99


def test_run_portfolio_cycle_writes_atomic_snapshot(tmp_path: Path) -> None:
    settings = AppSettings.model_validate({"paths": {"data_dir": str(tmp_path)}})
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
    out = run_portfolio_cycle(
        settings,
        now=now,
        fibo_snapshot={"items": []},
        pump_snapshot={"items": []},
        klines_1h_override={"BTCUSDT": [], "ETHUSDT": []},
        live_prices_override={"BTCUSDT": 95_000.0, "ETHUSDT": 3_400.0},
    )
    assert out["status"] == "ok"
    assert out["orders_allowed"] is False
    assert (tmp_path / "portfolio" / "snapshot.json").is_file()
    assert (tmp_path / "portfolio" / "blended_shadow.sqlite3").is_file()
