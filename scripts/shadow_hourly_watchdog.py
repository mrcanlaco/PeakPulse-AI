#!/usr/bin/env python3
"""Hourly Shadow & Paper OOS Watchdog for Oracle Cloud (OCI Dokploy stack).

Runs every hour via cron on the host VM:
1. Verifies container health for `daovang-oracle-paper_oos`, `daovang-oracle-scanner`,
   `daovang-oracle-execution`, and `daovang-oracle-web`.
2. Ensures `OBSERVED_VIEWS.json` fallback exists and auto-warms any missing monthly
   PIT Top-50 hourly Parquet files inside `daovang-oracle-paper_oos`.
3. Inspects `/api/fibo-short/paper-oos`, `/api/fibo-short/snapshot`, and
   `/api/execution/dashboard` for stale heartbeats or stuck `service_error` pauses.
4. Auto-restarts only the affected container (rate-limited to 1 restart per 30m).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_RUNTIME_DIR = Path(
    "/etc/dokploy/compose/daovang-daovang-beta-bw9sz2/files/runtime"
)


def _http_json(url: str, timeout: float = 20.0, retries: int = 2) -> dict | None:
    attempts = max(1, int(retries))
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ShadowWatchdog/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode("utf-8"))
        except Exception:
            if attempt + 1 < attempts:
                time.sleep(2.0)
    return None


def _check_paper_oos_status_disk(runtime_dir: Path, now_ts: float) -> dict | None:
    """Direct on-disk heartbeat check for `paper_oos_v1/STATUS.json` to avoid false daemon restarts on web timeout."""
    status_path = runtime_dir / "artifacts" / "fibo_trend_short" / "paper_oos_v1" / "STATUS.json"
    if not status_path.is_file():
        return None
    try:
        st = json.loads(status_path.read_text(encoding="utf-8-sig"))
        hb_ms = float(st.get("heartbeat_ms") or 0.0)
        bar_ms = float(st.get("last_bar_ms") or 0.0)
        hb_age = max(0.0, now_ts - hb_ms / 1000.0) if hb_ms > 0 else 9999.0
        bar_lag = max(0.0, now_ts - bar_ms / 1000.0) if bar_ms > 0 else 9999.0
        healthy = (
            not st.get("error")
            and int(st.get("critical_incidents") or 0) == 0
            and hb_age <= 180.0
            and bar_lag <= 900.0
        )
        return {
            "healthy": healthy,
            "heartbeat_age_sec": round(hb_age, 1),
            "bar_lag_sec": round(bar_lag, 1),
            "revision": st.get("revision"),
        }
    except Exception:
        return None


def _ensure_paper_oos_warmup(runtime_dir: Path) -> list[str]:
    healed: list[str] = []
    obs_views = (
        runtime_dir
        / "artifacts"
        / "fibo_trend_short"
        / "research_v4_0_21"
        / "OBSERVED_VIEWS.json"
    )
    if not obs_views.exists():
        try:
            obs_views.parent.mkdir(parents=True, exist_ok=True)
            obs_views.write_text("{}", encoding="utf-8")
            healed.append("created_observed_views_fallback")
        except OSError:
            pass

    paper_art = runtime_dir / "artifacts" / "fibo_trend_short" / "paper_oos_v1"
    mem_dir = paper_art / "membership"
    hourly_dir = paper_art / "hourly"
    if not mem_dir.is_dir():
        return healed
    mem_files = sorted(mem_dir.glob("*.json"))
    if not mem_files:
        return healed
    try:
        latest_mem = json.loads(mem_files[-1].read_text(encoding="utf-8"))
        missing_syms = [
            str(m["symbol"]).strip().upper()
            for m in latest_mem.get("members", [])
            if str(m.get("symbol", "")).strip()
            and not (hourly_dir / f"{str(m['symbol']).strip().upper()}.parquet").exists()
        ]
    except Exception:
        missing_syms = []

    if missing_syms:
        py_code = (
            "import json, pathlib, sys; "
            "sys.path.insert(0, '/app/artifacts/fibo_trend_short/paper_oos_v1/source_snapshot/scripts/fibo_research'); "
            "import paper_data_v1 as d; "
            "d.ROOT = pathlib.Path('/app'); "
            "d.ART = pathlib.Path('/app/artifacts/fibo_trend_short/paper_oos_v1'); "
            "st = json.load(open(d.ART / 'STATUS.json')); "
            "info, _ = d.request('exchangeInfo'); "
            "contracts = {a['symbol']: a for a in info['symbols']}; "
            "cutoff = (int(st['last_bar_ms']) // d.HOUR) * d.HOUR; "
            f"syms = {missing_syms!r}; "
            "[d.prepare_hourly(s, contracts[s], cutoff) for s in syms if s in contracts]"
        )
        res = subprocess.run(
            ["docker", "exec", "daovang-oracle-paper_oos", "python", "-c", py_code],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        if res.returncode == 0:
            healed.append(f"warmed_missing_hourly:{','.join(missing_syms)}")
    return healed


def _cleanup_stale_duckdb_copies(
    runtime_dir: Path,
    *,
    now_ts: float | None = None,
    tmp_max_age_sec: float = 900.0,
    copy_max_age_sec: float = 7200.0,
) -> dict[str, int]:
    """Safely prune orphaned `.ro_copy`, `.ro_copy.tmp`, and old read-snapshot dirs.

    Checks both `runtime_dir/data` (Docker bind mount -> `/app/data_live` on OCI)
    and `runtime_dir/data_live` (local/dev layout). Never touches `live.duckdb`,
    `live.duckdb.wal`, the active directory referenced by
    `live.duckdb.read-snapshot.json`, or the single newest `.ro_copy` file.
    """
    candidate_dirs: list[Path] = []
    seen_resolved: set[Path] = set()
    for name in ("data", "data_live"):
        cand = runtime_dir / name
        if cand.is_dir():
            resolved = cand.resolve()
            if resolved not in seen_resolved:
                seen_resolved.add(resolved)
                candidate_dirs.append(cand)
    if not candidate_dirs:
        return {"removed_entries": 0, "freed_mb": 0}
    ts_now = now_ts if now_ts is not None else time.time()

    removed = 0
    freed_bytes = 0

    for data_dir in candidate_dirs:
        protected_dirs: set[str] = set()
        meta_path = data_dir / "live.duckdb.read-snapshot.json"
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                rel_file = str(meta.get("file") or "").strip()
                if rel_file:
                    protected_dirs.add(Path(rel_file).parts[0])
                gen = str(meta.get("generation") or "").strip()
                if gen:
                    protected_dirs.add(f"live.duckdb.read-snapshot-{gen}")
            except Exception:
                pass

        # 1. Remove orphaned `.ro_copy.tmp` files older than tmp_max_age_sec
        for p in data_dir.glob(".live.duckdb.*.ro_copy.tmp"):
            try:
                st = p.stat()
                if (ts_now - st.st_mtime) >= tmp_max_age_sec:
                    p.unlink(missing_ok=True)
                    removed += 1
                    freed_bytes += st.st_size
            except OSError:
                continue

        # 2. Keep newest `.ro_copy` (may still be open by web container); prune older stale copies
        ro_copies = sorted(
            data_dir.glob(".live.duckdb.*.ro_copy"),
            key=lambda p: p.stat().st_mtime if p.exists() else 0.0,
            reverse=True,
        )
        for p in ro_copies[1:]:
            try:
                st = p.stat()
                if (ts_now - st.st_mtime) >= copy_max_age_sec:
                    p.unlink(missing_ok=True)
                    removed += 1
                    freed_bytes += st.st_size
            except OSError:
                continue

        # 3. Remove unreferenced `live.duckdb.read-snapshot-*` directories older than copy_max_age_sec
        for d in data_dir.glob("live.duckdb.read-snapshot-*"):
            if not d.is_dir() or d.name in protected_dirs:
                continue
            try:
                st = d.stat()
                if (ts_now - st.st_mtime) >= copy_max_age_sec:
                    dir_bytes = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
                    shutil.rmtree(d, ignore_errors=True)
                    removed += 1
                    freed_bytes += dir_bytes
            except OSError:
                continue

    return {
        "removed_entries": removed,
        "freed_mb": int(round(freed_bytes / 1_000_000)),
    }


def run_check(*, runtime_dir: Path, api_base: str, apply: bool) -> dict:
    now_ts = time.time()
    now_iso = datetime.now(timezone.utc).isoformat()
    state_path = runtime_dir / "data_live" / "shadow_hourly_watchdog.json"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except Exception:
        state = {"history": [], "last_restart_ts": 0.0}

    issues: list[str] = []
    healed = _ensure_paper_oos_warmup(runtime_dir) if apply else []
    if apply:
        pruned = _cleanup_stale_duckdb_copies(runtime_dir, now_ts=now_ts)
        if pruned["removed_entries"] > 0:
            healed.append(
                f"pruned_duckdb_copies:{pruned['removed_entries']}_files:{pruned['freed_mb']}MB"
            )
    restart_targets: list[str] = []

    # 1. Check Paper OOS v1
    paper = _http_json(f"{api_base}/api/fibo-short/paper-oos")
    if not paper or paper.get("status") != "ok":
        disk_st = _check_paper_oos_status_disk(runtime_dir, now_ts)
        if disk_st and disk_st["healthy"]:
            # Daemon itself is healthy on disk — do not needlessly restart `paper_oos` on a web API timeout
            issues.append(
                f"paper_oos_web_api_timeout_daemon_ok:hb={disk_st['heartbeat_age_sec']}s:rev={disk_st['revision']}"
            )
        else:
            issues.append("paper_oos_api_unavailable")
            restart_targets.append("daovang-oracle-paper_oos")
    else:
        health = paper.get("health") or {}
        study = paper.get("study") or {}
        raw_hb = health.get("heartbeat_age_sec")
        hb_age = float(raw_hb) if raw_hb is not None else 9999.0
        eng_utc = str(study.get("engine_clock_utc") or "")
        bar_lag = 0.0
        if eng_utc:
            try:
                eng_dt = datetime.fromisoformat(eng_utc.replace("Z", "+00:00"))
                bar_lag = max(0.0, now_ts - eng_dt.timestamp())
            except Exception:
                bar_lag = 9999.0
        if health.get("code") != "ACTIVE_OK" or hb_age > 360.0 or bar_lag > 900.0:
            issues.append(
                f"paper_oos_unhealthy:{health.get('code')}:age={hb_age:.0f}s:lag={bar_lag:.0f}s"
            )
            restart_targets.append("daovang-oracle-paper_oos")

    # 2. Check Fibo Short Snapshot & Shadow Comparison freshness
    snap = _http_json(f"{api_base}/api/fibo-short/snapshot")
    if not snap or snap.get("status") not in ("ok", "waiting"):
        issues.append("fibo_snapshot_unavailable")
        restart_targets.append("daovang-oracle-scanner")
    else:
        sc = snap.get("shadow_comparison") or {}
        tracks = sc.get("tracks") or []
        upd_raw = str(sc.get("updated_at") or snap.get("updated_at") or "")
        snap_age = 9999.0
        if upd_raw:
            try:
                upd_dt = datetime.fromisoformat(upd_raw.replace("Z", "+00:00"))
                snap_age = max(0.0, now_ts - upd_dt.timestamp())
            except Exception:
                snap_age = 9999.0
        if len(tracks) < 5 or snap_age > 900.0:
            issues.append(f"shadow_comparison_stale_or_incomplete:tracks={len(tracks)}:age={snap_age:.0f}s")
            restart_targets.append("daovang-oracle-scanner")
    # 3. Check 10k Paper Execution Dashboard
    exec_dash = _http_json(f"{api_base}/api/execution/dashboard?period=7d")
    if not exec_dash or not exec_dash.get("healthy"):
        issues.append("execution_engine_unhealthy")
        restart_targets.append("daovang-oracle-execution")
    elif (exec_dash.get("pause") or {}).get("reason") == "service_error":
        issues.append("execution_paused_service_error")
        restart_targets.append("daovang-oracle-execution")

    # 4. Ensure 8-hour stability & anomaly audit checkpoint exists for current 8h VN slot (00h/08h/16h)
    audit_resp = _http_json(f"{api_base}/api/portfolio/stability-audit")
    if apply:
        vn_hour = (datetime.fromtimestamp(now_ts, tz=timezone.utc).hour + 7) % 24
        vn_date = datetime.fromtimestamp(now_ts + 7 * 3600, tz=timezone.utc).strftime("%Y-%m-%d")
        expected_slot = f"{vn_date}_{(vn_hour // 8) * 8:02d}h"
        cur_slot = ((audit_resp or {}).get("latest") or {}).get("slot_vn")
        if cur_slot != expected_slot:
            audit_cmd = (
                "from pathlib import Path; "
                "from dao_vang.config.settings import AppSettings; "
                "from dao_vang.portfolio.service import run_stability_audit_8h; "
                "s = AppSettings.from_yaml(Path('/app/configs/msi-production.yaml')); "
                "run_stability_audit_8h(s, force=False, send_telegram=True)"
            )
            res_aud = subprocess.run(
                ["docker", "exec", "daovang-oracle-scanner", "python", "-c", audit_cmd],
                capture_output=True,
                text=True,
                timeout=45,
                check=False,
            )
            if res_aud.returncode == 0:
                healed.append(f"ran_stability_audit_8h:{expected_slot}")

    restarted: list[str] = []
    last_restart_ts = float(state.get("last_restart_ts") or 0.0)
    if apply and restart_targets and (now_ts - last_restart_ts) >= 1800.0:
        unique_targets = list(dict.fromkeys(restart_targets))
        subprocess.run(
            ["docker", "restart", *unique_targets],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        restarted = unique_targets
        state["last_restart_ts"] = now_ts

    entry = {
        "checked_at": now_iso,
        "healthy": len(issues) == 0,
        "issues": issues,
        "healed": healed,
        "restarted": restarted,
    }
    history = list(state.get("history") or [])
    history.append(entry)
    state["history"] = history[-48:]
    state["last_check"] = entry

    if apply:
        try:
            state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(state_path)
        except OSError:
            pass
    return entry


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--runtime-dir", type=Path, default=DEFAULT_RUNTIME_DIR)
    parser.add_argument("--api-base", type=str, default="http://127.0.0.1:18000")
    args = parser.parse_args()
    result = run_check(
        runtime_dir=args.runtime_dir,
        api_base=args.api_base.rstrip("/"),
        apply=args.apply,
    )
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["healthy"] or result["restarted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
