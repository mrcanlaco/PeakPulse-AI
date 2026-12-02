"""Canonical Multi-Strategy Plugin package for PeakPulse AI."""

from dao_vang.strategies.base import (
    ActionType,
    ExitMode,
    Side,
    StrategyContract,
    StrategyIntent,
    TakeProfitLeg,
    validate_intent,
)
from dao_vang.strategies.registry import (
    PortfolioRiskConfig,
    StrategiesManifest,
    StrategyRegistration,
    load_strategies_manifest,
)

__all__ = [
    "ActionType",
    "ExitMode",
    "PortfolioRiskConfig",
    "Side",
    "StrategiesManifest",
    "StrategyContract",
    "StrategyIntent",
    "StrategyRegistration",
    "TakeProfitLeg",
    "load_strategies_manifest",
    "validate_intent",
]
