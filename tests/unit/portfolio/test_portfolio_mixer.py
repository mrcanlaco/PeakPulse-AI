"""Unit tests for PortfolioMixer: netting, capped stacking, risk caps, and circuit breaker."""

from __future__ import annotations

from datetime import datetime, timezone

from dao_vang.portfolio.mixer import mix_strategy_intents
from dao_vang.strategies.base import StrategyIntent, TakeProfitLeg
from dao_vang.strategies.registry import load_strategies_manifest


def _make_intent(
    *,
    sid: str,
    symbol: str,
    side: str,
    action: str = "ENTER",
    price: float = 100.0,
    stop: float | None = None,
    conviction: float = 0.8,
    exit_mode: str = "price_ladder",
    now: datetime | None = None,
) -> StrategyIntent:
    ts = now or datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
    if stop is None and action == "ENTER":
        stop = price * (0.95 if side == "LONG" else 1.05)
    tp_legs = ()
    if action == "ENTER" and exit_mode == "price_ladder":
        tp_legs = (
            TakeProfitLeg(price=price * (1.05 if side == "LONG" else 0.95), fraction=0.5, ratchet_sl_to=price),
            TakeProfitLeg(price=price * (1.10 if side == "LONG" else 0.90), fraction=0.5),
        )
    return StrategyIntent(
        intent_id=f"{sid}|{symbol}|{side}|{action}|1",
        strategy_id=sid,
        symbol=symbol,
        side="LONG" if side == "LONG" else "SHORT",
        action="ENTER" if action == "ENTER" else "EXIT",
        signal_time_utc=ts,
        reference_price=price,
        conviction=conviction,
        stop_loss=stop,
        exit_mode="signal_exit" if exit_mode == "signal_exit" else "price_ladder",
        tp_legs=tp_legs,
    )


def test_same_side_stacking_applies_conservative_stop_and_attributions() -> None:
    manifest = load_strategies_manifest()
    now = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
    # Track A (weight 0.50, SL 104) and Track C (weight 0.30, SL 125) both SHORT ETHUSDT
    i_a = _make_intent(sid="fibo_short_v421", symbol="ETHUSDT", side="SHORT", price=100.0, stop=104.0, now=now)
    i_c = _make_intent(
        sid="dikibagast_ema_rsi_1h",
        symbol="ETHUSDT",
        side="SHORT",
        price=100.0,
        stop=125.0,
        exit_mode="signal_exit",
        now=now,
    )

    res = mix_strategy_intents(
        [i_a, i_c],
        manifest=manifest,
        current_open_positions={},
        current_drawdown_pct=0.0,
        now_utc=now,
    )
    assert len(res.approved_entries) == 1
    alloc = res.approved_entries[0]
    assert alloc.side == "SHORT"
    assert alloc.conflict_resolution == "capped_stack"
    # Conservative stop picks the tighter stop (104.0 < 125.0)
    assert alloc.stop_loss == 104.0
    assert alloc.total_risk_pct <= manifest.portfolio.max_single_symbol_risk_pct
    assert len(alloc.attributions) == 2
    assert abs(sum(a.share for a in alloc.attributions) - 1.0) < 1e-6
    assert any(c.resolution == "capped_stack" for c in res.conflicts)


def test_opposite_side_signals_net_partially_or_to_flat() -> None:
    manifest = load_strategies_manifest()
    now = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)

    # Track A SHORT (risk = 0.5 * 0.5 = 0.25%) vs Track C LONG (risk = 0.3 * 0.5 = 0.15%)
    # Net = -0.10% -> |net| >= 0.075% -> netted_partial SHORT (40% of A)
    i_a = _make_intent(sid="fibo_short_v421", symbol="ETHUSDT", side="SHORT", price=100.0, stop=104.0, now=now)
    i_c = _make_intent(
        sid="dikibagast_ema_rsi_1h",
        symbol="ETHUSDT",
        side="LONG",
        price=100.0,
        stop=75.0,
        exit_mode="signal_exit",
        now=now,
    )
    res = mix_strategy_intents(
        [i_a, i_c],
        manifest=manifest,
        current_open_positions={},
        current_drawdown_pct=0.0,
        now_utc=now,
    )
    assert len(res.approved_entries) == 1
    assert res.approved_entries[0].side == "SHORT"
    assert res.approved_entries[0].conflict_resolution == "netted_partial"
    assert res.approved_entries[0].total_risk_pct < 0.15
    assert any(c.resolution == "netted_partial" for c in res.conflicts)

    # If Track A risk is halved (0.25% -> 0.125%) vs Track C LONG (0.15%), |net| = 0.025% < 0.075% -> flat!
    i_a_half = StrategyIntent(**{**i_a.__dict__, "suggested_risk_pct": 0.25})
    res_flat = mix_strategy_intents(
        [i_a_half, i_c],
        manifest=manifest,
        current_open_positions={},
        current_drawdown_pct=0.0,
        now_utc=now,
    )
    assert res_flat.approved_entries == []
    assert res_flat.rejected_counts.get("netted_to_flat") == 1
    assert any(c.resolution == "netted_to_flat" for c in res_flat.conflicts)


def test_drawdown_circuit_breaker_blocks_entries_but_allows_exits() -> None:
    manifest = load_strategies_manifest()
    now = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
    enter_c = _make_intent(
        sid="dikibagast_ema_rsi_1h", symbol="BTCUSDT", side="LONG", action="ENTER", exit_mode="signal_exit", now=now
    )
    exit_c = _make_intent(
        sid="dikibagast_ema_rsi_1h", symbol="ETHUSDT", side="LONG", action="EXIT", exit_mode="signal_exit", now=now
    )

    res = mix_strategy_intents(
        [enter_c, exit_c],
        manifest=manifest,
        current_open_positions={},
        current_drawdown_pct=12.5,  # >= 12.0% pause threshold
        now_utc=now,
    )
    assert res.approved_entries == []
    assert len(res.exit_intents) == 1
    assert res.rejected_counts.get("drawdown_circuit_breaker") == 1


def test_portfolio_stop_risk_cap_blocks_excess_positions() -> None:
    manifest = load_strategies_manifest()
    now = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
    existing = {
        "p1": {"symbol": "ADAUSDT", "side": "SHORT", "stop_risk_pct": 2.9, "notional_pct": 20.0, "rem": 1.0, "attributions": []}
    }
    i_a = _make_intent(sid="fibo_short_v421", symbol="SOLUSDT", side="SHORT", price=100.0, stop=105.0, now=now)
    res = mix_strategy_intents(
        [i_a],
        manifest=manifest,
        current_open_positions=existing,
        current_drawdown_pct=0.0,
        now_utc=now,
    )
    assert res.approved_entries == []
    assert res.rejected_counts.get("max_portfolio_stop_risk_cap") == 1


def test_btc_atr_shock_guard_blocks_entries_but_allows_exits() -> None:
    manifest = load_strategies_manifest()
    now = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)
    enter_a = _make_intent(sid="fibo_short_v421", symbol="SOLUSDT", side="SHORT", action="ENTER", now=now)
    exit_c = _make_intent(
        sid="dikibagast_ema_rsi_1h", symbol="BTCUSDT", side="LONG", action="EXIT", exit_mode="signal_exit", now=now
    )

    # Above 2.2x cap -> blocks ENTER, preserves EXIT
    res_paused = mix_strategy_intents(
        [enter_a, exit_c],
        manifest=manifest,
        current_open_positions={},
        current_drawdown_pct=0.0,
        now_utc=now,
        btc_atr_shock_ratio=2.31,
    )
    assert res_paused.approved_entries == []
    assert len(res_paused.exit_intents) == 1
    assert res_paused.rejected_counts.get("btc_atr_shock_pause") == 1

    # Below 2.2x cap -> permits ENTER normally
    res_ok = mix_strategy_intents(
        [enter_a, exit_c],
        manifest=manifest,
        current_open_positions={},
        current_drawdown_pct=0.0,
        now_utc=now,
        btc_atr_shock_ratio=1.85,
    )
    assert len(res_ok.approved_entries) == 1
    assert len(res_ok.exit_intents) == 1


def test_daily_loss_circuit_breaker_blocks_entries_but_allows_exits() -> None:
    manifest = load_strategies_manifest()
    now = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)
    enter_a = _make_intent(sid="fibo_short_v421", symbol="SOLUSDT", side="SHORT", action="ENTER", now=now)
    exit_c = _make_intent(
        sid="dikibagast_ema_rsi_1h", symbol="BTCUSDT", side="LONG", action="EXIT", exit_mode="signal_exit", now=now
    )
    res = mix_strategy_intents(
        [enter_a, exit_c],
        manifest=manifest,
        current_open_positions={},
        current_drawdown_pct=2.6,
        now_utc=now,
        daily_loss_paused=True,
    )
    assert res.approved_entries == []
    assert len(res.exit_intents) == 1
    assert res.rejected_counts.get("daily_loss_circuit_breaker") == 1


def test_k3_asymmetric_btc_atr_shock_guard_normal_vs_strong_bear() -> None:
    manifest = load_strategies_manifest()
    now = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
    enter_a = _make_intent(sid="fibo_short_v421", symbol="SOLUSDT", side="SHORT", action="ENTER", now=now)
    exit_c = _make_intent(
        sid="dikibagast_ema_rsi_1h", symbol="BTCUSDT", side="LONG", action="EXIT", exit_mode="signal_exit", now=now
    )

    # Normal regime (cap 2.2x): 2.5x MUST pause new entries while allowing EXIT
    res_norm = mix_strategy_intents(
        [enter_a, exit_c],
        manifest=manifest,
        current_open_positions={},
        current_drawdown_pct=0.0,
        now_utc=now,
        btc_atr_shock_ratio=2.5,
        strong_bear_active=False,
    )
    assert res_norm.approved_entries == []
    assert len(res_norm.exit_intents) == 1
    assert res_norm.rejected_counts.get("btc_atr_shock_pause") == 1

    # Strong Bear regime (cap 3.0x): 2.5x MUST allow entry
    res_sb_ok = mix_strategy_intents(
        [enter_a],
        manifest=manifest,
        current_open_positions={},
        current_drawdown_pct=0.0,
        now_utc=now,
        btc_atr_shock_ratio=2.5,
        strong_bear_active=True,
    )
    assert len(res_sb_ok.approved_entries) == 1
    assert res_sb_ok.approved_entries[0].symbol == "SOLUSDT"

    # Strong Bear regime (cap 3.0x): extreme 3.2x MUST still pause new entries
    res_sb_blk = mix_strategy_intents(
        [enter_a, exit_c],
        manifest=manifest,
        current_open_positions={},
        current_drawdown_pct=0.0,
        now_utc=now,
        btc_atr_shock_ratio=3.2,
        strong_bear_active=True,
    )
    assert res_sb_blk.approved_entries == []
    assert len(res_sb_blk.exit_intents) == 1
    assert res_sb_blk.rejected_counts.get("btc_atr_shock_pause") == 1


def test_k3_c1_risk_free_slot_release_and_c2_strong_bear_capacity() -> None:
    manifest = load_strategies_manifest()
    now = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)

    # 4 open Track A SHORT positions (strategy max_positions=4): 1 is BE_LOCKED -> C1 releases 1 slot
    open_pos = {}
    for idx in range(4):
        is_be = idx == 0
        open_pos[f"p{idx}"] = {
            "symbol": f"COIN{idx}USDT",
            "side": "SHORT",
            "entry_price": 100.0,
            "active_stop": 100.0 if is_be else 108.0,
            "sl_ratchet_state": "BE_LOCKED" if is_be else "INITIAL_SL",
            "stop_risk_pct": 0.45,
            "notional_pct": 5.0,
            "rem": 0.5 if is_be else 1.0,
            "attributions": [{"strategy_id": "fibo_short_v421"}],
        }

    cand6 = _make_intent(sid="fibo_short_v421", symbol="COIN6USDT", side="SHORT", action="ENTER", now=now)
    cand7 = _make_intent(sid="fibo_short_v421", symbol="COIN7USDT", side="SHORT", action="ENTER", now=now)
    cand8 = _make_intent(sid="fibo_short_v421", symbol="COIN8USDT", side="SHORT", action="ENTER", now=now)

    # Normal regime with 3 at-risk + 1 BE-locked: admits 1 more (reaching 4 at-risk), rejects 2nd
    res_c1 = mix_strategy_intents(
        [cand6, cand7],
        manifest=manifest,
        current_open_positions=open_pos,
        current_drawdown_pct=0.0,
        now_utc=now,
        strong_bear_active=False,
    )
    assert len(res_c1.approved_entries) == 1
    assert res_c1.rejected_counts.get("strategy_max_positions_cap") == 1

    # Strong Bear regime (+2 extra slots -> 6 at-risk for SHORT): admits all 3 (total 6 at-risk + 1 BE = 7)
    res_c2 = mix_strategy_intents(
        [cand6, cand7, cand8],
        manifest=manifest,
        current_open_positions=open_pos,
        current_drawdown_pct=0.0,
        now_utc=now,
        strong_bear_active=True,
    )
    assert len(res_c2.approved_entries) == 3


def test_same_strategy_never_self_stacks_on_duplicate_symbol() -> None:
    manifest = load_strategies_manifest()
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    i_4h = _make_intent(sid="fibo_short_v421", symbol="XMRUSDT", side="SHORT", action="ENTER", conviction=0.72, now=now)
    i_1d = _make_intent(sid="fibo_short_v421", symbol="XMRUSDT", side="SHORT", action="ENTER", conviction=0.80, now=now)
    res = mix_strategy_intents(
        [i_4h, i_1d],
        manifest=manifest,
        current_open_positions={},
        current_drawdown_pct=0.0,
        now_utc=now,
    )
    assert len(res.approved_entries) == 1
    assert res.approved_entries[0].conflict_resolution == "single"
    assert len(res.approved_entries[0].attributions) == 1
    assert res.conflicts == []
