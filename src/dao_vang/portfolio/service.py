"""Cycle orchestrator for the Multi-Strategy Blended Portfolio (Tracks A + B + C)."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import structlog

from dao_vang.config.settings import AppSettings
from dao_vang.fibo_short.scanner_lane import _atomic_json_write, fetch_all_tickers
from dao_vang.portfolio.shadow_ledger import update_blended_shadow
from dao_vang.portfolio.stability_audit import (
    current_8h_slot_vn,
    evaluate_stability_audit,
    format_8h_telegram_report,
    load_previous_stability_audit,
    persist_stability_audit,
)
from dao_vang.strategies.adapters import (
    fibo_snapshot_to_intents,
    pump_snapshot_to_intents,
)
from dao_vang.strategies.base import StrategyIntent
from dao_vang.strategies.dikibagast_ema_rsi_1h import DikibagastEmaRsi1hStrategy
from dao_vang.strategies.registry import load_strategies_manifest

logger = structlog.get_logger(__name__)


def _read_json_safe(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _extract_track_navs(
    fibo_snap: dict[str, Any] | None,
    pump_snap: dict[str, Any] | None,
) -> dict[str, float]:
    out: dict[str, float] = {}
    if isinstance(fibo_snap, dict):
        ch = (fibo_snap.get("challenger_v427") or {}).get("accounts") or []
        for a in ch:
            if isinstance(a, dict) and a.get("scenario_id") == "standard_vip6":
                eq = a.get("equity")
                if eq is not None:
                    out["A_fibo"] = float(eq)
                    break
    if isinstance(pump_snap, dict):
        sp = (pump_snap.get("shadow_paper") or {}).get("accounts") or []
        for a in sp:
            if isinstance(a, dict) and a.get("scenario_id") == "standard_vip6":
                eq = a.get("equity")
                if eq is not None:
                    out["B_pump"] = float(eq)
                    break
    return out


def run_portfolio_cycle(
    settings: AppSettings,
    *,
    now: datetime | None = None,
    manifest_path: Path | str | None = None,
    fibo_snapshot: dict[str, Any] | None = None,
    pump_snapshot: dict[str, Any] | None = None,
    klines_1h_override: dict[str, Sequence[dict[str, Any]]] | None = None,
    live_prices_override: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Run one cycle collecting intents from Tracks A, B, C and updating Blended Shadow."""
    t0 = time.perf_counter()
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    manifest = load_strategies_manifest(manifest_path)

    data_dir = settings.paths.data_dir
    fibo_snap = (
        fibo_snapshot
        if fibo_snapshot is not None
        else _read_json_safe(data_dir / "fibo_trend_short" / "snapshot.json")
    )
    pump_snap = (
        pump_snapshot
        if pump_snapshot is not None
        else _read_json_safe(data_dir / "pump_microcap" / "snapshot.json")
    )

    base_url = str(settings.binance.base_url).rstrip("/")
    intents: list[StrategyIntent] = []

    enabled = manifest.enabled_strategies()
    if "fibo_short_v421" in enabled:
        intents.extend(fibo_snapshot_to_intents(fibo_snap, now_utc=now_utc))
    if "pump_microcap_v1" in enabled:
        intents.extend(pump_snapshot_to_intents(pump_snap, now_utc=now_utc))
    if "dikibagast_ema_rsi_1h" in enabled:
        reg_c = enabled["dikibagast_ema_rsi_1h"]
        syms = reg_c.universe if isinstance(reg_c.universe, tuple) else ("BTCUSDT", "ETHUSDT")
        strat_c = DikibagastEmaRsi1hStrategy(symbols=syms, base_url=base_url)
        ctx = {"klines_1h": klines_1h_override} if klines_1h_override is not None else {}
        intents.extend(strat_c.evaluate(now_utc=now_utc, context=ctx))

    live_prices: dict[str, float] = dict(live_prices_override or {})
    if not live_prices:
        try:
            for t in fetch_all_tickers(base_url):
                sym = str(t.get("symbol") or "").upper()
                px = float(t.get("lastPrice") or 0.0)
                if sym and px > 0:
                    live_prices[sym] = px
        except Exception as exc:
            logger.warning("portfolio_tickers_fetch_failed", error=str(exc))

    storage_dir = data_dir / "portfolio"
    summary = update_blended_shadow(
        storage_dir=storage_dir,
        manifest=manifest,
        intents=intents,
        live_prices=live_prices,
        now=now_utc,
        track_navs=_extract_track_navs(fibo_snap, pump_snap),
        base_url=base_url,
        fetch_funding=(live_prices_override is None),
    )
    summary["elapsed_s"] = round(time.perf_counter() - t0, 2)
    summary["intents_this_cycle"] = {
        "total": len(intents),
        "by_strategy": {
            sid: sum(1 for i in intents if i.strategy_id == sid)
            for sid in manifest.strategies
        },
        "items": [i.to_dict() for i in intents[:30]],
    }

    _atomic_json_write(storage_dir / "snapshot.json", summary)

    # Trigger 8-hour stability & anomaly audit automatically at 00:00 / 08:00 / 16:00 VN
    if live_prices_override is None:
        try:
            run_stability_audit_8h(
                settings,
                now=now_utc,
                force=False,
                send_telegram=True,
                fibo_snapshot=fibo_snap,
                pump_snapshot=pump_snap,
                portfolio_snapshot=summary,
            )
        except Exception as exc:
            logger.warning("stability_audit_8h_warning", error=str(exc))
    return summary


def _read_local_disk_usage(path: Path) -> dict[str, Any]:
    try:
        import shutil

        du = shutil.disk_usage(path)
        used_pct = round(100.0 * du.used / max(1, du.total), 1)
        return {"used_percent": used_pct, "free_bytes": du.free}
    except Exception:
        return {}


def _fetch_internal_json(url: str, timeout: float = 5.0) -> dict[str, Any] | None:
    try:
        import urllib.request

        req = urllib.request.Request(url, headers={"User-Agent": "StabilityAudit8h/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                return data if isinstance(data, dict) else None
    except Exception:
        return None
    return None


def run_stability_audit_8h(
    settings: AppSettings,
    *,
    now: datetime | None = None,
    force: bool = False,
    send_telegram: bool = True,
    internal_api_base: str = "http://daovang-oracle-web:8000",
    ready_payload: dict[str, Any] | None = None,
    paper_oos_payload: dict[str, Any] | None = None,
    fibo_snapshot: dict[str, Any] | None = None,
    pump_snapshot: dict[str, Any] | None = None,
    portfolio_snapshot: dict[str, Any] | None = None,
    execution_dashboard: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Run and persist one 8-hour stability & anomaly checkpoint (00h / 08h / 16h VN).

    Idempotent per 8h slot unless `force=True`. Operational reports are dispatched ONLY
    to `telegram.shadow_chat_id` (never to the public alert channel).
    """
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    slot_vn = current_8h_slot_vn(now_utc)
    data_dir = settings.paths.data_dir
    latest_path = data_dir / "portfolio" / "stability_audit_latest.json"

    existing_latest = _read_json_safe(latest_path)
    last_rec = (existing_latest or {}).get("latest") if isinstance(existing_latest, dict) else None
    if not force and isinstance(last_rec, dict) and last_rec.get("slot_vn") == slot_vn:
        return last_rec

    fibo_snap = (
        fibo_snapshot
        if fibo_snapshot is not None
        else _read_json_safe(data_dir / "fibo_trend_short" / "snapshot.json")
    )
    pump_snap = (
        pump_snapshot
        if pump_snapshot is not None
        else _read_json_safe(data_dir / "pump_microcap" / "snapshot.json")
    )
    port_snap = (
        portfolio_snapshot
        if portfolio_snapshot is not None
        else _read_json_safe(data_dir / "portfolio" / "snapshot.json")
    )

    api_base = internal_api_base.rstrip("/")
    ready = ready_payload
    if ready is None:
        ready = _fetch_internal_json(f"{api_base}/api/ready") or {
            "status": "ok",
            "checks": {"disk": _read_local_disk_usage(data_dir)},
        }
    paper_oos = paper_oos_payload
    if paper_oos is None:
        paper_oos = _fetch_internal_json(f"{api_base}/api/fibo-short/paper-oos")
    exec_dash = execution_dashboard
    if exec_dash is None:
        exec_dash = _fetch_internal_json(f"{api_base}/api/execution/dashboard?period=24h")
        if exec_dash is None:
            try:
                from dao_vang.web.execution_dashboard import (
                    dashboard as build_exec_dashboard,
                )

                exec_dash = build_exec_dashboard(settings, period="24h")
            except Exception:
                exec_dash = None

    prev_audit = load_previous_stability_audit(data_dir, exclude_slot=slot_vn)
    audit = evaluate_stability_audit(
        now_utc=now_utc,
        ready_payload=ready,
        paper_oos_payload=paper_oos,
        fibo_snapshot=fibo_snap,
        pump_snapshot=pump_snap,
        portfolio_snapshot=port_snap,
        execution_dashboard=exec_dash,
        previous_audit=prev_audit,
    )

    sent = False
    operating_mode = (
        str(getattr(settings.scanner, "operating_mode", "research") or "research").strip().lower()
    )
    shadow_chat_id = settings.telegram.shadow_chat_id
    if (
        send_telegram
        and operating_mode != "research"
        and settings.telegram.bot_token
        and shadow_chat_id
        and shadow_chat_id != settings.telegram.chat_id
    ):
        ks_active = False
        ks_path = getattr(settings.scanner, "kill_switch_path", None)
        if ks_path:
            from dao_vang.scanner.operations import KillSwitch

            ks_active = KillSwitch(ks_path).active
        if not ks_active:
            try:
                from dao_vang.alerts.telegram import TelegramNotifier

                notifier = TelegramNotifier(
                    settings.telegram,
                    web_base_url=settings.web.public_url,
                )
                msg = format_8h_telegram_report(audit, public_url=settings.web.public_url)
                sent = bool(notifier.send_message(msg, chat_id=shadow_chat_id))
            except Exception as exc:
                logger.warning("stability_audit_8h_telegram_failed", error=str(exc))

    audit["telegram_sent"] = sent
    persist_stability_audit(data_dir, audit)
    return audit
