"""Market-data layer for StockVision AI.

Responsibilities
----------------
* Download daily OHLCV history from Yahoo Finance (via ``yfinance``) with retries.
* Clean / validate the data (missing values, duplicates, ordering, columns).
* Persist every download as a CSV in ``data/historical/`` and read it back first.
* Fall back to the stored CSV when the network or Yahoo is unavailable and tell
  the caller (``df.attrs["notice"]``).
* Keep ``data/DATA_SOURCES.md`` and ``data/data_manifest.json`` in sync with the
  real downloads (provenance documentation).
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

import config

logger = logging.getLogger(__name__)

PERIOD_DAYS: dict[str, int | None] = {
    "1mo": 31, "3mo": 92, "6mo": 183, "1y": 366, "2y": 731,
    "5y": 1827, "10y": 3653, "max": None,
}

TICKER_PATTERN = re.compile(r"^[A-Z0-9^.\-=&]{1,20}$")

# Many stocks can be analyzed in parallel (Stock List tab): every write to the shared
# CSV / manifest files goes through this lock, and files are replaced atomically.
_WRITE_LOCK = threading.RLock()


def _atomic_write_text(path: Path, text: str) -> None:
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)

TERMS_NOTICE = (
    "Data is retrieved from Yahoo Finance through the open-source `yfinance` library. "
    "Yahoo Finance data is intended for personal, non-commercial use only and is subject to "
    "Yahoo's Terms of Service (https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html). "
    "`yfinance` is not affiliated with or endorsed by Yahoo. For any commercial use or "
    "redistribution of market data, obtain a license from a licensed market-data provider."
)

NEWS_SOURCES = [
    {
        "name": "Yahoo Finance news (via yfinance `Ticker.news`)",
        "usage": "Latest headlines per ticker for sentiment scoring (primary source).",
        "terms": "Personal, non-commercial use; headlines are not redistributed in bulk.",
    },
    {
        "name": "Google News RSS (https://news.google.com/rss/search)",
        "usage": "Fallback headline source when Yahoo returns no news.",
        "terms": "Subject to Google News terms; used for headline text only, links to original publishers.",
    },
]


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class StockDataError(Exception):
    """Base class for data-layer errors (message is user-friendly)."""


class InvalidTickerError(StockDataError):
    """The ticker symbol is malformed or unknown to the data provider."""


class EmptyDataError(StockDataError):
    """The provider returned no usable rows and no stored data exists."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def normalize_ticker(ticker: str) -> str:
    """Upper-case / strip a ticker and validate its characters.

    Raises:
        InvalidTickerError: if the ticker is empty or contains invalid characters.
    """
    if ticker is None or not str(ticker).strip():
        raise InvalidTickerError("Please enter a ticker symbol (e.g. AAPL, MSFT, TCS.NS).")
    t = str(ticker).strip().upper()
    if not TICKER_PATTERN.match(t):
        raise InvalidTickerError(
            f"'{ticker}' is not a valid ticker symbol. Use letters/digits such as AAPL or RELIANCE.NS."
        )
    return t


SEARCH_TYPES = {"EQUITY", "ETF", "INDEX"}


def search_stocks(query: str, limit: int = 8) -> list[dict[str, str]]:
    """Look up stocks by company name or symbol on Yahoo Finance.

    Returns a list of ``{"symbol", "name", "exchange", "type"}`` dicts, best match first
    (Yahoo's own ranking). Futures, options and mutual funds are skipped.

    Raises:
        StockDataError: if Yahoo's search cannot be reached.
    """
    import yfinance as yf

    try:
        quotes = yf.Search(query, max_results=limit * 2, news_count=0).quotes or []
    except Exception as exc:  # network / parsing problems
        raise StockDataError(f"Stock search is unavailable right now ({exc}).") from exc
    out: list[dict[str, str]] = []
    for q in quotes:
        sym, kind = str(q.get("symbol") or "").upper(), str(q.get("quoteType") or "").upper()
        if not sym or kind not in SEARCH_TYPES or not TICKER_PATTERN.match(sym):
            continue
        out.append({
            "symbol": sym,
            "name": str(q.get("longname") or q.get("shortname") or sym).strip(),
            "exchange": str(q.get("exchDisp") or q.get("exchange") or ""),
            "type": kind.title(),
        })
        if len(out) >= limit:
            break
    return out


def resolve_symbol(query: str) -> tuple[str, list[dict[str, str]]]:
    """Turn what the user typed (a company name like "apple" / "hdfc bank", or a
    ticker like "AAPL" / "TCS.NS") into a Yahoo ticker.

    Returns:
        (ticker, matches) - ``matches`` are the search results (may be empty when the
        input was used as a ticker directly).

    Raises:
        InvalidTickerError: if the input is empty or nothing matches it.
    """
    if query is None or not str(query).strip():
        raise InvalidTickerError("Please enter a stock name or ticker (e.g. Apple, Infosys, TCS.NS).")
    text = " ".join(str(query).split())
    upper = text.upper()
    looks_like_ticker = bool(TICKER_PATTERN.match(upper))
    # Explicit exchange suffixes / index symbols, or stocks we already have, are used as typed.
    if looks_like_ticker and ("." in upper or "^" in upper or csv_path(upper).exists()):
        return upper, []
    try:
        matches = search_stocks(text)
    except StockDataError:
        if looks_like_ticker:
            return upper, []  # offline: fall back to treating the input as a ticker
        raise InvalidTickerError(
            f"Could not search for '{text}' (no internet connection?). Enter the ticker symbol instead, e.g. AAPL."
        )
    if matches:
        exact = next((m for m in matches if m["symbol"] == upper), None)
        # Yahoo ranks the most-traded listing first (e.g. "TCS" -> TCS.NS); an exact symbol
        # match wins only when it is a plain US-style ticker the user typed in capitals.
        if exact and text == upper and matches[0]["symbol"].split(".")[0] != upper:
            return exact["symbol"], matches
        return matches[0]["symbol"], matches
    if looks_like_ticker:
        return normalize_ticker(upper), []
    raise InvalidTickerError(f"No stock found for '{text}'. Check the spelling or try the ticker symbol.")


def csv_path(ticker: str) -> Path:
    """Return the CSV path for a ticker inside ``data/historical`` (``^`` -> ``_``)."""
    safe = normalize_ticker(ticker).replace("^", "_")
    return config.HISTORICAL_DIR / f"{safe}.csv"


def benchmark_for(ticker: str) -> str:
    """Return the benchmark index for a ticker (^NSEI for Indian, ^GSPC otherwise)."""
    t = ticker.upper()
    return config.BENCHMARK_INDIA if t.endswith(".NS") or t.endswith(".BO") else config.BENCHMARK_US


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """Clean a raw OHLCV frame.

    * makes the index a timezone-naive ``DatetimeIndex`` named ``Date``
    * keeps the OHLCV (+ Adj Close if present) columns and validates they exist
    * removes duplicate dates, sorts ascending
    * drops rows without a Close price, forward-fills other gaps,
      removes non-positive prices.

    Raises:
        EmptyDataError: if the frame is empty or misses required columns.
    """
    if df is None or df.empty:
        raise EmptyDataError("No price data was returned.")
    df = df.copy()
    if isinstance(df.columns, pd.MultiIndex):  # yf.download may return MultiIndex
        df.columns = df.columns.get_level_values(0)
    missing = [c for c in config.REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise EmptyDataError(f"Price data is missing required columns: {missing}")
    keep = config.REQUIRED_COLUMNS + (["Adj Close"] if "Adj Close" in df.columns else [])
    df = df[keep]

    idx = pd.to_datetime(df.index, utc=False, errors="coerce")
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    df.index = idx.normalize()
    df.index.name = "Date"
    df = df[~df.index.isna()]
    df = df[~df.index.duplicated(keep="last")].sort_index()

    for c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["Close"])
    df = df.ffill()
    df["Volume"] = df["Volume"].fillna(0)
    price_cols = ["Open", "High", "Low", "Close"]
    df = df.dropna(subset=price_cols)
    df = df[(df[price_cols] > 0).all(axis=1)]
    if df.empty:
        raise EmptyDataError("Price data contained no valid rows after cleaning.")
    return df


def slice_period(df: pd.DataFrame, period: str) -> pd.DataFrame:
    """Return the trailing ``period`` (e.g. '1y', '5y', 'max') of a date-indexed frame."""
    days = PERIOD_DAYS.get(period)
    if days is None or df.empty:
        return df
    start = df.index.max() - pd.Timedelta(days=days)
    return df[df.index >= start]


def load_stored(ticker: str) -> pd.DataFrame | None:
    """Read the stored CSV for ``ticker`` or return ``None`` if absent/corrupt."""
    path = csv_path(ticker)
    if not path.exists():
        return None
    try:
        df = pd.read_csv(path, index_col="Date", parse_dates=["Date"])
        return clean_data(df)
    except Exception as exc:  # corrupt file should never crash the app
        logger.warning("Could not read stored CSV %s: %s", path.name, exc)
        return None


def save_stored(ticker: str, df: pd.DataFrame) -> Path:
    """Merge ``df`` with any stored CSV (union of dates, new rows win) and save it."""
    path = csv_path(ticker)
    with _WRITE_LOCK:
        old = load_stored(ticker)
        merged = df if old is None else pd.concat([old, df])
        merged = merged[~merged.index.duplicated(keep="last")].sort_index()
        _atomic_write_text(path, merged.to_csv(float_format="%.6f", lineterminator="\n"))
    return path


# ---------------------------------------------------------------------------
# Provenance (DATA_SOURCES.md + data_manifest.json)
# ---------------------------------------------------------------------------
def _load_manifest() -> dict[str, Any]:
    if config.DATA_MANIFEST_JSON.exists():
        try:
            return json.loads(config.DATA_MANIFEST_JSON.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _company_meta(ticker: str) -> tuple[str, str, str]:
    """Best-effort (company name, exchange, currency) lookup; never raises."""
    name, exchange, currency = ticker, "Unknown", ""
    try:
        import yfinance as yf

        tk = yf.Ticker(ticker)
        try:
            fi = tk.fast_info
            exchange = str(fi.get("exchange") or exchange)
            currency = str(fi.get("currency") or "")
        except Exception:
            pass
        try:
            info = tk.info or {}
            name = info.get("longName") or info.get("shortName") or name
            exchange = info.get("fullExchangeName") or info.get("exchange") or exchange
            currency = info.get("currency") or currency
        except Exception:
            pass
    except Exception:
        pass
    return str(name), str(exchange), str(currency)


def update_data_sources(ticker: str, df: pd.DataFrame, period: str, kind: str = "stock") -> None:
    """Record a real download in ``data_manifest.json`` and regenerate ``DATA_SOURCES.md``.

    Args:
        ticker: the downloaded symbol.
        df: the data that is now stored for this ticker (full CSV contents).
        period: the yfinance ``period`` argument that was requested.
        kind: ``"stock"`` or ``"benchmark"``.
    """
    prev = _load_manifest().get("files", {}).get(ticker, {})
    name, exchange, currency = (prev.get("company"), prev.get("exchange"), prev.get("currency"))
    if not name or name == ticker or not exchange or exchange == "Unknown":
        name, exchange, currency = _company_meta(ticker)  # network call: kept outside the lock
    with _WRITE_LOCK:
        _write_manifest_entry(ticker, df, period, kind, name, exchange, currency)


def _write_manifest_entry(ticker: str, df: pd.DataFrame, period: str, kind: str,
                          name: str, exchange: str, currency: str) -> None:
    manifest = _load_manifest()
    files = manifest.setdefault("files", {})
    path = csv_path(ticker)
    files[ticker] = {
        "ticker": ticker,
        "kind": kind,
        "company": name,
        "exchange": exchange,
        "currency": currency,
        "file": path.relative_to(config.ROOT_DIR).as_posix(),
        "provider": "Yahoo Finance (via the yfinance Python library)",
        "retrieval_method": (
            f"yfinance.Ticker('{ticker}').history(period='{period}', interval='1d', auto_adjust=False); "
            "cleaned (duplicates removed, sorted, gaps forward-filled) and merged with any previously stored rows"
        ),
        "date_range_start": df.index.min().strftime("%Y-%m-%d"),
        "date_range_end": df.index.max().strftime("%Y-%m-%d"),
        "rows": int(len(df)),
        "columns": ["Date"] + list(df.columns),
        "downloaded_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "yfinance_version": _yf_version(),
    }
    manifest["project"] = "StockVision AI"
    manifest["generated_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    manifest["terms_of_use"] = TERMS_NOTICE
    manifest["news_sources"] = NEWS_SOURCES
    manifest["benchmarks"] = {
        config.BENCHMARK_US: "S&P 500 index - benchmark for US tickers (beta)",
        config.BENCHMARK_INDIA: "NIFTY 50 index - benchmark for NSE (.NS) tickers (beta)",
    }
    _atomic_write_text(config.DATA_MANIFEST_JSON, json.dumps(manifest, indent=2))
    write_data_sources_md(manifest)


def _yf_version() -> str:
    try:
        import yfinance as yf

        return str(yf.__version__)
    except Exception:
        return "unknown"


def write_data_sources_md(manifest: dict[str, Any] | None = None) -> None:
    """Render ``DATA_SOURCES.md`` from the manifest (single source of truth)."""
    manifest = manifest or _load_manifest()
    files = manifest.get("files", {})
    lines = [
        "# Data Sources",
        "",
        "_This file is generated automatically by `data.py` from real downloads and is "
        "updated every time new data is downloaded. Do not edit by hand; the machine-readable "
        "copy is `data/data_manifest.json`._",
        "",
        f"Last updated: **{manifest.get('generated_at_utc', 'n/a')}**",
        "",
        "## Terms of use",
        "",
        manifest.get("terms_of_use", TERMS_NOTICE),
        "",
        "## Historical price files (`data/historical/`)",
        "",
        "| Ticker | Company | Exchange | Type | Date range | Rows | Downloaded (UTC) |",
        "|---|---|---|---|---|---|---|",
    ]
    for t, f in sorted(files.items(), key=lambda kv: (kv[1].get("kind") != "stock", kv[0])):
        lines.append(
            f"| {t} | {f['company']} | {f['exchange']} | {f['kind']} | "
            f"{f['date_range_start']} to {f['date_range_end']} | {f['rows']} | {f['downloaded_at_utc']} |"
        )
    lines += ["", "## Per-file details", ""]
    for t, f in sorted(files.items()):
        lines += [
            f"### {t} – {f['company']}",
            "",
            f"- **File:** `{f['file']}`",
            f"- **Exchange:** {f['exchange']}" + (f" (currency: {f['currency']})" if f.get("currency") else ""),
            f"- **Data provider:** {f['provider']}",
            f"- **Retrieval method:** {f['retrieval_method']}",
            f"- **Date range:** {f['date_range_start']} to {f['date_range_end']}",
            f"- **Rows:** {f['rows']}",
            f"- **Columns:** {', '.join(f['columns'])}",
            f"- **Downloaded:** {f['downloaded_at_utc']} (yfinance {f.get('yfinance_version', '?')})",
            "- **Terms:** personal / non-commercial use (Yahoo Finance). Use a licensed provider for commercial use.",
            "",
        ]
    lines += ["## News sources", ""]
    for n in manifest.get("news_sources", NEWS_SOURCES):
        lines.append(f"- **{n['name']}** – {n['usage']} _{n['terms']}_")
    lines += ["", "## Benchmark indices", ""]
    for b, desc in manifest.get("benchmarks", {}).items():
        lines.append(f"- **{b}** – {desc}")
    lines.append("")
    _atomic_write_text(config.DATA_SOURCES_MD, "\n".join(lines))


def last_download_time(ticker: str) -> datetime | None:
    """Return the UTC time the ticker was last downloaded, from the manifest."""
    f = _load_manifest().get("files", {}).get(ticker)
    if not f:
        return None
    try:
        return datetime.strptime(f["downloaded_at_utc"], "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------
def _download(ticker: str, period: str) -> pd.DataFrame:
    """Download with ``config.DOWNLOAD_RETRIES`` attempts.

    Returns an empty frame if Yahoo answered but had no data (likely invalid ticker).
    Raises ``ConnectionError`` if every attempt failed with an exception.
    """
    import yfinance as yf

    last_exc: Exception | None = None
    for attempt in range(1, config.DOWNLOAD_RETRIES + 1):
        try:
            raw = yf.Ticker(ticker).history(period=period, interval="1d", auto_adjust=False)
            if raw is not None and not raw.empty:
                return raw
            last_exc = None
            empty_answer = True
        except Exception as exc:  # network / Yahoo errors
            last_exc = exc
            empty_answer = False
            logger.warning("Download attempt %d/%d for %s failed: %s", attempt, config.DOWNLOAD_RETRIES, ticker, exc)
        if attempt < config.DOWNLOAD_RETRIES:
            time.sleep(config.RETRY_DELAY_SECONDS)
    if last_exc is not None and not empty_answer:
        raise ConnectionError(str(last_exc))
    return pd.DataFrame()


def _network_ok() -> bool:
    """Cheap connectivity probe to Yahoo (used to tell 'offline' from 'unknown ticker')."""
    try:
        import requests

        requests.head("https://query1.finance.yahoo.com", timeout=5)
        return True
    except Exception:
        return False


def fetch_stock_data(
    ticker: str,
    period: str = config.DEFAULT_PERIOD,
    force_download: bool = False,
    kind: str = "stock",
) -> pd.DataFrame:
    """Return cleaned daily OHLCV data for ``ticker`` covering ``period``.

    Order of preference:
      1. the stored CSV, if it was downloaded within ``CACHE_MAX_AGE_HOURS`` and covers the period;
      2. a fresh download (saved back to ``data/historical`` and documented);
      3. the stored CSV as an offline fallback (with a notice for the user).

    The returned frame carries ``df.attrs["source"]`` (``"download"``, ``"stored"`` or
    ``"stored_fallback"``) and ``df.attrs["notice"]`` (message to show the user, or "").

    Raises:
        InvalidTickerError: malformed symbol, or Yahoo has no data and nothing is stored.
        EmptyDataError / StockDataError: no data available at all.
    """
    t = normalize_ticker(ticker)
    if period not in PERIOD_DAYS:
        raise StockDataError(f"Unsupported period '{period}'. Choose one of {list(PERIOD_DAYS)}.")
    stored = load_stored(t)

    # 1. fresh-enough stored copy
    if stored is not None and not force_download:
        dl = last_download_time(t)
        fresh = dl is not None and datetime.now(timezone.utc) - dl < timedelta(hours=config.CACHE_MAX_AGE_HOURS)
        days = PERIOD_DAYS[period]
        covers = days is not None and stored.index.min() <= stored.index.max() - pd.Timedelta(days=days - 10)
        if fresh and covers:
            out = slice_period(stored, period)
            out.attrs.update(source="stored", notice="")
            return out

    # 2. download
    try:
        raw = _download(t, period)
    except ConnectionError as exc:
        raw = None
        net_error = str(exc)
    else:
        net_error = ""

    if raw is not None and not raw.empty:
        try:
            fresh_df = clean_data(raw)
        except EmptyDataError:
            fresh_df = None
        if fresh_df is not None:
            save_stored(t, fresh_df)
            full = load_stored(t)
            update_data_sources(t, full, period, kind=kind)
            out = slice_period(full, period)
            out.attrs.update(source="download", notice="")
            return out

    # 3. fallback
    if stored is not None:
        when = stored.index.max().strftime("%Y-%m-%d")
        out = slice_period(stored, period)
        out.attrs.update(
            source="stored_fallback",
            notice=(
                f"Live data could not be downloaded for {t}; showing stored data "
                f"from data/historical (last trading day {when})."
            ),
        )
        return out

    if raw is None or (raw is not None and raw.empty and not _network_ok()):
        raise StockDataError(
            f"Could not reach Yahoo Finance to download {t} and no stored data exists. "
            f"Check your internet connection and try again. ({net_error or 'no response'})"
        )
    raise InvalidTickerError(
        f"No data found for '{t}'. Check the symbol (Indian NSE stocks need the .NS suffix, e.g. TCS.NS)."
    )


def get_stock_info(ticker: str) -> dict[str, Any]:
    """Return a snapshot: current price, open, high, low, volume, previous close, company name.

    Uses live Yahoo data when possible and falls back to the last two rows of the
    stored CSV otherwise (``info["source"]`` says which). Never raises for network errors.
    """
    t = normalize_ticker(ticker)
    info: dict[str, Any] = {"ticker": t, "source": "live"}
    try:
        import yfinance as yf

        tk = yf.Ticker(t)
        fi = tk.fast_info
        info.update(
            price=float(fi["lastPrice"]),
            open=float(fi["open"]),
            high=float(fi["dayHigh"]),
            low=float(fi["dayLow"]),
            volume=float(fi["lastVolume"] or 0),
            previous_close=float(fi["previousClose"]),
            currency=str(fi.get("currency") or ""),
        )
        meta = _load_manifest().get("files", {}).get(t, {})
        name = meta.get("company")
        if not name or name == t:
            try:
                i = tk.info or {}
                name = i.get("longName") or i.get("shortName") or t
            except Exception:
                name = t
        info["name"] = name
        if any(pd.isna(info[k]) for k in ("price", "open", "high", "low", "previous_close")):
            raise ValueError("incomplete live quote")
        return info
    except Exception as exc:
        logger.info("Live quote unavailable for %s (%s); using stored data", t, exc)

    df = load_stored(t)
    if df is None or df.empty:
        raise StockDataError(f"No live quote and no stored data available for {t}.")
    last, prev = df.iloc[-1], (df.iloc[-2] if len(df) > 1 else df.iloc[-1])
    meta = _load_manifest().get("files", {}).get(t, {})
    return {
        "ticker": t,
        "source": "stored",
        "name": meta.get("company", t),
        "currency": meta.get("currency", ""),
        "price": float(last["Close"]),
        "open": float(last["Open"]),
        "high": float(last["High"]),
        "low": float(last["Low"]),
        "volume": float(last["Volume"]),
        "previous_close": float(prev["Close"]),
        "as_of": df.index[-1].strftime("%Y-%m-%d"),
    }


if __name__ == "__main__":  # pragma: no cover - manual data refresh
    logging.basicConfig(level=logging.INFO)
    for sym in config.SAMPLE_TICKERS:
        d = fetch_stock_data(sym, "10y", force_download=True)
        print(sym, len(d), d.index.min().date(), d.index.max().date(), d.attrs.get("source"))
    for sym in (config.BENCHMARK_US, config.BENCHMARK_INDIA):
        d = fetch_stock_data(sym, "10y", force_download=True, kind="benchmark")
        print(sym, len(d), d.attrs.get("source"))
