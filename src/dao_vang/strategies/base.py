"""Canonical Strategy Plugin contract and fail-closed StrategyIntent validation."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal, Protocol

Side = Literal["LONG", "SHORT"]
ActionType = Literal["ENTER", "EXIT"]
ExitMode = Literal["price_ladder", "signal_exit"]


@dataclass(frozen=True)
class TakeProfitLeg:
    """Single partial take-profit target with optional stop-loss ratchet."""

    price: float
    fraction: float
    ratchet_sl_to: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "price": self.price,
            "fraction": self.fraction,
            "ratchet_sl_to": self.ratchet_sl_to,
        }


@dataclass(frozen=True)
class StrategyIntent:
    """Normalized signal emitted by any Strategy Plugin into PortfolioMixer.

    Strategies NEVER size against total wallet equity or submit exchange orders directly.
    """

    intent_id: str
    strategy_id: str
    symbol: str
    side: Side
    action: ActionType
    signal_time_utc: datetime
    reference_price: float
    conviction: float
    stop_loss: float | None
    exit_mode: ExitMode
    tp_legs: tuple[TakeProfitLeg, ...] = ()
    horizon_hours: int | None = None
    suggested_risk_pct: float = 0.5
    max_notional_pct: float = 20.0
    timeframe: str = "1h"
    provenance_sha256: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent_id": self.intent_id,
            "strategy_id": self.strategy_id,
            "symbol": self.symbol,
            "side": self.side,
            "action": self.action,
            "signal_time_utc": self.signal_time_utc.astimezone(timezone.utc).isoformat(),
            "reference_price": self.reference_price,
            "conviction": self.conviction,
            "stop_loss": self.stop_loss,
            "exit_mode": self.exit_mode,
            "tp_legs": [leg.to_dict() for leg in self.tp_legs],
            "horizon_hours": self.horizon_hours,
            "suggested_risk_pct": self.suggested_risk_pct,
            "max_notional_pct": self.max_notional_pct,
            "timeframe": self.timeframe,
            "provenance_sha256": self.provenance_sha256,
            "metadata": dict(self.metadata),
        }


class StrategyContract(Protocol):
    """Protocol implemented by every Strategy Plugin in `dao_vang.strategies`."""

    strategy_id: str
    version: str
    provenance_sha256: str

    def evaluate(
        self,
        *,
        now_utc: datetime,
        context: dict[str, Any],
    ) -> list[StrategyIntent]:
        """Emit PIT-clean StrategyIntent records; fail-closed on missing/stale data."""
        ...


def validate_intent(
    intent: StrategyIntent,
    *,
    now_utc: datetime | None = None,
    max_signal_age_sec: float | None = 86_400.0,
) -> tuple[bool, str | None]:
    """Fail-closed validation of a single StrategyIntent before portfolio mixing."""
    if not intent.intent_id or not intent.strategy_id:
        return False, "missing_identifiers"
    sym = str(intent.symbol or "").strip().upper()
    if not sym or not sym.endswith("USDT"):
        return False, "invalid_symbol"
    if intent.side not in ("LONG", "SHORT"):
        return False, "invalid_side"
    if intent.action not in ("ENTER", "EXIT"):
        return False, "invalid_action"
    if intent.signal_time_utc.tzinfo is None:
        return False, "naive_signal_timestamp"
    if not math.isfinite(intent.reference_price) or intent.reference_price <= 0:
        return False, "invalid_reference_price"
    if not math.isfinite(intent.conviction) or not (0.0 < intent.conviction <= 1.0):
        return False, "invalid_conviction"

    if now_utc is not None and max_signal_age_sec is not None:
        age_sec = (now_utc.astimezone(timezone.utc) - intent.signal_time_utc.astimezone(timezone.utc)).total_seconds()
        if age_sec < -60.0:
            return False, "future_signal_timestamp"
        if age_sec > max_signal_age_sec:
            return False, "stale_signal_timestamp"

    if intent.action == "ENTER":
        if intent.stop_loss is None or not math.isfinite(intent.stop_loss) or intent.stop_loss <= 0:
            return False, "missing_or_invalid_stop_loss"
        if intent.side == "LONG" and intent.stop_loss >= intent.reference_price:
            return False, "long_stop_not_below_entry"
        if intent.side == "SHORT" and intent.stop_loss <= intent.reference_price:
            return False, "short_stop_not_above_entry"
        if not math.isfinite(intent.suggested_risk_pct) or intent.suggested_risk_pct <= 0:
            return False, "invalid_risk_pct"
        if not math.isfinite(intent.max_notional_pct) or intent.max_notional_pct <= 0:
            return False, "invalid_max_notional_pct"
        if intent.exit_mode == "price_ladder":
            if not intent.tp_legs:
                return False, "missing_tp_legs"
            total_frac = 0.0
            for leg in intent.tp_legs:
                if not math.isfinite(leg.price) or leg.price <= 0:
                    return False, "invalid_tp_price"
                if not math.isfinite(leg.fraction) or leg.fraction <= 0 or leg.fraction > 1.0:
                    return False, "invalid_tp_fraction"
                if intent.side == "LONG" and leg.price <= intent.reference_price:
                    return False, "long_tp_not_above_entry"
                if intent.side == "SHORT" and leg.price >= intent.reference_price:
                    return False, "short_tp_not_below_entry"
                total_frac += leg.fraction
            if total_frac > 1.0001:
                return False, "tp_fractions_exceed_one"

    return True, None
