from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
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
from dao_vang.execution.sources import fibo_short_signals
from dao_vang.fibo_short.adaptive_policy_v427 import (
    AdaptivePolicyConfig,
    evaluate_adaptive_signal,
)
from dao_vang.fibo_short.challenger_v427_shadow import (
    ChallengerV427ShadowStore,
    update_challenger_v427_shadow,
)
from dao_vang.fibo_short.scanner_lane import (
    _compute_btc_weak_context,
    fetch_all_funding_rates,
)
from dao_vang.web.execution_dashboard import dashboard as execution_dashboard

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
    require_nonnegative_funding: bool = True,
    entry_order_mode: str = "market",
    entry_limit_offset_bps: float = 10.0,
    entry_limit_ttl_seconds: int = 120,
    quote_override: dict | None = None,
) -> tuple[AppSettings, ExecutionEngine, PaperBroker]:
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
        require_nonnegative_funding=require_nonnegative_funding,
        entry_order_mode=entry_order_mode,  # type: ignore[arg-type]
        entry_limit_offset_bps=entry_limit_offset_bps,
        entry_limit_ttl_seconds=entry_limit_ttl_seconds,
        enable_trailing_tp=False,
    )
    engine = ExecutionEngine(settings, tmp_path / "scanner.duckdb")
    broker = PaperBroker(settings.execution, engine.store)
    default_quote = {
        "bid": 100.0,
        "ask": 100.04,
        "bids": [[100.0, 2.0], [99.95, 5.0], [99.90, 50.0]],
        "asks": [[100.04, 100.0]],
    }
    broker.quote = Mock(return_value=quote_override or default_quote)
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
    return settings, engine, broker


def _make_signal(
    engine: ExecutionEngine,
    *,
    event_id: str,
    symbol: str = "NEARUSDT",
    funding_rate: float | None = 0.0001,
    btc_weak: bool = True,
    pit_rank: int = 10,
    pit_wick_p90_pct: float = 1.6,
) -> TradeSignal:
    now = utc_now()
    return TradeSignal(
        event_id=event_id,
        source_id=event_id,
        symbol=symbol,
        manifest_id=engine.manifest.identity,
        observed_at=now - timedelta(seconds=1),
        expires_at=now + timedelta(minutes=5),
        reference_price=100.05,
        atr=1.5,
        stop_loss=104.5,
        tp1=95.0,
        tp2=90.0,
        tp3=85.0,
        higher_timeframe="1d",
        score=82.0,
        wave_key=f"{symbol}:1d:w1",
        btc_weak=btc_weak,
        pit_rank=pit_rank,
        pit_wick_p90_pct=pit_wick_p90_pct,
        funding_rate=funding_rate,
        matched_policies=["sniper_risk", "elite_sniper_risk"],
        eligible=True,
    )


# ---------------------------------------------------------------------------
# Priority 0: Real btc_weak + alpha_layers PIT metadata & funding wiring
# ---------------------------------------------------------------------------
def test_p0_btc_weak_context_and_sources_wiring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _fake_klines(symbol: str, interval: str, **kwargs):
        assert symbol == "BTCUSDT"
        if interval == "4h":
            # Strictly declining closes -> negative ewmac_16_64 -> btc_weak=True
            closes = [100_000.0 - i * 350.0 for i in range(90)]
        else:
            # Strictly rising closes -> positive ewmac_16_64 -> btc_weak=False
            closes = [60_000.0 + i * 350.0 for i in range(90)]
        return [{"close": c, "close_time": 1_700_000_000_000 + i * 1000} for i, c in enumerate(closes)]

    monkeypatch.setattr("dao_vang.fibo_short.scanner_lane.fetch_closed_klines", _fake_klines)
    ctx = _compute_btc_weak_context("https://fapi.binance.com", ["4h", "1d"])
    assert ctx["by_tf"]["4h"]["btc_weak"] is True
    assert ctx["by_tf"]["4h"]["ewmac_16_64"] <= 0.0
    assert ctx["by_tf"]["1d"]["btc_weak"] is False
    assert ctx["by_tf"]["1d"]["ewmac_16_64"] > 0.0

    # Verify sources.fibo_short_signals() extracts alpha_layers + btc_context fallback + funding_rate
    now = utc_now()
    snap_dir = tmp_path / "fibo_trend_short"
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap_payload = {
        "status": "ok",
        "updated_at": now.isoformat(),
        "btc_context": ctx,
        "items": [
            {
                "id": "NEARUSDT_4h_test",
                "symbol": "NEARUSDT",
                "higher_timeframe": "4h",
                "stage": "FIRED_CONFIRMED_SHORT",
                "score": 84.0,
                "signal_time": now.isoformat(),
                "matched_policies": ["sniper_risk", "elite_sniper_risk"],
                "h1_confirmation": {
                    "confirmed": True,
                    "candle_time": (now - timedelta(hours=1, seconds=30)).isoformat(),
                    "no_gain_1h": True,
                    "cond2_break_prev_low": True,
                    "max_pullback_fibo_ratio": 0.618,
                },
                "wave": {
                    "prior_pump_pct": 0.12,
                    "impulse_drop_pct": 0.09,
                    "impulse_ker": 0.68,
                    "swing_high_time": "2026-11-28 00:00",
                    "impulse_low_time": "2026-11-29 00:00",
                },
                "trade_setup": {
                    "entry_price": 5.0,
                    "sl_m6": 5.25,
                    "tp1": 4.70,
                    "tp2": 4.45,
                    "tp3": 4.20,
                    "atr_1h": 0.08,
                },
                "alpha_layers": {
                    "pit_top50_rank": 12,
                    "wick_p90_pct": 1.75,
                    "funding_rate": 0.00012,
                },
            }
        ],
    }
    (snap_dir / "snapshot.json").write_text(json.dumps(snap_payload), encoding="utf-8")

    settings = AppSettings(_env_file=None)
    settings.paths.data_dir = tmp_path
    manifest = StrategyManifest(
        frozen_at=now - timedelta(days=1),
        model_id="fibo_v427_test",
        label_version="v4_0_27",
        threshold=0.5,
        files={"test": "hash"},
        policy=policy_contract(settings.execution),
    )
    signals = list(fibo_short_signals(tmp_path, manifest, settings, now=now))
    assert len(signals) == 1
    sig = signals[0]
    assert sig.eligible is True
    assert sig.btc_weak is True  # pulled from btc_context.by_tf["4h"]
    assert sig.pit_rank == 12
    assert sig.pit_wick_p90_pct == pytest.approx(1.75)
    assert sig.funding_rate == pytest.approx(0.00012)


# ---------------------------------------------------------------------------
# Priority 1: G2 Negative Funding Crowding Guard
# ---------------------------------------------------------------------------
def test_p1_g2_negative_funding_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = AdaptivePolicyConfig(require_nonnegative_funding=True)
    dec_neg = evaluate_adaptive_signal(
        btc_weak=True,
        matched_policies=["sniper_risk", "elite_sniper_risk"],
        pit_rank=5,
        pit_wick_p90_pct=1.4,
        funding_rate=-0.00015,
        config=cfg,
    )
    assert dec_neg.allowed is False
    assert dec_neg.reason == "negative_funding_short_squeeze_guard"

    dec_zero = evaluate_adaptive_signal(
        btc_weak=True,
        matched_policies=["sniper_risk"],
        pit_rank=5,
        pit_wick_p90_pct=1.4,
        funding_rate=0.0,
        config=cfg,
    )
    assert dec_zero.allowed is True

    _, engine, broker = _make_engine(tmp_path, require_nonnegative_funding=True)
    sig_neg = _make_signal(engine, event_id="e_neg", funding_rate=-0.00025)
    assert engine._enter(sig_neg, broker.account()) == "negative_funding_short_squeeze_guard"

    sig_pos = _make_signal(engine, event_id="e_pos", funding_rate=0.0001)
    assert engine._enter(sig_pos, broker.account()) == "submitted"

    # Also verify fetch_all_funding_rates parses Binance /fapi/v1/premiumIndex
    mock_resp = Mock()
    mock_resp.raise_for_status = Mock()
    mock_resp.json = Mock(
        return_value=[
            {"symbol": "NEARUSDT", "lastFundingRate": "-0.00018000"},
            {"symbol": "SOLUSDT", "lastFundingRate": "0.00010000"},
        ]
    )
    monkeypatch.setattr("dao_vang.fibo_short.scanner_lane._HTTP_CLIENT.get", Mock(return_value=mock_resp))
    rates = fetch_all_funding_rates("https://fapi.binance.com")
    assert rates["NEARUSDT"] == pytest.approx(-0.00018)
    assert rates["SOLUSDT"] == pytest.approx(0.0001)


# ---------------------------------------------------------------------------
# Priority 2: L1/L2 Microstructure Telemetry + Limit Pullback Entry Mode
# ---------------------------------------------------------------------------
def test_p2_l1_l2_microstructure_telemetry_and_dashboard(tmp_path: Path) -> None:
    settings, engine, broker = _make_engine(tmp_path)
    quote = {
        "bid": 100.0,
        "ask": 100.05,
        "bids": [[100.0, 2.0], [99.95, 3.0], [99.90, 20.0]],
        "asks": [[100.05, 50.0]],
    }
    micro = ExecutionEngine._measure_entry_microstructure(
        quote, qty=10.0, reference_price=100.10, quote_latency_ms=14.5, max_slippage_bps=30.0
    )
    # 2@100.0 + 3@99.95 + 5@99.90 = 999.35 / 10 = 99.935
    assert micro["spread_bps"] == pytest.approx(5.0, abs=0.01)
    assert micro["l2_vwap_sell_price"] == pytest.approx(99.935, abs=1e-6)
    assert micro["l2_market_impact_bps"] == pytest.approx(6.5, abs=0.05)
    assert micro["reference_to_bid_slip_bps"] == pytest.approx(9.99, abs=0.05)
    assert micro["quote_latency_ms"] == pytest.approx(14.5)

    # Enter a trade and check dashboard() summarizes telemetry cleanly without polluting activity
    assert engine._enter(_make_signal(engine, event_id="e_micro"), broker.account()) == "submitted"
    engine.store.set("heartbeat", {"at": utc_now().isoformat(), "healthy": True})
    snap = execution_dashboard(settings, period="24h")
    ms = snap["microstructure_summary"]
    assert ms["samples"] == 1
    assert ms["median_spread_bps"] == pytest.approx(4.0, abs=0.05)
    assert ms["median_l2_impact_bps"] > 0.0
    assert all(ev["kind"] != "execution_microstructure" for ev in snap["activity"])


def test_p2_limit_pullback_fill_and_ttl_expiry(tmp_path: Path) -> None:
    # Case A: Limit pullback SELL rests above ask, then fills when bid bounces to limit
    settings, engine, broker = _make_engine(
        tmp_path / "fill_case",
        entry_order_mode="limit_pullback",
        entry_limit_offset_bps=10.0,
        entry_limit_ttl_seconds=120,
        quote_override={
            "bid": 100.0,
            "ask": 100.00,
            "bids": [[100.0, 100.0]],
            "asks": [[100.0, 100.0]],
        },
    )
    assert engine._enter(_make_signal(engine, event_id="e_lim_fill"), broker.account()) == "submitted"
    # Before price bounces: order is NEW, reconcile waits cleanly (no pause)
    engine.reconcile()
    tr = engine.store.trades()[0]
    assert tr["status"] == "entry_pending"
    assert tr["entry_limit_price"] == pytest.approx(100.10)
    assert not engine.store.get("pause", {}).get("paused")

    # Bid bounces up to 100.15 -> PaperBroker.sync fills the Limit SELL
    broker.quote.return_value = {
        "bid": 100.15,
        "ask": 100.16,
        "bids": [[100.15, 100.0]],
        "asks": [[100.16, 100.0]],
    }
    broker.market._request = Mock(return_value={"markPrice": "100.15"})
    broker.sync()
    engine.reconcile()
    tr_after = engine.store.trades()[0]
    assert tr_after["status"] == "open"
    assert tr_after["entry_price"] == pytest.approx(100.10)

    # Case B: Limit pullback expires after TTL -> cancelled cleanly and counted in dashboard
    settings2, engine2, broker2 = _make_engine(
        tmp_path / "expire_case",
        entry_order_mode="limit_pullback",
        entry_limit_offset_bps=15.0,
        entry_limit_ttl_seconds=30,
    )
    assert engine2._enter(_make_signal(engine2, event_id="e_lim_exp"), broker2.account()) == "submitted"
    tr2 = engine2.store.trades()[0]
    tr2["entry_expires_at"] = (utc_now() - timedelta(seconds=5)).isoformat()
    engine2.store.trade(tr2)
    engine2.reconcile()

    all_trades = engine2.store.trades(False)
    assert all_trades[0]["status"] == "rejected"
    assert all_trades[0]["auto_close_reason"] == "limit_entry_expired"
    assert not engine2.store.get("pause", {}).get("paused")
    engine2.store.set("heartbeat", {"at": utc_now().isoformat(), "healthy": True})
    dash2 = execution_dashboard(settings2, period="24h")
    assert dash2["microstructure_summary"]["limit_entries_attempted"] == 1
    assert dash2["microstructure_summary"]["limit_entries_expired"] == 1


# ---------------------------------------------------------------------------
# Priority 3: Independent Shadow Challenger v4.0.27 Ledger
# ---------------------------------------------------------------------------
def _fake_fibo_signal(
    symbol: str,
    *,
    tf: str = "1d",
    entry: float = 100.0,
    sl: float = 105.0,
    tp1: float = 94.0,
    tp2: float = 88.0,
    tp3: float = 82.0,
    btc_weak: bool = True,
    rank: int = 12,
    wick: float = 1.6,
    funding_rate: float = 0.0001,
    wave_hi: str = "2026-11-28 00:00",
    wave_lo: str = "2026-11-29 00:00",
):
    return SimpleNamespace(
        symbol=symbol,
        higher_timeframe=tf,
        stage="FIRED_CONFIRMED_SHORT",
        score=85.0,
        matched_policies=["sniper_risk", "elite_sniper_risk"],
        h1_confirmation=SimpleNamespace(confirmed=True),
        wave=SimpleNamespace(swing_high_time=wave_hi, impulse_low_time=wave_lo),
        trade_setup=SimpleNamespace(
            entry_price=entry,
            sl_m6=sl,
            tp1=tp1,
            tp2=tp2,
            tp3=tp3,
            sl_within_cap=True,
        ),
        alpha_layers={
            "btc_weak": btc_weak,
            "pit_top50_rank": rank,
            "wick_p90_pct": wick,
            "funding_rate": funding_rate,
            "funding_rate_bps": round(funding_rate * 10000.0, 3),
        },
    )


def test_p3_challenger_v427_shadow_lifecycle(tmp_path: Path) -> None:
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    sig_ok = _fake_fibo_signal("NEARUSDT", funding_rate=0.00015)
    sig_neg_fund = _fake_fibo_signal("BADUSDT", funding_rate=-0.0002)

    # Cycle 1: admits NEARUSDT and rejects BADUSDT due to G2 negative funding
    s1 = update_challenger_v427_shadow(
        tmp_path,
        signals=[sig_ok, sig_neg_fund],
        live_prices={"NEARUSDT": 100.0, "BADUSDT": 100.0},
        now=t0,
    )
    assert len(s1["accounts"]) == 2
    by_id = {a["account_id"]: a for a in s1["accounts"]}
    vip6 = by_id["v427_def_tiered__standard_vip6"]
    stress = by_id["v427_def_tiered__stress_regular"]
    assert vip6["open_positions_count"] == 1
    assert stress["open_positions_count"] == 1
    assert vip6["rejected"]["negative_funding_short_squeeze_guard"] == 1

    # Cycle 2: Price drops to TP1 (94.0) -> 50% Maker Limit TP1 fill + BE lock
    s2 = update_challenger_v427_shadow(
        tmp_path,
        signals=[],
        live_prices={"NEARUSDT": 93.8},
        now=t0 + timedelta(hours=2),
    )
    pos2 = {a["account_id"]: a for a in s2["accounts"]}["v427_def_tiered__standard_vip6"]["open_positions"][0]
    assert pos2["tp1_hit"] is True
    assert pos2["rem"] == pytest.approx(0.50)
    assert pos2["active_stop"] == pytest.approx(100.0)
    assert pos2["sl_ratchet_state"] == "BE_LOCKED"

    # Cycle 3: Price drops to TP2 (88.0) -> 30% Maker Limit TP2 fill + TP1 lock
    s3 = update_challenger_v427_shadow(
        tmp_path,
        signals=[],
        live_prices={"NEARUSDT": 87.9},
        now=t0 + timedelta(hours=4),
    )
    pos3 = {a["account_id"]: a for a in s3["accounts"]}["v427_def_tiered__standard_vip6"]["open_positions"][0]
    assert pos3["tp2_hit"] is True
    assert pos3["rem"] == pytest.approx(0.20)
    assert pos3["active_stop"] == pytest.approx(94.0)
    assert pos3["sl_ratchet_state"] == "TP1_LOCKED"

    # Cycle 4: Price bounces back to TP1 (94.0) -> remaining 20% closes via ratchet with profit
    s4 = update_challenger_v427_shadow(
        tmp_path,
        signals=[],
        live_prices={"NEARUSDT": 94.2},
        now=t0 + timedelta(hours=6),
    )
    acc4 = {a["account_id"]: a for a in s4["accounts"]}["v427_def_tiered__standard_vip6"]
    assert acc4["open_positions_count"] == 0
    assert acc4["closed_trades_count"] == 1
    assert acc4["recent_closed_trades"][0]["exit_reason"] == "ratchet"
    assert acc4["net_return_pct"] > 0.0
    assert acc4["win_rate_pct"] == 100.0

    # Verify independent SQLite read_summary() works cleanly
    reloaded = ChallengerV427ShadowStore(tmp_path / "challenger_v427_shadow.sqlite3").read_summary()
    assert reloaded is not None
    assert reloaded["accounts"][0]["closed_trades_count"] == 1
