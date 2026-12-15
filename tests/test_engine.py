"""Decision-engine tests with hand-made inputs (clear BUY, clear SELL, HOLD)."""
from __future__ import annotations

import pytest

import config
import engine
import indicators
from conftest import make_ohlcv

BULL_PRED = {"probability_up": 0.62, "change_pct": 1.2, "predicted_price": 101.2}
BEAR_PRED = {"probability_up": 0.38, "change_pct": -1.3, "predicted_price": 98.7}
FLAT_PRED = {"probability_up": 0.50, "change_pct": 0.0, "predicted_price": 100.0}

BULL_TECH = dict(close=110, rsi=28, macd=1.0, macd_signal=0.5, macd_hist=0.5, macd_hist_prev=0.3,
                 bb_pctb=0.1, sma_short=105, sma_long=100)
BEAR_TECH = dict(close=90, rsi=78, macd=-1.0, macd_signal=-0.5, macd_hist=-0.5, macd_hist_prev=-0.3,
                 bb_pctb=0.95, sma_short=95, sma_long=100)
NEUTRAL_TECH = dict(close=100, rsi=50, macd=0.1, macd_signal=0.1, macd_hist=0.0, macd_hist_prev=0.0,
                    bb_pctb=0.5, sma_short=100, sma_long=100)


def sent(avg: float, n: int = 10) -> dict:
    lab = "Positive" if avg >= 0.05 else "Negative" if avg <= -0.05 else "Neutral"
    return {"average_score": avg, "n": n, "overall": lab, "counts": {"Positive": 0, "Negative": 0, "Neutral": n}}


def test_clear_buy():
    d = engine.decide(BULL_PRED, BULL_TECH, sent(0.4), {"level": "Low", "volatility": 0.15, "max_drawdown": 0.1})
    assert d["signal"] == "BUY" and d["score"] > config.BUY_THRESHOLD
    assert d["summary"].startswith("Recommendation: BUY.")
    assert "Predicted trend is positive" in d["summary"] and "RSI shows a favorable condition" in d["summary"]
    assert "MACD indicates positive momentum" in d["summary"] and "Risk is low" in d["summary"]
    assert 50 <= d["confidence"] <= 100


def test_clear_sell():
    d = engine.decide(BEAR_PRED, BEAR_TECH, sent(-0.4), {"level": "High", "volatility": 0.6, "max_drawdown": 0.5})
    assert d["signal"] == "SELL" and d["score"] < config.SELL_THRESHOLD
    assert "negative momentum" in d["summary"] and "Risk is high" in d["summary"]


def test_hold():
    d = engine.decide(FLAT_PRED, NEUTRAL_TECH, sent(0.0), {"level": "Medium"})
    assert d["signal"] == "HOLD"
    assert config.SELL_THRESHOLD < d["score"] < config.BUY_THRESHOLD


def test_mixed_signals_hold():
    """Bullish model and technicals vs very negative news and high risk -> not a confident BUY."""
    d = engine.decide(FLAT_PRED, BULL_TECH, sent(-0.5), {"level": "High"})
    assert d["signal"] in ("HOLD", "SELL")


def test_scores_bounded_and_contributions_sum():
    for args in [(BULL_PRED, BULL_TECH, sent(1.0), {"level": "Low"}),
                 (BEAR_PRED, BEAR_TECH, sent(-1.0), {"level": "High"})]:
        d = engine.decide(*args)
        assert -1 <= d["score"] <= 1
        for f in d["factors"].values():
            assert -1 <= f["score"] <= 1
        assert sum(f["contribution"] for f in d["factors"].values()) == pytest.approx(d["score"], abs=1e-3)


def test_reason_for_every_factor():
    d = engine.decide(BULL_PRED, BULL_TECH, sent(0.4), {"level": "Medium"})
    text = " ".join(d["reasons"])
    for kw in ("Predicted trend", "RSI", "MACD", "Bollinger", "average", "News sentiment", "Risk is"):
        assert kw in text


def test_no_news_neutral_sentiment():
    s, reason = engine.score_sentiment({"n": 0, "average_score": 0})
    assert s == 0 and "neutral" in reason


def test_high_risk_lowers_score():
    a = engine.decide(BULL_PRED, BULL_TECH, sent(0.2), {"level": "Low"})["score"]
    b = engine.decide(BULL_PRED, BULL_TECH, sent(0.2), {"level": "High"})["score"]
    assert b < a


def test_technical_snapshot_from_real_indicators():
    snap = engine.technical_snapshot(indicators.add_all_indicators(make_ohlcv(200)))
    assert 0 <= snap["rsi"] <= 100 and snap["sma_long"] > 0
