"""XGBoost prediction module.

Two models are trained per ticker:

* **Regressor** – predicts the next-day *return*; the predicted next-day close is
  ``close_t * (1 + predicted_return)``. Gradient-boosted trees cannot extrapolate price
  *levels* outside the range seen in training (a stock at an all-time high would be
  capped), so learning the return and converting it to a price is the standard fix.
  All regression metrics are reported on the **price level** against the naive
  "tomorrow = today" baseline.
* **Classifier** – predicts the probability that the next-day close is above today's.

Evaluation protocol (no leakage):
  rows are sorted by date -> the last 20% is the untouched TEST set -> the last 15% of
  the training rows is the early-stopping VALIDATION slice -> the scaler is fit on the
  remaining training rows only. Nothing is shuffled. Features at day *t* only use data
  available at the close of day *t*; targets are day *t+1*.

After evaluation a *production* model is refit on all labelled rows with the number of
trees found by early stopping, and is what ``predict_next`` uses. Reported metrics always
come from the evaluation model on the held-out test set.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
)
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier, XGBRegressor

import config
import data as data_mod
import indicators

logger = logging.getLogger(__name__)

MODEL_VERSION = 1

FEATURES: list[str] = [
    "RSI", "MACD_norm", "MACD_Signal_norm", "MACD_Hist_norm", "BB_PctB", "BB_Width",
    "Close_SMA20", "Close_SMA50", "SMA20_SMA50", "EMA12_EMA26",
    "Return", "Ret_lag1", "Ret_lag2", "Ret_lag3", "Ret_lag4", "Ret_lag5",
    "Ret_5d", "Ret_10d", "Volatility", "Vol_change", "Vol_ratio20", "HL_range", "OC_change",
]

REG_PARAMS: dict[str, Any] = dict(
    n_estimators=1000, learning_rate=0.03, max_depth=3, min_child_weight=5,
    subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0, objective="reg:squarederror",
    random_state=config.RANDOM_STATE, n_jobs=1, early_stopping_rounds=50, eval_metric="rmse",
)
CLF_PARAMS: dict[str, Any] = dict(
    n_estimators=1000, learning_rate=0.03, max_depth=3, min_child_weight=5,
    subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0, objective="binary:logistic",
    random_state=config.RANDOM_STATE, n_jobs=1, early_stopping_rounds=50, eval_metric="logloss",
)


class ModelError(Exception):
    """Raised when a model cannot be trained or used (message is user-friendly)."""


# ---------------------------------------------------------------------------
# Features / targets
# ---------------------------------------------------------------------------
def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Return a frame with the model ``FEATURES`` (plus Close) computed from an OHLCV frame.

    Every feature on row *t* uses only information available at the close of day *t*.
    Price-scale-dependent indicators are normalised by the close so that the model
    generalises across price regimes.
    """
    x = indicators.add_all_indicators(df)
    c = x["Close"]
    out = pd.DataFrame(index=x.index)
    out["Close"] = c
    out["RSI"] = x["RSI"]
    out["MACD_norm"] = x["MACD"] / c
    out["MACD_Signal_norm"] = x["MACD_Signal"] / c
    out["MACD_Hist_norm"] = x["MACD_Hist"] / c
    out["BB_PctB"] = x["BB_PctB"]
    out["BB_Width"] = (x["BB_Upper"] - x["BB_Lower"]) / x["BB_Middle"]
    out["Close_SMA20"] = c / x[f"SMA_{config.SMA_SHORT}"] - 1
    out["Close_SMA50"] = c / x[f"SMA_{config.SMA_LONG}"] - 1
    out["SMA20_SMA50"] = x[f"SMA_{config.SMA_SHORT}"] / x[f"SMA_{config.SMA_LONG}"] - 1
    out["EMA12_EMA26"] = x[f"EMA_{config.MACD_FAST}"] / x[f"EMA_{config.MACD_SLOW}"] - 1
    out["Return"] = x["Return"]
    for lag in range(1, 6):
        out[f"Ret_lag{lag}"] = x["Return"].shift(lag)
    out["Ret_5d"] = c.pct_change(5)
    out["Ret_10d"] = c.pct_change(10)
    out["Volatility"] = x["Volatility"]
    vol = x["Volume"].replace(0, np.nan)
    out["Vol_change"] = vol.pct_change().clip(-5, 5)
    out["Vol_ratio20"] = (vol / vol.rolling(20, min_periods=20).mean()).clip(0, 10)
    out["HL_range"] = (x["High"] - x["Low"]) / c
    out["OC_change"] = (x["Close"] - x["Open"]) / x["Open"]
    return out.replace([np.inf, -np.inf], np.nan)


def build_dataset(df: pd.DataFrame) -> pd.DataFrame:
    """Features + targets, with rows lacking any feature or the next-day target dropped.

    Targets (shifted by -1, i.e. tomorrow relative to the row's date):
      ``Target_Close`` next-day close, ``Target_Return`` next-day return,
      ``Target_Up`` 1 if next-day close > today's close else 0.
    """
    f = build_features(df)
    f["Target_Close"] = f["Close"].shift(-1)
    f["Target_Return"] = f["Target_Close"] / f["Close"] - 1
    f["Target_Up"] = (f["Target_Close"] > f["Close"]).astype(int)
    f = f.dropna(subset=FEATURES + ["Target_Close"])
    return f


@dataclass
class Split:
    """Index boundaries of a chronological split."""

    train_fit: pd.DataFrame
    valid: pd.DataFrame
    test: pd.DataFrame


def chronological_split(
    ds: pd.DataFrame,
    test_fraction: float = config.TEST_FRACTION,
    valid_fraction: float = config.VALIDATION_FRACTION,
) -> Split:
    """Split a date-sorted dataset into train-fit / validation / test with no shuffling.

    test = last ``test_fraction`` of rows; validation = last ``valid_fraction`` of the
    remaining (training) rows; train_fit = everything before that.
    """
    ds = ds.sort_index()
    n = len(ds)
    n_test = int(round(n * test_fraction))
    n_train = n - n_test
    n_valid = int(round(n_train * valid_fraction))
    return Split(
        train_fit=ds.iloc[: n_train - n_valid],
        valid=ds.iloc[n_train - n_valid: n_train],
        test=ds.iloc[n_train:],
    )


# ---------------------------------------------------------------------------
# Training
# ---------------------------------------------------------------------------
def _paths(ticker: str) -> dict[str, Path]:
    safe = data_mod.normalize_ticker(ticker).replace("^", "_")
    return {
        "model": config.MODELS_DIR / f"{safe}_model.joblib",
        "metrics": config.MODELS_DIR / f"{safe}_metrics.json",
        "preds": config.MODELS_DIR / f"{safe}_test_predictions.csv",
    }


def class_balance_weight(y_up: np.ndarray) -> float:
    """``scale_pos_weight`` = #down / #up on the given (training) labels.

    Balancing the classes centres the classifier's probabilities on 0.5 instead of on
    the market's up-day base rate (~52%), so the 0.5 threshold separates bullish from
    bearish predictions rather than always answering "UP".
    """
    pos = float(np.sum(y_up == 1))
    neg = float(np.sum(y_up == 0))
    return neg / pos if pos > 0 and neg > 0 else 1.0


def _fit_pair(X_fit, y_fit_ret, y_fit_up, X_val, y_val_ret, y_val_up) -> tuple[XGBRegressor, XGBClassifier, float]:
    reg = XGBRegressor(**REG_PARAMS)
    reg.fit(X_fit, y_fit_ret, eval_set=[(X_val, y_val_ret)], verbose=False)
    spw = class_balance_weight(y_fit_up)  # computed on training rows only
    clf = XGBClassifier(**CLF_PARAMS, scale_pos_weight=spw)
    clf.fit(X_fit, y_fit_up, eval_set=[(X_val, y_val_up)], verbose=False)
    return reg, clf, spw


def _no_es(params: dict[str, Any], n_trees: int) -> dict[str, Any]:
    p = {k: v for k, v in params.items() if k != "early_stopping_rounds"}
    p["n_estimators"] = max(int(n_trees), 1)
    return p


def train_model(ticker: str, df: pd.DataFrame | None = None, save: bool = True) -> dict[str, Any]:
    """Train, evaluate and (optionally) save the regressor + classifier for ``ticker``.

    Args:
        ticker: symbol (used for file names and metadata).
        df: OHLCV data; if None, up to 10 years are loaded via ``data.fetch_stock_data``.
        save: write ``models/<TICKER>_model.joblib``, ``_metrics.json`` and ``_test_predictions.csv``.

    Returns:
        The model bundle (dict) including ``metrics``.
    """
    t = data_mod.normalize_ticker(ticker)
    if df is None:
        df = data_mod.fetch_stock_data(t, "10y")
    ds = build_dataset(df)
    if len(ds) < config.MIN_ROWS_FOR_TRAINING:
        raise ModelError(
            f"Not enough history to train a model for {t} ({len(ds)} usable rows; "
            f"{config.MIN_ROWS_FOR_TRAINING} needed)."
        )
    sp = chronological_split(ds)
    scaler = StandardScaler().fit(sp.train_fit[FEATURES].values)  # fit on training rows only
    X_fit = scaler.transform(sp.train_fit[FEATURES].values)
    X_val = scaler.transform(sp.valid[FEATURES].values)
    X_test = scaler.transform(sp.test[FEATURES].values)

    reg, clf, spw = _fit_pair(
        X_fit, sp.train_fit["Target_Return"].values, sp.train_fit["Target_Up"].values,
        X_val, sp.valid["Target_Return"].values, sp.valid["Target_Up"].values,
    )
    reg_trees = int(reg.best_iteration) + 1
    clf_trees = int(clf.best_iteration) + 1

    # ---- evaluation on the untouched test set
    test = sp.test
    pred_ret = reg.predict(X_test)
    pred_close = test["Close"].values * (1 + pred_ret)
    actual_close = test["Target_Close"].values
    naive_close = test["Close"].values
    prob_up = clf.predict_proba(X_test)[:, 1]
    pred_up = (prob_up >= 0.5).astype(int)
    actual_up = test["Target_Up"].values
    always_up = np.ones_like(actual_up)
    train_up_rate = float(pd.concat([sp.train_fit, sp.valid])["Target_Up"].mean())

    def _reg(pred: np.ndarray) -> dict[str, float]:
        return {
            "MAE": float(mean_absolute_error(actual_close, pred)),
            "RMSE": float(np.sqrt(mean_squared_error(actual_close, pred))),
            "R2": float(r2_score(actual_close, pred)),
            "MAPE_pct": float(np.mean(np.abs((actual_close - pred) / actual_close)) * 100),
        }

    def _clf(pred: np.ndarray) -> dict[str, Any]:
        return {
            "accuracy": float(accuracy_score(actual_up, pred)),
            "precision": float(precision_score(actual_up, pred, zero_division=0)),
            "recall": float(recall_score(actual_up, pred, zero_division=0)),
            "f1": float(f1_score(actual_up, pred, zero_division=0)),
            "confusion_matrix": confusion_matrix(actual_up, pred, labels=[0, 1]).tolist(),
        }

    # Directional accuracy of the regressor (sign of predicted return)
    reg_dir_acc = float(np.mean((pred_ret > 0).astype(int) == actual_up))

    metrics: dict[str, Any] = {
        "ticker": t,
        "model_version": MODEL_VERSION,
        "trained_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "n_rows": int(len(ds)),
        "n_train_fit": int(len(sp.train_fit)),
        "n_valid": int(len(sp.valid)),
        "n_test": int(len(test)),
        "train_period": [sp.train_fit.index.min().strftime("%Y-%m-%d"), sp.valid.index.max().strftime("%Y-%m-%d")],
        "valid_period": [sp.valid.index.min().strftime("%Y-%m-%d"), sp.valid.index.max().strftime("%Y-%m-%d")],
        "test_period": [test.index.min().strftime("%Y-%m-%d"), test.index.max().strftime("%Y-%m-%d")],
        "regression": {
            "model": _reg(pred_close),
            "naive_yesterday_price": _reg(naive_close),
            "model_directional_accuracy": reg_dir_acc,
            "best_n_trees": reg_trees,
        },
        "classification": {
            "model": _clf(pred_up),
            "always_up": _clf(always_up),
            "test_up_rate": float(actual_up.mean()),
            "train_up_rate": train_up_rate,
            "best_n_trees": clf_trees,
            "scale_pos_weight": spw,
        },
        "features": FEATURES,
    }

    # ---- production refit on all labelled rows (same hyper-parameters, fixed tree count)
    scaler_full = StandardScaler().fit(ds[FEATURES].values)
    X_all = scaler_full.transform(ds[FEATURES].values)
    reg_full = XGBRegressor(**_no_es(REG_PARAMS, reg_trees)).fit(X_all, ds["Target_Return"].values)
    clf_full = XGBClassifier(
        **_no_es(CLF_PARAMS, clf_trees), scale_pos_weight=class_balance_weight(ds["Target_Up"].values)
    ).fit(X_all, ds["Target_Up"].values)

    importances = pd.DataFrame(
        {"feature": FEATURES, "classifier": clf_full.feature_importances_, "regressor": reg_full.feature_importances_}
    ).sort_values("classifier", ascending=False)
    metrics["feature_importance"] = importances.to_dict(orient="records")

    bundle = {
        "ticker": t,
        "model_version": MODEL_VERSION,
        "features": FEATURES,
        "scaler": scaler_full,
        "regressor": reg_full,
        "classifier": clf_full,
        "data_end": ds.index.max().strftime("%Y-%m-%d"),
        "metrics": metrics,
    }
    preds = pd.DataFrame(
        {
            "Date": test.index,  # date of the feature row; actual/predicted refer to the NEXT trading day
            "Close_today": naive_close,
            "Actual_next_close": actual_close,
            "Predicted_next_close": pred_close,
            "Prob_up": prob_up,
            "Actual_up": actual_up,
        }
    )
    if save:
        p = _paths(t)
        joblib.dump(bundle, p["model"])
        p["metrics"].write_text(json.dumps(metrics, indent=2), encoding="utf-8", newline="\n")
        preds.to_csv(p["preds"], index=False, float_format="%.6f", lineterminator="\n")
    bundle["test_predictions"] = preds
    return bundle


def save_model(bundle: dict[str, Any]) -> Path:
    """Persist a model bundle to ``models/<TICKER>_model.joblib``."""
    p = _paths(bundle["ticker"])
    joblib.dump({k: v for k, v in bundle.items() if k != "test_predictions"}, p["model"])
    return p["model"]


def load_model(ticker: str) -> dict[str, Any] | None:
    """Load a saved bundle, or ``None`` if missing/incompatible."""
    p = _paths(ticker)
    if not p["model"].exists():
        return None
    try:
        b = joblib.load(p["model"])
        if b.get("model_version") != MODEL_VERSION or b.get("features") != FEATURES:
            return None
        return b
    except Exception as exc:
        logger.warning("Could not load model for %s: %s", ticker, exc)
        return None


def load_metrics(ticker: str) -> dict[str, Any] | None:
    """Return the saved metrics JSON for a ticker, if any."""
    p = _paths(ticker)["metrics"]
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return None


def load_test_predictions(ticker: str) -> pd.DataFrame | None:
    """Return the saved test-set predictions CSV for a ticker, if any."""
    p = _paths(ticker)["preds"]
    if p.exists():
        return pd.read_csv(p, parse_dates=["Date"])
    return None


def get_or_train(ticker: str, df: pd.DataFrame | None = None) -> tuple[dict[str, Any], bool]:
    """Load the saved model or train one on first use. Returns ``(bundle, trained_now)``."""
    b = load_model(ticker)
    if b is not None:
        return b, False
    if df is None:
        df = data_mod.fetch_stock_data(ticker, "10y")
    return train_model(ticker, df, save=True), True


def predict_next(bundle: dict[str, Any], df: pd.DataFrame) -> dict[str, Any]:
    """Predict the next trading day from the most recent row of ``df``.

    Returns:
        dict with ``last_close``, ``predicted_price``, ``change_pct``, ``direction`` ("UP"/"DOWN",
        from the classifier), ``probability_up``, ``as_of`` (date of last row) and
        ``feature_importance`` (top features, classifier gain).
    """
    feats = build_features(df)
    last = feats[FEATURES].dropna()
    if last.empty:
        raise ModelError("Not enough recent data to compute model features (need ~60 trading days).")
    row = last.iloc[[-1]]
    X = bundle["scaler"].transform(row.values)
    pred_ret = float(bundle["regressor"].predict(X)[0])
    prob_up = float(bundle["classifier"].predict_proba(X)[0, 1])
    close = float(feats.loc[row.index[0], "Close"])
    fi = bundle["metrics"].get("feature_importance", [])
    return {
        "as_of": row.index[0].strftime("%Y-%m-%d"),
        "last_close": close,
        "predicted_return": pred_ret,
        "predicted_price": close * (1 + pred_ret),
        "change_pct": pred_ret * 100,
        "probability_up": prob_up,
        "direction": "UP" if prob_up >= 0.5 else "DOWN",
        "feature_importance": fi[:10],
    }


if __name__ == "__main__":  # pragma: no cover - (re)train shipped sample models
    logging.basicConfig(level=logging.INFO)
    for sym in config.SAMPLE_TICKERS:
        b = train_model(sym, data_mod.load_stored(sym))
        m = b["metrics"]
        r, c = m["regression"], m["classification"]
        print(
            f"{sym:12s} test {m['test_period']} n={m['n_test']} | "
            f"MAE {r['model']['MAE']:.3f} vs naive {r['naive_yesterday_price']['MAE']:.3f} | "
            f"RMSE {r['model']['RMSE']:.3f} vs {r['naive_yesterday_price']['RMSE']:.3f} | "
            f"R2 {r['model']['R2']:.4f} vs {r['naive_yesterday_price']['R2']:.4f} | "
            f"Acc {c['model']['accuracy']:.3f} vs always-up {c['always_up']['accuracy']:.3f} | "
            f"F1 {c['model']['f1']:.3f} | trees reg {r['best_n_trees']} clf {c['best_n_trees']}"
        )
