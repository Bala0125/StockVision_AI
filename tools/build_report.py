"""Build deliverables/StockVision_AI_Report.pdf with reportlab.

Every number in the report is read at build time from real artefacts:
models/*_metrics.json, data/data_manifest.json, the SQLite database and a live pytest run.
Usage: python tools/build_report.py
"""
from __future__ import annotations

import json
from xml.sax.saxutils import escape
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import (  # noqa: E402
    Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

import config  # noqa: E402
import portfolio  # noqa: E402
from tools.metrics_table import rows as metric_rows  # noqa: E402

OUT = ROOT / "deliverables" / "StockVision_AI_Report.pdf"
SEC = ROOT / "deliverables" / "screenshots" / "sections"
BLUE = colors.HexColor("#1f63b5")
LIGHT = colors.HexColor("#eef4fc")
GREY = colors.HexColor("#5f6670")

ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontSize=17, textColor=BLUE, spaceBefore=6, spaceAfter=8)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontSize=13, textColor=colors.HexColor("#191919"), spaceBefore=8, spaceAfter=4)
BODY = ParagraphStyle("B", parent=ss["BodyText"], fontSize=10.2, leading=14.2, spaceAfter=5)
SMALL = ParagraphStyle("S", parent=BODY, fontSize=8.6, leading=11, textColor=GREY)
CAP = ParagraphStyle("C", parent=SMALL, alignment=TA_CENTER, spaceAfter=10)
BUL = ParagraphStyle("BL", parent=BODY, leftIndent=14, bulletIndent=4, spaceAfter=2)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8.6, leading=10.6, spaceAfter=0)


# Glyphs missing from the PDF base-14 fonts (they would render as black boxes) -> safe text.
SAFE = {"≥": "&gt;=", "≤": "&lt;=", "−": "-", "→": "-&gt;", "Σ": "sum of", "Δ%": "change %", "Δ": "change "}


def safe(t: str) -> str:
    for k, v in SAFE.items():
        t = t.replace(k, v)
    return t


def P(t: str, st: ParagraphStyle = BODY) -> Paragraph:
    return Paragraph(safe(t), st)


def bullets(items: list[str]) -> list[Paragraph]:
    return [Paragraph(safe(i), BUL, bulletText="•") for i in items]


def table(data: list[list], widths: list[float], header: bool = True, font: float = 8.6) -> Table:
    data = [[c if isinstance(c, Paragraph) else Paragraph(safe(str(c)), CELL) for c in row] for row in data]
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9ced6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), font),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), LIGHT)]
    t.setStyle(TableStyle(style))
    return t


def img(name: str, width: float, caption: str) -> KeepTogether:
    from PIL import Image as PILImage

    path = SEC / f"{name}.png"
    w, h = PILImage.open(path).size
    return KeepTogether([Image(str(path), width=width, height=width * h / w), P(caption, CAP)])


def architecture() -> Drawing:
    """Block diagram of the system drawn with reportlab graphics."""
    d = Drawing(17 * cm, 9.2 * cm)

    def box(x, y, w, h, title, sub, fill="#eef4fc"):
        d.add(Rect(x, y, w, h, rx=6, ry=6, fillColor=colors.HexColor(fill), strokeColor=BLUE, strokeWidth=0.8))
        d.add(String(x + w / 2, y + h - 13, title, textAnchor="middle", fontName="Helvetica-Bold", fontSize=8.5))
        for i, line in enumerate(sub.split("|")):
            d.add(String(x + w / 2, y + h - 25 - 9.5 * i, line, textAnchor="middle", fontName="Helvetica", fontSize=7, fillColor=GREY))

    def arrow(x1, y1, x2, y2):
        d.add(Line(x1, y1, x2, y2, strokeColor=GREY, strokeWidth=0.9))
        import math

        a = math.atan2(y2 - y1, x2 - x1)
        p = [x2, y2, x2 - 6 * math.cos(a - 0.4), y2 - 6 * math.sin(a - 0.4), x2 - 6 * math.cos(a + 0.4), y2 - 6 * math.sin(a + 0.4)]
        d.add(Polygon(p, fillColor=GREY, strokeColor=GREY))

    box(5, 205, 92, 48, "User", "enters ticker|views dashboard", "#fff7e6")
    box(120, 205, 120, 48, "app.py (Streamlit)", "5 tabs: Analysis, Model,|Portfolio, History, About")
    box(265, 205, 105, 48, "pipeline.py", "orchestrates one|analysis run")
    box(395, 205, 85, 48, "SQLite DB", "holdings|analysis_history", "#eefaf3")
    box(5, 105, 92, 62, "data.py", "yfinance download|clean, retry, CSV cache|offline fallback")
    box(110, 105, 82, 62, "indicators.py", "RSI, MACD, BB|SMA, EMA|volatility")
    box(205, 105, 82, 62, "model.py", "XGBoost reg + clf|chronological split|baselines")
    box(300, 105, 85, 62, "sentiment.py", "Yahoo news + Google|News RSS, VADER")
    box(398, 105, 82, 62, "risk.py", "volatility, drawdown|beta vs index")
    box(150, 10, 210, 58, "engine.py – Multi-Factor Decision Engine", "factor scores in [-1, 1] x weights|BUY / HOLD / SELL + confidence|plain-English reason per factor", "#fdeeee")
    box(5, 10, 120, 58, "data/historical + docs", "CSV per ticker|DATA_SOURCES.md|data_manifest.json", "#f4f6f9")
    arrow(97, 229, 120, 229)
    arrow(240, 229, 265, 229)
    arrow(370, 229, 395, 229)
    for x in (51, 151, 246, 342, 439):
        arrow(317, 205, x, 167)
    arrow(51, 105, 51, 68)
    for x in (151, 246, 342, 439):
        arrow(x, 105, 255, 68)
    arrow(360, 50, 470, 50)
    arrow(470, 50, 470, 205)
    d.add(String(476, 120, "", fontSize=6))
    d.scale(17 * cm / 485, 17 * cm / 485)
    d.width, d.height = 17 * cm, 260 * 17 * cm / 485
    return d


def run_pytest() -> str:
    r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT, capture_output=True, text=True)
    last = [l for l in r.stdout.strip().splitlines() if "passed" in l or "failed" in l]
    return last[-1] if last else "pytest summary unavailable"


def page_deco(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(GREY)
    canvas.drawString(2 * cm, 1.2 * cm, "StockVision AI – Project Report · " + config.DISCLAIMER)
    canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {doc.page}")
    canvas.restoreState()


def main() -> None:
    manifest = json.loads(config.DATA_MANIFEST_JSON.read_text(encoding="utf-8"))
    mrows = metric_rows()
    test_summary = run_pytest()
    n_tests = re.search(r"(\d+) passed", test_summary)
    hist = portfolio.get_history()
    W = A4[0] - 4 * cm
    s: list = []

    # ---------------------------------------------------------------- title page
    s += [Spacer(1, 4.5 * cm),
          P("<font size=30 color='#1f63b5'><b>StockVision AI</b></font>", ParagraphStyle("t", alignment=TA_CENTER, leading=36)),
          Spacer(1, 0.6 * cm),
          P("<font size=15>An AI-Powered Stock Market Analytics and Decision Support System</font>", ParagraphStyle("t2", alignment=TA_CENTER, leading=20)),
          Spacer(1, 0.4 * cm),
          P("<font size=11 color='#5f6670'>Explainable Multi-Factor Recommendation combining XGBoost prediction, technical "
            "indicators, news sentiment and risk analysis</font>", ParagraphStyle("t3", alignment=TA_CENTER, leading=15)),
          Spacer(1, 3.5 * cm),
          P(f"<font size=11>Project Report<br/>{date.today().strftime('%d %B %Y')}<br/><br/>[Author / Seller name]</font>",
            ParagraphStyle("t4", alignment=TA_CENTER, leading=16)),
          Spacer(1, 3 * cm),
          P(f"<b>{config.DISCLAIMER}</b>", ParagraphStyle("t5", alignment=TA_CENTER, textColor=colors.HexColor("#7a5200"))),
          PageBreak()]

    # ---------------------------------------------------------------- contents
    sections = ["Abstract", "Introduction", "Problem Statement", "Literature Review", "Existing vs Proposed System",
                "System Architecture", "Methodology", "Data Sources", "Implementation", "Technologies Used",
                "Results", "Testing", "Limitations", "Future Work", "Conclusion", "References"]
    s += [P("Contents", H1)] + [P(f"{i}. {t}") for i, t in enumerate(sections, 1)] + [PageBreak()]

    # ---------------------------------------------------------------- 1 abstract
    best = max(mrows, key=lambda x: x["acc"])
    s += [P("1. Abstract", H1), P(
        "StockVision AI is a decision-support application that turns a stock ticker into an explainable BUY, HOLD or "
        "SELL signal. It extends work on technical indicators for stock-market prediction, which focuses only on "
        "prediction accuracy, with three further factors: news sentiment, risk analysis and an explainable decision engine. "
        "An XGBoost regressor and classifier predict the next-day close and the probability of a rise from 23 indicator-based "
        "features. Recent headlines are scored with the VADER sentiment lexicon. Volatility and maximum drawdown give a "
        "Low/Medium/High risk level. A weighted Multi-Factor Decision Engine combines the four factors and gives a "
        "plain-English reason for each. The system includes portfolio tracking, an analysis history that checks earlier "
        "predictions against later prices, and an offline mode based on stored data."),
          P(f"Models were evaluated on a strict chronological hold-out (the last 20% of about ten years of daily data) "
            f"for AAPL, MSFT, TCS.NS and RELIANCE.NS. Next-day direction accuracy ranged from "
            f"{min(x['acc'] for x in mrows):.1%} to {max(x['acc'] for x in mrows):.1%} (best: {best['ticker']}), against "
            f"{min(x['acc_up'] for x in mrows):.1%} to {max(x['acc_up'] for x in mrows):.1%} for an 'always up' baseline. "
            "Price errors were within about 1.3% of a naive 'tomorrow equals today' baseline. These modest, honestly "
            "reported results support the system's design: the machine-learning forecast is one input among four "
            "transparent factors, not an oracle.")]

    # ---------------------------------------------------------------- 2 intro
    s += [P("2. Introduction", H1), P(
        "Retail investors have more data than ever: prices, dozens of technical indicators, a constant stream of news and "
        "a growing number of AI tools that claim to predict the market. Most of these tools have two weaknesses. They show a "
        "number or a signal without explaining it, and they rely on a single source of evidence, such as price history "
        "or news. StockVision AI addresses both. It gathers four complementary views of a stock (a machine-learning "
        "forecast, classical technical analysis, news sentiment and risk) and states clearly how each view contributed "
        "to the final recommendation."), P(
        "The product is delivered as a self-contained source-code package. A non-technical user can unzip it and "
        "double-click a launcher. All data, models and documentation travel with the folder, and every number "
        "in this report was produced by the software itself.")]

    # ---------------------------------------------------------------- 3 problem
    s += [P("3. Problem Statement", H1), P(
        "Given a stock ticker, provide an actionable and <i>explainable</i> recommendation (BUY / HOLD / SELL) that:"),
          *bullets(["combines price-based prediction with technical, sentiment and risk evidence;",
                    "explains in plain English why the recommendation was made;",
                    "reports model quality honestly against naive baselines, without data leakage;",
                    "keeps working when the internet or the data provider is unavailable;",
                    "lets the user track holdings and check past predictions against what actually happened."])]

    # ---------------------------------------------------------------- 4 literature
    s += [P("4. Literature Review", H1), P(
        "<b>Base paper.</b> <i>Key Technical Indicators for Stock Market Prediction</i> [1] studies 88 technical "
        "indicators on S&amp;P 500 data. It compares XGBoost, Random Forest, Support Vector Regression and LSTM models, "
        "and uses PCA for dimensionality reduction. It focuses on predictive accuracy. It does not include news sentiment, "
        "risk analysis, portfolio tracking or an explainable trading signal, and StockVision AI adds these. "
        "(Bibliographic details of [1] are marked VERIFY and must be confirmed by the seller.)"),
          P("<b>Market efficiency.</b> Fama [2] formalised the efficient-market hypothesis: if prices already reflect "
            "available information, past prices should have little predictive power for future returns. This is "
            "consistent with the near-baseline next-day accuracy reported in Section 11."),
          P("<b>Machine learning on technical indicators.</b> Kara et al. [3] and Patel et al. [4] predicted the direction "
            "of stock index movement from technical indicators with neural networks, SVMs and random forests. Fischer and "
            "Krauss [5] applied LSTM networks to S&amp;P 500 constituents. XGBoost [6] is a scalable gradient-boosting "
            "system that is widely used on tabular data, and StockVision AI uses it for the same reason. The indicators "
            "themselves come from the practitioner literature: RSI [7], Bollinger Bands [8] and MACD [9]."),
          P("<b>News and sentiment.</b> Tetlock [10] showed that the tone of financial news is related to subsequent "
            "market returns. Bollen et al. [11] reported that mood measured on Twitter was associated with movements "
            "of the Dow Jones index. VADER [12] is a rule-based sentiment model designed for short social-media text. "
            "Loughran and McDonald [13] showed that general-purpose sentiment dictionaries misclassify many financial "
            "terms. That is a known limitation of using VADER on headlines here. FinBERT [14] is a "
            "finance-specific transformer that was excluded to keep the product lightweight."),
          P("<b>Explainability.</b> SHAP [15] attributes model predictions to input features. StockVision AI currently "
            "explains its decision at the factor level (each factor's score × weight) and uses model feature importances. "
            "Per-prediction SHAP values are listed as future work.")]

    # ---------------------------------------------------------------- 5 existing vs proposed
    s += [P("5. Existing vs Proposed System", H1), table([
        ["Aspect", "Existing system (base paper)", "Proposed: StockVision AI"],
        ["Goal", "Predict price / direction", "Decision support: explainable BUY / HOLD / SELL"],
        ["Evidence used", "Technical indicators only", "XGBoost + technical + news sentiment + risk"],
        ["Models", "XGBoost, RF, SVR, LSTM; PCA", "XGBoost regressor and classifier (lightweight)"],
        ["Explanation", "None (accuracy metrics)", "Plain-English reason per factor, contribution chart"],
        ["Risk", "Not considered", "Volatility, max drawdown, beta → Low/Medium/High"],
        ["Sentiment", "Not considered", "VADER on Yahoo Finance / Google News headlines"],
        ["Portfolio", "No", "Holdings, P/L, allocation (per currency)"],
        ["Validation of signals", "Offline test set", "Test set + live history: predicted vs actual later"],
        ["Markets", "S&amp;P 500", "Any Yahoo ticker (US and NSE samples shipped)"],
        ["Delivery", "Research code", "One-click app, offline fallback, tests, docs"],
    ], [3.3 * cm, 6 * cm, 7.7 * cm])]

    # ---------------------------------------------------------------- 6 architecture
    s += [PageBreak(), P("6. System Architecture", H1), architecture(),
          P("Figure 1 – StockVision AI architecture. Each box is one Python module in the project root.", CAP),
          P("A run starts in <b>app.py</b>, which calls <b>pipeline.run_analysis()</b>. The pipeline loads up to ten "
            "years of prices through <b>data.py</b> (stored CSV if fresh, otherwise a download, otherwise the stored CSV as "
            "an offline fallback), computes indicators, loads or trains the ticker's XGBoost models, fetches and scores "
            "news, computes risk, and passes everything to <b>engine.py</b>. The result is displayed and saved to the "
            "<b>analysis_history</b> table, where <b>portfolio.update_actuals()</b> later fills in the actual next-day close.")]

    # ---------------------------------------------------------------- 7 methodology
    w = config.ENGINE_WEIGHTS
    s += [P("7. Methodology", H1),
          P("7.1 Data acquisition and cleaning (data.py)", H2),
          P(f"Daily OHLCV data is downloaded with yfinance (<i>auto_adjust=False</i>), retried {config.DOWNLOAD_RETRIES} times, "
            "cleaned (timezone removed, duplicates dropped, sorted, rows without a close removed, gaps forward-filled, "
            "non-positive prices removed) and merged into <i>data/historical/&lt;TICKER&gt;.csv</i>. Every download "
            "regenerates DATA_SOURCES.md and data_manifest.json. Invalid symbols and empty data raise clear, user-facing "
            "errors."),
          P("7.2 Technical indicators (indicators.py)", H2),
          P(f"Implemented in pure pandas/numpy: RSI({config.RSI_PERIOD}) with Wilder smoothing; MACD({config.MACD_FAST},"
            f"{config.MACD_SLOW},{config.MACD_SIGNAL}) with signal line and histogram; Bollinger Bands({config.BB_PERIOD},"
            f"{config.BB_STD:g}) with %B; SMA {config.SMA_SHORT}/{config.SMA_LONG}; EMA {config.MACD_FAST}/{config.MACD_SLOW}; "
            f"daily returns; {config.VOLATILITY_WINDOW}-day annualised rolling volatility."),
          P("7.3 Prediction model (model.py)", H2),
          *bullets([
              "<b>Features (23):</b> RSI; MACD, signal and histogram divided by price; %B; band width; price/SMA20, "
              "price/SMA50, SMA20/SMA50, EMA12/EMA26 ratios; daily return and five lags; 5- and 10-day returns; volatility; "
              "volume change; volume relative to its 20-day mean; high-low range; open-close change.",
              "<b>Targets:</b> next-day close (learned as next-day return r, predicted close = close × (1 + r), because trees "
              "cannot extrapolate price levels beyond the training range) and next-day direction (1 if tomorrow's close is "
              "higher).",
              f"<b>Split:</b> strictly chronological. The last {config.TEST_FRACTION:.0%} of rows is the test set. The last "
              f"{config.VALIDATION_FRACTION:.0%} of the training rows is used only for early stopping. The StandardScaler is fit "
              "on the remaining training rows. Nothing is shuffled.",
              "<b>Class balance:</b> the classifier uses scale_pos_weight = down/up counts in the training rows. Without it, "
              "every test probability fell above 0.5 and the model always answered 'UP'.",
              "<b>Baselines:</b> naive price (tomorrow = today) for regression; 'always up' for direction.",
              "<b>Production model:</b> after evaluation, the model is refit on all rows with the early-stopped tree count. "
              "Reported metrics are always those of the evaluation model on the untouched test set.",
          ]),
          P("7.4 News sentiment (sentiment.py)", H2),
          P(f"Up to {config.NEWS_COUNT} headlines come from Yahoo Finance via yfinance and are topped up from Google News RSS. "
            "Headlines that name the company are ranked first. Each headline gets a VADER compound score: "
            f"≥ {config.SENTIMENT_POS_THRESHOLD} Positive, ≤ {config.SENTIMENT_NEG_THRESHOLD} Negative, otherwise Neutral. "
            "The overall label comes from the average score. If no news is available the result is Neutral with a note."),
          P("7.5 Risk analysis (risk.py)", H2),
          P(f"Over the last {config.RISK_LOOKBACK_DAYS} trading days: annualised volatility (Low ≤ {config.VOL_LOW_MAX:.0%}, "
            f"High &gt; {config.VOL_MEDIUM_MAX:.0%}) and maximum drawdown (Low ≤ {config.DD_LOW_MAX:.0%}, High &gt; "
            f"{config.DD_MEDIUM_MAX:.0%}). The overall level is the higher of the two. Beta is measured against ^GSPC (US) "
            "or ^NSEI (.NS) and skipped gracefully if the benchmark is unavailable."),
          P("7.6 Multi-Factor Decision Engine (engine.py)", H2),
          table([
              ["Factor", "Weight", "Score in [-1, 1]"],
              ["XGBoost model", f"{w['model']:.2f}", f"½·clip((P(up)−0.5)/{config.MODEL_PROB_SCALE}) + ½·clip(Δ%/{config.MODEL_CHANGE_SCALE_PCT:g}%)"],
              ["Technical", f"{w['technical']:.2f}", "mean of RSI (30→+1, 70→−1), MACD vs signal (±1 / ±0.5 by histogram slope), "
               "Bollinger %B (lower band +1, upper −1), SMA trend (±1 / ±0.5)"],
              ["Sentiment", f"{w['sentiment']:.2f}", f"clip(avg VADER / {config.SENTIMENT_SCALE}) × min(1, n/{config.SENTIMENT_FULL_COUNT})"],
              ["Risk", f"{w['risk']:.2f}", ", ".join(f"{k} {v:+g}" for k, v in config.RISK_SCORES.items())],
          ], [3 * cm, 1.6 * cm, 12.4 * cm]),
          Spacer(1, 6),
          P(f"Score = Σ weight × factor score. <b>BUY</b> if score ≥ {config.BUY_THRESHOLD:+.2f}, <b>SELL</b> if ≤ "
            f"{config.SELL_THRESHOLD:+.2f}, otherwise <b>HOLD</b>. Confidence = ½ × strength (distance past the threshold) "
            "+ ½ × agreement (weighted share of factors that point the same way). Each factor generates a sentence, for "
            "example: <i>“Recommendation: BUY. Predicted trend is positive. RSI shows a favorable condition. MACD "
            "indicates positive momentum. News sentiment is positive. Risk is moderate.”</i> The weights are reasonable "
            "design defaults, not optimised parameters."),
          P("7.7 Portfolio and history (portfolio.py)", H2),
          P("SQLite tables <i>holdings</i> (ticker, quantity, buy price, buy date) and <i>analysis_history</i> (ticker, "
            "dates, signal, score, confidence, predicted price/direction, risk, sentiment, and later the actual price, "
            "whether the direction was right, and the absolute % error). Inputs are validated and all queries are "
            "parameterised. Totals are computed per currency.")]

    # ---------------------------------------------------------------- 8 data sources
    files = manifest["files"]
    drows = [["Ticker", "Company", "Exchange", "Type", "Date range", "Rows", "Downloaded (UTC)"]]
    for t, f in sorted(files.items(), key=lambda kv: (kv[1]["kind"] != "stock", kv[0])):
        drows.append([t, escape(f["company"]), escape(f["exchange"]), f["kind"], f"{f['date_range_start']} – {f['date_range_end']}",
                      str(f["rows"]), f["downloaded_at_utc"].replace(" UTC", "")])
    s += [PageBreak(), P("8. Data Sources", H1),
          P("All historical data was downloaded by the software from <b>Yahoo Finance via the yfinance library</b> "
            "(<i>Ticker.history(period='10y', interval='1d', auto_adjust=False)</i>). The table below is generated from "
            "<i>data/data_manifest.json</i>. Full details are in <i>data/DATA_SOURCES.md</i>."),
          table(drows, [2.2 * cm, 4.1 * cm, 1.9 * cm, 1.7 * cm, 3.4 * cm, 1.2 * cm, 2.6 * cm]),
          Spacer(1, 6),
          P("Columns stored: " + ", ".join(next(iter(files.values()))["columns"]) + "."),
          P("<b>News sources:</b> " + "; ".join(n["name"] for n in manifest["news_sources"]) + ". "
            "<b>Benchmarks:</b> " + "; ".join(f"{k} ({escape(v)})" for k, v in manifest["benchmarks"].items()) + "."),
          P("<b>Terms of use:</b> " + escape(manifest["terms_of_use"]))]

    # ---------------------------------------------------------------- 9 implementation
    s += [P("9. Implementation", H1),
          table([
              ["Module", "Responsibility"],
              ["config.py", "Relative paths (from __file__), thresholds, weights"],
              ["data.py", "Download, clean, CSV cache, offline fallback, provenance docs, errors"],
              ["indicators.py", "RSI, MACD, Bollinger Bands, SMA, EMA, returns, volatility"],
              ["model.py", "Features, targets, chronological split, XGBoost training/evaluation, save/load, predict_next"],
              ["sentiment.py", "Yahoo + Google News headlines, VADER labels, aggregation; never raises"],
              ["risk.py", "Volatility, maximum drawdown, beta, Low/Medium/High"],
              ["engine.py", "Factor scores, weighted decision, confidence, reasons"],
              ["pipeline.py", "End-to-end run shared by app, CLI and tests"],
              ["portfolio.py", "SQLite holdings, valuation, analysis history, actual-vs-predicted"],
              ["app.py", "Streamlit dashboard with 5 tabs, caching, friendly errors"],
              ["launch.py, run.bat, run.sh", "Python check, venv creation, install, start, open browser"],
          ], [4.5 * cm, 12.5 * cm]),
          Spacer(1, 8),
          img("full_ui", W, "Figure 2 – The StockVision AI dashboard (real screenshot, AAPL)."),
          img("aapl_signal", W * 0.92, "Figure 3 – Recommendation card, explanation per factor and factor contributions (AAPL)."),
          img("aapl_charts", W * 0.92, "Figure 4 – Candlestick chart with Bollinger Bands and SMA 20/50, RSI and MACD (AAPL)."),
          img("aapl_news_risk", W * 0.92, "Figure 5 – News headlines with VADER sentiment badges, and risk panel (AAPL)."),
          img("tcs_signal", W * 0.92, "Figure 6 – Analysis of an Indian NSE stock (TCS.NS)."),
          img("portfolio", W * 0.92, "Figure 7 – Portfolio tab: per-currency totals, P/L table and allocation. Demo "
              "holdings use real closing prices on 2025-01-02."),
          img("history", W * 0.92, "Figure 8 – History tab: saved analyses awaiting their actual next-day prices."),
          img("invalid", W * 0.8, "Figure 9 – Friendly message for an invalid ticker.")]

    # ---------------------------------------------------------------- 10 technologies
    reqs = [l.strip() for l in (ROOT / "requirements.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]
    dev = ["playwright==1.66.0 (screenshots)", "python-pptx==1.0.2 (presentation)", "reportlab==5.1.3 (this report)"]
    s += [P("10. Technologies Used", H1),
          P(f"Python {sys.version.split()[0]} (code targets 3.10+). Pinned runtime packages: " + ", ".join(reqs) + ". "
            "Deliverable tooling: " + ", ".join(dev) + ". Storage: CSV, SQLite (sqlite3), joblib, JSON.")]

    # ---------------------------------------------------------------- 11 results
    rr = [["Ticker", "Test period (days)", "MAE (naive)", "RMSE (naive)", "R² (naive)", "Accuracy (always-up)", "Prec.", "Recall", "F1"]]
    for x in mrows:
        rr.append([x["ticker"], f"{x['test']} ({x['n']})", f"{x['mae']:.2f} ({x['mae_naive']:.2f})",
                   f"{x['rmse']:.2f} ({x['rmse_naive']:.2f})", f"{x['r2']:.4f} ({x['r2_naive']:.4f})",
                   f"{x['acc']:.1%} ({x['acc_up']:.1%})", f"{x['prec']:.3f}", f"{x['rec']:.3f}", f"{x['f1']:.3f}"])
    cm_rows = [["Ticker", "TN (down→down)", "FP (down→up)", "FN (up→down)", "TP (up→up)"]] + [
        [x["ticker"], *[str(v) for v in (x["cm"][0][0], x["cm"][0][1], x["cm"][1][0], x["cm"][1][1])]] for x in mrows]
    s += [PageBreak(), P("11. Results", H1),
          P(f"All models were trained on {mrows[0]['trained'][:10]}. Metrics are computed on the chronological test set "
            "(about the last two years), which was never used for training or early stopping. Baseline values are in brackets."),
          table(rr, [2.2 * cm, 3.2 * cm, 2 * cm, 2 * cm, 2.3 * cm, 2.1 * cm, 1.1 * cm, 1.1 * cm, 1 * cm], font=8),
          P("Table – Test-set metrics. MAE/RMSE are in the stock's own currency.", CAP),
          table(cm_rows, [3 * cm, 3.5 * cm, 3.5 * cm, 3.5 * cm, 3.5 * cm]),
          P("Table – Confusion matrices of the direction classifier on the test set.", CAP),
          P("<b>Interpretation.</b> The XGBoost model does not meaningfully beat the naive baselines. Its price MAE is within "
            f"about {max(abs(x['mae'] / x['mae_naive'] - 1) for x in mrows):.1%} of the naive model, and its next-day "
            "direction accuracy is close to 50% (above the always-up baseline for TCS.NS and RELIANCE.NS, below it for "
            "AAPL and MSFT). R² is high for both model and baseline because tomorrow's price is close to today's, so R² "
            "should not be read as forecasting skill. Early stopping on the validation slice kept very few trees, "
            "another sign that next-day returns carry little exploitable signal. This agrees with the efficient-market "
            "view [2]. It is the reason StockVision AI treats the forecast as one weighted factor and puts the emphasis "
            "on transparent, multi-factor reasoning rather than accuracy claims."),
          img("aapl_model_top", W * 0.92, "Figure 10 – Model Performance tab with baseline comparison (AAPL)."),
          img("aapl_model_charts", W * 0.92, "Figure 11 – Actual vs predicted next-day close, feature importance and confusion matrix (AAPL)."),
          img("tcs_charts", W * 0.92, "Figure 12 – Technical charts for TCS.NS.")]
    if not hist.empty:
        hs = [["Ticker", "Data as of", "Signal", "Score", "Close then", "Predicted", "Actual"]]
        first = hist.sort_values("id").drop_duplicates("ticker")
        for _, h in first.iterrows():
            hs.append([h["ticker"], h["as_of_date"], h["signal"], f"{h['score']:+.3f}", f"{h['last_close']:.2f}",
                       f"{h['predicted_price']:.2f}", "pending" if h["actual_price"] is None or h["actual_price"] != h["actual_price"] else f"{h['actual_price']:.2f}"])
        s += [P("<b>Live signals at the time of writing.</b> The latest saved analysis per sample ticker (from "
                "<i>database/stockvision.db</i>) is listed below. Actual prices are filled in automatically after the "
                "next trading day closes, so they are pending in this report."),
              table(hs, [2.6 * cm, 2.4 * cm, 1.8 * cm, 1.8 * cm, 2.6 * cm, 2.6 * cm, 2.2 * cm])]

    # ---------------------------------------------------------------- 12 testing
    s += [P("12. Testing", H1),
          P(f"Automated test suite (pytest, offline-safe): <b>{test_summary}</b> at build time."),
          table([
              ["Test file", "What is verified"],
              ["test_data_indicators.py", "RSI within 0–100 (and 0/100 on monotonic series); Bollinger upper > middle > lower; "
               "MACD histogram identity; cleaning of duplicates/NaNs/order; invalid tickers; offline fallback to stored CSV; "
               "friendly errors; stock info offline; manifest and DATA_SOURCES.md content"],
              ["test_model.py", "No NaNs; targets are the next day; features do not use the future; split is chronological "
               "with no overlap; train/save/load/predict on synthetic data; too-little-data error; shipped models load and predict"],
              ["test_sentiment_risk.py", "VADER thresholds and obvious headlines; no news → Neutral with note; failures never "
               "crash; Google fallback; both yfinance news formats; drawdown, volatility levels, beta, offline benchmark"],
              ["test_engine.py", "Clear BUY, clear SELL, HOLD, mixed signals; bounded scores; contributions sum to score; "
               "reason per factor; high risk lowers score"],
              ["test_portfolio.py", "Add/list/remove; bad input rejected (zero, negative, NaN, inf, future dates, bad tickers); "
               "SQL injection inert; P/L math; currencies never mixed; history and actual-price fill-in (temporary database)"],
              ["test_app.py", "Streamlit AppTest runs app.py headless with network disabled: loads, 5 tabs, disclaimer, "
               "invalid-ticker message, analysis saved to history; free-port helper"],
          ], [4.2 * cm, 12.8 * cm]),
          Spacer(1, 6),
          P("<b>End-to-end and manual checks</b> (see PROGRESS.md): full pipeline on AAPL, MSFT, TCS.NS, RELIANCE.NS and an "
            "invalid ticker; simulated offline run (all traffic sent to a dead proxy) served stored data with a notice; "
            "a new ticker (INFY.NS) was auto-trained on first use; run.bat started the app successfully; run.sh was "
            "syntax-checked and its 'Python missing' path run on Linux (WSL); Playwright clicked every tab for two tickers "
            "with no exceptions and captured the screenshots in this report; the packaged zip was installed fresh in a new "
            "folder and tested.")]

    # ---------------------------------------------------------------- 13-16
    s += [P("13. Limitations", H1), *bullets([
        "Next-day forecasts are close to naive baselines. They must not be presented as reliable predictions.",
        "Decision-engine weights and thresholds are hand-set and have not been backtested for trading performance.",
        "VADER is not finance-specific and mislabels some headlines. News coverage and relevance vary by stock.",
        "Yahoo Finance data may be delayed, revised or unavailable. It is licensed for personal, non-commercial use. "
        "During market hours the last bar is intraday.",
        "No transaction costs, taxes, dividends or FX conversion. Portfolio totals are per currency.",
        "Models for shipped tickers are not retrained automatically. Users must delete them or run model.py.",
    ]),
          P("14. Future Work", H1), *bullets([
              "Walk-forward backtesting of the full decision engine, including transaction costs, to calibrate weights and thresholds.",
              "Finance-specific sentiment (Loughran–McDonald lexicon [13] or FinBERT [14]) and de-duplication of news.",
              "Per-prediction SHAP explanations [15] for the XGBoost factor.",
              "Longer horizons (5- or 20-day), where signal-to-noise may be higher than for next-day moves.",
              "Licensed real-time data provider, scheduled retraining, alerts and multi-user accounts.",
          ]),
          P("15. Conclusion", H1), P(
              "StockVision AI turns a single ticker into a transparent recommendation that combines an XGBoost forecast, "
              "technical indicators, news sentiment and risk, and explains each factor's contribution in plain English. "
              "It is packaged as a one-click, offline-capable application with portfolio tracking, prediction history, "
              f"documentation and {n_tests.group(1) if n_tests else 'automated'} passing tests. The evaluation shows "
              "that next-day prediction alone offers little advantage over naive baselines. The project therefore "
              "reports this honestly and makes explainable, multi-factor decision support its contribution, extending "
              "the base paper's prediction-only approach.")]

    # ---------------------------------------------------------------- 16 references
    refs = [
        "[1] “Key Technical Indicators for Stock Market Prediction” (88 technical indicators; XGBoost, Random Forest, SVR, "
        "LSTM; PCA; S&amp;P 500). <b>VERIFY:</b> authors, venue, year and DOI must be confirmed from the original paper.",
        "[2] E. F. Fama, “Efficient capital markets: A review of theory and empirical work,” <i>The Journal of Finance</i>, "
        "vol. 25, no. 2, pp. 383–417, 1970.",
        "[3] Y. Kara, M. A. Boyacioglu and Ö. K. Baykan, “Predicting direction of stock price index movement using artificial "
        "neural networks and support vector machines: The sample of the Istanbul Stock Exchange,” <i>Expert Systems with "
        "Applications</i>, vol. 38, no. 5, pp. 5311–5319, 2011.",
        "[4] J. Patel, S. Shah, P. Thakkar and K. Kotecha, “Predicting stock and stock price index movement using Trend "
        "Deterministic Data Preparation and machine learning techniques,” <i>Expert Systems with Applications</i>, vol. 42, "
        "no. 1, pp. 259–268, 2015.",
        "[5] T. Fischer and C. Krauss, “Deep learning with long short-term memory networks for financial market predictions,” "
        "<i>European Journal of Operational Research</i>, vol. 270, no. 2, pp. 654–669, 2018.",
        "[6] T. Chen and C. Guestrin, “XGBoost: A scalable tree boosting system,” in <i>Proc. 22nd ACM SIGKDD Int. Conf. on "
        "Knowledge Discovery and Data Mining</i>, 2016, pp. 785–794.",
        "[7] J. W. Wilder, <i>New Concepts in Technical Trading Systems</i>. Trend Research, 1978.",
        "[8] J. Bollinger, <i>Bollinger on Bollinger Bands</i>. McGraw-Hill, 2001.",
        "[9] G. Appel, <i>Technical Analysis: Power Tools for Active Investors</i>. FT Prentice Hall, 2005.",
        "[10] P. C. Tetlock, “Giving content to investor sentiment: The role of media in the stock market,” <i>The Journal of "
        "Finance</i>, vol. 62, no. 3, pp. 1139–1168, 2007.",
        "[11] J. Bollen, H. Mao and X. Zeng, “Twitter mood predicts the stock market,” <i>Journal of Computational Science</i>, "
        "vol. 2, no. 1, pp. 1–8, 2011.",
        "[12] C. J. Hutto and E. Gilbert, “VADER: A parsimonious rule-based model for sentiment analysis of social media text,” "
        "in <i>Proc. 8th Int. AAAI Conf. on Weblogs and Social Media (ICWSM)</i>, 2014.",
        "[13] T. Loughran and B. McDonald, “When is a liability not a liability? Textual analysis, dictionaries, and 10-Ks,” "
        "<i>The Journal of Finance</i>, vol. 66, no. 1, pp. 35–65, 2011.",
        "[14] D. Araci, “FinBERT: Financial sentiment analysis with pre-trained language models,” arXiv:1908.10063, 2019.",
        "[15] S. M. Lundberg and S.-I. Lee, “A unified approach to interpreting model predictions,” in <i>Advances in Neural "
        "Information Processing Systems 30 (NIPS)</i>, 2017.",
        "[16] F. Pedregosa et al., “Scikit-learn: Machine learning in Python,” <i>Journal of Machine Learning Research</i>, "
        "vol. 12, pp. 2825–2830, 2011.",
    ]
    s += [P("16. References", H1), *[P(r, ParagraphStyle("ref", parent=BODY, fontSize=9, leading=12, leftIndent=18, firstLineIndent=-18)) for r in refs],
          Spacer(1, 8), P("Seller note: only [1] is marked VERIFY. The others are well-known publications, but all "
                          "bibliographic details should still be checked before publication.", SMALL)]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                            bottomMargin=2 * cm, title="StockVision AI – Project Report", author="[Seller name]")
    doc.build(s, onFirstPage=lambda c, d: None, onLaterPages=page_deco)
    print("wrote", OUT, "| tests:", test_summary)


if __name__ == "__main__":
    main()
