"""Generic parity & cryptographic verification tests for FreqPilot Handoff Bundles."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dao_vang.strategies.dikibagast_ema_rsi_1h import compute_dikibagast_signals
from dao_vang.strategies.handoff import (
    load_handoff_bundle,
    verify_entries_against_handoff,
)
from dao_vang.strategies.registry import load_strategies_manifest

FREQPILOT_ARCHIVE = Path(
    r"E:\FreqPilot\freqpilot\work\release-dossiers-10k\freqpilot-10k-DikibagastEmaRsi1h-b9f8eb39c3.zip"
)


def test_strategies_manifest_verifies_dikibagast_handoff_bundle() -> None:
    manifest = load_strategies_manifest()
    reg_c = manifest.strategies["dikibagast_ema_rsi_1h"]
    assert reg_c.handoff_verified is True
    assert reg_c.handoff_run_id == "b9f8eb39c3c24f6fb621ac4cebac7884"
    assert len(reg_c.handoff_sha256) == 64
    assert reg_c.handoff_summary is not None
    assert reg_c.handoff_summary["reference_entries_count"] == 30
    assert reg_c.handoff_summary["protocol"]["wallet_usdt"] == 10000.0


def test_handoff_loader_fails_closed_on_tampered_sha256(tmp_path: Path) -> None:
    src = Path("configs/handoffs/dikibagast_ema_rsi_1h.handoff.json")
    raw = json.loads(src.read_text(encoding="utf-8"))
    raw["verified_metrics"]["profit_pct"] = 999.0  # Tamper without updating handoff_sha256
    tampered = tmp_path / "tampered.handoff.json"
    tampered.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(ValueError, match="integrity check failed"):
        load_handoff_bundle(tampered)


def test_handoff_loader_fails_closed_on_expected_sha_mismatch() -> None:
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_handoff_bundle(
            "configs/handoffs/dikibagast_ema_rsi_1h.handoff.json",
            expected_sha256="0" * 64,
        )


def test_verify_entries_against_handoff_exact_30_of_30_parity() -> None:
    bundle = load_handoff_bundle("configs/handoffs/dikibagast_ema_rsi_1h.handoff.json")
    assert len(bundle.reference_entries) == 30

    if not FREQPILOT_ARCHIVE.is_file():
        pytest.skip("Local FreqPilot 10k archive not present in this environment")

    observed: list[tuple[str, int, str]] = []
    pair_files = {
        "BTCUSDT": "inputs/data/futures/BTC_USDT_USDT-1h-futures.feather",
        "ETHUSDT": "inputs/data/futures/ETH_USDT_USDT-1h-futures.feather",
    }
    with zipfile.ZipFile(FREQPILOT_ARCHIVE, "r") as zf:
        for sym, member in pair_files.items():
            with zf.open(member) as fh:
                df = pd.read_feather(fh)
            ts_ms = df["date"].astype("datetime64[ms, UTC]").astype("int64").to_numpy()
            sig = compute_dikibagast_signals(
                high=df["high"].to_numpy(dtype=np.float64),
                low=df["low"].to_numpy(dtype=np.float64),
                close=df["close"].to_numpy(dtype=np.float64),
                volume=df["volume"].to_numpy(dtype=np.float64),
            )
            for idx in np.where(sig["enter_long"])[0]:
                observed.append((sym, int(ts_ms[idx]), "LONG"))
            for idx in np.where(sig["enter_short"])[0]:
                observed.append((sym, int(ts_ms[idx]), "SHORT"))

    report = verify_entries_against_handoff(observed, bundle)
    assert report["total_reference"] == 30
    assert report["matched"] == 30
    assert report["missing"] == []
    assert report["parity_pct"] == 100.0
    assert report["exact_parity"] is True
