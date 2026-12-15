"""Print the real test-set metrics of the shipped models as a Markdown table.

Every number comes from models/<TICKER>_metrics.json (written by model.train_model).
Usage: python tools/metrics_table.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
import model  # noqa: E402


def rows() -> list[dict]:
    out = []
    for t in config.SAMPLE_TICKERS:
        m = model.load_metrics(t)
        r, c = m["regression"], m["classification"]
        out.append({
            "ticker": t, "test": f"{m['test_period'][0]} to {m['test_period'][1]}", "n": m["n_test"],
            "mae": r["model"]["MAE"], "mae_naive": r["naive_yesterday_price"]["MAE"],
            "rmse": r["model"]["RMSE"], "rmse_naive": r["naive_yesterday_price"]["RMSE"],
            "r2": r["model"]["R2"], "r2_naive": r["naive_yesterday_price"]["R2"],
            "acc": c["model"]["accuracy"], "acc_up": c["always_up"]["accuracy"],
            "prec": c["model"]["precision"], "rec": c["model"]["recall"], "f1": c["model"]["f1"],
            "cm": c["model"]["confusion_matrix"], "trained": m["trained_at_utc"],
        })
    return out


def markdown() -> str:
    lines = [
        "| Ticker | Test period (days) | MAE (naive) | RMSE (naive) | R² (naive) | Accuracy (always-up) | Precision | Recall | F1 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for x in rows():
        lines.append(
            f"| {x['ticker']} | {x['test']} ({x['n']}) | {x['mae']:.2f} ({x['mae_naive']:.2f}) | "
            f"{x['rmse']:.2f} ({x['rmse_naive']:.2f}) | {x['r2']:.4f} ({x['r2_naive']:.4f}) | "
            f"{x['acc']:.1%} ({x['acc_up']:.1%}) | {x['prec']:.3f} | {x['rec']:.3f} | {x['f1']:.3f} |"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    print(markdown())
    for x in rows():
        print(x["ticker"], "confusion [[TN, FP], [FN, TP]] =", x["cm"], "| trained", x["trained"])
