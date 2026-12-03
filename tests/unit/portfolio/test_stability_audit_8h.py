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
