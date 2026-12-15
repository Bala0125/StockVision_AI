"""Risk analysis module.

* Annualised volatility of daily returns over the last ``RISK_LOOKBACK_DAYS``.
* Maximum drawdown (largest peak-to-trough fall) over the same window.
* Each is mapped to Low / Medium / High with thresholds from ``config.py``; the overall
  level is the *higher* (more conservative) of the two.
* Beta against a benchmark (^GSPC for US tickers, ^NSEI for .NS) as an optional extra:
  skipped gracefully if benchmark data is unavailable.
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

import config

logger = logging.getLogger(__name__)
LEVELS = ("Low", "Medium", "High")


def annualized_volatility(close: pd.Series) -> float:
    """Annualised standard deviation of daily returns (fraction)."""
    r = close.pct_change().dropna()
    return float(r.std() * np.sqrt(252)) if len(r) > 1 else float("nan")


def max_drawdown(close: pd.Series) -> float:
    """Maximum drawdown as a positive fraction (0.25 = 25% fall from peak)."""
    if close.empty:
        return float("nan")
    peak = close.cummax()
    return float(-((close / peak) - 1).min())


def level_for(value: float, low_max: float, medium_max: float) -> str:
    """Map a value to Low / Medium / High using two thresholds."""
    if value is None or not np.isfinite(value):
        return "Medium"
    if value <= low_max:
        return "Low"
    if value <= medium_max:
        return "Medium"
    return "High"


def compute_beta(stock_close: pd.Series, bench_close: pd.Series) -> float | None:
    """Beta = cov(stock, benchmark) / var(benchmark) on aligned daily returns."""
    joined = pd.concat([stock_close.pct_change(), bench_close.pct_change()], axis=1, join="inner").dropna()
    if len(joined) < 60:
        return None
    var = joined.iloc[:, 1].var()
    if not var or not np.isfinite(var):
        return None
    return float(joined.iloc[:, 0].cov(joined.iloc[:, 1]) / var)


def get_beta(ticker: str, stock_close: pd.Series) -> tuple[float | None, str, str]:
    """Return ``(beta, benchmark, note)``; never raises."""
    import data as data_mod

    bench = data_mod.benchmark_for(ticker)
    try:
        bdf = data_mod.fetch_stock_data(bench, "2y", kind="benchmark")
        window = stock_close.iloc[-config.RISK_LOOKBACK_DAYS:]
        beta = compute_beta(window, bdf["Close"])
        if beta is None:
            return None, bench, "Not enough overlapping data to compute beta."
        return beta, bench, ""
    except Exception as exc:
        logger.info("Beta unavailable for %s: %s", ticker, exc)
        return None, bench, "Benchmark data unavailable; beta skipped."


def analyze_risk(df: pd.DataFrame, ticker: str | None = None, include_beta: bool = True) -> dict[str, Any]:
    """Compute the risk profile for an OHLCV frame.

    Returns dict with ``level`` (Low/Medium/High), ``volatility``, ``max_drawdown``,
    ``volatility_level``, ``drawdown_level``, ``beta``, ``benchmark``, ``note``, ``lookback_days``.
    """
    close = df["Close"].dropna().iloc[-config.RISK_LOOKBACK_DAYS:]
    vol = annualized_volatility(close)
    mdd = max_drawdown(close)
    vl = level_for(vol, config.VOL_LOW_MAX, config.VOL_MEDIUM_MAX)
    dl = level_for(mdd, config.DD_LOW_MAX, config.DD_MEDIUM_MAX)
    overall = LEVELS[max(LEVELS.index(vl), LEVELS.index(dl))]
    beta, bench, note = (None, "", "")
    if include_beta and ticker:
        beta, bench, note = get_beta(ticker, df["Close"])
    return {
        "level": overall,
        "volatility": vol,
        "max_drawdown": mdd,
        "volatility_level": vl,
        "drawdown_level": dl,
        "beta": beta,
        "benchmark": bench,
        "note": note,
        "lookback_days": int(len(close)),
    }
