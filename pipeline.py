"""End-to-end analysis pipeline shared by the Streamlit app, the CLI and the tests.

``run_analysis(ticker)`` = data -> indicators -> model -> sentiment -> risk -> engine,
then the result is saved to ``analysis_history`` (unless ``save=False``).
"""
from __future__ import annotations

import logging
import sys
from typing import Any

import config
import data as data_mod
import engine
import indicators
import model as model_mod
import risk as risk_mod
import sentiment as sent_mod

logger = logging.getLogger(__name__)


def run_analysis(
    ticker: str,
    period: str = config.DEFAULT_PERIOD,
    save: bool = True,
    include_news: bool = True,
) -> dict[str, Any]:
    """Run the full analysis for one ticker.

    Raises the data layer's user-friendly errors (``InvalidTickerError``, ``StockDataError``)
    and ``ModelError``; all other factors degrade gracefully.
    """
    t = data_mod.normalize_ticker(ticker)
    notices: list[str] = []

    # Model training/prediction always uses the full stored history (up to 10y).
    full = data_mod.fetch_stock_data(t, "10y")
    if full.attrs.get("notice"):
        notices.append(full.attrs["notice"])
    display = data_mod.slice_period(full, period)
    df_ind = indicators.add_all_indicators(full)

    bundle, trained_now = model_mod.get_or_train(t, full)
    if trained_now:
        notices.append(f"A new model was trained for {t} on {bundle['metrics']['n_rows']} trading days.")
    pred = model_mod.predict_next(bundle, full)

    try:
        info = data_mod.get_stock_info(t)
    except data_mod.StockDataError:
        info = {"ticker": t, "name": t, "source": "stored"}
    if info.get("source") == "stored" and not any("stored data" in n for n in notices):
        notices.append("Live quote unavailable; price details are from the last stored trading day.")

    sent = (
        sent_mod.analyze_sentiment(t, company=info.get("name"))
        if include_news
        else sent_mod.analyze_sentiment(t, headlines=[])
    )
    rsk = risk_mod.analyze_risk(full, t)
    tech = engine.technical_snapshot(df_ind)
    decision = engine.decide(pred, tech, sent, rsk)

    result = {
        "ticker": t,
        "info": info,
        "prediction": pred,
        "technical": tech,
        "sentiment": sent,
        "risk": rsk,
        "decision": decision,
        "metrics": bundle["metrics"],
        "notices": notices,
        "data_source": full.attrs.get("source", ""),
        "display_df": indicators.add_all_indicators(full).loc[display.index],
    }
    if save:
        try:
            import portfolio

            portfolio.save_analysis(result)
        except Exception as exc:  # history must never break an analysis
            logger.warning("Could not save analysis history: %s", exc)
    return result


def format_report(res: dict[str, Any]) -> str:
    """Plain-text report used by the CLI."""
    d, p = res["decision"], res["prediction"]
    lines = [
        f"=== {res['ticker']} - {res['info'].get('name', '')} ===",
        f"Last close {p['last_close']:.2f} (as of {p['as_of']}) -> predicted next close {p['predicted_price']:.2f} "
        f"({p['change_pct']:+.2f}%), P(up) {p['probability_up']:.1%}",
        f"SIGNAL: {d['signal']}  score {d['score']:+.3f}  confidence {d['confidence']}%",
        d["summary"],
        "Reasons:",
        *[f"  * {r}" if not r.startswith("  -") else f"    {r.strip()}" for r in d["reasons"]],
        *[f"NOTE: {n}" for n in res["notices"]],
        config.DISCLAIMER,
    ]
    return "\n".join(lines)


if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.WARNING)
    for sym in sys.argv[1:] or config.SAMPLE_TICKERS:
        try:
            print(format_report(run_analysis(sym)))
        except (data_mod.StockDataError, model_mod.ModelError) as exc:
            print(f"=== {sym} ===\nERROR: {exc}")
        print()
