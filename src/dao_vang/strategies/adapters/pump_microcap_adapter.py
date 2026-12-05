"""Thin read-only adapter converting Track B (`Pump-Dump $10M-$500M`) snapshots into `StrategyIntent`s.

Reuses `evaluate_shadow_entry_gate` from `dao_vang.pump_microcap.shadow_ledger` verbatim.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from dao_vang.pump_microcap.shadow_ledger import (
    HARD_SL_PCT,
    HORIZON_HOURS,
    NOTIONAL_PCT_PER_TRADE,
    TP1_DROP_PCT,
    TP2_DROP_PCT,
    evaluate_shadow_entry_gate,
)
from dao_vang.strategies.base import StrategyIntent, TakeProfitLeg

STRATEGY_ID = "pump_microcap_v1"
PROVENANCE_SHA256 = "pump_microcap_shadow_v1"


def pump_snapshot_to_intents(
    snapshot: dict[str, Any] | None,
    *,
    now_utc: datetime,
) -> list[StrategyIntent]:
    """Convert Track B items passing Phase 2 survival gates into canonical `StrategyIntent`s."""
    if not isinstance(snapshot, dict):
        return []
    items = snapshot.get("items") or []
    if not isinstance(items, list):
        return []

    hour_bucket = now_utc.astimezone(timezone.utc).strftime("%Y%m%d%H")
    out: list[StrategyIntent] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        ok, _ = evaluate_shadow_entry_gate(item)
        if not ok:
            continue
        sym = str(item.get("symbol") or "").strip().upper()
        entry = float(item.get("price") or 0.0)
        if not sym or entry <= 0:
            continue

        stop = entry * (1.0 + HARD_SL_PCT)
        tp1 = entry * (1.0 - TP1_DROP_PCT)
        tp2 = entry * (1.0 - TP2_DROP_PCT)
        taker_buy = float(item.get("taker_buy_ratio_1h") or 0.48)
        taker_sell = max(0.0, min(1.0, 1.0 - taker_buy))
        conviction = max(0.3, min(1.0, taker_sell))

        out.append(
            StrategyIntent(
                intent_id=f"{STRATEGY_ID}|{sym}|{hour_bucket}",
                strategy_id=STRATEGY_ID,
                symbol=sym,
                side="SHORT",
                action="ENTER",
                signal_time_utc=now_utc.astimezone(timezone.utc),
                reference_price=entry,
                conviction=round(conviction, 4),
                stop_loss=stop,
                exit_mode="price_ladder",
                tp_legs=(
                    TakeProfitLeg(price=tp1, fraction=0.50, ratchet_sl_to=entry),
                    TakeProfitLeg(price=tp2, fraction=0.50, ratchet_sl_to=None),
                ),
                horizon_hours=HORIZON_HOURS,
                suggested_risk_pct=round(NOTIONAL_PCT_PER_TRADE * HARD_SL_PCT, 4),
                max_notional_pct=NOTIONAL_PCT_PER_TRADE,
                timeframe="1h",
                provenance_sha256=PROVENANCE_SHA256,
                metadata={
                    "track_code": "B",
                    "market_cap_usd": item.get("market_cap_usd"),
                    "pump_pct_5d": item.get("pump_pct_5d"),
                    "taker_buy_ratio_1h": taker_buy,
                    "funding_rate_bps": item.get("funding_rate_bps"),
                },
            )
        )
    return out
