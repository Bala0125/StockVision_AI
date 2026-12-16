"""Tests for data.py and indicators.py (offline-safe)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import config
import data
import indicators


# ---------------------------------------------------------------- indicators
def test_rsi_within_bounds(synthetic_df):
    r = indicators.rsi(synthetic_df["Close"]).dropna()
    assert len(r) > 0
    assert r.between(0, 100).all()


def test_rsi_monotonic_series_extremes():
    up = pd.Series(np.arange(1, 60, dtype=float))
    down = up[::-1].reset_index(drop=True)
    assert indicators.rsi(up).dropna().iloc[-1] == pytest.approx(100.0)
    assert indicators.rsi(down).dropna().iloc[-1] == pytest.approx(0.0)


def test_bollinger_order(synthetic_df):
    bb = indicators.bollinger_bands(synthetic_df["Close"]).dropna()
    assert (bb["BB_Upper"] > bb["BB_Middle"]).all()
    assert (bb["BB_Middle"] > bb["BB_Lower"]).all()


def test_macd_hist_is_difference(synthetic_df):
    m = indicators.macd(synthetic_df["Close"]).dropna()
    assert np.allclose(m["MACD_Hist"], m["MACD"] - m["MACD_Signal"])


def test_add_all_indicators_columns(synthetic_df):
    out = indicators.add_all_indicators(synthetic_df)
    for col in ["RSI", "MACD", "MACD_Signal", "MACD_Hist", "BB_Upper", "BB_Middle", "BB_Lower",
                "SMA_20", "SMA_50", "EMA_12", "EMA_26", "Return", "Volatility"]:
        assert col in out.columns
    assert out["SMA_50"].iloc[:49].isna().all() and out["SMA_50"].iloc[49:].notna().all()
    assert len(out) == len(synthetic_df)


@pytest.mark.parametrize("ticker", config.SAMPLE_TICKERS)
def test_indicators_on_stored_data(ticker):
    df = data.load_stored(ticker)
    assert df is not None and len(df) > 500, "sample CSV must ship with the project"
    out = indicators.add_all_indicators(df).dropna()
    assert out["RSI"].between(0, 100).all()
    assert (out["BB_Upper"] >= out["BB_Middle"]).all() and (out["BB_Middle"] >= out["BB_Lower"]).all()


# ---------------------------------------------------------------- data layer
def test_clean_data_handles_dupes_nans_order(synthetic_df):
    messy = pd.concat([synthetic_df.iloc[::-1], synthetic_df.iloc[:5]])
    messy.iloc[3, messy.columns.get_loc("Volume")] = np.nan
    messy.iloc[7, messy.columns.get_loc("Close")] = np.nan
    clean = data.clean_data(messy)
    assert clean.index.is_monotonic_increasing
    assert not clean.index.duplicated().any()
    assert not clean.isna().any().any()
    assert len(clean) == len(synthetic_df) - 1 or len(clean) == len(synthetic_df)


def test_clean_data_rejects_missing_columns():
    with pytest.raises(data.EmptyDataError):
        data.clean_data(pd.DataFrame({"Close": [1, 2, 3]}))
    with pytest.raises(data.EmptyDataError):
        data.clean_data(pd.DataFrame())


@pytest.mark.parametrize("bad", ["", "   ", "AA PL", "DROP TABLE;", None, "X" * 30])
def test_invalid_ticker_format(bad):
    with pytest.raises(data.InvalidTickerError):
        data.normalize_ticker(bad)


def test_normalize_ticker():
    assert data.normalize_ticker(" tcs.ns ") == "TCS.NS"
    assert data.benchmark_for("TCS.NS") == "^NSEI"
    assert data.benchmark_for("AAPL") == "^GSPC"


def test_offline_fallback_uses_stored_csv(offline):
    df = data.fetch_stock_data("AAPL", "1y", force_download=True)
    assert df.attrs["source"] == "stored_fallback"
    assert "stored data" in df.attrs["notice"]
    assert 200 < len(df) < 270


def test_offline_unknown_ticker_raises_friendly_error(offline):
    with pytest.raises(data.StockDataError):
        data.fetch_stock_data("ZZZNOTSTORED", "1y")


def test_unknown_ticker_when_online(monkeypatch):
    monkeypatch.setattr(data, "_download", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(data, "_network_ok", lambda: True)
    with pytest.raises(data.InvalidTickerError):
        data.fetch_stock_data("ZZZNOTSTORED", "1y")


def test_get_stock_info_offline(monkeypatch):
    import yfinance as yf

    def _boom(*a, **k):
        raise ConnectionError("offline")

    monkeypatch.setattr(yf, "Ticker", _boom)
    info = data.get_stock_info("MSFT")
    assert info["source"] == "stored"
    for k in ("price", "open", "high", "low", "volume", "previous_close", "name"):
        assert k in info
    assert info["high"] >= info["low"]


def test_manifest_and_sources_doc_exist():
    import json

    m = json.loads(config.DATA_MANIFEST_JSON.read_text(encoding="utf-8"))
    for t in config.SAMPLE_TICKERS:
        f = m["files"][t]
        assert f["rows"] > 0 and f["provider"].startswith("Yahoo")
        assert (config.ROOT_DIR / f["file"]).exists()
    md = config.DATA_SOURCES_MD.read_text(encoding="utf-8")
    assert "non-commercial" in md and "Google News RSS" in md and "^NSEI" in md


def test_slice_period(synthetic_df):
    out = data.slice_period(synthetic_df, "1y")
    assert (out.index.max() - out.index.min()).days <= 366
    assert len(data.slice_period(synthetic_df, "max")) == len(synthetic_df)


def test_resolve_symbol_uses_search_and_suffixes(monkeypatch):
    monkeypatch.setattr(data, "search_stocks", lambda q, limit=8: [
        {"symbol": "HDFCBANK.NS", "name": "HDFC Bank", "exchange": "NSE", "type": "Equity"},
        {"symbol": "HDB", "name": "HDFC Bank ADR", "exchange": "NYSE", "type": "Equity"}])
    tk, matches = data.resolve_symbol("  hdfc   bank ")
    assert tk == "HDFCBANK.NS" and len(matches) == 2
    assert data.resolve_symbol("infy.ns") == ("INFY.NS", [])  # explicit suffix used as typed


def test_resolve_symbol_errors(monkeypatch):
    monkeypatch.setattr(data, "search_stocks", lambda q, limit=8: [])
    with pytest.raises(data.InvalidTickerError, match="No stock found"):
        data.resolve_symbol("no such company")
    with pytest.raises(data.InvalidTickerError):
        data.resolve_symbol("   ")

    def offline(*a, **k):
        raise data.StockDataError("offline")

    monkeypatch.setattr(data, "search_stocks", offline)
    assert data.resolve_symbol("nvda") == ("NVDA", [])  # offline: ticker-like input used directly
