"""Fail-closed loader and parity verifier for FreqPilot Strategy Handoff Bundles (`freqpilot_handoff_v1`)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

HANDOFF_SCHEMA_VERSION = "freqpilot_handoff_v1"


@dataclass(frozen=True)
class HandoffReferenceEntry:
    symbol: str
    pair: str
    side: str
    signal_bar_utc: str
    open_date_utc: str
    close_date_utc: str | None
    open_rate: float
    close_rate: float | None
    exit_reason: str
    profit_ratio: float
    profit_abs: float


@dataclass(frozen=True)
class FreqPilotHandoffBundle:
    schema_version: str
    source_platform: str
    engine: str
    strategy_class: str
    strategy_id: str
    run_id: str
    strategy_source_sha256: str
    archive_file: str
    archive_sha256: str
    handoff_sha256: str
    protocol: dict[str, Any]
    exit_contract: dict[str, Any]
    verified_metrics: dict[str, Any]
    validation_gates: dict[str, Any]
    reference_entries: tuple[HandoffReferenceEntry, ...]

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "source_platform": self.source_platform,
            "engine": self.engine,
            "strategy_class": self.strategy_class,
            "strategy_id": self.strategy_id,
            "run_id": self.run_id,
            "archive_sha256": self.archive_sha256,
            "handoff_sha256": self.handoff_sha256,
            "protocol": self.protocol,
            "exit_contract": self.exit_contract,
            "verified_metrics": self.verified_metrics,
            "validation_gates": self.validation_gates,
            "reference_entries_count": len(self.reference_entries),
        }


def compute_handoff_sha256(payload: dict[str, Any]) -> str:
    body = {k: v for k, v in payload.items() if k != "handoff_sha256"}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def resolve_handoff_path(path_value: str | Path, *, config_dir: Path | None = None) -> Path:
    p = Path(path_value)
    if p.is_absolute():
        return p
    candidates = [
        p,
        Path(__file__).resolve().parents[3] / p,
    ]
    if config_dir is not None:
        candidates.insert(0, config_dir / p)
        candidates.insert(1, config_dir.parent / p)
    for cand in candidates:
        if cand.is_file():
            return cand
    return candidates[0]


def load_handoff_bundle(
    path: str | Path,
    *,
    expected_sha256: str | None = None,
    expected_strategy_id: str | None = None,
    config_dir: Path | None = None,
) -> FreqPilotHandoffBundle:
    """Load and cryptographically verify a `freqpilot_handoff_v1` JSON file (fail-closed)."""
    resolved = resolve_handoff_path(path, config_dir=config_dir)
    if not resolved.is_file():
        raise FileNotFoundError(f"Strategy handoff bundle not found: {resolved}")

    raw = json.loads(resolved.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Handoff bundle must be a JSON object")

    schema = str(raw.get("schema_version") or "")
    if schema != HANDOFF_SCHEMA_VERSION:
        raise ValueError(f"Unsupported handoff schema_version: {schema!r}")

    embedded_sha = str(raw.get("handoff_sha256") or "").strip().lower()
    computed_sha = compute_handoff_sha256(raw).lower()
    if not embedded_sha or embedded_sha != computed_sha:
        raise ValueError(
            f"Handoff bundle integrity check failed ({resolved.name}): "
            f"embedded={embedded_sha[:12]} computed={computed_sha[:12]}"
        )

    if expected_sha256:
        exp = expected_sha256.strip().lower()
        if not (computed_sha == exp or computed_sha.startswith(exp)):
            raise ValueError(
                f"Handoff SHA-256 mismatch for {resolved.name}: expected {exp}, got {computed_sha}"
            )

    strategy_id = str(raw.get("strategy_id") or "").strip()
    if expected_strategy_id and strategy_id != expected_strategy_id:
        raise ValueError(
            f"Handoff strategy_id mismatch: expected {expected_strategy_id!r}, got {strategy_id!r}"
        )

    gates = raw.get("validation_gates") or {}
    if gates.get("lookahead_bias") is not False:
        raise ValueError("Handoff bundle failed lookahead_bias gate")

    entries: list[HandoffReferenceEntry] = []
    for item in raw.get("reference_entries") or []:
        entries.append(
            HandoffReferenceEntry(
                symbol=str(item["symbol"]).upper(),
                pair=str(item.get("pair") or item["symbol"]),
                side=str(item["side"]).upper(),
                signal_bar_utc=str(item["signal_bar_utc"]),
                open_date_utc=str(item["open_date_utc"]),
                close_date_utc=item.get("close_date_utc"),
                open_rate=float(item["open_rate"]),
                close_rate=float(item["close_rate"]) if item.get("close_rate") is not None else None,
                exit_reason=str(item.get("exit_reason") or ""),
                profit_ratio=float(item.get("profit_ratio") or 0.0),
                profit_abs=float(item.get("profit_abs") or 0.0),
            )
        )

    return FreqPilotHandoffBundle(
        schema_version=schema,
        source_platform=str(raw.get("source_platform") or "freqpilot.dev"),
        engine=str(raw.get("engine") or "freqtrade_2026.9"),
        strategy_class=str(raw.get("strategy_class") or ""),
        strategy_id=strategy_id,
        run_id=str(raw.get("run_id") or ""),
        strategy_source_sha256=str(raw.get("strategy_source_sha256") or ""),
        archive_file=str(raw.get("archive_file") or ""),
        archive_sha256=str(raw.get("archive_sha256") or ""),
        handoff_sha256=computed_sha,
        protocol=dict(raw.get("protocol") or {}),
        exit_contract=dict(raw.get("exit_contract") or {}),
        verified_metrics=dict(raw.get("verified_metrics") or {}),
        validation_gates=dict(gates),
        reference_entries=tuple(entries),
    )


def _iso_to_epoch_ms(iso_str: str) -> int:
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def verify_entries_against_handoff(
    observed_signals: Sequence[tuple[str, int, str]],
    bundle: FreqPilotHandoffBundle,
) -> dict[str, Any]:
    """Compare observed `(symbol, signal_bar_ms, side)` tuples against handoff reference entries.

    A strategy passes parity when every reference entry's `(symbol, signal_bar_ms, side)`
    is emitted by the ported strategy signal generator.
    """
    observed_set = {(s.upper(), int(ts_ms), side.upper()) for s, ts_ms, side in observed_signals}
    ref_keys = [
        (e.symbol.upper(), _iso_to_epoch_ms(e.signal_bar_utc), e.side.upper())
        for e in bundle.reference_entries
    ]
    matched = [k for k in ref_keys if k in observed_set]
    missing = [k for k in ref_keys if k not in observed_set]
    total = len(ref_keys)
    parity_pct = round(100.0 * len(matched) / total, 4) if total > 0 else 0.0
    return {
        "strategy_id": bundle.strategy_id,
        "run_id": bundle.run_id,
        "total_reference": total,
        "matched": len(matched),
        "missing": missing,
        "parity_pct": parity_pct,
        "exact_parity": total > 0 and len(missing) == 0,
    }
