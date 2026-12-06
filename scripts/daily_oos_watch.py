"""Read-only daily OOS & stability monitor for PeakPulse AI on Oracle Cloud VPS.

Collects live health, K3/H1c execution metrics, 12 frozen paper_oos accounts,
Challenger v4.0.27, Track B Pump-Dump, Track C Dikibagast, Blended A+B+C,
8h stability audit anomalies, and 14-day correlation milestone progress.
Strictly read-only; never prints secrets or modifies remote state.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

DEFAULT_HOST = "opc@161.118.250.182"
DEFAULT_KEY = r"C:\Users\HLC 2023\Documents\Codex\2026-10-23\t-i-m-i-ng-k\outputs\oracle-free-vm-01.key"

REMOTE_PY = r"""
import json, urllib.request

def get(path):
    with urllib.request.urlopen(f"http://127.0.0.1:8000{path}", timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))

ready = get("/api/ready")
fibo = get("/api/fibo-short")
oos = get("/api/fibo-short/paper-oos")
ex = get("/api/execution/dashboard?period=7d")
port = get("/api/portfolio/snapshot")
audit = get("/api/portfolio/stability-audit")
try:
    pump = get("/api/pump-microcap")
except Exception as exc:
    pump = {"error": str(exc)}

def find_scen(accs, sid):
    return next((a for a in (accs or []) if a.get("scenario_id") == sid), {})

oos_sniper = next((a for a in (oos.get("accounts") or []) if a.get("account_id") == "sniper_risk__standard_vip6"), {})
oos_elite = next((a for a in (oos.get("accounts") or []) if a.get("account_id") == "elite_sniper_risk__standard_vip6"), {})
ch = oos.get("challenger_v427") or {}
ch_vip = find_scen(ch.get("accounts"), "standard_vip6")
ch_str = find_scen(ch.get("accounts"), "stress_regular")

pm_sp = (pump.get("shadow_paper") or {}) if isinstance(pump, dict) else {}
pm_vip = find_scen(pm_sp.get("accounts"), "standard_vip6")
pm_str = find_scen(pm_sp.get("accounts"), "stress_regular")

bl_vip = find_scen(port.get("accounts"), "standard_vip6")
bl_str = find_scen(port.get("accounts"), "stress_regular")
tc_vip = find_scen(port.get("track_c_standalone"), "standard_vip6")

corr = port.get("correlation") or {}
mg = port.get("market_guards") or {}
latest_audit = audit.get("latest") or {}

summary = {
    "ready": {
        "status": ready.get("status"),
        "time": ready.get("time"),
        "disk_used_pct": ((ready.get("checks") or {}).get("disk") or {}).get("used_percent"),
        "disk_free_gb": round((((ready.get("checks") or {}).get("disk") or {}).get("free_bytes") or 0) / 1e9, 1),
        "scanner_hb_age_s": ((ready.get("checks") or {}).get("scanner") or {}).get("heartbeat_age_seconds"),
    },
    "market_regime": {
        "btc_4h_close": (((fibo.get("btc_context") or {}).get("by_tf") or {}).get("4h") or {}).get("close"),
        "btc_ewmac_d1": mg.get("btc_ewmac_d1"),
        "strong_bear_active": mg.get("strong_bear_active"),
        "btc_atr_ratio": mg.get("btc_atr_ratio"),
        "btc_atr_shock_cap": mg.get("btc_atr_shock_cap"),
        "atr_shock_active": mg.get("atr_shock_active"),
        "btc_ret_24h_pct": mg.get("btc_ret_24h_pct"),
        "daily_loss_24h_pct": mg.get("daily_loss_24h_pct"),
        "daily_loss_pause_active": mg.get("daily_loss_pause_active"),
    },
    "milestone_14d": {
        "corr_days": corr.get("observed_return_days", 0),
        "min_days_required": corr.get("min_days_required", 14),
        "ready_for_next_phase_eval": bool(corr.get("ready")),
        "matrix": corr.get("matrix") if corr.get("ready") else None,
        "diversification_ratio": (port.get("diversification") or {}).get("diversification_ratio"),
    },
    "tracks": {
        "paper_oos_12_frozen": {
            "hb_age_s": (oos.get("health") or {}).get("heartbeat_age_sec"),
            "sniper_vip6_eq": oos_sniper.get("equity"),
            "sniper_vip6_ret_pct": oos_sniper.get("net_return_pct"),
            "sniper_vip6_dd_pct": oos_sniper.get("max_dd_pct"),
            "sniper_open": oos_sniper.get("open_positions_count"),
            "sniper_closed": oos_sniper.get("closed_trades_count"),
            "elite_vip6_ret_pct": oos_elite.get("net_return_pct"),
        },
        "challenger_v427_k3": {
            "regime": ch.get("market_regime"),
            "vip6_eq": ch_vip.get("equity"),
            "vip6_ret_pct": ch_vip.get("net_return_pct"),
            "stress_ret_pct": ch_str.get("net_return_pct"),
            "max_dd_pct": ch_vip.get("max_dd_pct"),
            "open": ch_vip.get("open_positions_count"),
            "closed": ch_vip.get("closed_trades_count"),
            "wr_pct": ch_vip.get("win_rate_pct"),
            "rejected": ch_vip.get("rejected"),
            "open_symbols": [p.get("symbol") for p in (ch_vip.get("open_positions") or [])],
        },
        "execution_paper_10k_k3": {
            "healthy": ex.get("healthy"),
            "paused": (ex.get("pause") or {}).get("paused"),
            "pause_reason": (ex.get("pause") or {}).get("reason"),
            "equity": (ex.get("account") or {}).get("equity"),
            "dd_pct": round(float((ex.get("account") or {}).get("drawdown") or 0.0) * 100.0, 2),
            "open": len(ex.get("positions") or []),
            "open_symbols": [p.get("symbol") for p in (ex.get("positions") or [])],
            "closed": (ex.get("totals") or {}).get("closed_count"),
            "wins": (ex.get("totals") or {}).get("wins"),
            "l2_samples": (ex.get("microstructure_summary") or {}).get("samples"),
            "median_l2_impact_bps": (ex.get("microstructure_summary") or {}).get("median_l2_impact_bps"),
        },
        "track_b_pump_dump": {
            "vip6_eq": pm_vip.get("equity"),
            "vip6_ret_pct": pm_vip.get("net_return_pct"),
            "stress_ret_pct": pm_str.get("net_return_pct"),
            "max_dd_pct": pm_vip.get("max_dd_pct"),
            "open": pm_vip.get("open_positions_count"),
            "closed": pm_vip.get("closed_trades_count"),
            "wr_pct": pm_vip.get("win_rate_pct"),
            "pit_total": ((pump.get("pit_ledger") or {}).get("total_pit_records") if isinstance(pump, dict) else None),
        },
        "track_c_dikibagast": {
            "vip6_eq": tc_vip.get("equity"),
            "vip6_ret_pct": tc_vip.get("net_return_pct"),
            "max_dd_pct": tc_vip.get("max_dd_pct"),
            "open": tc_vip.get("open_positions_count"),
            "closed": tc_vip.get("closed_trades_count"),
        },
        "blended_abc_k3": {
            "orders_allowed": port.get("orders_allowed"),
            "vip6_eq": bl_vip.get("equity"),
            "vip6_ret_pct": bl_vip.get("net_return_pct"),
            "stress_ret_pct": bl_str.get("net_return_pct"),
            "max_dd_pct": bl_vip.get("max_dd_pct"),
            "open": bl_vip.get("open_positions_count"),
            "closed": bl_vip.get("closed_trades_count"),
            "wr_pct": bl_vip.get("win_rate_pct"),
            "attribution_pnl": bl_vip.get("attribution_pnl"),
            "l2_samples": (port.get("microstructure_summary") or {}).get("samples"),
            "median_l2_impact_10k_bps": (port.get("microstructure_summary") or {}).get("median_l2_impact_10k_bps"),
            "median_l2_impact_50k_bps": (port.get("microstructure_summary") or {}).get("median_l2_impact_50k_bps"),
        },
    },
    "audit_8h": {
        "slot_vn": latest_audit.get("slot_vn"),
        "status": latest_audit.get("status"),
        "anomalies": [
            {"code": a.get("code"), "severity": a.get("severity"), "track": a.get("track"), "detail": a.get("detail")}
            for a in (latest_audit.get("anomalies") or [])
        ],
    },
}
print(json.dumps(summary, indent=2, ensure_ascii=False))
"""


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.environ.get("DAO_VANG_ORACLE_HOST", DEFAULT_HOST))
    parser.add_argument("--key", default=os.environ.get("DAO_VANG_ORACLE_SSH_KEY", DEFAULT_KEY))
    args = parser.parse_args()

    key_path = Path(args.key).expanduser()
    if not key_path.is_file():
        print(f"ERROR: SSH key not found at {key_path}", file=sys.stderr)
        return 2

    ssh_cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15"]
    if os.name == "nt":
        ssh_cmd.extend(["-F", "NUL"])
    ssh_cmd.extend(["-i", str(key_path), "-o", "IdentitiesOnly=yes", args.host])

    remote_cmd = (
        "sudo docker ps --format '{{.Names}}|{{.Status}}' | grep '^daovang-oracle-' ; "
        "echo '---WATCHDOG_24H_ISSUES---' ; "
        "sudo tail -n 24 /var/log/daovang-shadow-watchdog.log 2>/dev/null | grep -v '\"healthy\": true' || echo 'NONE' ; "
        "echo '---METRICS_JSON---' ; "
        "sudo docker exec -i daovang-oracle-web python -"
    )
    proc = subprocess.run(
        [*ssh_cmd, remote_cmd],
        input=REMOTE_PY,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
