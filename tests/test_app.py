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
    monkeypatch.setattr(yf, "Ticker", boom)
    monkeypatch.setattr(sentiment, "_yahoo_news", lambda *a, **k: [])
    monkeypatch.setattr(sentiment, "_google_news", lambda *a, **k: [])
    # Work on a copy of the database so tests never touch the shipped one.
    db = tmp_path / "app.db"
    shutil.copy(config.DATABASE_PATH, db)
    monkeypatch.setattr(config, "DATABASE_PATH", db)
    return db


def analyze_button(at: AppTest):
    return next(b for b in at.button if b.label.endswith("Analyze"))


def run_app() -> AppTest:
    at = AppTest.from_file(str(config.ROOT_DIR / "app.py"), default_timeout=180)
    at.run()
    return at


def test_app_loads_offline_with_sample(no_network):
    at = run_app()
    assert not at.exception, at.exception
    assert len(at.tabs) == 5
    text = " ".join(m.value for m in at.markdown)
    assert config.DISCLAIMER in text
    assert "Recommendation:" in text  # the AAPL sample analysis rendered


def test_invalid_ticker_is_friendly(no_network):
    at = run_app()
    at.text_input(key="ticker_box").set_value("BAD TICKER!")
    analyze_button(at).click().run()  # form values are sent on submit
    assert not at.exception
    msgs = " ".join(w.value for w in at.warning) + " ".join(e.value for e in at.error)
    assert "not a valid ticker" in msgs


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
