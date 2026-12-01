from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest

from dao_vang.config.settings import AppSettings, BinanceAgentOSConfig
from dao_vang.data.collectors.binance_agent_os import (
    fetch_market_cap as fetch_agent_os_mcap,
)
from dao_vang.data.collectors.coinmarketcap import (
    CoinMarketCapData,
    _select_best_token,
    symbol_price_multiplier,
)
from dao_vang.pump_microcap.scanner_lane import (
    PumpMicrocapPitStore,
    classify_market_cap_band,
    run_cycle,
)


def test_cmc_price_verification_blocks_wrong_ticker_and_handles_1000_multiplier() -> None:
    assert symbol_price_multiplier("1000PEPEUSDT") == 1000.0
    assert symbol_price_multiplier("1MBABYDOGEUSDT") == 1_000_000.0
    assert symbol_price_multiplier("BTWUSDT") == 1.0

    tokens = [
        {
            "name": "Fake Giant BTW",
            "slug": "fake-btw",
            "is_active": 1,
            "cmc_rank": 15,
            "quote": {"USD": {"price": 120.0, "market_cap": 17_400_000_000.0}},
        },
        {
            "name": "Real Bitway",
            "slug": "bitway-btw",
            "is_active": 1,
            "cmc_rank": 950,
            "quote": {"USD": {"price": 0.042, "market_cap": 32_000_000.0}},
        },
    ]
    # Price-verified selection picks Real Bitway ($32M) instead of Fake Giant ($17.4B)
    best = _select_best_token(tokens, unit_ref_price=0.041)
    assert best is not None
    assert best["slug"] == "bitway-btw"

    # If no token matches Binance unit price within 2x, fail closed (None)
    assert _select_best_token(tokens, unit_ref_price=2.5) is None


def test_agent_os_rejects_inflated_impersonator_mcap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = {
        "code": "000000",
        "data": [
            {
                "symbol": "BTW",
                "marketCap": "17428739946.92",
                "price": "99.5",
                "volume24h": "1200",
                "liquidity": "500",
            },
            {
                "symbol": "BTW",
                "marketCap": "28500000.0",
                "price": "0.0405",
                "volume24h": "4800000",
                "liquidity": "650000",
            },
        ],
    }
    mock_resp = Mock()
    mock_resp.status_code = 200
    mock_resp.raise_for_status = Mock()
    mock_resp.json = Mock(return_value=payload)
    mock_client = Mock()
    mock_client.__enter__ = Mock(return_value=mock_client)
    mock_client.__exit__ = Mock(return_value=False)
    mock_client.get = Mock(return_value=mock_resp)
    monkeypatch.setattr("dao_vang.data.collectors.binance_agent_os.httpx.Client", Mock(return_value=mock_client))

    cfg = BinanceAgentOSConfig(enabled=True)
    # With reference_price=0.04 -> picks real $28.5M token
    assert fetch_agent_os_mcap("BTWUSDT", cfg, reference_price=0.04) == pytest.approx(28_500_000.0)
    # Even without reference_price -> prefers real $4.8M volume over $17.4B scam supply
    assert fetch_agent_os_mcap("BTWUSDT", cfg) == pytest.approx(28_500_000.0)
    # Unmatched reference_price -> fail-closed None (never fabricates)
    assert fetch_agent_os_mcap("BTWUSDT", cfg, reference_price=3.0) is None


def test_pump_microcap_run_cycle_and_pit_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert classify_market_cap_band(None) == "UNKNOWN_MCAP"
    assert classify_market_cap_band(5_000_000.0) == "UNDER_10M"
    assert classify_market_cap_band(45_000_000.0) == "IN_RANGE_10M_500M"
    assert classify_market_cap_band(900_000_000.0) == "OVER_500M"

    settings = AppSettings(_env_file=None)
    settings.paths.data_dir = tmp_path
    settings.coinmarketcap.enabled = True
    settings.binance_agent_os.enabled = False

    tickers = [
        {
            "symbol": "MICROUSDT",
            "lastPrice": "1.40",
            "priceChangePercent": "28.5",
            "quoteVolume": "25000000",
        },
        {
            "symbol": "BIGCAPUSDT",
            "lastPrice": "10.0",
            "priceChangePercent": "18.0",
            "quoteVolume": "90000000",
        },
        {
            "symbol": "BTCUSDT",  # blacklisted major
            "lastPrice": "60000",
            "priceChangePercent": "15.0",
            "quoteVolume": "5000000000",
        },
    ]

    cmc_fake = {
        "MICROUSDT": CoinMarketCapData(
            symbol="MICROUSDT",
            clean_symbol="MICRO",
            name="Micro Token",
            slug="micro-token",
            market_cap_usd=42_000_000.0,
            price_usd=1.40,
            cmc_rank=620,
            cmc_url="https://coinmarketcap.com/currencies/micro-token/",
            fdv_usd=85_000_000.0,
            circulating_supply=30_000_000.0,
        ),
        "BIGCAPUSDT": CoinMarketCapData(
            symbol="BIGCAPUSDT",
            clean_symbol="BIGCAP",
            name="Big Cap",
            slug="big-cap",
            market_cap_usd=2_500_000_000.0,
            price_usd=10.0,
            cmc_rank=40,
            cmc_url="https://coinmarketcap.com/currencies/big-cap/",
        ),
    }

    monkeypatch.setattr(
        "dao_vang.pump_microcap.scanner_lane.batch_fetch_market_data",
        Mock(return_value=cmc_fake),
    )
    monkeypatch.setattr(
        "dao_vang.pump_microcap.scanner_lane.fetch_all_funding_rates",
        Mock(return_value={"MICROUSDT": -0.0008, "BIGCAPUSDT": 0.0001}),
    )

    def _fake_klines(sym: str, interval: str, base_url: str, limit: int, now_ms: int):
        if interval == "1d":
            return [
                {"open": 1.00, "high": 1.20, "low": 0.98, "close": 1.15, "volume": 1000.0, "taker_buy_vol": 600.0},
                {"open": 1.15, "high": 1.60, "low": 1.10, "close": 1.40, "volume": 2000.0, "taker_buy_vol": 900.0},
            ]
        # 1h bars: peak at bar 1 (1.60), latest closed bar drops from 1.45 -> 1.40 (-3.45%)
        return [
            {"open": 1.30, "high": 1.50, "low": 1.28, "close": 1.48, "volume": 500.0, "taker_buy_vol": 300.0},
            {"open": 1.48, "high": 1.60, "low": 1.45, "close": 1.52, "volume": 600.0, "taker_buy_vol": 320.0},
            {"open": 1.52, "high": 1.54, "low": 1.42, "close": 1.45, "volume": 500.0, "taker_buy_vol": 200.0},
            {"open": 1.45, "high": 1.48, "low": 1.38, "close": 1.40, "volume": 550.0, "taker_buy_vol": 220.0},
        ]

    monkeypatch.setattr("dao_vang.pump_microcap.scanner_lane._fetch_closed_klines_raw", _fake_klines)
    monkeypatch.setattr("dao_vang.pump_microcap.scanner_lane._fetch_oi_qty_change_1h", Mock(return_value=(15_000_000.0, -4.25)))
    monkeypatch.setattr("dao_vang.pump_microcap.scanner_lane._fetch_orderbook_micro", Mock(return_value=(6.5, 145_000.0)))

    now = datetime(2026, 12, 2, 1, 15, tzinfo=timezone.utc)
    res = run_cycle(settings, now=now, tickers_override=tickers)
    assert res["status"] == "ok"
    assert res["orders_allowed"] is False
    assert res["telegram_enabled"] is False
    assert res["counts"]["gainers_scanned"] == 2
    assert res["counts"]["in_band_10m_500m"] == 1
    assert res["counts"]["weakness_observed"] == 1

    micro_item = next(x for x in res["items"] if x["symbol"] == "MICROUSDT")
    assert micro_item["stage"] == "WEAKNESS_OBSERVED"
    assert micro_item["market_cap_band"] == "IN_RANGE_10M_500M"
    assert micro_item["funding_carry_warning"] is True  # -8 bps < -5 bps
    assert micro_item["failed_bounce_below_peak"] is True
    assert micro_item["oi_qty_change_1h_pct"] == pytest.approx(-4.25)
    assert micro_item["spread_bps"] == pytest.approx(6.5)

    # Hourly dedup in isolated PIT SQLite store
    res2 = run_cycle(settings, now=now, tickers_override=tickers)
    assert res2["pit_ledger"]["inserted_this_cycle"] == 0
    assert res2["pit_ledger"]["total_pit_records"] == 2
    assert PumpMicrocapPitStore(tmp_path / "pump_microcap" / "pit_snapshots.sqlite3").summary_stats()["in_band_pit_records"] == 1
