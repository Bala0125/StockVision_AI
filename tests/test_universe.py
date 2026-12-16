"""Ready-made stock lists and the parallel batch runner (network mocked)."""
from __future__ import annotations

import os
import time

import pytest

import pipeline
import universe

NSE_CSV = (
    "Company Name,Industry,Symbol,Series,ISIN Code\n"
    "Infosys Ltd.,Information Technology,INFY,EQ,INE009A01021\n"
    "HDFC Bank Ltd.,Financial Services,HDFCBANK,EQ,INE040A01034\n"
)
EQUITY_L = (
    "SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING\n"
    "INFY,Infosys Limited,EQ,08-FEB-1995\n"
    "XYZ,Some Bond,BZ,01-JAN-2020\n"
)


@pytest.fixture
def tmp_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(universe, "UNIVERSE_DIR", tmp_path)
    return tmp_path


def test_nse_index_list(monkeypatch, tmp_cache):
    monkeypatch.setattr(universe, "_get", lambda url: NSE_CSV)
    df, note = universe.get_universe("🇮🇳 NIFTY 50", refresh=True)
    assert df["symbol"].tolist() == ["INFY.NS", "HDFCBANK.NS"] and note is None
    assert set(df["sector"]) == {"Information Technology", "Financial Services"}


def test_all_nse_keeps_equity_series_only(monkeypatch, tmp_cache):
    monkeypatch.setattr(universe, "_get", lambda url: EQUITY_L)
    df, _ = universe.get_universe("🇮🇳 All NSE-listed stocks", refresh=True)
    assert df["symbol"].tolist() == ["INFY.NS"]


def test_cached_copy_used_when_download_fails(monkeypatch, tmp_cache):
    monkeypatch.setattr(universe, "_get", lambda url: NSE_CSV)
    universe.get_universe("🇮🇳 NIFTY IT", refresh=True)
    path = universe._cache_path("🇮🇳 NIFTY IT")
    old = time.time() - 3 * 24 * 3600
    os.utime(path, (old, old))  # make the cache stale

    def fail(url):
        raise ConnectionError("offline")

    monkeypatch.setattr(universe, "_get", fail)
    df, note = universe.get_universe("🇮🇳 NIFTY IT")
    assert len(df) == 2 and "using the copy saved" in note
    with pytest.raises(universe.UniverseError):
        universe.get_universe("🇮🇳 NIFTY Pharma")  # no cache at all
    with pytest.raises(universe.UniverseError):
        universe.get_universe("not a list")


def test_analyze_many_reports_each_stock(monkeypatch):
    import data

    monkeypatch.setattr(data, "fetch_stock_data", lambda *a, **k: None)

    def fake_run(t, period, save, include_news):
        if t == "BAD":
            raise data.StockDataError("No data found for 'BAD'.")
        return {"ticker": t}

    monkeypatch.setattr(pipeline, "run_analysis", fake_run)
    monkeypatch.setattr(pipeline, "summary_row", lambda r: {"Ticker": r["ticker"]})
    out = list(pipeline.analyze_many(["AAPL", "BAD", "MSFT"], resolve=False, workers=3))
    ok = {r["Ticker"] for _, r, e in out if r}
    bad = [(i, e) for i, r, e in out if e]
    assert ok == {"AAPL", "MSFT"} and bad == [("BAD", "No data found for 'BAD'.")]
