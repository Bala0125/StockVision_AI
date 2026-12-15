"""Portfolio + analysis-history tests using a temporary database."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

import portfolio


@pytest.fixture
def db(tmp_path):
    p = tmp_path / "test.db"
    portfolio.init_db(p)
    return p


def fixed_prices(t):
    return {"AAPL": (200.0, "live"), "MSFT": (300.0, "stored")}.get(t, (None, "unavailable"))


def test_add_list_remove(db):
    i = portfolio.add_holding("aapl", 10, 150, "2024-01-02", db_path=db)
    portfolio.add_holding("MSFT", 2.5, 400, None, db_path=db)
    h = portfolio.list_holdings(db)
    assert len(h) == 2 and set(h["ticker"]) == {"AAPL", "MSFT"}
    assert portfolio.remove_holding(i, db) is True
    assert portfolio.remove_holding(i, db) is False
    assert portfolio.remove_holding("not-an-id", db) is False
    assert len(portfolio.list_holdings(db)) == 1


@pytest.mark.parametrize(
    "ticker,qty,price,d",
    [("", 1, 1, None), ("AAPL", 0, 1, None), ("AAPL", -5, 1, None), ("AAPL", "abc", 1, None),
     ("AAPL", 1, 0, None), ("AAPL", 1, float("nan"), None), ("AAPL", 1, float("inf"), None),
     ("AAPL", 1, 10, "not a date"), ("AAPL", 1, 10, (date.today() + timedelta(days=5)).isoformat()),
     ("BAD TICKER", 1, 10, None)],
)
def test_bad_input_rejected(db, ticker, qty, price, d):
    with pytest.raises(portfolio.PortfolioError):
        portfolio.add_holding(ticker, qty, price, d, db_path=db)
    assert portfolio.list_holdings(db).empty


def test_sql_injection_is_inert(db):
    portfolio.add_holding("AAPL", 1, 10, db_path=db)
    portfolio.remove_holding("1; DROP TABLE holdings", db)
    assert len(portfolio.list_holdings(db)) == 1


def test_summary_math(db):
    portfolio.add_holding("AAPL", 10, 150, db_path=db)   # cost 1500 value 2000
    portfolio.add_holding("MSFT", 2, 400, db_path=db)    # cost 800  value 600
    portfolio.add_holding("ZZZZ", 1, 100, db_path=db)    # unpriced -> valued at cost
    t, tot = portfolio.portfolio_summary(db, price_fn=fixed_prices)
    a = t[t.ticker == "AAPL"].iloc[0]
    assert a["pl"] == pytest.approx(500) and a["return_pct"] == pytest.approx(33.3333, rel=1e-4)
    usd = tot["USD"]
    assert usd["cost"] == pytest.approx(2400) and usd["value"] == pytest.approx(2700)
    assert usd["pl"] == pytest.approx(300) and usd["return_pct"] == pytest.approx(12.5)
    assert t["allocation_pct"].sum() == pytest.approx(100)
    assert t[t.ticker == "ZZZZ"].iloc[0]["price_source"] == "unavailable"


def test_currencies_never_mixed(db):
    portfolio.add_holding("AAPL", 1, 100, db_path=db)
    portfolio.add_holding("NEWCO.NS", 1, 1000, db_path=db)
    prices = lambda t: (200.0, "live") if t == "AAPL" else (1500.0, "live")  # noqa: E731
    t, tot = portfolio.portfolio_summary(db, price_fn=prices)
    assert set(tot) == {"USD", "INR"}
    assert tot["USD"]["value"] == pytest.approx(200) and tot["INR"]["value"] == pytest.approx(1500)
    assert list(t["allocation_pct"]) == [pytest.approx(100), pytest.approx(100)]


def test_empty_summary(db):
    t, tot = portfolio.portfolio_summary(db, price_fn=fixed_prices)
    assert t.empty and tot == {}


def fake_result(as_of="2025-01-02", last=100.0, pred=101.0, direction="UP"):
    return {
        "ticker": "AAPL",
        "prediction": {"as_of": as_of, "last_close": last, "predicted_price": pred,
                       "change_pct": (pred / last - 1) * 100, "direction": direction, "probability_up": 0.55},
        "decision": {"signal": "BUY", "score": 0.3, "confidence": 70, "summary": "Recommendation: BUY."},
        "sentiment": {"overall": "Positive", "average_score": 0.2},
        "risk": {"level": "Medium"},
    }


def test_history_and_actuals(db):
    portfolio.save_analysis(fake_result(direction="UP"), db)
    portfolio.save_analysis(fake_result(direction="DOWN"), db)
    portfolio.save_analysis(fake_result(as_of="2025-01-06"), db)  # no later data yet
    closes = pd.Series([100.0, 102.0, 103.0],
                       index=pd.to_datetime(["2025-01-02", "2025-01-03", "2025-01-06"]))
    n = portfolio.update_actuals(db, closes_fn=lambda t: closes)
    assert n == 2
    h = portfolio.get_history("AAPL", db).sort_values("id")
    assert list(h["actual_price"].iloc[:2]) == [102.0, 102.0]
    assert list(h["direction_correct"].iloc[:2]) == [1, 0]
    assert h["abs_error_pct"].iloc[0] == pytest.approx(abs(101 - 102) / 102 * 100)
    assert pd.isna(h["actual_price"].iloc[2])
    assert portfolio.update_actuals(db, closes_fn=lambda t: closes) == 0  # idempotent
    assert portfolio.clear_history(db) == 3
