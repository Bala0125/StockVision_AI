"""Headless smoke tests of the Streamlit app (AppTest) with the network switched off."""
from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest

import config
import launch


@pytest.fixture
def no_network(monkeypatch, tmp_path):
    import shutil

    import data
    import sentiment
    import yfinance as yf

    def boom(*a, **k):
        raise ConnectionError("offline (test)")

    monkeypatch.setattr(data, "_download", boom)
    monkeypatch.setattr(data, "_network_ok", lambda: False)

    def no_search(*a, **k):
        raise data.StockDataError("offline (test)")

    monkeypatch.setattr(data, "search_stocks", no_search)
    monkeypatch.setattr(yf, "Ticker", boom)
    monkeypatch.setattr(sentiment, "_yahoo_news", lambda *a, **k: [])
    monkeypatch.setattr(sentiment, "_google_news", lambda *a, **k: [])
    import streamlit as st

    st.cache_data.clear()  # results cached by an earlier test must not leak into this one
    # Work on a copy of the database so tests never touch the shipped one.
    db = tmp_path / "app.db"
    shutil.copy(config.DATABASE_PATH, db)
    monkeypatch.setattr(config, "DATABASE_PATH", db)
    return db


def list_results(at: AppTest):
    """The Stock List results table (the History tab also has Signal/Score columns)."""
    for d in at.dataframe:
        v = getattr(d.value, "data", d.value)  # Styler -> DataFrame
        if {"Ticker", "Expected change %", "P(up) %"} <= set(v.columns):
            return v
    raise AssertionError("no Stock List results table")


def analyze_button(at: AppTest):
    return next(b for b in at.button if b.label.endswith("Analyze"))


def run_app() -> AppTest:
    at = AppTest.from_file(str(config.ROOT_DIR / "app.py"), default_timeout=180)
    at.run()
    return at


def test_app_loads_offline_with_sample(no_network):
    at = run_app()
    assert not at.exception, at.exception
    assert len(at.tabs) == 6
    text = " ".join(m.value for m in at.markdown)
    assert "educational" not in text.lower()
    assert "Recommendation:" in text  # the AAPL sample analysis rendered


def test_invalid_ticker_is_friendly(no_network):
    at = run_app()
    at.text_input(key="ticker_box").set_value("BAD TICKER!")
    analyze_button(at).click().run()  # form values are sent on submit
    assert not at.exception
    msgs = " ".join(w.value for w in at.warning) + " ".join(e.value for e in at.error)
    assert "Could not search" in msgs


def test_unknown_name_is_friendly(no_network, monkeypatch):
    import data

    monkeypatch.setattr(data, "search_stocks", lambda *a, **k: [])
    at = run_app()
    at.text_input(key="ticker_box").set_value("no such company xyz")
    analyze_button(at).click().run()
    assert not at.exception
    msgs = " ".join(w.value for w in at.warning)
    assert "No stock found" in msgs


def test_company_name_and_list(no_network, monkeypatch):
    import data

    fake = {"microsoft": "MSFT", "reliance": "RELIANCE.NS"}
    monkeypatch.setattr(data, "search_stocks", lambda q, limit=8: [
        {"symbol": fake[q.lower()], "name": q.title(), "exchange": "", "type": "Equity"}] if q.lower() in fake else [])
    at = run_app()
    at.text_input(key="ticker_box").set_value("Microsoft")
    analyze_button(at).click().run()
    assert not at.exception
    assert "(MSFT)" in " ".join(h.value for h in at.subheader)
    at.radio(key="list_src").set_value("✍️ Type my own list").run()
    at.text_area(key="list_box").set_value("microsoft, reliance, nothing-here").run()
    at.button(key="list_run").click().run()
    assert not at.exception
    assert set(list_results(at)["Ticker"]) == {"MSFT", "RELIANCE.NS"}
    failed = [d for d in at.dataframe if "Reason" in getattr(d.value, "data", d.value).columns]
    assert failed and "nothing-here" in set(getattr(failed[0].value, "data", failed[0].value)["Stock"])


def test_ready_made_list(no_network, monkeypatch):
    import pandas as pd

    import universe

    monkeypatch.setattr(universe, "get_universe", lambda name, refresh=False: (pd.DataFrame(
        {"symbol": ["MSFT", "AAPL"], "name": ["Microsoft", "Apple"], "sector": ["Tech", "Tech"]}), None))
    at = run_app()
    at.button(key="list_run").click().run()
    assert not at.exception
    res = list_results(at)
    assert set(res["Ticker"]) == {"MSFT", "AAPL"}
    assert set(res["Sector"]) == {"Tech"}


def test_analyze_saves_history(no_network):
    import portfolio

    before = len(portfolio.get_history(db_path=no_network))
    at = run_app()
    at.text_input(key="ticker_box").set_value("MSFT")
    analyze_button(at).click().run()
    assert not at.exception
    assert len(portfolio.get_history(db_path=no_network)) == before + 1


def test_free_port_is_free():
    import socket

    p = launch.free_port()
    with socket.socket() as s:
        s.bind(("127.0.0.1", p))
