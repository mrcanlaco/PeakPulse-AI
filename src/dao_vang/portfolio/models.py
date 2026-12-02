"""Data structures for the Multi-Strategy Portfolio Mixer & Risk Overlay."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from dao_vang.strategies.base import ExitMode, Side, StrategyIntent, TakeProfitLeg


@dataclass(frozen=True)
class AttributionLeg:
    """Single strategy's proportional ownership inside a blended portfolio position."""

    strategy_id: str
    track_code: str
    share: float
    allocated_risk_pct: float
    notional_pct: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy_id": self.strategy_id,
            "track_code": self.track_code,
            "share": round(self.share, 4),
            "allocated_risk_pct": round(self.allocated_risk_pct, 4),
            "notional_pct": round(self.notional_pct, 4),
        }


@dataclass(frozen=True)
class ApprovedAllocation:
    """Risk-checked, conflict-resolved target allocation ready for Shadow/Execution."""

    symbol: str
    side: Side
    reference_price: float
    stop_loss: float
    exit_mode: ExitMode
    tp_legs: tuple[TakeProfitLeg, ...]
    horizon_hours: int | None
    total_risk_pct: float
    total_notional_pct: float
    combined_conviction: float
    attributions: tuple[AttributionLeg, ...]
    source_intent_ids: tuple[str, ...]
    timeframe: str
    conflict_resolution: str = "single"

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "side": self.side,
            "reference_price": self.reference_price,
            "stop_loss": self.stop_loss,
            "exit_mode": self.exit_mode,
            "tp_legs": [leg.to_dict() for leg in self.tp_legs],
            "horizon_hours": self.horizon_hours,
            "total_risk_pct": round(self.total_risk_pct, 4),
            "total_notional_pct": round(self.total_notional_pct, 4),
            "combined_conviction": round(self.combined_conviction, 4),
            "attributions": [a.to_dict() for a in self.attributions],
            "source_intent_ids": list(self.source_intent_ids),
            "timeframe": self.timeframe,
            "conflict_resolution": self.conflict_resolution,
        }


@dataclass(frozen=True)
class ConflictEvent:
    """Audit record when multiple strategies interact on the same symbol."""

    timestamp_utc: str
    symbol: str
    resolution: str  # "capped_stack" | "netted_to_flat" | "netted_partial" | "highest_conviction"
    strategy_ids: tuple[str, ...]
    details: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp_utc": self.timestamp_utc,
            "symbol": self.symbol,
            "resolution": self.resolution,
            "strategy_ids": list(self.strategy_ids),
            "details": self.details,
        }


@dataclass
class MixResult:
    """Complete deterministic output of one `PortfolioMixer.mix()` cycle."""

    exit_intents: list[StrategyIntent] = field(default_factory=list)
    approved_entries: list[ApprovedAllocation] = field(default_factory=list)
    conflicts: list[ConflictEvent] = field(default_factory=list)
    rejected_counts: dict[str, int] = field(default_factory=dict)
