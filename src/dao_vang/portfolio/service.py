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
    return summary
