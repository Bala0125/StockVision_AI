"""Tests for sentiment.py and risk.py (offline-safe)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import config
import data
import risk
import sentiment
from conftest import make_ohlcv


# ---------------------------------------------------------------- sentiment
def test_label_thresholds():
    assert sentiment.label_for(0.05) == "Positive"
    assert sentiment.label_for(-0.05) == "Negative"
    assert sentiment.label_for(0.0) == "Neutral"
    assert sentiment.label_for(0.049) == "Neutral"


def test_vader_on_obvious_headlines():
    res = sentiment.analyze_sentiment(
        "TEST",
        headlines=[
            {"title": "Company posts record profit and strong growth, shares soar"},
            {"title": "Company crashes after fraud scandal and huge losses"},
            {"title": "Company to hold annual meeting on Tuesday"},
        ],
    )
    labels = [h["label"] for h in res["headlines"]]
    assert labels == ["Positive", "Negative", "Neutral"]
    assert res["counts"] == {"Positive": 1, "Neutral": 1, "Negative": 1}
    assert -1 <= res["average_score"] <= 1


def test_no_news_is_neutral_with_note(monkeypatch):
    monkeypatch.setattr(sentiment, "_yahoo_news", lambda *a, **k: [])
    monkeypatch.setattr(sentiment, "_google_news", lambda *a, **k: [])
    res = sentiment.analyze_sentiment("AAPL")
    assert res["overall"] == "Neutral" and res["n"] == 0 and res["note"]


def test_news_failures_never_crash(monkeypatch):
    def boom(*a, **k):
        raise ConnectionError("offline")

    monkeypatch.setattr(sentiment, "_yahoo_news", boom)
    monkeypatch.setattr(sentiment, "_google_news", boom)
    res = sentiment.analyze_sentiment("AAPL")
    assert res["overall"] == "Neutral" and res["source"] == "none"


def test_google_fallback_used(monkeypatch):
    monkeypatch.setattr(sentiment, "_yahoo_news", lambda *a, **k: [])
    monkeypatch.setattr(sentiment, "_google_news", lambda *a, **k: [{"title": "Great quarter", "publisher": "X", "link": "", "published": ""}])
    res = sentiment.analyze_sentiment("AAPL")
    assert res["source"] == "Google News RSS" and res["n"] == 1


def test_parse_both_yfinance_formats():
    new = {"content": {"title": "T1", "provider": {"displayName": "P"}, "canonicalUrl": {"url": "u"}, "pubDate": "2026-01-01"}}
    old = {"title": "T2", "publisher": "Q", "link": "v", "providerPublishTime": 1700000000}
    a, b = sentiment._parse_yf_item(new), sentiment._parse_yf_item(old)
    assert (a["title"], a["publisher"], a["link"]) == ("T1", "P", "u")
    assert (b["title"], b["publisher"], b["link"]) == ("T2", "Q", "v") and b["published"].startswith("2023")
    assert sentiment._parse_yf_item({"content": {"title": ""}}) is None


# ---------------------------------------------------------------- risk
def test_max_drawdown_known_value():
    s = pd.Series([100, 120, 60, 90, 130, 65.0])
    assert risk.max_drawdown(s) == pytest.approx(0.5)


def test_volatility_levels():
    assert risk.level_for(0.10, config.VOL_LOW_MAX, config.VOL_MEDIUM_MAX) == "Low"
    assert risk.level_for(0.30, config.VOL_LOW_MAX, config.VOL_MEDIUM_MAX) == "Medium"
    assert risk.level_for(0.90, config.VOL_LOW_MAX, config.VOL_MEDIUM_MAX) == "High"
    assert risk.level_for(float("nan"), 0.1, 0.2) == "Medium"


def test_calm_vs_wild_series():
    calm = make_ohlcv(400, seed=1)
    calm["Close"] = 100 * np.exp(np.cumsum(np.full(400, 0.0005)))  # smooth uptrend
    wild = make_ohlcv(400, seed=2)
    wild["Close"] = 100 * np.exp(np.cumsum(np.random.default_rng(0).normal(0, 0.06, 400)))
    assert risk.analyze_risk(calm, include_beta=False)["level"] == "Low"
    assert risk.analyze_risk(wild, include_beta=False)["level"] == "High"


def test_beta_identity_is_one():
    s = make_ohlcv(300)["Close"]
    assert risk.compute_beta(s, s) == pytest.approx(1.0)
    assert risk.compute_beta(s.iloc[:10], s.iloc[:10]) is None


def test_beta_offline_uses_stored_benchmark(offline):
    r = risk.analyze_risk(data.load_stored("AAPL"), "AAPL")
    assert r["benchmark"] == "^GSPC" and r["beta"] is not None and 0 < r["beta"] < 3


def test_beta_skipped_gracefully(monkeypatch):
    def boom(*a, **k):
        raise data.StockDataError("no benchmark")

    monkeypatch.setattr(data, "fetch_stock_data", boom)
    r = risk.analyze_risk(make_ohlcv(300), "AAPL")
    assert r["beta"] is None and r["note"] and r["level"] in risk.LEVELS
