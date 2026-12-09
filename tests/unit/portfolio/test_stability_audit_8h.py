"""Tests for 8-hour stability & anomaly audit and Blended post-SL cooldown."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from dao_vang.portfolio.shadow_ledger import update_blended_shadow
from dao_vang.portfolio.stability_audit import (
    current_8h_slot_vn,
    evaluate_stability_audit,
    format_8h_telegram_report,
    load_previous_stability_audit,
    persist_stability_audit,
)
from dao_vang.strategies.base import StrategyIntent, TakeProfitLeg
from dao_vang.strategies.registry import load_strategies_manifest


def test_blended_stop_loss_enforces_12h_symbol_cooldown(tmp_path: Path) -> None:
    manifest = load_strategies_manifest()
    t0 = datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc)

    def _intent(idx: int, ts: datetime) -> StrategyIntent:
        return StrategyIntent(
            intent_id=f"pump_microcap_v1|AGTUSDT|{idx}",
            strategy_id="pump_microcap_v1",
            symbol="AGTUSDT",
            side="SHORT",
            action="ENTER",
            signal_time_utc=ts,
            reference_price=0.015,
            conviction=0.60,
            stop_loss=0.0174,
            exit_mode="price_ladder",
            tp_legs=(TakeProfitLeg(price=0.0135, fraction=0.5), TakeProfitLeg(price=0.012, fraction=0.5)),
            horizon_hours=48,
            suggested_risk_pct=0.4,
            max_notional_pct=5.0,
            timeframe="1h",
            provenance_sha256="pump_microcap_shadow_v1",
            metadata={"track_code": "B"},
        )

    # 1. Enter AGTUSDT
    s1 = update_blended_shadow(
        storage_dir=tmp_path,
        manifest=manifest,
        intents=[_intent(1, t0)],
        live_prices={"AGTUSDT": 0.015},
        now=t0,
        fetch_funding=False,
    )
    vip1 = next(a for a in s1["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip1["open_positions_count"] == 1

    # 2. Hit stop-loss 1h later -> triggers 12h cooldown on (pump_microcap_v1, AGTUSDT)
    t1 = t0 + timedelta(hours=1)
    s2 = update_blended_shadow(
        storage_dir=tmp_path,
        manifest=manifest,
        intents=[_intent(2, t1)],
        live_prices={"AGTUSDT": 0.018},
        now=t1,
        fetch_funding=False,
    )
    vip2 = next(a for a in s2["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip2["closed_trades_count"] == 1
    assert vip2["open_positions_count"] == 0

    # 3. Attempt immediate re-entry 2h later -> must be blocked by cooldown
    t2 = t1 + timedelta(hours=2)
    s3 = update_blended_shadow(
        storage_dir=tmp_path,
        manifest=manifest,
        intents=[_intent(3, t2)],
        live_prices={"AGTUSDT": 0.015},
        now=t2,
        fetch_funding=False,
    )
    vip3 = next(a for a in s3["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip3["open_positions_count"] == 0
    assert vip3["rejected"].get("symbol_cooldown_after_exit", 0) >= 1

    # 4. After 12h cooldown expires -> re-entry is permitted
    t3 = t1 + timedelta(hours=13)
    s4 = update_blended_shadow(
        storage_dir=tmp_path,
        manifest=manifest,
        intents=[_intent(4, t3)],
        live_prices={"AGTUSDT": 0.015},
        now=t3,
        fetch_funding=False,
    )
    vip4 = next(a for a in s4["accounts"] if a["scenario_id"] == "standard_vip6")
    assert vip4["open_positions_count"] == 1


def test_stability_audit_8h_detects_anomalies_and_persists_history(tmp_path: Path) -> None:
    # 09:05 UTC = 16:05 Vietnam -> slot 2026-12-03_16h
    now_utc = datetime(2026, 12, 3, 9, 5, tzinfo=timezone.utc)
    assert current_8h_slot_vn(now_utc) == "2026-12-03_16h"

    audit = evaluate_stability_audit(
        now_utc=now_utc,
        ready_payload={"status": "ok", "checks": {"disk": {"used_percent": 32.5, "free_bytes": 120e9}}},
        paper_oos_payload={
            "health": {"heartbeat_age_sec": 30.0},
            "accounts": [
                {"policy_id": "sniper_risk", "scenario_id": "standard_vip6", "equity": 11140.0, "net_return_pct": 11.4, "max_dd_pct": 3.1, "open_positions_count": 3, "closed_trades_count": 74},
                {"policy_id": "sniper_risk", "scenario_id": "stress_regular", "equity": 10127.0, "net_return_pct": 1.27, "max_dd_pct": 4.2, "open_positions_count": 2, "closed_trades_count": 81},
            ],
            "challenger_v427": {
                "accounts": [
                    {"scenario_id": "standard_vip6", "equity": 10334.0, "net_return_pct": 3.34, "max_dd_pct": 1.19, "open_positions_count": 4, "closed_trades_count": 0, "rejected": {"negative_funding_short_squeeze_guard": 128}},
                    {"scenario_id": "stress_regular", "equity": 10150.0, "net_return_pct": 1.50, "max_dd_pct": 1.20, "open_positions_count": 4, "closed_trades_count": 0},
                ]
            },
        },
        fibo_snapshot={"updated_at": now_utc.isoformat()},
        pump_snapshot={
            "updated_at": now_utc.isoformat(),
            "pit_ledger": {"total_pit_records": 564},
            "shadow_paper": {
                "accounts": [
                    {"scenario_id": "standard_vip6", "equity": 10050.0, "net_return_pct": 0.50, "max_dd_pct": 1.59, "open_positions_count": 4, "closed_trades_count": 2, "funding_pct": -0.20},
                    {"scenario_id": "stress_regular", "equity": 10034.0, "net_return_pct": 0.34, "max_dd_pct": 1.66, "open_positions_count": 4, "closed_trades_count": 2},
                ]
            },
        },
        portfolio_snapshot={
            "updated_at_utc": now_utc.isoformat(),
            "correlation": {"observed_return_days": 1},
            "accounts": [
                {
                    "scenario_id": "standard_vip6",
                    "equity": 9983.3,
                    "net_return_pct": -0.167,
                    "max_dd_pct": 0.25,
                    "open_positions_count": 3,
                    "closed_trades_count": 3,
                    "funding_pct": 0.0,
                    "conflicts_count": 0,
                    "rejected": {"future_signal_timestamp": 245},
                    "open_positions": [],
                    "recent_closed_trades": [
                        {"symbol": "AGTUSDT", "exit_reason": "stop_loss", "exit_utc": (now_utc - timedelta(hours=4)).isoformat()},
                        {"symbol": "AGTUSDT", "exit_reason": "stop_loss", "exit_utc": (now_utc - timedelta(hours=1)).isoformat()},
                    ],
                },
                {"scenario_id": "stress_regular", "equity": 9981.3, "net_return_pct": -0.187},
            ],
            "track_c_standalone": [
                {"scenario_id": "standard_vip6", "equity": 10000.0, "net_return_pct": 0.0, "max_dd_pct": 0.0, "open_positions_count": 0, "closed_trades_count": 0}
            ],
        },
        execution_dashboard={
            "healthy": True,
            "account": {"equity": 10944.87, "drawdown": 0.0029},
            "positions": [],
            "totals": {"closed_count": 106},
            "microstructure_summary": {"samples": 1, "median_l2_impact_bps": 4.2},
        },
    )

    codes = {a["code"] for a in audit["anomalies"]}
    assert audit["status"] == "RED"
    assert "TECH_REJECT_FUTURE_SIGNAL_TIMESTAMP" in codes
    assert "TRACK_A_STARVATION" in codes
    assert "REPEAT_SL_SAME_SYMBOL" in codes
    assert "FUNDING_BLEED" in codes
    assert "STRESS_SLIPPAGE_GAP" in codes
    assert len(audit["suggestions"]) >= 4

    latest_path, hist_path = persist_stability_audit(tmp_path, audit)
    assert latest_path.is_file() and hist_path.is_file()

    # Run next 8h slot -> verifies previous audit lookup & delta calculation
    prev = load_previous_stability_audit(tmp_path, exclude_slot="2026-12-04_00h")
    assert prev is not None and prev["slot_vn"] == "2026-12-03_16h"

    msg = format_8h_telegram_report(audit, public_url="https://pulse.freqpilot.dev")
    assert "KIỂM TOÁN ỔN ĐỊNH &amp; BẤT THƯỜNG 8H (2026-12-03_16h VN)" in msg
    assert "AGTUSDT×2" in msg
    assert "Gợi ý cải tiến phương pháp" in msg


def test_compute_btc_atr_shock_strictly_pit_and_detects_spike() -> None:
    from dao_vang.portfolio.service import compute_btc_atr_shock_from_klines

    base_ms = int(datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    klines = []
    # 720 calm bars (range ~1% of close=100) + 14 shock bars (range ~4% of close=90) + 1 forming bar
    for i in range(735):
        open_ms = base_ms + i * 3_600_000
        close_ms = open_ms + 3_599_999
        if i < 720:
            c, h, lo = 100.0, 100.5, 99.5
        elif i < 734:
            c, h, lo = 90.0, 91.8, 88.2
        else:
            # Incomplete forming bar with absurd spike -> must be excluded by PIT guard
            c, h, lo = 50.0, 120.0, 40.0
        klines.append([open_ms, c, h, lo, c, 1000.0, close_ms])

    now_ms = base_ms + 734 * 3_600_000 + 60_000  # 1 minute into bar 734 (bar 734 still forming)
    info = compute_btc_atr_shock_from_klines(klines, now_ms=now_ms)
    assert info is not None
    assert info["bars_used"] == 720
    assert info["atr_ratio"] >= 2.2
    assert info["atr14_pct"] > info["med30d_atr_pct"] * 2.2


def test_blended_daily_loss_circuit_breaker_and_atr_shock_audit(tmp_path: Path) -> None:
    manifest = load_strategies_manifest()
    t0 = datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc)

    def _enter_c(idx: int, sym: str, ts: datetime, px: float = 100.0) -> StrategyIntent:
        return StrategyIntent(
            intent_id=f"dikibagast_ema_rsi_1h|{sym}|{idx}",
            strategy_id="dikibagast_ema_rsi_1h",
            symbol=sym,
            side="LONG",
            action="ENTER",
            signal_time_utc=ts,
            reference_price=px,
            conviction=0.8,
            stop_loss=px * 0.5,
            exit_mode="signal_exit",
            max_notional_pct=20.0,
            timeframe="1h",
            provenance_sha256="355afab9d5",
        )

    # 1. Open BTCUSDT LONG (notional = 30% * 20% = 6% NAV -> $600)
    s1 = update_blended_shadow(
        storage_dir=tmp_path,
        manifest=manifest,
        intents=[_enter_c(1, "BTCUSDT", t0, px=100.0)],
        live_prices={"BTCUSDT": 100.0, "ETHUSDT": 100.0},
        now=t0,
        fetch_funding=False,
        btc_atr_shock_info={"atr_ratio": 1.1, "atr14_pct": 0.9, "med30d_atr_pct": 0.82, "bar_close_utc": t0.isoformat()},
    )
    assert s1["market_guards"]["atr_shock_active"] is False
    assert s1["market_guards"]["daily_loss_pause_active"] is False

    # 2. BTC crashes -45% (6% * 45% = -2.7% NAV >= 2.5% rolling 24h loss cap!) -> triggers 12h pause & blocks ETH entry
    t1 = t0 + timedelta(hours=1)
    s2 = update_blended_shadow(
        storage_dir=tmp_path,
        manifest=manifest,
        intents=[_enter_c(2, "ETHUSDT", t1, px=100.0)],
        live_prices={"BTCUSDT": 55.0, "ETHUSDT": 100.0},
        now=t1,
        fetch_funding=False,
        btc_atr_shock_info={"atr_ratio": 2.45, "atr14_pct": 2.0, "med30d_atr_pct": 0.82, "bar_close_utc": t1.isoformat()},
    )
    vip2 = next(a for a in s2["accounts"] if a["scenario_id"] == "standard_vip6")
    assert s2["market_guards"]["daily_loss_pause_active"] is True
    assert s2["market_guards"]["atr_shock_active"] is True
    assert vip2["open_positions_count"] == 1  # ETHUSDT entry blocked
    assert vip2["rejected"].get("daily_loss_circuit_breaker", 0) >= 1

    # 3. Verify 8h stability audit surfaces both active market guards cleanly
    audit = evaluate_stability_audit(now_utc=t1, portfolio_snapshot=s2)
    codes = {a["code"] for a in audit["anomalies"]}
    assert "BTC_ATR_SHOCK_GUARD_ACTIVE" in codes
    assert "DAILY_LOSS_CIRCUIT_BREAKER_ACTIVE" in codes
    msg = format_8h_telegram_report(audit)
    assert "Chốt chặn Sốc" in msg
    assert "TẠM DỪNG MỞ MỚI" in msg

    # 4. After 13h cooldown & normal ATR (1.2x), new entry resumes automatically without infinite re-lock
    t2 = t1 + timedelta(hours=13)
    s3 = update_blended_shadow(
        storage_dir=tmp_path,
        manifest=manifest,
        intents=[_enter_c(3, "ETHUSDT", t2, px=100.0)],
        live_prices={"BTCUSDT": 55.0, "ETHUSDT": 100.0},
        now=t2,
        fetch_funding=False,
        btc_atr_shock_info={"atr_ratio": 1.2, "atr14_pct": 1.0, "med30d_atr_pct": 0.82, "bar_close_utc": t2.isoformat()},
    )
    vip3 = next(a for a in s3["accounts"] if a["scenario_id"] == "standard_vip6")
    assert s3["market_guards"]["daily_loss_pause_active"] is False
    assert s3["market_guards"]["atr_shock_active"] is False
    assert vip3["open_positions_count"] == 2  # ETHUSDT admitted after cooldown!


def test_funding_bleed_ignores_single_historical_outlier_but_flags_systemic_7d_bleed() -> None:
    now_utc = datetime(2026, 12, 9, 16, 0, tzinfo=timezone.utc)
    # Case 1: Single outlier trade (MEMEUSDT -0.327%) while open positions earn positive funding -> NO false YELLOW
    pump_single_outlier = {
        "updated_at": now_utc.isoformat(),
        "shadow_paper": {
            "accounts": [
                {
                    "scenario_id": "standard_vip6",
                    "equity": 10040.0,
                    "net_return_pct": 0.40,
                    "max_dd_pct": 4.1,
                    "funding_pct": -0.28,
                    "open_positions": [{"symbol": "B2USDT", "funding": 1.07}],
                    "recent_closed_trades": [
                        {"symbol": "MEMEUSDT", "funding_pct": -0.327, "exit_utc": (now_utc - timedelta(days=2)).isoformat()},
                        {"symbol": "ARXUSDT", "funding_pct": 0.022, "exit_utc": (now_utc - timedelta(days=1)).isoformat()},
                    ],
                },
                {"scenario_id": "stress_regular", "equity": 9975.0, "net_return_pct": -0.25},
            ]
        },
    }
    audit_ok = evaluate_stability_audit(now_utc=now_utc, pump_snapshot=pump_single_outlier)
    assert "FUNDING_BLEED" not in {a["code"] for a in audit_ok["anomalies"]}

    # Case 2: Systemic funding bleed (>= 2 trades with <= -0.05% each summing <= -0.15% in 7d) -> MUST warn
    pump_systemic = {
        "updated_at": now_utc.isoformat(),
        "shadow_paper": {
            "accounts": [
                {
                    "scenario_id": "standard_vip6",
                    "equity": 10010.0,
                    "net_return_pct": 0.10,
                    "max_dd_pct": 4.1,
                    "funding_pct": -0.30,
                    "open_positions": [],
                    "recent_closed_trades": [
                        {"symbol": "MEMEUSDT", "funding_pct": -0.12, "exit_utc": (now_utc - timedelta(days=2)).isoformat()},
                        {"symbol": "RIVERUSDT", "funding_pct": -0.09, "exit_utc": (now_utc - timedelta(days=1)).isoformat()},
                    ],
                },
                {"scenario_id": "stress_regular", "equity": 9950.0, "net_return_pct": -0.50},
            ]
        },
    }
    audit_warn = evaluate_stability_audit(now_utc=now_utc, pump_snapshot=pump_systemic)
    assert "FUNDING_BLEED" in {a["code"] for a in audit_warn["anomalies"]}
