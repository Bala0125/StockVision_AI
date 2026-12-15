"""Technical indicators implemented with plain pandas / numpy.

All functions take a price ``Series`` (or an OHLCV ``DataFrame``) indexed by date and
return Series/DataFrames aligned to the same index. Warm-up periods are NaN.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import config


def rsi(close: pd.Series, period: int = config.RSI_PERIOD) -> pd.Series:
    """Relative Strength Index using Wilder's smoothing (values in [0, 100])."""
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out = 100.0 - 100.0 / (1.0 + rs)
    # No losses in the window -> RSI 100; no movement at all -> 50.
    out = out.where(~((avg_loss == 0) & (avg_gain > 0)), 100.0)
    out = out.where(~((avg_loss == 0) & (avg_gain == 0)), 50.0)
    out[avg_gain.isna()] = np.nan
    return out.rename("RSI")


def ema(close: pd.Series, span: int) -> pd.Series:
    """Exponential moving average."""
    return close.ewm(span=span, adjust=False, min_periods=span).mean()


def sma(close: pd.Series, window: int) -> pd.Series:
    """Simple moving average."""
    return close.rolling(window=window, min_periods=window).mean()


def macd(
    close: pd.Series,
    fast: int = config.MACD_FAST,
    slow: int = config.MACD_SLOW,
    signal: int = config.MACD_SIGNAL,
) -> pd.DataFrame:
    """MACD line, signal line and histogram."""
    line = ema(close, fast) - ema(close, slow)
    sig = line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return pd.DataFrame({"MACD": line, "MACD_Signal": sig, "MACD_Hist": line - sig})


def bollinger_bands(close: pd.Series, window: int = config.BB_PERIOD, num_std: float = config.BB_STD) -> pd.DataFrame:
    """Bollinger Bands (middle = SMA, upper/lower = middle +/- num_std * rolling std)."""
    mid = sma(close, window)
    std = close.rolling(window=window, min_periods=window).std(ddof=0)
    upper, lower = mid + num_std * std, mid - num_std * std
    width = (upper - lower)
    pct_b = (close - lower) / width.replace(0.0, np.nan)
    return pd.DataFrame({"BB_Middle": mid, "BB_Upper": upper, "BB_Lower": lower, "BB_PctB": pct_b})


def daily_returns(close: pd.Series) -> pd.Series:
    """Simple daily percentage returns (fraction)."""
    return close.pct_change().rename("Return")


def rolling_volatility(close: pd.Series, window: int = config.VOLATILITY_WINDOW, annualize: bool = True) -> pd.Series:
    """Rolling standard deviation of daily returns (annualised with sqrt(252) by default)."""
    vol = daily_returns(close).rolling(window=window, min_periods=window).std()
    if annualize:
        vol = vol * np.sqrt(252)
    return vol.rename("Volatility")


def add_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of an OHLCV frame with all indicators added as columns.

    Adds: RSI, MACD, MACD_Signal, MACD_Hist, BB_Middle, BB_Upper, BB_Lower, BB_PctB,
    SMA_20, SMA_50, EMA_12, EMA_26, Return, Volatility.
    """
    if "Close" not in df.columns:
        raise ValueError("DataFrame must contain a 'Close' column")
    out = df.copy()
    c = out["Close"].astype(float)
    out["RSI"] = rsi(c)
    out = out.join(macd(c))
    out = out.join(bollinger_bands(c))
    out[f"SMA_{config.SMA_SHORT}"] = sma(c, config.SMA_SHORT)
    out[f"SMA_{config.SMA_LONG}"] = sma(c, config.SMA_LONG)
    out[f"EMA_{config.MACD_FAST}"] = ema(c, config.MACD_FAST)
    out[f"EMA_{config.MACD_SLOW}"] = ema(c, config.MACD_SLOW)
    out["Return"] = daily_returns(c)
    out["Volatility"] = rolling_volatility(c)
    return out
