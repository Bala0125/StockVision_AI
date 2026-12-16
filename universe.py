"""Ready-made stock lists ("universes") for the Stock List tab.

Every list is downloaded from its official or primary source, never typed in by hand:

* NSE India index files (``nsearchives.nseindia.com/content/indices/...``) for NIFTY indices and sectors.
* NSE's full equity master list (``EQUITY_L.csv``) for "All NSE stocks" (series EQ only).
* Wikipedia's "List of S&P 500 companies" table for the S&P 500.
* Yahoo Finance screeners (``yfinance.screen``) for today's most active / gainers / losers, etc.

A downloaded list is cached in ``data/universes/`` (24 h for index lists, 1 h for live screeners).
If a download fails, the cached copy is used and a notice is returned.
"""
from __future__ import annotations

import io
import logging
import re
import time
from pathlib import Path

import pandas as pd

import config

logger = logging.getLogger(__name__)

UNIVERSE_DIR: Path = config.DATA_DIR / "universes"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
NSE_INDEX_URL = "https://nsearchives.nseindia.com/content/indices/{file}"
NSE_ALL_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"

COLUMNS = ["symbol", "name", "sector"]

# name -> (kind, argument, max cache age in hours)
UNIVERSES: dict[str, tuple[str, str, float]] = {
    "🇮🇳 NIFTY 50": ("nse", "ind_nifty50list.csv", 24),
    "🇮🇳 NIFTY Next 50": ("nse", "ind_niftynext50list.csv", 24),
    "🇮🇳 NIFTY 100": ("nse", "ind_nifty100list.csv", 24),
    "🇮🇳 NIFTY Midcap 100": ("nse", "ind_niftymidcap100list.csv", 24),
    "🇮🇳 NIFTY Midcap 150": ("nse", "ind_niftymidcap150list.csv", 24),
    "🇮🇳 NIFTY Smallcap 100": ("nse", "ind_niftysmallcap100list.csv", 24),
    "🇮🇳 NIFTY Smallcap 250": ("nse", "ind_niftysmallcap250list.csv", 24),
    "🇮🇳 NIFTY 500": ("nse", "ind_nifty500list.csv", 24),
    "🇮🇳 NIFTY Bank": ("nse", "ind_niftybanklist.csv", 24),
    "🇮🇳 NIFTY Financial Services": ("nse", "ind_niftyfinancelist.csv", 24),
    "🇮🇳 NIFTY IT": ("nse", "ind_niftyitlist.csv", 24),
    "🇮🇳 NIFTY Pharma": ("nse", "ind_niftypharmalist.csv", 24),
    "🇮🇳 NIFTY Auto": ("nse", "ind_niftyautolist.csv", 24),
    "🇮🇳 NIFTY FMCG": ("nse", "ind_niftyfmcglist.csv", 24),
    "🇮🇳 NIFTY Metal": ("nse", "ind_niftymetallist.csv", 24),
    "🇮🇳 NIFTY Energy": ("nse", "ind_niftyenergylist.csv", 24),
    "🇮🇳 NIFTY Realty": ("nse", "ind_niftyrealtylist.csv", 24),
    "🇮🇳 All NSE-listed stocks": ("nse_all", "", 24),
    "🇺🇸 S&P 500": ("sp500", "", 24),
    "🇺🇸 Most active today": ("screen", "most_actives", 1),
    "🇺🇸 Top gainers today": ("screen", "day_gainers", 1),
    "🇺🇸 Top losers today": ("screen", "day_losers", 1),
    "🇺🇸 Undervalued large caps": ("screen", "undervalued_large_caps", 24),
    "🇺🇸 Growth technology stocks": ("screen", "growth_technology_stocks", 24),
    "⭐ Stocks already in StockVision": ("local", "", 0),
    "💼 My portfolio": ("portfolio", "", 0),
}


class UniverseError(Exception):
    """A list could not be downloaded and no cached copy exists."""


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _cache_path(name: str) -> Path:
    return UNIVERSE_DIR / f"{_slug(name)}.csv"


def _get(url: str) -> str:
    import requests

    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.text


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df[COLUMNS].copy()
    df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
    df["name"] = df["name"].fillna("").astype(str).str.strip()
    df["sector"] = df["sector"].fillna("").astype(str).str.strip()
    df = df[df["symbol"].str.len() > 0].drop_duplicates("symbol").reset_index(drop=True)
    return df


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------
def _nse_index(file: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(_get(NSE_INDEX_URL.format(file=file))))
    df.columns = [c.strip() for c in df.columns]
    return pd.DataFrame({"symbol": df["Symbol"].astype(str).str.strip() + ".NS",
                         "name": df["Company Name"], "sector": df["Industry"]})


def _nse_all() -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(_get(NSE_ALL_URL)))
    df.columns = [c.strip() for c in df.columns]
    df = df[df["SERIES"].astype(str).str.strip() == "EQ"]
    return pd.DataFrame({"symbol": df["SYMBOL"].astype(str).str.strip() + ".NS",
                         "name": df["NAME OF COMPANY"], "sector": ""})


def _sp500() -> pd.DataFrame:
    tables = pd.read_html(io.StringIO(_get(SP500_URL)))
    t = next(t for t in tables if "Symbol" in t.columns and "Security" in t.columns)
    return pd.DataFrame({"symbol": t["Symbol"].astype(str).str.replace(".", "-", regex=False),  # BRK.B -> BRK-B
                         "name": t["Security"], "sector": t.get("GICS Sector", "")})


def _screen(key: str) -> pd.DataFrame:
    import yfinance as yf

    quotes = (yf.screen(key, count=250) or {}).get("quotes", [])
    return pd.DataFrame({
        "symbol": [q.get("symbol", "") for q in quotes],
        "name": [q.get("longName") or q.get("shortName") or q.get("symbol", "") for q in quotes],
        "sector": [q.get("fullExchangeName") or q.get("exchange") or "" for q in quotes],
    })


def _local() -> pd.DataFrame:
    import data as data_mod

    files = data_mod._load_manifest().get("files", {})
    rows = []
    for p in sorted(config.HISTORICAL_DIR.glob("*.csv")):
        sym = p.stem
        if sym.startswith("_"):  # benchmark indices are stored as _GSPC / _NSEI
            continue
        meta = files.get(sym, {})
        if meta.get("kind") == "benchmark":
            continue
        rows.append({"symbol": sym, "name": meta.get("company", sym), "sector": meta.get("exchange", "")})
    return pd.DataFrame(rows, columns=COLUMNS)


def _portfolio() -> pd.DataFrame:
    import portfolio

    h = portfolio.list_holdings()
    syms = sorted(set(h["ticker"].astype(str))) if len(h) else []
    return pd.DataFrame({"symbol": syms, "name": syms, "sector": ""})


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def list_names() -> list[str]:
    return list(UNIVERSES)


def get_universe(name: str, refresh: bool = False) -> tuple[pd.DataFrame, str | None]:
    """Return ``(stocks, notice)`` for a ready-made list.

    ``stocks`` has the columns ``symbol`` (Yahoo ticker), ``name`` and ``sector``.
    ``notice`` is set when an older cached copy had to be used.

    Raises:
        UniverseError: unknown list, or download failed with no cached copy.
    """
    if name not in UNIVERSES:
        raise UniverseError(f"Unknown stock list '{name}'.")
    kind, arg, max_age_h = UNIVERSES[name]
    if kind == "local":
        return _clean(_local()), None
    if kind == "portfolio":
        return _clean(_portfolio()), None

    path = _cache_path(name)
    fresh = path.exists() and (time.time() - path.stat().st_mtime) < max_age_h * 3600
    if fresh and not refresh:
        return _clean(pd.read_csv(path, keep_default_na=False)), None
    try:
        df = {"nse": lambda: _nse_index(arg), "nse_all": _nse_all, "sp500": _sp500,
              "screen": lambda: _screen(arg)}[kind]()
        df = _clean(df)
        if df.empty:
            raise ValueError("the source returned an empty list")
        UNIVERSE_DIR.mkdir(parents=True, exist_ok=True)
        df.to_csv(path, index=False, lineterminator="\n")
        return df, None
    except Exception as exc:
        logger.warning("Could not download list %s: %s", name, exc)
        if path.exists():
            when = pd.Timestamp(path.stat().st_mtime, unit="s").strftime("%d %b %Y %H:%M")
            return (_clean(pd.read_csv(path, keep_default_na=False)),
                    f"Could not refresh '{name}' ({exc}); using the copy saved on {when}.")
        raise UniverseError(f"Could not download the list '{name}': {exc}") from exc
