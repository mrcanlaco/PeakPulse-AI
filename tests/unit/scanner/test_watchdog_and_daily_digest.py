"""Unit tests for VPS DuckDB stale-copy cleanup and unified 2-track daily digest."""

from __future__ import annotations

import importlib.util
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dao_vang.config.settings import AppSettings
from dao_vang.fibo_short.challenger_v427_shadow import (
    ChallengerV427ShadowStore,
    _init_account,
)
from dao_vang.fibo_short.scanner_lane import (
    evaluate_and_report_shadow_health,
    format_shadow_daily_telegram_report,
)


def _load_watchdog_module() -> Any:
    script_path = Path(__file__).resolve().parents[3] / "scripts" / "shadow_hourly_watchdog.py"
    spec = importlib.util.spec_from_file_location("shadow_hourly_watchdog", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _touch_with_size(path: Path, size_bytes: int, mtime: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size_bytes)
    os.utime(path, (mtime, mtime))


def test_cleanup_stale_duckdb_copies_preserves_live_and_active_snapshot(tmp_path: Path) -> None:
    watchdog = _load_watchdog_module()
    now_ts = 1_800_000_000.0
    data_dir = tmp_path / "data_live"
    data_dir.mkdir(parents=True)

    # Core live DuckDB files — must NEVER be touched regardless of age
    live_db = data_dir / "live.duckdb"
    live_wal = data_dir / "live.duckdb.wal"
    _touch_with_size(live_db, 1024, now_ts - 86400)
    _touch_with_size(live_wal, 512, now_ts - 86400)

    # Active read-snapshot referenced in JSON — must be protected even if old
    active_snap_dir = data_dir / "live.duckdb.read-snapshot-activegen"
    _touch_with_size(active_snap_dir / "live.duckdb", 2_000_000, now_ts - 20_000)
    os.utime(active_snap_dir, (now_ts - 20_000, now_ts - 20_000))
    (data_dir / "live.duckdb.read-snapshot.json").write_text(
        json.dumps(
            {
                "generation": "activegen",
                "file": "live.duckdb.read-snapshot-activegen/live.duckdb",
            }
        ),
        encoding="utf-8",
    )

    # Unreferenced stale snapshot dir (> 2h old) — MUST be pruned
    stale_snap_dir = data_dir / "live.duckdb.read-snapshot-oldgen"
    _touch_with_size(stale_snap_dir / "live.duckdb", 3_000_000, now_ts - 15_000)
    os.utime(stale_snap_dir, (now_ts - 15_000, now_ts - 15_000))

    # Unreferenced recent snapshot dir (< 2h old) — MUST be kept
    recent_snap_dir = data_dir / "live.duckdb.read-snapshot-newgen"
    _touch_with_size(recent_snap_dir / "live.duckdb", 1_000_000, now_ts - 300)
    os.utime(recent_snap_dir, (now_ts - 300, now_ts - 300))

    # `.ro_copy` files: newest MUST be kept even if > 2h; older stale pruned; recent kept
    newest_copy = data_dir / ".live.duckdb.9.ro_copy"
    recent_copy = data_dir / ".live.duckdb.8.ro_copy"
    stale_copy = data_dir / ".live.duckdb.1.ro_copy"
    _touch_with_size(newest_copy, 1_500_000, now_ts - 10_000)
    _touch_with_size(recent_copy, 1_500_000, now_ts - 600)
    _touch_with_size(stale_copy, 2_000_000, now_ts - 25_000)
    # Note: recent_copy has newer mtime than newest_copy so recent_copy is index 0,
    # newest_copy is index 1 (> 7200s old -> pruned) and stale_copy is index 2 (> 7200s -> pruned).
    # Let's make newest_copy genuinely newest (now_ts - 8000) and test recent_copy separately.
    os.utime(newest_copy, (now_ts - 100, now_ts - 100))
    os.utime(recent_copy, (now_ts - 600, now_ts - 600))

    # `.ro_copy.tmp` files: stale (> 15m) pruned, fresh (< 15m) kept
    stale_tmp = data_dir / ".live.duckdb.7.orphan.ro_copy.tmp"
    fresh_tmp = data_dir / ".live.duckdb.7.active.ro_copy.tmp"
    _touch_with_size(stale_tmp, 1_500_000, now_ts - 3_600)
    _touch_with_size(fresh_tmp, 500_000, now_ts - 60)

    res = watchdog._cleanup_stale_duckdb_copies(tmp_path, now_ts=now_ts)

    assert res["removed_entries"] == 3
    assert res["freed_mb"] >= 6

    # Protected & fresh files MUST survive
    assert live_db.exists()
    assert live_wal.exists()
    assert active_snap_dir.exists()
    assert recent_snap_dir.exists()
    assert newest_copy.exists()
    assert recent_copy.exists()
    assert fresh_tmp.exists()

    # Stale orphans MUST be deleted
    assert not stale_snap_dir.exists()
    assert not stale_copy.exists()
    assert not stale_tmp.exists()

    # Even if the single remaining `.ro_copy` becomes older than 2h, it MUST stay protected
    recent_copy.unlink()
    os.utime(newest_copy, (now_ts - 50_000, now_ts - 50_000))
    res_second = watchdog._cleanup_stale_duckdb_copies(tmp_path, now_ts=now_ts)
    assert res_second["removed_entries"] == 0
    assert newest_copy.exists()


def test_cleanup_stale_duckdb_copies_supports_oci_data_mount_dir(tmp_path: Path) -> None:
    watchdog = _load_watchdog_module()
    now_ts = 1_800_000_000.0
    oci_data = tmp_path / "data"
    oci_data.mkdir(parents=True)
    keep_new = oci_data / ".live.duckdb.8.ro_copy"
    prune_old = oci_data / ".live.duckdb.1.ro_copy"
    _touch_with_size(keep_new, 1_000_000, now_ts - 120)
    _touch_with_size(prune_old, 2_000_000, now_ts - 20_000)

    res = watchdog._cleanup_stale_duckdb_copies(tmp_path, now_ts=now_ts)
    assert res["removed_entries"] == 1
    assert res["freed_mb"] == 2
    assert keep_new.exists()
    assert not prune_old.exists()


def test_format_shadow_daily_telegram_report_includes_both_tracks_and_disk() -> None:
    now = datetime(2026, 12, 2, 1, 5, 0, tzinfo=timezone.utc)
    shadow_comparison = {
        "updated_at": now.isoformat(),
        "tracks": [
            {
                "track_id": "sniper_risk",
                "win_rate_pct": 62.5,
                "delta_win_rate_vs_legacy_pct": 8.4,
                "avg_trade_return_pct": 1.35,
                "max_dd_pct": 3.2,
            },
            {
                "track_id": "elite_sniper_risk",
                "win_rate_pct": 68.0,
                "avg_trade_return_pct": 1.9,
                "active_count": 2,
                "closed_count": 11,
            },
        ],
    }
    monitor_state = {"healthy_hours_last_24h": 24, "checked_hours_last_24h": 24}
    paper_oos_summary = {
        "status": "OBSERVING",
        "revision": 312,
        "open_positions": 3,
        "closed_trades": 14,
    }
    challenger_v427 = {
        "accounts": [
            {
                "scenario_id": "standard_vip6",
                "net_return_pct": 2.45,
                "max_dd_pct": 0.9,
                "open_positions_count": 1,
                "closed_trades_count": 4,
                "rejected": {"negative_funding_short_squeeze_guard": 3},
            },
            {
                "scenario_id": "stress_regular",
                "net_return_pct": 1.80,
                "max_dd_pct": 1.1,
                "open_positions_count": 1,
                "closed_trades_count": 4,
                "rejected": {},
            },
        ]
    }
    execution_summary = {
        "account": {"equity": 10042.75},
        "totals": {"closed_count": 6},
        "microstructure_summary": {
            "samples": 5,
            "median_spread_bps": 2.3,
            "median_l2_impact_bps": 4.1,
        },
    }
    pump_microcap_summary = {
        "pit_ledger": {"total_pit_records": 48, "in_band_pit_records": 19},
        "shadow_paper": {
            "accounts": [
                {
                    "scenario_id": "standard_vip6",
                    "net_return_pct": 0.65,
                    "open_positions_count": 2,
                    "closed_trades_count": 1,
                    "funding_pct": 0.012,
                },
                {
                    "scenario_id": "stress_regular",
                    "net_return_pct": 0.31,
                    "open_positions_count": 2,
                    "closed_trades_count": 1,
                    "funding_pct": 0.012,
                },
            ]
        },
    }

    msg = format_shadow_daily_telegram_report(
        shadow_comparison=shadow_comparison,
        monitor_state=monitor_state,
        paper_oos_summary=paper_oos_summary,
        now=now,
        public_url="https://pulse.freqpilot.dev",
        challenger_v427=challenger_v427,
        execution_summary=execution_summary,
        pump_microcap_summary=pump_microcap_summary,
        disk_free_gb=27.4,
    )

    assert "BÁO CÁO SHADOW HÀNG NGÀY · NỀN $10,000" in msg
    assert "Đĩa trống <code>27.4GB</code>" in msg
    assert "Nhánh A · Sniper v4.0.21:" in msg
    assert "Paper OOS (12 TK):" in msg
    assert "Challenger v4.0.27+G2" in msg
    assert "G2 chặn <code>3</code>" in msg
    assert "Paper $10k (v4.0.27)" in msg
    assert "$10,042.75" in msg
    assert "L1/L2 <code>5</code> mẫu" in msg
    assert "Nhánh B · Pump-Dump ($10M–$500M)" in msg
    assert "PIT <code>48</code> (<code>19</code> trong dải)" in msg
    assert "https://pulse.freqpilot.dev/#paper-oos" in msg


def test_format_shadow_daily_telegram_report_backward_compatible() -> None:
    now = datetime(2026, 12, 2, 1, 5, 0, tzinfo=timezone.utc)
    msg = format_shadow_daily_telegram_report(
        shadow_comparison={"tracks": []},
        monitor_state={"healthy_hours_last_24h": 1, "checked_hours_last_24h": 1},
        paper_oos_summary={"status": "OBSERVING", "revision": 1},
        now=now,
    )
    assert "BÁO CÁO SHADOW HÀNG NGÀY · NỀN $10,000" in msg
    assert "Challenger v4.0.27+G2" not in msg
    assert "Nhánh B · Pump-Dump" not in msg
    assert "Đĩa trống" not in msg


def test_evaluate_and_report_shadow_health_sends_only_to_private_shadow_chat(
    tmp_path: Path, monkeypatch: Any
) -> None:
    now = datetime(2026, 12, 2, 1, 5, 0, tzinfo=timezone.utc)
    now_iso = now.isoformat()
    data_dir = tmp_path / "data_live"
    storage_dir = data_dir / "fibo_trend_short"
    storage_dir.mkdir(parents=True)

    # Seed Challenger v4.0.27 store
    ch_store = ChallengerV427ShadowStore(storage_dir / "challenger_v427_shadow.sqlite3")
    ch_state = {
        "version": "v4.0.27_shadow_challenger",
        "started_at_utc": now_iso,
        "updated_at_utc": now_iso,
        "accounts": {
            "v427_def_tiered__standard_vip6": _init_account(
                "v427_def_tiered__standard_vip6", "standard_vip6", now_iso
            ),
            "v427_def_tiered__stress_regular": _init_account(
                "v427_def_tiered__stress_regular", "stress_regular", now_iso
            ),
        },
    }
    ch_store.save(ch_state, now_iso)

    # Seed Track B snapshot
    pump_dir = data_dir / "pump_microcap"
    pump_dir.mkdir(parents=True)
    (pump_dir / "snapshot.json").write_text(
        json.dumps(
            {
                "pit_ledger": {"total_pit_records": 30, "in_band_pit_records": 12},
                "shadow_paper": {
                    "accounts": [
                        {
                            "scenario_id": "standard_vip6",
                            "net_return_pct": 0.42,
                            "open_positions_count": 2,
                            "closed_trades_count": 0,
                            "funding_pct": 0.0,
                        },
                        {
                            "scenario_id": "stress_regular",
                            "net_return_pct": 0.15,
                            "open_positions_count": 2,
                            "closed_trades_count": 0,
                            "funding_pct": 0.0,
                        },
                    ]
                },
            }
        ),
        encoding="utf-8",
    )

    # Seed healthy Paper OOS STATUS.json
    oos_dir = tmp_path / "paper_oos_v1"
    oos_dir.mkdir(parents=True)
    now_ms = int(now.timestamp() * 1000)
    (oos_dir / "STATUS.json").write_text(
        json.dumps(
            {
                "status": "OBSERVING",
                "revision": 100,
                "heartbeat_ms": now_ms - 5_000,
                "last_bar_ms": now_ms - 60_000,
                "last_signal_ms": now_ms - 60_000,
                "open_positions": 1,
                "closed_trades": {"sniper_risk": 5},
                "critical_incidents": 0,
                "error": None,
            }
        ),
        encoding="utf-8",
    )

    shadow_comparison = {
        "updated_at": now_iso,
        "tracks": [
            {
                "track_id": tid,
                "total_m1_signals": 5,
                "accepted_count": 3,
                "rejected_noise_count": 2,
                "active_count": 1,
                "closed_count": 2,
                "win_rate_pct": 60.0,
                "avg_trade_return_pct": 1.1,
                "max_dd_pct": 2.0,
            }
            for tid in (
                "sniper_risk",
                "elite_sniper_risk",
                "sniper_rr1_horizon24",
                "sniper_horizon24",
                "m6_risk",
            )
        ],
    }

    sent_calls: list[tuple[str, str | None]] = []

    def _fake_send(self: Any, text: str, parse_mode: str = "HTML", chat_id: str | None = None) -> bool:
        sent_calls.append((text, chat_id))
        return True

    monkeypatch.setattr("dao_vang.alerts.telegram.TelegramNotifier.send_message", _fake_send)

    settings = AppSettings.model_validate(
        {
            "paths": {"data_dir": str(data_dir)},
            "scanner": {"operating_mode": "shadow"},
            "fibo_trend_short": {"telegram_enabled": True},
            "telegram": {
                "bot_token": "test-token",
                "chat_id": "-100PUBLIC",
                "shadow_chat_id": "-100PRIVATE",
            },
        }
    )

    res = evaluate_and_report_shadow_health(
        settings=settings,
        storage_dir=storage_dir,
        shadow_comparison=shadow_comparison,
        now=now,
        paper_oos_dir=oos_dir,
        force_daily_report=True,
    )
    assert res["daily_report_sent_this_cycle"] is True
    assert len(sent_calls) == 1
    body, target_chat = sent_calls[0]
    assert target_chat == "-100PRIVATE"
    assert "Challenger v4.0.27+G2" in body
    assert "Nhánh B · Pump-Dump ($10M–$500M)" in body
    assert "Đĩa trống" in body

    # Guard: identical public & shadow chat_id MUST refuse to send
    sent_calls.clear()
    settings_same = AppSettings.model_validate(
        {
            "paths": {"data_dir": str(data_dir)},
            "scanner": {"operating_mode": "shadow"},
            "fibo_trend_short": {"telegram_enabled": True},
            "telegram": {
                "bot_token": "test-token",
                "chat_id": "-100PUBLIC",
                "shadow_chat_id": "-100PUBLIC",
            },
        }
    )
    res_same = evaluate_and_report_shadow_health(
        settings=settings_same,
        storage_dir=storage_dir,
        shadow_comparison=shadow_comparison,
        now=now,
        paper_oos_dir=oos_dir,
        force_daily_report=True,
    )
    assert res_same["daily_report_sent_this_cycle"] is False
    assert sent_calls == []


def test_watchdog_does_not_restart_healthy_paper_oos_on_web_timeout(
    tmp_path: Path, monkeypatch: Any
) -> None:
    watchdog = _load_watchdog_module()
    now_ts = 1_800_000_000.0
    now_iso = datetime.fromtimestamp(now_ts, tz=timezone.utc).isoformat()
    oos_dir = tmp_path / "artifacts" / "fibo_trend_short" / "paper_oos_v1"
    oos_dir.mkdir(parents=True)
    # Seed healthy STATUS.json on disk
    (oos_dir / "STATUS.json").write_text(
        json.dumps(
            {
                "heartbeat_ms": int((now_ts - 15) * 1000),
                "last_bar_ms": int((now_ts - 60) * 1000),
                "revision": 14671,
                "error": None,
                "critical_incidents": 0,
            }
        ),
        encoding="utf-8",
    )

    def _fake_http(url: str, timeout: float = 20.0, retries: int = 2) -> dict | None:
        if url.endswith("/api/fibo-short/paper-oos"):
            return None  # Simulate transient web timeout
        if url.endswith("/api/fibo-short/snapshot"):
            return {"status": "ok", "updated_at": now_iso, "shadow_comparison": {"updated_at": now_iso, "tracks": [1, 2, 3, 4, 5]}}
        if "execution/dashboard" in url:
            return {"healthy": True, "pause": {"reason": None}}
        return {"latest": {"slot_vn": "ok"}}

    restarted_cmds: list[list[str]] = []

    def _fake_run(cmd: list[str], **kwargs: Any) -> Any:
        if cmd[:2] == ["docker", "restart"]:
            restarted_cmds.append(cmd)

        class _R:
            returncode = 0

        return _R()

    monkeypatch.setattr(watchdog, "_http_json", _fake_http)
    monkeypatch.setattr(watchdog.subprocess, "run", _fake_run)
    monkeypatch.setattr(watchdog.time, "time", lambda: now_ts)

    res = watchdog.run_check(runtime_dir=tmp_path, api_base="http://127.0.0.1:18000", apply=True)
    assert any("paper_oos_web_api_timeout_daemon_ok" in x for x in res["issues"])
    assert res["restarted"] == []
    assert restarted_cmds == []

    # Now make STATUS.json stale (> 10 min) -> watchdog MUST restart paper_oos
    (oos_dir / "STATUS.json").write_text(
        json.dumps(
            {
                "heartbeat_ms": int((now_ts - 900) * 1000),
                "last_bar_ms": int((now_ts - 1200) * 1000),
                "revision": 14671,
                "error": None,
                "critical_incidents": 0,
            }
        ),
        encoding="utf-8",
    )
    res_stale = watchdog.run_check(runtime_dir=tmp_path, api_base="http://127.0.0.1:18000", apply=True)
    assert "paper_oos_api_unavailable" in res_stale["issues"]
    assert res_stale["restarted"] == ["daovang-oracle-paper_oos"]
    assert restarted_cmds == [["docker", "restart", "daovang-oracle-paper_oos"]]


def test_paper_oos_reader_singleton_reuses_incremental_instance(tmp_path: Path) -> None:
    from dao_vang.web import api_server

    art_dir = tmp_path / "paper_oos_v1"
    art_dir.mkdir(parents=True)
    srv_path = Path(__file__).resolve().parents[3] / "apps" / "fibo-paper-monitor" / "server.py"
    api_server._PAPER_OOS_READERS.clear()
    r1 = api_server._get_paper_oos_reader(srv_path, art_dir)
    r2 = api_server._get_paper_oos_reader(srv_path, art_dir)
    assert r1 is not None
    assert r1 is r2
    api_server._PAPER_OOS_READERS.clear()


def test_watchdog_treats_zero_second_heartbeat_as_healthy(tmp_path: Path, monkeypatch: Any) -> None:
    watchdog = _load_watchdog_module()
    now_ts = 1_800_000_000.0
    now_iso = datetime.fromtimestamp(now_ts, tz=timezone.utc).isoformat()

    def _fake_http(url: str, timeout: float = 20.0, retries: int = 2) -> dict | None:
        if url.endswith("/api/fibo-short/paper-oos"):
            return {
                "status": "ok",
                "health": {"code": "ACTIVE_OK", "heartbeat_age_sec": 0.0},
                "study": {"engine_clock_utc": now_iso},
            }
        if url.endswith("/api/fibo-short/snapshot"):
            return {"status": "ok", "updated_at": now_iso, "shadow_comparison": {"updated_at": now_iso, "tracks": [1, 2, 3, 4, 5]}}
        if "execution/dashboard" in url:
            return {"healthy": True, "pause": {"reason": None}}
        return {"latest": {"slot_vn": "ok"}}

    monkeypatch.setattr(watchdog, "_http_json", _fake_http)
    monkeypatch.setattr(watchdog.time, "time", lambda: now_ts)

    res = watchdog.run_check(runtime_dir=tmp_path, api_base="http://127.0.0.1:18000", apply=False)
    assert res["healthy"] is True
    assert res["issues"] == []
