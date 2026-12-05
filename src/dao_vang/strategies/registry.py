"""Registry loader for `configs/strategies.yaml`."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from dao_vang.strategies.handoff import load_handoff_bundle


@dataclass(frozen=True)
class PortfolioRiskConfig:
    base_equity: float = 10_000.0
    orders_allowed: bool = False
    portfolio_risk_budget_pct: float = 1.0
    max_single_symbol_risk_pct: float = 0.75
    max_single_symbol_notional_pct: float = 25.0
    max_portfolio_stop_risk_pct: float = 3.0
    max_open_positions: int = 8
    max_net_short_notional_pct: float = 80.0
    max_net_long_notional_pct: float = 80.0
    conflict_policy: str = "net_exposure"
    min_net_conviction: float = 0.15
    drawdown_pause_pct: float = 12.0
    btc_atr_shock_ratio_cap: float = 2.2
    btc_atr_shock_ratio_cap_strong_bear: float = 3.0
    strong_bear_ewmac_d1_threshold: float = -1.0
    strong_bear_extra_positions: int = 2
    strong_bear_stop_risk_pct: float = 4.0
    risk_free_slot_release: bool = True
    daily_loss_pause_pct: float = 2.5
    daily_loss_cooldown_hours: int = 12
    diversification_multiplier: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "base_equity": self.base_equity,
            "orders_allowed": self.orders_allowed,
            "portfolio_risk_budget_pct": self.portfolio_risk_budget_pct,
            "max_single_symbol_risk_pct": self.max_single_symbol_risk_pct,
            "max_single_symbol_notional_pct": self.max_single_symbol_notional_pct,
            "max_portfolio_stop_risk_pct": self.max_portfolio_stop_risk_pct,
            "max_open_positions": self.max_open_positions,
            "max_net_short_notional_pct": self.max_net_short_notional_pct,
            "max_net_long_notional_pct": self.max_net_long_notional_pct,
            "conflict_policy": self.conflict_policy,
            "min_net_conviction": self.min_net_conviction,
            "drawdown_pause_pct": self.drawdown_pause_pct,
            "btc_atr_shock_ratio_cap": self.btc_atr_shock_ratio_cap,
            "btc_atr_shock_ratio_cap_strong_bear": self.btc_atr_shock_ratio_cap_strong_bear,
            "strong_bear_ewmac_d1_threshold": self.strong_bear_ewmac_d1_threshold,
            "strong_bear_extra_positions": self.strong_bear_extra_positions,
            "strong_bear_stop_risk_pct": self.strong_bear_stop_risk_pct,
            "risk_free_slot_release": self.risk_free_slot_release,
            "daily_loss_pause_pct": self.daily_loss_pause_pct,
            "daily_loss_cooldown_hours": self.daily_loss_cooldown_hours,
            "diversification_multiplier": self.diversification_multiplier,
        }


@dataclass(frozen=True)
class StrategyRegistration:
    strategy_id: str
    display_name: str
    track_code: str
    enabled: bool
    mode: str
    sides: tuple[str, ...]
    universe: str | tuple[str, ...]
    weight: float
    risk_per_trade_pct: float
    max_notional_pct: float
    max_positions: int
    source: str
    provenance_sha256: str
    handoff_path: str = ""
    handoff_run_id: str = ""
    handoff_sha256: str = ""
    handoff_verified: bool = False
    handoff_summary: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy_id": self.strategy_id,
            "display_name": self.display_name,
            "track_code": self.track_code,
            "enabled": self.enabled,
            "mode": self.mode,
            "sides": list(self.sides),
            "universe": list(self.universe) if isinstance(self.universe, tuple) else self.universe,
            "weight": self.weight,
            "risk_per_trade_pct": self.risk_per_trade_pct,
            "max_notional_pct": self.max_notional_pct,
            "max_positions": self.max_positions,
            "source": self.source,
            "provenance_sha256": self.provenance_sha256,
            "handoff_path": self.handoff_path,
            "handoff_run_id": self.handoff_run_id,
            "handoff_sha256": self.handoff_sha256,
            "handoff_verified": self.handoff_verified,
            "handoff_summary": self.handoff_summary,
        }


@dataclass(frozen=True)
class StrategiesManifest:
    version: str
    portfolio: PortfolioRiskConfig
    strategies: dict[str, StrategyRegistration]

    def enabled_strategies(self) -> dict[str, StrategyRegistration]:
        return {k: v for k, v in self.strategies.items() if v.enabled}

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "portfolio": self.portfolio.to_dict(),
            "strategies": [s.to_dict() for s in self.strategies.values()],
        }


def resolve_strategies_config_path(explicit_path: Path | str | None = None) -> Path:
    if explicit_path is not None:
        return Path(explicit_path)
    candidates = [
        Path("configs/strategies.yaml"),
        Path(__file__).resolve().parents[3] / "configs" / "strategies.yaml",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    return candidates[0]


def load_strategies_manifest(path: Path | str | None = None) -> StrategiesManifest:
    """Load and validate `configs/strategies.yaml` (fail-closed on malformed schema)."""
    cfg_path = resolve_strategies_config_path(path)
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Strategies manifest not found: {cfg_path}")

    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError("Strategies manifest root must be a mapping")

    port_raw = raw.get("portfolio") or {}
    if not isinstance(port_raw, dict):
        raise ValueError("portfolio section must be a mapping")

    # Safety lock: blended portfolio manifest never permits direct live orders
    orders_allowed = bool(port_raw.get("orders_allowed", False))
    conflict_policy = str(port_raw.get("conflict_policy", "net_exposure")).strip()
    if conflict_policy not in ("net_exposure", "highest_conviction", "stand_aside"):
        raise ValueError(f"Unsupported conflict_policy: {conflict_policy}")

    portfolio = PortfolioRiskConfig(
        base_equity=float(port_raw.get("base_equity", 10_000.0)),
        orders_allowed=orders_allowed,
        portfolio_risk_budget_pct=float(port_raw.get("portfolio_risk_budget_pct", 1.0)),
        max_single_symbol_risk_pct=float(port_raw.get("max_single_symbol_risk_pct", 0.75)),
        max_single_symbol_notional_pct=float(port_raw.get("max_single_symbol_notional_pct", 25.0)),
        max_portfolio_stop_risk_pct=float(port_raw.get("max_portfolio_stop_risk_pct", 3.0)),
        max_open_positions=int(port_raw.get("max_open_positions", 8)),
        max_net_short_notional_pct=float(port_raw.get("max_net_short_notional_pct", 80.0)),
        max_net_long_notional_pct=float(port_raw.get("max_net_long_notional_pct", 80.0)),
        conflict_policy=conflict_policy,
        min_net_conviction=float(port_raw.get("min_net_conviction", 0.15)),
        drawdown_pause_pct=float(port_raw.get("drawdown_pause_pct", 12.0)),
        btc_atr_shock_ratio_cap=float(port_raw.get("btc_atr_shock_ratio_cap", 2.2)),
        btc_atr_shock_ratio_cap_strong_bear=float(
            port_raw.get("btc_atr_shock_ratio_cap_strong_bear", 3.0)
        ),
        strong_bear_ewmac_d1_threshold=float(
            port_raw.get("strong_bear_ewmac_d1_threshold", -1.0)
        ),
        strong_bear_extra_positions=int(port_raw.get("strong_bear_extra_positions", 2)),
        strong_bear_stop_risk_pct=float(port_raw.get("strong_bear_stop_risk_pct", 4.0)),
        risk_free_slot_release=bool(port_raw.get("risk_free_slot_release", True)),
        daily_loss_pause_pct=float(port_raw.get("daily_loss_pause_pct", 2.5)),
        daily_loss_cooldown_hours=int(port_raw.get("daily_loss_cooldown_hours", 12)),
        diversification_multiplier=float(port_raw.get("diversification_multiplier", 1.0)),
    )
    if portfolio.base_equity <= 0 or portfolio.max_open_positions <= 0:
        raise ValueError("Invalid portfolio base_equity or max_open_positions")
    if portfolio.max_portfolio_stop_risk_pct <= 0 or portfolio.max_single_symbol_risk_pct <= 0:
        raise ValueError("Portfolio risk caps must be positive")
    if (
        portfolio.btc_atr_shock_ratio_cap <= 0
        or portfolio.btc_atr_shock_ratio_cap_strong_bear < portfolio.btc_atr_shock_ratio_cap
        or portfolio.strong_bear_extra_positions < 0
        or portfolio.strong_bear_stop_risk_pct < portfolio.max_portfolio_stop_risk_pct
        or portfolio.daily_loss_pause_pct <= 0
        or portfolio.daily_loss_cooldown_hours <= 0
    ):
        raise ValueError("Portfolio shock & daily loss guard parameters invalid")

    strats_raw = raw.get("strategies") or {}
    if not isinstance(strats_raw, dict) or not strats_raw:
        raise ValueError("strategies section must contain at least one strategy")

    strategies: dict[str, StrategyRegistration] = {}
    for sid, entry in strats_raw.items():
        if not isinstance(entry, dict):
            raise ValueError(f"Strategy entry {sid!r} must be a mapping")
        weight = float(entry.get("weight", 0.0))
        risk_pct = float(entry.get("risk_per_trade_pct", 0.5))
        max_notional = float(entry.get("max_notional_pct", 20.0))
        max_pos = int(entry.get("max_positions", 2))
        if weight < 0 or weight > 1.0:
            raise ValueError(f"Strategy {sid} weight must be in [0, 1]")
        if risk_pct <= 0 or max_notional <= 0 or max_pos <= 0:
            raise ValueError(f"Strategy {sid} risk/notional/max_positions must be positive")

        raw_univ = entry.get("universe", "")
        universe: str | tuple[str, ...]
        if isinstance(raw_univ, list):
            universe = tuple(str(s).strip().upper() for s in raw_univ if str(s).strip())
        else:
            universe = str(raw_univ).strip()

        sides = tuple(str(s).strip().upper() for s in (entry.get("sides") or ["SHORT"]))
        handoff_path = str(entry.get("handoff_path") or "").strip()
        handoff_run_id = str(entry.get("handoff_run_id") or "").strip()
        handoff_sha256 = str(entry.get("handoff_sha256") or "").strip()
        handoff_verified = False
        handoff_summary: dict[str, Any] | None = None
        if handoff_path:
            bundle = load_handoff_bundle(
                handoff_path,
                expected_sha256=handoff_sha256 or None,
                expected_strategy_id=str(sid),
                config_dir=cfg_path.parent,
            )
            if handoff_run_id and bundle.run_id != handoff_run_id:
                raise ValueError(
                    f"Strategy {sid} handoff_run_id mismatch: expected {handoff_run_id}, got {bundle.run_id}"
                )
            handoff_run_id = bundle.run_id
            handoff_sha256 = bundle.handoff_sha256
            handoff_verified = True
            handoff_summary = bundle.to_summary_dict()

        strategies[str(sid)] = StrategyRegistration(
            strategy_id=str(sid),
            display_name=str(entry.get("display_name") or sid),
            track_code=str(entry.get("track_code") or "?"),
            enabled=bool(entry.get("enabled", False)),
            mode=str(entry.get("mode", "shadow_blended")),
            sides=sides,
            universe=universe,
            weight=weight,
            risk_per_trade_pct=risk_pct,
            max_notional_pct=max_notional,
            max_positions=max_pos,
            source=str(entry.get("source") or ""),
            provenance_sha256=str(entry.get("provenance_sha256") or ""),
            handoff_path=handoff_path,
            handoff_run_id=handoff_run_id,
            handoff_sha256=handoff_sha256,
            handoff_verified=handoff_verified,
            handoff_summary=handoff_summary,
        )

    return StrategiesManifest(
        version=str(raw.get("version", "1.0")),
        portfolio=portfolio,
        strategies=strategies,
    )
