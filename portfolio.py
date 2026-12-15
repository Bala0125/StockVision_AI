"""Portfolio tracking and analysis history (SQLite, ``database/stockvision.db``).

Tables
------
``holdings``          one row per purchase lot (ticker, quantity, buy price, buy date).
``analysis_history``  one row per analysis the user runs: signal, score, predicted price,
                      risk, sentiment, and later the *actual* next-day close so earlier
                      predictions can be checked.

All functions accept an optional ``db_path`` (used by tests with a temporary database).
"""
from __future__ import annotations

import math
import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

import pandas as pd

import config
import data as data_mod

SCHEMA = """
CREATE TABLE IF NOT EXISTS holdings (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker     TEXT    NOT NULL,
    quantity   REAL    NOT NULL CHECK (quantity > 0),
    buy_price  REAL    NOT NULL CHECK (buy_price > 0),
    buy_date   TEXT    NOT NULL,
    added_at   TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS analysis_history (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker              TEXT NOT NULL,
    analyzed_at         TEXT NOT NULL,   -- local timestamp of the analysis
    as_of_date          TEXT NOT NULL,   -- trading day of the last close used
    signal              TEXT NOT NULL,
    score               REAL NOT NULL,
    confidence          INTEGER,
    last_close          REAL,
    predicted_price     REAL,
    predicted_change_pct REAL,
    predicted_direction TEXT,
    probability_up      REAL,
    risk                TEXT,
    sentiment           TEXT,
    sentiment_score     REAL,
    summary             TEXT,
    actual_date         TEXT,            -- filled in later
    actual_price        REAL,            -- filled in later
    direction_correct   INTEGER,         -- 1/0, filled in later
    abs_error_pct       REAL             -- filled in later
);
CREATE INDEX IF NOT EXISTS idx_hist_ticker ON analysis_history (ticker);
"""


class PortfolioError(ValueError):
    """Invalid user input for the portfolio (message is user-friendly)."""


# ---------------------------------------------------------------------------
# Connection
# ---------------------------------------------------------------------------
def _db(db_path: str | Path | None) -> Path:
    return Path(db_path) if db_path else config.DATABASE_PATH


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Open (and initialise if needed) the SQLite database."""
    path = _db(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def init_db(db_path: str | Path | None = None) -> Path:
    """Create the tables if they do not exist; returns the database path."""
    with closing(connect(db_path)) as con:
        con.commit()
    return _db(db_path)


# ---------------------------------------------------------------------------
# Holdings
# ---------------------------------------------------------------------------
def _validate_number(value: Any, name: str) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise PortfolioError(f"{name} must be a number.") from None
    if not math.isfinite(v) or v <= 0:
        raise PortfolioError(f"{name} must be greater than zero.")
    return v


def _validate_date(value: Any) -> str:
    if value in (None, ""):
        return date.today().isoformat()
    try:
        d = pd.Timestamp(value).date()
    except Exception:
        raise PortfolioError("Buy date must be a valid date (YYYY-MM-DD).") from None
    if d > date.today():
        raise PortfolioError("Buy date cannot be in the future.")
    if d.year < 1900:
        raise PortfolioError("Buy date is too far in the past.")
    return d.isoformat()


def add_holding(
    ticker: str, quantity: Any, buy_price: Any, buy_date: Any = None, db_path: str | Path | None = None
) -> int:
    """Validate and insert a holding; returns its id. Raises ``PortfolioError`` on bad input."""
    try:
        t = data_mod.normalize_ticker(ticker)
    except data_mod.InvalidTickerError as exc:
        raise PortfolioError(str(exc)) from None
    q = _validate_number(quantity, "Quantity")
    p = _validate_number(buy_price, "Buy price")
    d = _validate_date(buy_date)
    with closing(connect(db_path)) as con:
        cur = con.execute(
            "INSERT INTO holdings (ticker, quantity, buy_price, buy_date, added_at) VALUES (?, ?, ?, ?, ?)",
            (t, q, p, d, datetime.now().isoformat(timespec="seconds")),
        )
        con.commit()
        return int(cur.lastrowid)


def remove_holding(holding_id: Any, db_path: str | Path | None = None) -> bool:
    """Delete a holding by id; returns True if a row was removed."""
    try:
        hid = int(holding_id)
    except (TypeError, ValueError):
        return False
    with closing(connect(db_path)) as con:
        cur = con.execute("DELETE FROM holdings WHERE id = ?", (hid,))
        con.commit()
        return cur.rowcount > 0


def list_holdings(db_path: str | Path | None = None) -> pd.DataFrame:
    """All holdings as a DataFrame (empty frame with columns if none)."""
    with closing(connect(db_path)) as con:
        return pd.read_sql_query(
            "SELECT id, ticker, quantity, buy_price, buy_date FROM holdings ORDER BY ticker, buy_date", con
        )


def current_price(ticker: str) -> tuple[float | None, str]:
    """Latest price for a ticker: live quote, else last stored close. Returns ``(price, source)``."""
    try:
        info = data_mod.get_stock_info(ticker)
        return float(info["price"]), info.get("source", "live")
    except Exception:
        df = data_mod.load_stored(ticker)
        if df is not None and not df.empty:
            return float(df["Close"].iloc[-1]), "stored"
    return None, "unavailable"


def currency_for(ticker: str) -> str:
    """Trading currency of a ticker: from the data manifest, else by exchange suffix."""
    try:
        cur = data_mod._load_manifest().get("files", {}).get(ticker, {}).get("currency")
        if cur:
            return str(cur).upper()
    except Exception:
        pass
    t = ticker.upper()
    if t.endswith((".NS", ".BO")):
        return "INR"
    if t.endswith(".L"):
        return "GBP"
    return "USD"


def portfolio_summary(
    db_path: str | Path | None = None,
    price_fn: Callable[[str], tuple[float | None, str]] | None = None,
) -> tuple[pd.DataFrame, dict[str, dict[str, float]]]:
    """Valuation table and totals per currency.

    Returns ``(table, totals)``. The table has: id, ticker, currency, quantity, buy_price,
    buy_date, current_price, price_source, cost, value, pl, return_pct, allocation_pct
    (share of the value held in the same currency). ``totals`` maps each currency to
    ``{cost, value, pl, return_pct}``; amounts in different currencies are never added.
    Holdings whose price is unavailable are valued at cost (``price_source='unavailable'``).
    """
    price_fn = price_fn or current_price
    h = list_holdings(db_path)
    if h.empty:
        cols = ["id", "ticker", "currency", "quantity", "buy_price", "buy_date", "current_price", "price_source",
                "cost", "value", "pl", "return_pct", "allocation_pct"]
        return pd.DataFrame(columns=cols), {}
    prices = {t: price_fn(t) for t in h["ticker"].unique()}
    h.insert(2, "currency", [currency_for(t) for t in h["ticker"]])
    h["current_price"] = [prices[t][0] if prices[t][0] is not None else bp for t, bp in zip(h["ticker"], h["buy_price"])]
    h["price_source"] = [prices[t][1] for t in h["ticker"]]
    h["cost"] = h["quantity"] * h["buy_price"]
    h["value"] = h["quantity"] * h["current_price"]
    h["pl"] = h["value"] - h["cost"]
    h["return_pct"] = h["pl"] / h["cost"] * 100
    cur_value = h.groupby("currency")["value"].transform("sum")
    h["allocation_pct"] = (h["value"] / cur_value * 100).where(cur_value > 0, 0.0)
    totals: dict[str, dict[str, float]] = {}
    for cur, g in h.groupby("currency"):
        cost, value = float(g["cost"].sum()), float(g["value"].sum())
        totals[str(cur)] = {"cost": cost, "value": value, "pl": value - cost,
                            "return_pct": (value - cost) / cost * 100 if cost else 0.0}
    return h, totals


# ---------------------------------------------------------------------------
# Analysis history
# ---------------------------------------------------------------------------
def save_analysis(result: dict[str, Any], db_path: str | Path | None = None) -> int:
    """Store one pipeline result (see ``pipeline.run_analysis``); returns the row id."""
    p, d = result["prediction"], result["decision"]
    s, r = result["sentiment"], result["risk"]
    with closing(connect(db_path)) as con:
        cur = con.execute(
            """INSERT INTO analysis_history (ticker, analyzed_at, as_of_date, signal, score, confidence,
                   last_close, predicted_price, predicted_change_pct, predicted_direction, probability_up,
                   risk, sentiment, sentiment_score, summary)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                result["ticker"], datetime.now().isoformat(timespec="seconds"), p["as_of"], d["signal"],
                float(d["score"]), int(d["confidence"]), float(p["last_close"]), float(p["predicted_price"]),
                float(p["change_pct"]), p["direction"], float(p["probability_up"]), r["level"],
                s["overall"], float(s["average_score"]), d["summary"],
            ),
        )
        con.commit()
        return int(cur.lastrowid)


def get_history(ticker: str | None = None, db_path: str | Path | None = None) -> pd.DataFrame:
    """Past analyses, newest first (optionally for one ticker)."""
    q = "SELECT * FROM analysis_history"
    args: tuple = ()
    if ticker:
        q += " WHERE ticker = ?"
        args = (ticker.strip().upper(),)
    with closing(connect(db_path)) as con:
        return pd.read_sql_query(q + " ORDER BY analyzed_at DESC, id DESC", con, params=args)


def _stored_closes(ticker: str) -> pd.Series | None:
    try:
        df = data_mod.fetch_stock_data(ticker, "1y")
    except Exception:
        df = data_mod.load_stored(ticker)
    return None if df is None or df.empty else df["Close"]


def update_actuals(
    db_path: str | Path | None = None,
    closes_fn: Callable[[str], pd.Series | None] | None = None,
) -> int:
    """Fill in the actual next-trading-day close for past analyses where it is now known.

    For each history row without an actual price, the first trading day *after* ``as_of_date``
    is looked up. The row gets ``actual_price``, ``actual_date``, ``direction_correct``
    (did the price move in the predicted direction?) and ``abs_error_pct``
    (|predicted - actual| / actual). Returns the number of rows updated.
    """
    closes_fn = closes_fn or _stored_closes
    updated = 0
    with closing(connect(db_path)) as con:
        rows = con.execute(
            "SELECT id, ticker, as_of_date, last_close, predicted_price, predicted_direction "
            "FROM analysis_history WHERE actual_price IS NULL"
        ).fetchall()
        cache: dict[str, pd.Series | None] = {}
        for row in rows:
            t = row["ticker"]
            if t not in cache:
                cache[t] = closes_fn(t)
            closes = cache[t]
            if closes is None:
                continue
            later = closes[closes.index > pd.Timestamp(row["as_of_date"])]
            if later.empty:
                continue
            # Only use a *completed* day: if the next day is today the market may still be open.
            nxt_date = later.index[0]
            if nxt_date.date() >= date.today() and len(later) == 1:
                continue
            actual = float(later.iloc[0])
            went_up = actual > float(row["last_close"])
            correct = int(went_up == (row["predicted_direction"] == "UP"))
            err = abs(float(row["predicted_price"]) - actual) / actual * 100
            con.execute(
                "UPDATE analysis_history SET actual_date=?, actual_price=?, direction_correct=?, abs_error_pct=? "
                "WHERE id=?",
                (nxt_date.strftime("%Y-%m-%d"), actual, correct, err, row["id"]),
            )
            updated += 1
        con.commit()
    return updated


def clear_history(db_path: str | Path | None = None) -> int:
    """Delete all analysis history; returns number of rows removed."""
    with closing(connect(db_path)) as con:
        cur = con.execute("DELETE FROM analysis_history")
        con.commit()
        return cur.rowcount
