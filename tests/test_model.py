"""Tests for model.py: chronological split, no leakage, no NaNs, predictions work."""
from __future__ import annotations

import numpy as np
import pytest

import config
import data
import model
from conftest import make_ohlcv


@pytest.fixture(scope="module")
def ds():
    return model.build_dataset(make_ohlcv(800, seed=1))


def test_dataset_has_no_nans(ds):
    assert not ds[model.FEATURES + ["Target_Close", "Target_Return", "Target_Up"]].isna().any().any()


def test_targets_are_next_day(ds):
    raw = make_ohlcv(800, seed=1)
    for d in ds.index[:20]:
        pos = raw.index.get_loc(d)
        assert ds.loc[d, "Target_Close"] == pytest.approx(raw["Close"].iloc[pos + 1])
        assert ds.loc[d, "Target_Up"] == int(raw["Close"].iloc[pos + 1] > raw["Close"].iloc[pos])


def test_features_do_not_use_future(ds):
    """Changing tomorrow's price must not change today's features."""
    raw = make_ohlcv(800, seed=1)
    f1 = model.build_features(raw)
    raw2 = raw.copy()
    raw2.iloc[-1, raw2.columns.get_loc("Close")] *= 1.5
    f2 = model.build_features(raw2)
    assert np.allclose(f1[model.FEATURES].iloc[:-1].fillna(0), f2[model.FEATURES].iloc[:-1].fillna(0))


def test_split_is_chronological(ds):
    sp = model.chronological_split(ds)
    assert sp.train_fit.index.max() < sp.valid.index.min()
    assert sp.valid.index.max() < sp.test.index.min()
    assert len(sp.train_fit) + len(sp.valid) + len(sp.test) == len(ds)
    assert len(sp.test) == pytest.approx(0.2 * len(ds), abs=1)
    for part in (sp.train_fit, sp.valid, sp.test):
        assert part.index.is_monotonic_increasing


def test_train_and_predict_synthetic(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    df = make_ohlcv(700, seed=3)
    b = model.train_model("SYNTH", df, save=True)
    m = b["metrics"]
    assert (tmp_path / "SYNTH_model.joblib").exists() and (tmp_path / "SYNTH_metrics.json").exists()
    assert m["n_test"] > 0 and 0 <= m["classification"]["model"]["accuracy"] <= 1
    assert np.array(m["classification"]["model"]["confusion_matrix"]).sum() == m["n_test"]
    for k in ("MAE", "RMSE", "R2"):
        assert np.isfinite(m["regression"]["model"][k])
    loaded = model.load_model("SYNTH")
    assert loaded is not None
    p = model.predict_next(loaded, df)
    assert p["direction"] in ("UP", "DOWN") and 0 <= p["probability_up"] <= 1
    assert p["predicted_price"] > 0
    assert p["predicted_price"] == pytest.approx(p["last_close"] * (1 + p["change_pct"] / 100))


def test_too_little_data_raises():
    with pytest.raises(model.ModelError):
        model.train_model("TINY", make_ohlcv(120), save=False)


@pytest.mark.parametrize("ticker", config.SAMPLE_TICKERS)
def test_shipped_models_load_and_predict(ticker):
    b = model.load_model(ticker)
    assert b is not None, "pre-trained sample model must ship in models/"
    p = model.predict_next(b, data.load_stored(ticker))
    assert np.isfinite(p["predicted_price"]) and p["direction"] in ("UP", "DOWN")
    assert model.load_metrics(ticker)["n_test"] > 100
