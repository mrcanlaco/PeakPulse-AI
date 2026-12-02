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

    # Also verify 4-series NAV curve & diversification metrics
    nav_b = 10_000.0
    nav_mix = 10_000.0
    nav_a_10k = 10_000.0
    nav_c_10k = 10_000.0
    store2 = BlendedShadowStore(tmp_path / "nav_curve_test.sqlite3")
    for i, dl in enumerate(deltas):
        day = (base + timedelta(days=i)).strftime("%Y-%m-%d")
        nav_a_10k *= 1.0 + dl
        nav_b *= 1.0 + 0.5 * dl
        nav_c_10k *= 1.0 - dl
        # Blended with 50% A + 20% B + 30% C has lower volatility than weighted sum of vols
        nav_mix *= 1.0 + (0.5 * dl + 0.2 * 0.5 * dl - 0.3 * dl)
        store2.record_daily_nav(
            day,
            {"A_fibo": nav_a_10k, "B_pump": nav_b, "C_dikibagast": nav_c_10k, "BLENDED": nav_mix},
            base.isoformat(),
        )
    comp = store2.build_nav_comparison()
    assert len(comp["nav_curve"]) == len(deltas)
    assert comp["diversification"]["observed_days"] == len(deltas)
    assert comp["diversification"]["diversification_ratio"] is not None
    assert comp["diversification"]["diversification_ratio"] > 1.0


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
    assert out["base_equity"] == 10_000.0
    assert (tmp_path / "portfolio" / "snapshot.json").is_file()
    assert (tmp_path / "portfolio" / "blended_shadow.sqlite3").is_file()


def test_legacy_100_nav_migrates_idempotently_to_10000_usd(tmp_path: Path) -> None:
    """Existing SQLite state stored on 100-NAV base scales cleanly to $10,000 with identical % metrics."""
    from dao_vang.fibo_short.challenger_v427_shadow import ChallengerV427ShadowStore
    from dao_vang.pump_microcap.shadow_ledger import PumpMicrocapShadowStore

    now_iso = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc).isoformat()

    # 1. BlendedShadowStore migration (including daily_nav_series)
    b_store = BlendedShadowStore(tmp_path / "blended_shadow.sqlite3")
    legacy_blended = {
        "version": "blended_portfolio_shadow_v1",
        "orders_allowed": False,
        "started_at_utc": now_iso,
        "updated_at_utc": now_iso,
        "accounts": {
            "blended__standard_vip6": {
                "account_id": "blended__standard_vip6",
                "scenario_id": "standard_vip6",
                "started_at_utc": now_iso,
                "equity": 102.5,
                "peak_equity": 103.0,
                "max_dd_pct": 0.4854,
                "fees_pct": 0.05,
                "slippage_pct": 0.02,
                "funding_pct": 0.01,
                "positions": {
                    "p1": {
                        "id": "p1",
                        "symbol": "BTCUSDT",
                        "side": "LONG",
                        "entry_price": 100.0,
                        "mark_price": 105.0,
                        "qty": 0.2,
                        "rem": 1.0,
                        "realized_pnl": -0.02,
                        "fees": 0.01,
                        "slippage": 0.01,
                        "funding": 0.0,
                    }
                },
                "closed_trades": [{"id": "c1", "nav_pnl_pct": 2.5}],
                "attribution_pnl": {"fibo_short_v421": 2.5},
                "conflicts": [],
            }
        },
        "track_c_standalone": {},
    }
    b_store.save(legacy_blended, now_iso)
    b_store.record_daily_nav("2026-12-01", {"BLENDED": 100.0}, now_iso)
    loaded = b_store.load(now_iso)
    acc = loaded["accounts"]["blended__standard_vip6"]
    assert loaded["base_equity"] == 10_000.0
    assert acc["equity"] == 10_250.0
    assert acc["peak_equity"] == 10_300.0
    assert acc["positions"]["p1"]["qty"] == 20.0
    assert acc["closed_trades"][0]["pnl_usd"] == 250.0
    # Second load must be strictly idempotent (never scale twice)
    b_store.save(loaded, now_iso)
    loaded2 = b_store.load(now_iso)
    assert loaded2["accounts"]["blended__standard_vip6"]["equity"] == 10_250.0

    # 2. ChallengerV427ShadowStore & PumpMicrocapShadowStore migration
    ch_store = ChallengerV427ShadowStore(tmp_path / "ch.sqlite3")
    ch_store.save(
        {
            "version": "v4.0.27_shadow_challenger",
            "accounts": {
                "v427_def_tiered__standard_vip6": {
                    "account_id": "v427_def_tiered__standard_vip6",
                    "scenario_id": "standard_vip6",
                    "equity": 100.6605,
                    "peak_equity": 100.6605,
                    "max_dd_pct": 0.0,
                    "fees_pct": 0.01,
                    "slippage_pct": 0.01,
                    "positions": {},
                    "closed_trades": [{"id": "t1", "nav_pnl_pct": 0.6605}],
                }
            },
        },
        now_iso,
    )
    ch_sum = ch_store.read_summary()
    assert ch_sum is not None
    ch_vip = ch_sum["accounts"][0]
    assert ch_vip["initial_equity"] == 10_000.0
    assert ch_vip["equity"] == 10_066.05
    assert ch_vip["pnl_usd"] == 66.05
    assert abs(ch_vip["net_return_pct"] - 0.6605) < 1e-4

    pm_store = PumpMicrocapShadowStore(tmp_path / "pm.sqlite3")
    pm_store.save(
        {
            "version": "pump_microcap_shadow_v1",
            "accounts": {
                "pump_microcap_v1__standard_vip6": {
                    "account_id": "pump_microcap_v1__standard_vip6",
                    "scenario_id": "standard_vip6",
                    "equity": 99.6108,
                    "peak_equity": 100.0,
                    "max_dd_pct": 0.3892,
                    "fees_pct": 0.02,
                    "slippage_pct": 0.02,
                    "funding_pct": 0.0,
                    "positions": {},
                    "closed_trades": [],
                }
            },
        },
        now_iso,
    )
    pm_sum = pm_store.read_summary()
    assert pm_sum is not None
    pm_vip = pm_sum["accounts"][0]
    assert pm_vip["initial_equity"] == 10_000.0
    assert pm_vip["equity"] == 9_961.08
    assert pm_vip["pnl_usd"] == -38.92
    assert abs(pm_vip["net_return_pct"] - (-0.3892)) < 1e-4


def test_l1_l2_orderbook_impact_and_sqlite_summary(tmp_path: Path) -> None:
    from dao_vang.portfolio.shadow_ledger import compute_l2_orderbook_impact

    bids = [
        ["100.00", "10.0"],   # $1,000 at 100.00
        ["99.90", "20.0"],    # $1,998 at 99.90
        ["99.70", "50.0"],    # $4,985 at 99.70
    ]
    asks = [
        ["100.04", "15.0"],
        ["100.10", "40.0"],
    ]
    probe = compute_l2_orderbook_impact(
        bids,
        asks,
        side="SHORT",
        notional_10k_usd=1000.0,
        notional_50k_usd=5000.0,
        quote_latency_ms=42.5,
    )
    assert probe is not None
    assert probe["spread_bps"] > 0
    assert probe["l2_impact_10k_bps"] == 0.0  # Fully filled on top bid ($1,000)
    assert probe["l2_impact_50k_bps"] > 10.0  # Walks through 99.90 and 99.70
    assert probe["depth_50bps_usd"] > 7000.0
    assert probe["depth_exhausted_50k"] is False

    store = BlendedShadowStore(tmp_path / "micro.sqlite3")
    now_iso = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc).isoformat()
    store.record_l1_l2_sample(
        recorded_at_utc=now_iso,
        symbol="ETHUSDT",
        side="SHORT",
        tracks="A+B",
        probe=probe,
    )
    ms = store.summarize_microstructure()
    assert ms["samples"] == 1
    assert ms["median_l2_impact_10k_bps"] == 0.0
    assert ms["median_l2_impact_50k_bps"] > 10.0
    assert ms["latest"]["symbol"] == "ETHUSDT"
    assert ms["latest"]["tracks"] == "A+B"
