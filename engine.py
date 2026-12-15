"""Explainable Multi-Factor Decision Engine.

Four factors are each converted to a score in [-1, 1]:

========== =================================================================
model      XGBoost: probability of a rise and predicted % change
technical  mean of RSI, MACD, Bollinger-band position and SMA-trend sub-scores
sentiment  average VADER score of recent headlines (damped when few headlines)
risk       Low / Medium / High risk level (high risk lowers the score)
========== =================================================================

``score = sum(weight_f * score_f)`` with weights from ``config.ENGINE_WEIGHTS``;
``score >= BUY_THRESHOLD`` -> BUY, ``score <= SELL_THRESHOLD`` -> SELL, else HOLD.
Every factor contributes a plain-English reason so the user can see *why*.
"""
from __future__ import annotations

from typing import Any, Mapping

import numpy as np
import pandas as pd

import config


def _clip(x: float) -> float:
    return float(np.clip(x, -1.0, 1.0)) if x is not None and np.isfinite(x) else 0.0


def _tone(score: float, pos: str, neg: str, neutral: str, band: float = 0.15) -> str:
    return pos if score >= band else neg if score <= -band else neutral


# ---------------------------------------------------------------------------
# Factor scores
# ---------------------------------------------------------------------------
def score_model(pred: Mapping[str, Any]) -> tuple[float, str]:
    """Score from the XGBoost output (``probability_up``, ``change_pct``, ``predicted_price``)."""
    p = float(pred.get("probability_up", 0.5))
    chg = float(pred.get("change_pct", 0.0))
    s = _clip(0.5 * _clip((p - 0.5) / config.MODEL_PROB_SCALE) + 0.5 * _clip(chg / config.MODEL_CHANGE_SCALE_PCT))
    trend = _tone(s, "positive", "negative", "flat / uncertain")
    price = pred.get("predicted_price")
    price_txt = f" to {price:,.2f}" if price is not None else ""
    reason = (
        f"Predicted trend is {trend} (model expects a {chg:+.2f}% move{price_txt}; "
        f"probability of a rise {p:.0%})."
    )
    return s, reason


def technical_snapshot(df_ind: pd.DataFrame) -> dict[str, float]:
    """Pick the latest indicator values (needs columns from ``indicators.add_all_indicators``)."""
    last = df_ind.dropna(subset=["RSI", "MACD", "MACD_Signal", "BB_PctB", f"SMA_{config.SMA_LONG}"]).iloc[-1]
    prev = df_ind.loc[: last.name].dropna(subset=["MACD_Hist"]).iloc[-2]
    return {
        "close": float(last["Close"]),
        "rsi": float(last["RSI"]),
        "macd": float(last["MACD"]),
        "macd_signal": float(last["MACD_Signal"]),
        "macd_hist": float(last["MACD_Hist"]),
        "macd_hist_prev": float(prev["MACD_Hist"]),
        "bb_pctb": float(last["BB_PctB"]),
        "sma_short": float(last[f"SMA_{config.SMA_SHORT}"]),
        "sma_long": float(last[f"SMA_{config.SMA_LONG}"]),
    }


def score_technical(t: Mapping[str, float]) -> tuple[float, list[str], dict[str, float]]:
    """Average of four technical sub-scores; returns ``(score, reasons, sub_scores)``."""
    reasons: list[str] = []
    rsi = t["rsi"]
    rsi_s = _clip((50.0 - rsi) / (50.0 - config.RSI_OVERSOLD))
    if rsi <= config.RSI_OVERSOLD:
        reasons.append(f"RSI is {rsi:.0f} (oversold), a favorable condition for a rebound.")
    elif rsi >= config.RSI_OVERBOUGHT:
        reasons.append(f"RSI is {rsi:.0f} (overbought), an unfavorable condition; a pullback is possible.")
    else:
        lean = "slightly favorable" if rsi < 50 else "slightly stretched" if rsi > 50 else "neutral"
        reasons.append(f"RSI is {rsi:.0f}, in the neutral zone ({lean}).")

    above = t["macd"] > t["macd_signal"]
    rising = t["macd_hist"] > t["macd_hist_prev"]
    macd_s = (1.0 if rising else 0.5) if above else (-1.0 if not rising else -0.5)
    if above:
        reasons.append("MACD is above its signal line, indicating positive momentum"
                       + (" that is strengthening." if rising else ", though it is fading."))
    else:
        reasons.append("MACD is below its signal line, indicating negative momentum"
                       + (" that is strengthening." if not rising else ", though it is easing."))

    b = t["bb_pctb"]
    bb_s = _clip((0.5 - b) * 2.0)
    if b < 0:
        reasons.append("Price is below the lower Bollinger Band (stretched to the downside).")
    elif b > 1:
        reasons.append("Price is above the upper Bollinger Band (stretched to the upside).")
    elif b < 0.25:
        reasons.append("Price is near the lower Bollinger Band (relatively cheap within its recent range).")
    elif b > 0.75:
        reasons.append("Price is near the upper Bollinger Band (relatively expensive within its recent range).")
    else:
        reasons.append("Price is in the middle of its Bollinger Bands.")

    c, ss, sl = t["close"], t["sma_short"], t["sma_long"]
    if c > ss > sl:
        sma_s, txt = 1.0, f"Price is above the {config.SMA_SHORT}- and {config.SMA_LONG}-day averages (uptrend)."
    elif c < ss < sl:
        sma_s, txt = -1.0, f"Price is below the {config.SMA_SHORT}- and {config.SMA_LONG}-day averages (downtrend)."
    elif c > sl:
        sma_s, txt = 0.5, f"Price is above its {config.SMA_LONG}-day average (mild uptrend)."
    else:
        sma_s, txt = -0.5, f"Price is below its {config.SMA_LONG}-day average (mild downtrend)."
    reasons.append(txt)

    subs = {"rsi": rsi_s, "macd": macd_s, "bollinger": bb_s, "sma_trend": sma_s}
    return float(np.mean(list(subs.values()))), reasons, subs


def score_sentiment(sent: Mapping[str, Any]) -> tuple[float, str]:
    """Score from ``analyze_sentiment`` output."""
    n = int(sent.get("n", len(sent.get("headlines", []))))
    avg = float(sent.get("average_score", 0.0))
    if n == 0:
        return 0.0, "No recent news was found, so sentiment is treated as neutral."
    s = _clip(avg / config.SENTIMENT_SCALE) * min(1.0, n / config.SENTIMENT_FULL_COUNT)
    counts = sent.get("counts", {})
    label = str(sent.get("overall", "Neutral")).lower()
    return s, (
        f"News sentiment is {label} (average score {avg:+.2f} across {n} headlines: "
        f"{counts.get('Positive', 0)} positive, {counts.get('Negative', 0)} negative, "
        f"{counts.get('Neutral', 0)} neutral)."
    )


def score_risk(r: Mapping[str, Any]) -> tuple[float, str]:
    """Score from ``analyze_risk`` output (high risk lowers the score)."""
    level = r.get("level", "Medium")
    s = config.RISK_SCORES.get(level, 0.0)
    word = {"Low": "low", "Medium": "moderate", "High": "high"}.get(level, "moderate")
    vol, mdd = r.get("volatility"), r.get("max_drawdown")
    detail = []
    if vol is not None and np.isfinite(vol):
        detail.append(f"annualised volatility {vol:.0%}")
    if mdd is not None and np.isfinite(mdd):
        detail.append(f"max drawdown {mdd:.0%} over the last year")
    if r.get("beta") is not None:
        detail.append(f"beta {r['beta']:.2f} vs {r.get('benchmark', 'benchmark')}")
    return s, f"Risk is {word}" + (f" ({', '.join(detail)})." if detail else ".")


# ---------------------------------------------------------------------------
# Decision
# ---------------------------------------------------------------------------
def signal_for(score: float) -> str:
    """Map a combined score to BUY / HOLD / SELL using the config thresholds."""
    if score >= config.BUY_THRESHOLD:
        return "BUY"
    if score <= config.SELL_THRESHOLD:
        return "SELL"
    return "HOLD"


def decide(
    prediction: Mapping[str, Any],
    technical: Mapping[str, float],
    sentiment: Mapping[str, Any],
    risk: Mapping[str, Any],
    weights: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Combine the four factors into an explainable recommendation.

    Returns:
        ``{signal, score, confidence, reasons[], factors{}, summary}`` where ``factors`` holds
        each factor's score, weight and contribution, and ``summary`` is a one-paragraph
        plain-English explanation starting with "Recommendation: ...".
    """
    w = dict(weights or config.ENGINE_WEIGHTS)
    total_w = sum(w.values()) or 1.0
    w = {k: v / total_w for k, v in w.items()}

    m_s, m_r = score_model(prediction)
    t_s, t_rs, t_sub = score_technical(technical)
    s_s, s_r = score_sentiment(sentiment)
    r_s, r_r = score_risk(risk)
    scores = {"model": m_s, "technical": t_s, "sentiment": s_s, "risk": r_s}
    score = float(sum(w[k] * scores[k] for k in scores))
    signal = signal_for(score)

    # Confidence = half "how far past the threshold", half "how many factors agree".
    if signal == "HOLD":
        strength = 1.0 - min(1.0, abs(score) / config.BUY_THRESHOLD)
        agree = sum(w[k] for k, v in scores.items() if abs(v) < 0.25)
    else:
        direction = 1 if signal == "BUY" else -1
        strength = min(1.0, abs(score) / 0.5)
        agree = sum(w[k] for k, v in scores.items() if v * direction > 0)
    confidence = round(100 * (0.5 * strength + 0.5 * agree))

    tech_word = _tone(t_s, "supportive", "unsupportive", "mixed")
    reasons = [m_r, f"Technical picture is {tech_word} overall (score {t_s:+.2f}):", *[f"  - {r}" for r in t_rs], s_r, r_r]
    summary_bits = {
        "model": "Predicted trend is " + _tone(m_s, "positive", "negative", "flat") + ".",
        "rsi": "RSI shows " + ("a favorable" if t_sub["rsi"] > 0.1 else "an unfavorable" if t_sub["rsi"] < -0.1 else "a neutral") + " condition.",
        "macd": "MACD indicates " + ("positive" if t_sub["macd"] > 0 else "negative") + " momentum.",
        "sent": f"News sentiment is {str(sentiment.get('overall', 'Neutral')).lower()}.",
        "risk": "Risk is " + {"Low": "low", "Medium": "moderate", "High": "high"}.get(risk.get("level", "Medium"), "moderate") + ".",
    }
    summary = f"Recommendation: {signal}. " + " ".join(summary_bits.values())
    factors = {
        k: {"score": round(scores[k], 4), "weight": round(w[k], 4), "contribution": round(w[k] * scores[k], 4)}
        for k in scores
    }
    factors["technical"]["sub_scores"] = {k: round(v, 3) for k, v in t_sub.items()}
    return {
        "signal": signal,
        "score": round(score, 4),
        "confidence": int(confidence),
        "reasons": reasons,
        "factors": factors,
        "summary": summary,
    }
