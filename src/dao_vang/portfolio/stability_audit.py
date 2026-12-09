"""8-Hour System Stability, Anomaly Detection & Strategy Improvement Audit.

Evaluates infrastructure freshness and cross-track trading behavior every 8 hours
(00:00, 08:00, 16:00 Vietnam time — aligned with Binance Futures 8h funding cycles)
to detect pipeline bugs (e.g., timezone rejection starvation), repeated stop-loss
whipsaws, funding bleed, slippage divergence, and drawdown breaches early.

Strictly read-only with respect to trading execution (`orders_allowed: false`);
dispatches operational digests ONLY to the private `telegram.shadow_chat_id`.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from dao_vang.domain.time import as_system_timezone
from dao_vang.fibo_short.scanner_lane import _atomic_json_write

AUDIT_INTERVAL_HOURS = 8
AUDIT_SLOTS_VN = (0, 8, 16)
MAX_HISTORY_RECORDS = 180  # ~60 days of 8h checkpoints


def _parse_iso_ts(raw: Any) -> float | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def _age_seconds(raw_ts: Any, now_ts: float) -> float | None:
    ts = _parse_iso_ts(raw_ts)
    if ts is None:
        return None
    return round(max(0.0, now_ts - ts), 1)


def current_8h_slot_vn(now_utc: datetime) -> str:
    """Return canonical 8h slot key in Vietnam time, e.g. `2026-12-03_16h`."""
    vn_dt = as_system_timezone(now_utc.astimezone(timezone.utc))
    slot_hour = (vn_dt.hour // AUDIT_INTERVAL_HOURS) * AUDIT_INTERVAL_HOURS
    return f"{vn_dt.strftime('%Y-%m-%d')}_{slot_hour:02d}h"


def _find_acc(accounts: list[dict[str, Any]] | None, scenario_id: str) -> dict[str, Any]:
    for a in accounts or []:
        if isinstance(a, dict) and a.get("scenario_id") == scenario_id:
            return a
    return {}


def _find_policy_acc(
    accounts: list[dict[str, Any]] | None, policy_id: str, scenario_id: str
) -> dict[str, Any]:
    for a in accounts or []:
        if (
            isinstance(a, dict)
            and a.get("policy_id") == policy_id
            and a.get("scenario_id") == scenario_id
        ):
            return a
    return {}


def evaluate_stability_audit(
    *,
    now_utc: datetime,
    ready_payload: dict[str, Any] | None = None,
    paper_oos_payload: dict[str, Any] | None = None,
    fibo_snapshot: dict[str, Any] | None = None,
    pump_snapshot: dict[str, Any] | None = None,
    portfolio_snapshot: dict[str, Any] | None = None,
    execution_dashboard: dict[str, Any] | None = None,
    previous_audit: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run all 8h stability & trading anomaly detectors and synthesize improvement actions."""
    now_utc = now_utc.astimezone(timezone.utc)
    now_ts = now_utc.timestamp()
    vn_dt = as_system_timezone(now_utc)
    slot_vn = current_8h_slot_vn(now_utc)

    anomalies: list[dict[str, Any]] = []
    suggestions: list[str] = []

    def _add_anomaly(
        code: str,
        severity: str,
        track: str,
        title_vi: str,
        detail: str,
        suggestion_vi: str,
    ) -> None:
        anomalies.append(
            {
                "code": code,
                "severity": severity,  # CRITICAL | WARN | INFO
                "track": track,
                "title_vi": title_vi,
                "detail": detail,
                "suggestion_vi": suggestion_vi,
            }
        )
        if suggestion_vi and suggestion_vi not in suggestions:
            suggestions.append(suggestion_vi)

    # 1. Infrastructure & Freshness checks
    checks = (ready_payload or {}).get("checks") or {}
    scanner_chk = checks.get("scanner") or {}
    disk_chk = checks.get("disk") or {}
    disk_used_pct = float(disk_chk.get("used_percent") or 0.0) if disk_chk else None
    disk_free_gb = (
        round(float(disk_chk["free_bytes"]) / 1e9, 2)
        if isinstance(disk_chk.get("free_bytes"), (int, float))
        else None
    )

    fibo_age = _age_seconds((fibo_snapshot or {}).get("updated_at"), now_ts)
    pump_age = _age_seconds((pump_snapshot or {}).get("updated_at"), now_ts)
    port_age = _age_seconds((portfolio_snapshot or {}).get("updated_at_utc"), now_ts)
    oos_hb_age = float(((paper_oos_payload or {}).get("health") or {}).get("heartbeat_age_sec") or 0.0)
    exec_healthy = bool((execution_dashboard or {}).get("healthy")) if execution_dashboard else None

    if ready_payload and ready_payload.get("status") != "ok":
        _add_anomaly(
            "READY_DEGRADED",
            "CRITICAL",
            "INFRA",
            "Cổng /api/ready không ở trạng thái OK",
            f"status={ready_payload.get('status')}",
            "Kiểm tra container web/scanner trên Oracle VPS và nhật ký watchdog.",
        )

    for label, age_s in (
        ("Fibo Short", fibo_age),
        ("Pump-Dump", pump_age),
        ("Portfolio Blended", port_age),
    ):
        if age_s is not None and age_s > 1200.0:
            _add_anomaly(
                "STALE_SNAPSHOT",
                "CRITICAL",
                "INFRA",
                f"Snapshot {label} bị trễ quá 20 phút",
                f"age={age_s:.0f}s (>1200s)",
                f"Kiểm tra vòng quét scanner daemon cho {label}; kiểm tra lỗi API Binance hoặc khóa DB.",
            )

    if paper_oos_payload and oos_hb_age > 360.0:
        _add_anomaly(
            "PAPER_OOS_STALE",
            "CRITICAL",
            "A",
            "Daemon Paper OOS 12 TK chậm nhịp tim",
            f"heartbeat_age={oos_hb_age:.0f}s (>360s)",
            "Kiểm tra container daovang-oracle-paper_oos và tiến độ tải Parquet hàng giờ.",
        )

    if exec_healthy is False:
        _add_anomaly(
            "EXECUTION_UNHEALTHY",
            "CRITICAL",
            "A",
            "Dịch vụ Thực thi Paper $10k không khỏe",
            f"pause={(execution_dashboard or {}).get('pause')}",
            "Kiểm tra log container daovang-oracle-execution và trạng thái pause.",
        )

    if disk_used_pct is not None and disk_used_pct >= 80.0:
        _add_anomaly(
            "DISK_PRESSURE",
            "CRITICAL",
            "INFRA",
            "Ổ đĩa VPS vượt ngưỡng 80%",
            f"used={disk_used_pct:.1f}%, free={disk_free_gb}GB",
            "Kiểm tra watchdog dọn `.ro_copy` DuckDB và log Docker trên VPS.",
        )

    # 2. Extract Track Metrics on Unified $10,000 Base
    oos_n3_vip = _find_policy_acc((paper_oos_payload or {}).get("accounts"), "sniper_risk", "standard_vip6")
    oos_n3_str = _find_policy_acc((paper_oos_payload or {}).get("accounts"), "sniper_risk", "stress_regular")
    ch_accounts = ((paper_oos_payload or {}).get("challenger_v427") or {}).get("accounts") or (
        ((fibo_snapshot or {}).get("challenger_v427") or {}).get("accounts") or []
    )
    ch_vip = _find_acc(ch_accounts, "standard_vip6")
    ch_str = _find_acc(ch_accounts, "stress_regular")

    pm_accounts = ((pump_snapshot or {}).get("shadow_paper") or {}).get("accounts") or []
    pm_vip = _find_acc(pm_accounts, "standard_vip6")
    pm_str = _find_acc(pm_accounts, "stress_regular")

    bl_accounts = (portfolio_snapshot or {}).get("accounts") or []
    bl_vip = _find_acc(bl_accounts, "standard_vip6")
    bl_str = _find_acc(bl_accounts, "stress_regular")
    c_accounts = (portfolio_snapshot or {}).get("track_c_standalone") or []
    c_vip = _find_acc(c_accounts, "standard_vip6")
    market_guards = dict((portfolio_snapshot or {}).get("market_guards") or {})

    exec_acct = (execution_dashboard or {}).get("account") or {}
    exec_totals = (execution_dashboard or {}).get("totals") or {}
    exec_micro = (execution_dashboard or {}).get("microstructure_summary") or {}
    exec_eq = float(exec_acct["equity"]) if exec_acct.get("equity") is not None else None
    exec_dd_pct = round(float(exec_acct.get("drawdown") or 0.0) * 100.0, 2) if exec_acct else None

    tracks: dict[str, dict[str, Any]] = {
        "A_n3_vip6": {
            "equity": float(oos_n3_vip.get("equity") or 10000.0),
            "net_return_pct": float(oos_n3_vip.get("net_return_pct") or 0.0),
            "stress_return_pct": float(oos_n3_str.get("net_return_pct") or 0.0),
            "max_dd_pct": float(oos_n3_vip.get("max_dd_pct") or 0.0),
            "open": int(oos_n3_vip.get("open_positions_count") or 0),
            "closed": int(oos_n3_vip.get("closed_trades_count") or 0),
        },
        "A_challenger_v427": {
            "equity": float(ch_vip.get("equity") or 10000.0),
            "net_return_pct": float(ch_vip.get("net_return_pct") or 0.0),
            "stress_return_pct": float(ch_str.get("net_return_pct") or 0.0),
            "max_dd_pct": float(ch_vip.get("max_dd_pct") or 0.0),
            "open": int(ch_vip.get("open_positions_count") or 0),
            "closed": int(ch_vip.get("closed_trades_count") or 0),
            "g2_blocked": int((ch_vip.get("rejected") or {}).get("negative_funding_short_squeeze_guard") or 0),
        },
        "A_execution_10k": {
            "equity": round(exec_eq, 2) if exec_eq is not None else None,
            "net_return_pct": round((exec_eq / 10000.0 - 1.0) * 100.0, 4) if exec_eq is not None else None,
            "max_dd_pct": exec_dd_pct,
            "open": len((execution_dashboard or {}).get("positions") or []),
            "closed": int(exec_totals.get("closed_count") or 0),
            "l2_samples": int(exec_micro.get("samples") or 0),
            "median_l2_impact_bps": exec_micro.get("median_l2_impact_bps"),
        },
        "B_pump_shadow": {
            "equity": float(pm_vip.get("equity") or 10000.0),
            "net_return_pct": float(pm_vip.get("net_return_pct") or 0.0),
            "stress_return_pct": float(pm_str.get("net_return_pct") or 0.0),
            "max_dd_pct": float(pm_vip.get("max_dd_pct") or 0.0),
            "open": int(pm_vip.get("open_positions_count") or 0),
            "closed": int(pm_vip.get("closed_trades_count") or 0),
            "funding_pct": float(pm_vip.get("funding_pct") or 0.0),
            "pit_total": int(((pump_snapshot or {}).get("pit_ledger") or {}).get("total_pit_records") or 0),
        },
        "C_dikibagast": {
            "equity": float(c_vip.get("equity") or 10000.0),
            "net_return_pct": float(c_vip.get("net_return_pct") or 0.0),
            "max_dd_pct": float(c_vip.get("max_dd_pct") or 0.0),
            "open": int(c_vip.get("open_positions_count") or 0),
            "closed": int(c_vip.get("closed_trades_count") or 0),
        },
        "BLENDED": {
            "equity": float(bl_vip.get("equity") or 10000.0),
            "net_return_pct": float(bl_vip.get("net_return_pct") or 0.0),
            "stress_return_pct": float(bl_str.get("net_return_pct") or 0.0),
            "max_dd_pct": float(bl_vip.get("max_dd_pct") or 0.0),
            "open": int(bl_vip.get("open_positions_count") or 0),
            "closed": int(bl_vip.get("closed_trades_count") or 0),
            "funding_pct": float(bl_vip.get("funding_pct") or 0.0),
            "conflicts": int(bl_vip.get("conflicts_count") or 0),
            "rejected": dict(bl_vip.get("rejected") or {}),
            "attribution_pnl": dict(bl_vip.get("attribution_pnl") or {}),
            "corr_days": int(((portfolio_snapshot or {}).get("correlation") or {}).get("observed_return_days") or 0),
            "market_guards": market_guards,
        },
    }

    # Compute 8h deltas vs previous audit
    prev_tracks = (previous_audit or {}).get("tracks") or {}
    deltas_8h: dict[str, dict[str, Any]] = {}
    for k, cur in tracks.items():
        prev = prev_tracks.get(k) or {}
        if cur.get("net_return_pct") is not None and prev.get("net_return_pct") is not None:
            deltas_8h[k] = {
                "return_pct_delta": round(float(cur["net_return_pct"]) - float(prev["net_return_pct"]), 4),
                "closed_delta": int(cur.get("closed") or 0) - int(prev.get("closed") or 0),
            }

    # 3. Anomaly Detectors for Strategy & Pipeline Quality
    # 3a. Technical rejection spikes in Blended (timestamp / schema bugs)
    prev_bl_rej = (prev_tracks.get("BLENDED") or {}).get("rejected") or {}
    cur_bl_rej = tracks["BLENDED"]["rejected"]
    tech_keys = (
        "future_signal_timestamp",
        "naive_signal_timestamp",
        "stale_signal",
        "invalid_symbol",
        "invalid_stop_loss",
        "invalid_reference_price",
    )
    for rk in tech_keys:
        cur_v = int(cur_bl_rej.get(rk) or 0)
        prev_v = int(prev_bl_rej.get(rk) or 0)
        delta_v = cur_v - prev_v
        if (previous_audit is not None and delta_v > 0) or (previous_audit is None and cur_v >= 5):
            _add_anomaly(
                f"TECH_REJECT_{rk.upper()}",
                "CRITICAL",
                "BLENDED",
                f"Bộ trộn từ chối tín hiệu do lỗi kỹ thuật `{rk}`",
                f"total={cur_v}, delta_8h=+{delta_v}",
                f"Kiểm tra ngay adapter nguồn phát sinh `{rk}` để không bỏ lỡ tín hiệu thật vào danh mục Hỗn hợp.",
            )

    # 3b. Track A Starvation in Blended (Track A active in Challenger, zero trades/open in Blended)
    bl_open_positions = bl_vip.get("open_positions") or []
    bl_closed_trades = bl_vip.get("recent_closed_trades") or []
    a_in_blended = any(
        any(leg.get("strategy_id") == "fibo_short_v421" for leg in (p.get("attributions") or []))
        for p in (*bl_open_positions, *bl_closed_trades)
    )
    if (tracks["A_challenger_v427"]["open"] + tracks["A_challenger_v427"]["closed"]) >= 3 and not a_in_blended:
        _add_anomaly(
            "TRACK_A_STARVATION",
            "WARN",
            "BLENDED",
            "Nhánh A đang có nhiều lệnh ở Challenger nhưng chưa vào Hỗn hợp",
            f"challenger_active={tracks['A_challenger_v427']['open']}, closed={tracks['A_challenger_v427']['closed']}, blended_A=0",
            "Đối chiếu điều kiện lọc giữa fibo_short_adapter.py và ChallengerV427 (múi giờ, max_positions, ngưỡng conviction).",
        )

    # 3c. Repeated Stop-Loss on same symbol within 48h (whipsaw detector)
    for track_label, closed_list in (
        ("BLENDED", bl_closed_trades),
        ("B", pm_vip.get("recent_closed_trades") or []),
        ("A", ch_vip.get("recent_closed_trades") or []),
    ):
        sl_counts: Counter[str] = Counter()
        for tr in closed_list:
            reason = str(tr.get("exit_reason") or "").lower()
            if "stop" not in reason and "sl" not in reason:
                continue
            exit_ts = _parse_iso_ts(tr.get("exit_utc"))
            if exit_ts is not None and (now_ts - exit_ts) <= 48 * 3600:
                sym = str(tr.get("symbol") or "").upper()
                if sym:
                    sl_counts[sym] += 1
        repeat_syms = {s: c for s, c in sl_counts.items() if c >= 2}
        if repeat_syms:
            _add_anomaly(
                "REPEAT_SL_SAME_SYMBOL",
                "WARN",
                track_label,
                f"Trùng mã dính SL liên tiếp trong 48h ({track_label})",
                ", ".join(f"{s}×{c}" for s, c in sorted(repeat_syms.items())),
                f"Tăng thời gian cooldown sau SL hoặc bổ sung bộ lọc nhiễu râu/thanh khoản cho các mã bị quét lặp ở {track_label}.",
            )

    # 3d. Funding Bleed detector (7-day rolling window with systemic check so a single old outlier trade
    # does not pin audit status to YELLOW indefinitely while active positions have positive funding)
    for track_label, acc_data, raw_acc in (
        ("B", tracks["B_pump_shadow"], pm_vip),
        ("BLENDED", tracks["BLENDED"], bl_vip),
    ):
        fr_pct = float(acc_data.get("funding_pct") or 0.0)
        closed_hist = raw_acc.get("recent_closed_trades") or []
        open_hist = raw_acc.get("open_positions") or []
        if closed_hist or open_hist:
            fr_7d_pct = 0.0
            neg_trades_7d = 0
            for tr in closed_hist:
                exit_ts = _parse_iso_ts(tr.get("exit_utc"))
                if exit_ts is not None and (now_ts - exit_ts) <= 7 * 86400:
                    f_val = float(tr.get("funding_pct") or 0.0)
                    fr_7d_pct += f_val
                    if f_val <= -0.05:
                        neg_trades_7d += 1
            for pos in open_hist:
                f_usd = float(pos.get("funding") or 0.0)
                f_pct = f_usd / 100.0  # $10,000 unified base -> 1% NAV = $100
                fr_7d_pct += f_pct
                if f_pct <= -0.05:
                    neg_trades_7d += 1
            is_systemic_bleed = (fr_7d_pct <= -0.15 and neg_trades_7d >= 2) or (fr_7d_pct <= -0.50)
            if is_systemic_bleed:
                _add_anomaly(
                    "FUNDING_BLEED",
                    "WARN",
                    track_label,
                    f"Chi phí Funding âm 7 ngày bào mòn lợi nhuận ({track_label})",
                    f"funding_7d={fr_7d_pct:+.4f}% NAV ({neg_trades_7d} lệnh âm), cumulative={fr_pct:+.4f}%",
                    f"Nâng chốt chặn min_funding_bps (ví dụ từ -5 bps lên -2 bps hoặc 0 bps) cho nhánh {track_label}.",
                )
        elif fr_pct <= -0.15:
            _add_anomaly(
                "FUNDING_BLEED",
                "WARN",
                track_label,
                f"Chi phí Funding âm bào mòn lợi nhuận ({track_label})",
                f"cumulative_funding={fr_pct:+.4f}% NAV",
                f"Nâng chốt chặn min_funding_bps (ví dụ từ -5 bps lên -2 bps hoặc 0 bps) cho nhánh {track_label}.",
            )

    # 3e. VIP6 vs Stress Divergence (liquidity sensitivity detector)
    for track_label, name, acc_data in (
        ("A", "Challenger v4.0.27", tracks["A_challenger_v427"]),
        ("B", "Pump-Dump", tracks["B_pump_shadow"]),
        ("BLENDED", "Hỗn hợp A+B+C", tracks["BLENDED"]),
    ):
        vip_r = float(acc_data.get("net_return_pct") or 0.0)
        str_r = float(acc_data.get("stress_return_pct") or 0.0)
        gap = vip_r - str_r
        if gap >= 1.5:
            _add_anomaly(
                "STRESS_SLIPPAGE_GAP",
                "WARN",
                track_label,
                f"Chênh lệch VIP6 vs Stress giãn rộng ở {name}",
                f"VIP6={vip_r:+.2f}% vs Stress={str_r:+.2f}% (gap={gap:.2f}%)",
                f"Ưu tiên lệnh Limit Pullback hoặc tăng ngưỡng độ sâu L2 tối thiểu cho {name} để giảm độ nhạy trượt giá.",
            )

    # 3f. L2 Entry Slippage Telemetry Breach ($10k / $50k)
    l2_tel = (portfolio_snapshot or {}).get("l2_telemetry") or {}
    overall_l2 = l2_tel.get("overall") or {}
    med_imp_10k = overall_l2.get("median_l2_impact_10k_bps")
    exhausted_50k = int(overall_l2.get("depth_exhausted_50k_count") or 0)
    if med_imp_10k is not None and float(med_imp_10k) > 15.0:
        _add_anomaly(
            "L2_IMPACT_10K_HIGH",
            "WARN",
            "BLENDED",
            "Trượt giá sổ lệnh L2 thực tế mức $10k vượt 15 bps",
            f"median_l2_impact_10k={float(med_imp_10k):.2f} bps (samples={overall_l2.get('samples')})",
            "Giảm quy mô tối đa mỗi mã hoặc nâng ngưỡng độ sâu bid/ask 50 bps trước khi vào lệnh.",
        )
    if exhausted_50k > 0:
        _add_anomaly(
            "L2_DEPTH_EXHAUSTED_50K",
            "INFO",
            "BLENDED",
            "Ghi nhận lệnh vượt độ sâu sổ lệnh ở quy mô $50k",
            f"depth_exhausted_50k_count={exhausted_50k}",
            "Giữ trần kích thước cứng theo độ sâu sổ lệnh (đặc biệt Nhánh B) nếu mở rộng danh mục lên $50k.",
        )

    # 3g. Drawdown Early Warning
    bl_dd = tracks["BLENDED"]["max_dd_pct"]
    if bl_dd >= 7.2:  # 60% of 12% drawdown_pause_pct
        _add_anomaly(
            "BLENDED_DRAWDOWN_HIGH",
            "CRITICAL" if bl_dd >= 10.0 else "WARN",
            "BLENDED",
            "Drawdown danh mục Hỗn hợp tiến sát cầu dao 12%",
            f"max_dd={bl_dd:.2f}% (pause_cap=12.0%)",
            "Rà lại attribution từng nhánh A/B/C và tạm giảm trọng số nhánh đang gây lỗ liên tiếp.",
        )
    if exec_dd_pct is not None and exec_dd_pct >= 10.0:
        _add_anomaly(
            "EXECUTION_DRAWDOWN_HIGH",
            "CRITICAL" if exec_dd_pct >= 15.0 else "WARN",
            "A",
            "Drawdown sổ Paper $10k vượt 10%",
            f"drawdown={exec_dd_pct:.2f}% (pause_cap=20.0%)",
            "Kiểm tra chế độ phòng thủ BTC 0.5x và nhật ký trượt giá L1/L2 của Paper $10k.",
        )

    # 3h. Market Shock & Rolling 24h Loss Circuit Breakers
    if market_guards.get("atr_shock_active"):
        ratio_v = market_guards.get("btc_atr_ratio")
        cap_v = market_guards.get("btc_atr_shock_cap", 2.2)
        atr_pct_v = market_guards.get("btc_atr14_pct")
        sb_tag = "STRONG_BEAR (K3)" if market_guards.get("strong_bear_active") else "Bình thường"
        _add_anomaly(
            "BTC_ATR_SHOCK_GUARD_ACTIVE",
            "INFO",
            "BLENDED",
            f"Chốt chặn Sốc Biến động BTC ATR ({sb_tag}) đang tạm dừng mở lệnh mới",
            f"BTC ATR ratio={ratio_v}× >= {cap_v}× (ATR14={atr_pct_v}%, mode={sb_tag})",
            "Cơ chế bảo vệ G3 bất đối xứng K3 (2.2× bình thường / 3.0× Strong Bear, kiểm chứng 6 năm PIT) đang chặn mở mới vùng quá nóng; vẫn giữ nguyên quản trị TP/SL vị thế đang mở.",
        )
    if market_guards.get("daily_loss_pause_active"):
        loss24_v = market_guards.get("daily_loss_24h_pct")
        cap24_v = market_guards.get("daily_loss_pause_pct", 2.5)
        cd_h = market_guards.get("daily_loss_cooldown_hours", 12)
        _add_anomaly(
            "DAILY_LOSS_CIRCUIT_BREAKER_ACTIVE",
            "WARN",
            "BLENDED",
            "Cầu dao lỗ cuốn chiếu 24h đang tạm dừng mở mới",
            f"loss_24h={loss24_v}% >= {cap24_v}% (nghỉ {cd_h}h)",
            "Cầu dao bảo vệ đuôi rủi ro đang khóa mở mới 12h để chặn chuỗi lệnh lỗ liên hoàn; rà soát attribution nhánh gây lỗ sau kỳ nghỉ.",
        )

    severities = {a["severity"] for a in anomalies}
    overall_status = "RED" if "CRITICAL" in severities else ("YELLOW" if "WARN" in severities else "GREEN")

    return {
        "version": "stability_audit_8h_v1",
        "audit_id": f"audit_{slot_vn}",
        "slot_vn": slot_vn,
        "checked_at_utc": now_utc.isoformat(),
        "checked_at_vn": vn_dt.strftime("%Y-%m-%d %H:%M:%S +07"),
        "interval_hours": AUDIT_INTERVAL_HOURS,
        "status": overall_status,
        "market_guards": market_guards,
        "infra": {
            "ready_status": (ready_payload or {}).get("status"),
            "scanner_heartbeat_age_s": scanner_chk.get("heartbeat_age_seconds"),
            "fibo_snapshot_age_s": fibo_age,
            "pump_snapshot_age_s": pump_age,
            "portfolio_snapshot_age_s": port_age,
            "paper_oos_heartbeat_age_s": round(oos_hb_age, 1) if paper_oos_payload else None,
            "execution_healthy": exec_healthy,
            "disk_used_pct": disk_used_pct,
            "disk_free_gb": disk_free_gb,
        },
        "tracks": tracks,
        "deltas_8h": deltas_8h,
        "anomalies": anomalies,
        "anomaly_counts": {
            "critical": sum(1 for a in anomalies if a["severity"] == "CRITICAL"),
            "warn": sum(1 for a in anomalies if a["severity"] == "WARN"),
            "info": sum(1 for a in anomalies if a["severity"] == "INFO"),
        },
        "suggestions": suggestions,
    }


def persist_stability_audit(storage_dir: Path, audit: dict[str, Any]) -> tuple[Path, Path]:
    """Atomically write latest 8h audit JSON and append to rolling JSONL history."""
    out_dir = Path(storage_dir) / "portfolio"
    out_dir.mkdir(parents=True, exist_ok=True)
    latest_path = out_dir / "stability_audit_latest.json"
    history_path = out_dir / "stability_audit_8h.jsonl"

    records: list[dict[str, Any]] = []
    if history_path.is_file():
        for line in history_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    records.append(obj)
            except json.JSONDecodeError:
                continue

    # Replace same 8h slot if re-run inside same window, otherwise append
    slot = audit.get("slot_vn")
    if records and records[-1].get("slot_vn") == slot:
        records[-1] = audit
    else:
        records.append(audit)
    records = records[-MAX_HISTORY_RECORDS:]

    tmp_hist = history_path.with_suffix(".jsonl.tmp")
    tmp_hist.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
        encoding="utf-8",
    )
    tmp_hist.replace(history_path)

    latest_payload = {
        "latest": audit,
        "history": records[-24:],  # Last 8 days of 8h checkpoints for UI/API
    }
    _atomic_json_write(latest_path, latest_payload)
    return latest_path, history_path


def load_previous_stability_audit(storage_dir: Path, *, exclude_slot: str | None = None) -> dict[str, Any] | None:
    """Load the most recent prior 8h audit record (for computing 8h deltas)."""
    history_path = Path(storage_dir) / "portfolio" / "stability_audit_8h.jsonl"
    if not history_path.is_file():
        return None
    lines = [ln.strip() for ln in history_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    for line in reversed(lines):
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            if exclude_slot and obj.get("slot_vn") == exclude_slot:
                continue
            return obj
    return None


def format_8h_telegram_report(audit: dict[str, Any], *, public_url: str = "") -> str:
    """Format concise Vietnamese 8h Stability & Anomaly Audit for private shadow_chat_id."""
    status = str(audit.get("status") or "GREEN")
    icon = {"GREEN": "🟢", "YELLOW": "🟡", "RED": "🔴"}.get(status, "⚪")
    slot_vn = escape(str(audit.get("slot_vn") or ""))
    infra = audit.get("infra") or {}
    tracks = audit.get("tracks") or {}
    deltas = audit.get("deltas_8h") or {}

    def _d_str(key: str) -> str:
        d = (deltas.get(key) or {}).get("return_pct_delta")
        return f" (8h <code>{float(d):+.2f}%</code>)" if d is not None else ""

    ch = tracks.get("A_challenger_v427") or {}
    ex = tracks.get("A_execution_10k") or {}
    pm = tracks.get("B_pump_shadow") or {}
    tc = tracks.get("C_dikibagast") or {}
    bl = tracks.get("BLENDED") or {}

    disk_part = (
        f" · Đĩa <code>{infra['disk_used_pct']:.1f}%</code> ({infra['disk_free_gb']}GB trống)"
        if infra.get("disk_used_pct") is not None
        else ""
    )

    lines = [
        f"{icon} <b>KIỂM TOÁN ỔN ĐỊNH &amp; BẤT THƯỜNG 8H ({slot_vn} VN)</b>",
        f"⚙️ <b>Hạ tầng:</b> Trạng thái <code>{status}</code>{disk_part}",
        f"🎯 <b>A · v4.0.27+G2:</b> <code>${float(ch.get('equity') or 10000):,.2f}</code> (<code>{float(ch.get('net_return_pct') or 0):+.2f}%</code>){_d_str('A_challenger_v427')} · Mở <code>{int(ch.get('open') or 0)}</code> · G2 <code>{int(ch.get('g2_blocked') or 0)}</code>",
    ]
    if ex.get("equity") is not None:
        lines.append(
            f"💵 <b>Paper $10k:</b> <code>${float(ex['equity']):,.2f}</code> (<code>{float(ex.get('net_return_pct') or 0):+.2f}%</code>){_d_str('A_execution_10k')} · DD <code>{float(ex.get('max_dd_pct') or 0):.2f}%</code> · L2 <code>{int(ex.get('l2_samples') or 0)}</code> mẫu"
        )
    lines.extend(
        [
            f"🔥 <b>B · Pump-Dump:</b> <code>${float(pm.get('equity') or 10000):,.2f}</code> (<code>{float(pm.get('net_return_pct') or 0):+.2f}%</code>){_d_str('B_pump_shadow')} · Mở <code>{int(pm.get('open') or 0)}/4</code> · PIT <code>{int(pm.get('pit_total') or 0)}</code>",
            f"📈 <b>C · Dikibagast:</b> <code>${float(tc.get('equity') or 10000):,.2f}</code> (<code>{float(tc.get('net_return_pct') or 0):+.2f}%</code>) · Mở <code>{int(tc.get('open') or 0)}</code> / Đóng <code>{int(tc.get('closed') or 0)}</code>",
            f"🔀 <b>Hỗn hợp A+B+C:</b> <code>${float(bl.get('equity') or 10000):,.2f}</code> (<code>{float(bl.get('net_return_pct') or 0):+.2f}%</code>){_d_str('BLENDED')} · DD <code>{float(bl.get('max_dd_pct') or 0):.2f}%</code> · Mở <code>{int(bl.get('open') or 0)}</code> / Đóng <code>{int(bl.get('closed') or 0)}</code> · Corr <code>{int(bl.get('corr_days') or 0)}/14d</code>",
        ]
    )

    mg = audit.get("market_guards") or bl.get("market_guards") or {}
    if isinstance(mg, dict) and (mg.get("btc_atr_ratio") is not None or mg.get("daily_loss_pause_active")):
        atr_r = mg.get("btc_atr_ratio")
        atr_cap = float(mg.get("btc_atr_shock_cap") or 2.2)
        atr_txt = f"{float(atr_r):.2f}×/{atr_cap:.1f}×" if atr_r is not None else "N/A"
        sb_badge = " · 🐻 STRONG BEAR K3" if mg.get("strong_bear_active") else ""
        atr_state = "⏸️ TẠM DỪNG MỞ MỚI" if mg.get("atr_shock_active") else "✅ Bình thường"
        loss24 = float(mg.get("daily_loss_24h_pct") or 0.0)
        loss_cap = float(mg.get("daily_loss_pause_pct") or 2.5)
        loss_state = " · 🔴 CẦU DAO 24H BẬT" if mg.get("daily_loss_pause_active") else ""
        lines.append(
            f"🛡️ <b>Chốt chặn Sốc:</b> BTC ATR <code>{atr_txt}</code> ({atr_state}){sb_badge} · Lỗ 24h <code>{loss24:.2f}%/{loss_cap:.1f}%</code>{loss_state}"
        )

    anomalies = audit.get("anomalies") or []
    if not anomalies:
        lines.append("✅ <b>Bất thường phát hiện:</b> Không có — 3 nhánh và bộ trộn hoạt động bình thường.")
    else:
        lines.append(f"⚠️ <b>Phát hiện {len(anomalies)} điểm bất thường / cần lưu ý:</b>")
        for item in anomalies[:5]:
            sev = str(item.get("severity") or "INFO")
            sev_ico = "🔴" if sev == "CRITICAL" else ("🟡" if sev == "WARN" else "ℹ️")
            lines.append(
                f"  {sev_ico} <b>[{escape(str(item.get('track') or ''))}]</b> {escape(str(item.get('title_vi') or ''))} — <code>{escape(str(item.get('detail') or ''))}</code>"
            )
        suggestions = audit.get("suggestions") or []
        if suggestions:
            lines.append("💡 <b>Gợi ý cải tiến phương pháp:</b>")
            for sug in suggestions[:3]:
                lines.append(f"  • {escape(str(sug))}")

    if public_url:
        url = f"{public_url.rstrip('/')}/#blended-portfolio"
        lines.append(f"🔗 <a href=\"{escape(url, quote=True)}\">Mở Danh Mục Hỗn Hợp &amp; Nhật Ký 8h</a>")
    return "\n".join(lines)
