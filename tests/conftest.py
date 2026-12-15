"""Shared pytest fixtures. Tests are offline-safe: no test needs the internet."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def make_ohlcv(n: int = 600, seed: int = 0, drift: float = 0.0005) -> pd.DataFrame:
    """Synthetic random-walk OHLCV frame indexed by business days."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2020-01-01", periods=n, name="Date")
    close = 100 * np.exp(np.cumsum(rng.normal(drift, 0.015, n)))
    open_ = close * (1 + rng.normal(0, 0.003, n))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.004, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.004, n)))
    vol = rng.integers(1_000_000, 5_000_000, n).astype(float)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=idx)


@pytest.fixture
def synthetic_df() -> pd.DataFrame:
    return make_ohlcv()


@pytest.fixture
def offline(monkeypatch):
    """Make every download fail as if the network were down."""
    import data

    def _fail(*a, **k):
        raise ConnectionError("simulated offline")

    monkeypatch.setattr(data, "_download", _fail)
    monkeypatch.setattr(data, "_network_ok", lambda: False)
    return True
