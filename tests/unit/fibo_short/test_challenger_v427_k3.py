from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from dao_vang.fibo_short.adaptive_policy_v427 import is_strong_bear_from_btc_context
from dao_vang.fibo_short.challenger_v427_shadow import update_challenger_v427_shadow


def _make_signal(symbol: str, *, tf: str = "4h", rank: int = 10, score: float = 80.0):
    return SimpleNamespace(
        symbol=symbol,
        higher_timeframe=tf,
        stage="FIRED_CONFIRMED_SHORT",
        score=score,
        matched_policies=["sniper_risk", "elite_sniper_risk"],
        h1_confirmation=SimpleNamespace(confirmed=True),
        wave=SimpleNamespace(swing_high_time="2026-12-04 00:00", impulse_low_time="2026-12-04 12:00"),
        trade_setup=SimpleNamespace(
            entry_price=100.0,
            sl_m6=106.0,
            tp1=92.0,
            tp2=88.0,
            tp3=84.0,
            sl_within_cap=True,
        ),
        alpha_layers={
            "btc_weak": True,
            "pit_top50_rank": rank,
            "wick_p90_pct": 1.5,
            "funding_rate": 0.0001,
            "funding_rate_bps": 1.0,
        },
    )


def test_is_strong_bear_from_btc_context_pit_helper() -> None:
    strong_ctx = {
        "by_tf": {
            "1d": {"ewmac_16_64": -2.5, "btc_weak": True},
            "4h": {"ewmac_16_64": -1.2, "btc_weak": True},
        }
    }
    weak_only_ctx = {
        "by_tf": {
            "1d": {"ewmac_16_64": -0.4, "btc_weak": True},
            "4h": {"ewmac_16_64": -0.8, "btc_weak": True},
        }
    }
    is_sb, ew = is_strong_bear_from_btc_context(strong_ctx)
    assert is_sb is True and ew == -2.5
    is_sb2, ew2 = is_strong_bear_from_btc_context(weak_only_ctx)
    assert is_sb2 is False and ew2 == -0.4


def test_challenger_v427_k3_asymmetric_atr_c1_be_release_and_c2_slots(tmp_path: Path) -> None:
    now = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
    norm_ctx = {"by_tf": {"1d": {"ewmac_16_64": -0.3, "btc_weak": True}, "4h": {"ewmac_16_64": -0.5, "btc_weak": True}}}
    sb_ctx = {"by_tf": {"1d": {"ewmac_16_64": -2.4, "btc_weak": True}, "4h": {"ewmac_16_64": -1.5, "btc_weak": True}}}

    # 1. A2 Normal: 2.5x ATR MUST block admission
    sig0 = _make_signal("AAAUSDT")
    out_norm_blk = update_challenger_v427_shadow(
        tmp_path / "case_a2", [sig0], {"AAAUSDT": 100.0}, now, btc_context=norm_ctx, btc_atr_ratio=2.5
    )
    vip_blk = next(a for a in out_norm_blk["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip_blk["open_positions_count"] == 0
    assert vip_blk["rejected"].get("btc_atr_shock_pause") == 1
    assert out_norm_blk["market_regime"]["strong_bear_active"] is False

    # 2. A2 Strong Bear: 2.5x ATR MUST admit, while 3.2x ATR MUST still block
    sig_ok = _make_signal("BBBUSDT")
    out_sb_ok = update_challenger_v427_shadow(
        tmp_path / "case_a2_sb", [sig_ok], {"BBBUSDT": 100.0}, now, btc_context=sb_ctx, btc_atr_ratio=2.5
    )
    vip_ok = next(a for a in out_sb_ok["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip_ok["open_positions_count"] == 1
    assert out_sb_ok["market_regime"]["mode"] == "STRONG_BEAR_K3"
    assert out_sb_ok["market_regime"]["btc_atr_shock_cap"] == 3.0

    sig_hi = _make_signal("CCCUSDT")
    out_sb_hi = update_challenger_v427_shadow(
        tmp_path / "case_a2_sb", [sig_hi], {"BBBUSDT": 100.0, "CCCUSDT": 100.0}, now, btc_context=sb_ctx, btc_atr_ratio=3.2
    )
    vip_hi = next(a for a in out_sb_hi["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip_hi["open_positions_count"] == 1
    assert vip_hi["rejected"].get("btc_atr_shock_pause") == 1

    # 3. C2 Strong Bear: admits up to 6+ concurrent positions (vs normal cap of 4-5 under 2% risk cap)
    # Using sl_m6=106 (6% SL): 0.5% risk -> ~8.3% notional/trade; 6 trades = 3.0% risk, 50% notional
    batch_7 = [_make_signal(f"SYM{i}USDT", score=90.0 - i) for i in range(7)]
    prices_7 = {f"SYM{i}USDT": 100.0 for i in range(7)}
    out_c2 = update_challenger_v427_shadow(
        tmp_path / "case_c2", batch_7, prices_7, now, btc_context=sb_ctx, btc_atr_ratio=2.0
    )
    vip_c2 = next(a for a in out_c2["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip_c2["open_positions_count"] == 6  # 6 * 0.5% = 3.0% risk cap (up from 4 in normal 2% cap)

    # 4. C1 Risk-Free BE Release: drop SYM0..SYM1 to TP1 (92.0) -> BE_LOCKED -> frees risk slots for SYM7..SYM8
    prices_tp1 = {**prices_7, "SYM0USDT": 91.5, "SYM1USDT": 91.5, "SYM7USDT": 100.0, "SYM8USDT": 100.0}
    extra_2 = [_make_signal("SYM7USDT", score=88.0), _make_signal("SYM8USDT", score=87.0)]
    out_c1 = update_challenger_v427_shadow(
        tmp_path / "case_c2", extra_2, prices_tp1, now, btc_context=sb_ctx, btc_atr_ratio=2.0
    )
    vip_c1 = next(a for a in out_c1["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip_c1["open_positions_count"] == 8


def test_challenger_v427_h1c_sl_parity_admits_16pct_and_rejects_28pct(tmp_path: Path) -> None:
    now = datetime(2026, 12, 6, 8, 0, tzinfo=timezone.utc)
    sb_ctx = {"by_tf": {"1d": {"ewmac_16_64": -4.5, "btc_weak": True}, "4h": {"ewmac_16_64": -3.0, "btc_weak": True}}}

    # Wide-SL post-crash setup (SL = 16%): live detector leaves matched_policies=[] (sl_within_cap=False)
    # while eligible_milestones contains m6_f4_sniper -> H1c MUST admit and scale down notional to 0.5% NAV risk
    sig_16 = _make_signal("APTUSDT")
    sig_16.matched_policies = []
    sig_16.eligible_milestones = ["m1_f1a_pump50", "m6_f4_expanded", "m6_f4_sniper", "m6_f4_elite_sniper"]
    sig_16.trade_setup = SimpleNamespace(
        entry_price=100.0, sl_m6=116.0, tp1=86.0, tp2=78.0, tp3=70.0, sl_within_cap=False
    )

    # Extreme SL = 28% (> 25% cap): MUST still be rejected
    sig_28 = _make_signal("PEPEUSDT")
    sig_28.matched_policies = []
    sig_28.eligible_milestones = ["m1_f1a_pump50", "m6_f4_expanded", "m6_f4_sniper"]
    sig_28.trade_setup = SimpleNamespace(
        entry_price=100.0, sl_m6=128.0, tp1=80.0, tp2=70.0, tp3=60.0, sl_within_cap=False
    )

    out = update_challenger_v427_shadow(
        tmp_path / "case_h1c", [sig_16, sig_28], {"APTUSDT": 100.0, "PEPEUSDT": 100.0}, now, btc_context=sb_ctx, btc_atr_ratio=2.5
    )
    vip = next(a for a in out["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip["open_positions_count"] == 1
    pos = vip["open_positions"][0]
    assert pos["symbol"] == "APTUSDT"
    # Notional scaled down: 0.5% of $10,000 = $50 / ~16.25% SL ~= $308 (far below $2,000 max notional cap)
    assert pos["notional_usd"] < 350.0


def test_challenger_v427_blocks_duplicate_symbol_across_4h_and_1d(tmp_path: Path) -> None:
    now = datetime(2026, 12, 9, 16, 0, tzinfo=timezone.utc)
    sb_ctx = {"by_tf": {"1d": {"ewmac_16_64": -5.0, "btc_weak": True}, "4h": {"ewmac_16_64": -2.8, "btc_weak": True}}}
    sig_4h = _make_signal("DASHUSDT", tf="4h", score=82.0)
    sig_1d = _make_signal("DASHUSDT", tf="1d", score=70.0)
    out = update_challenger_v427_shadow(
        tmp_path / "case_dup", [sig_4h, sig_1d], {"DASHUSDT": 100.0}, now, btc_context=sb_ctx, btc_atr_ratio=1.35
    )
    vip = next(a for a in out["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip["open_positions_count"] == 1
    assert vip["open_positions"][0]["tf"] == "1d"  # P1.1b prioritizes 1d over 4h
    assert vip["rejected"].get("duplicate_symbol") == 1
