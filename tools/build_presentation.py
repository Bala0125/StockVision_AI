"""Build deliverables/StockVision_AI_Presentation.pptx with python-pptx.

All numbers come from real artefacts (models/*_metrics.json, data/data_manifest.json, pytest).
Screenshots come from deliverables/screenshots/sections (real app captures).
Usage: python tools/build_presentation.py
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image as PILImage  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.chart.data import CategoryChartData  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION  # noqa: E402
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE  # noqa: E402
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.util import Emu, Inches, Pt  # noqa: E402

import config  # noqa: E402
from tools.metrics_table import rows as metric_rows  # noqa: E402

OUT = ROOT / "deliverables" / "StockVision_AI_Presentation.pptx"
SEC = ROOT / "deliverables" / "screenshots" / "sections"

NAVY = RGBColor(0x14, 0x21, 0x3D)
NAVY2 = RGBColor(0x22, 0x33, 0x5A)
AMBER = RGBColor(0xFC, 0xA3, 0x11)
INK = RGBColor(0x1B, 0x1F, 0x24)
MUTED = RGBColor(0x5F, 0x66, 0x70)
TINT = RGBColor(0xF1, 0xF4, 0xF9)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GOOD = RGBColor(0x00, 0x8A, 0x17)
BAD = RGBColor(0xD9, 0x3A, 0x3B)
HOLD = RGBColor(0xC9, 0x8A, 0x00)
BLUE = RGBColor(0x25, 0x7D, 0xE0)
HEAD, BODY = "Cambria", "Calibri"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
SW, SH = 13.333, 7.5


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def bg(slide, color: RGBColor) -> None:
    f = slide.background.fill
    f.solid()
    f.fore_color.rgb = color


def text(slide, x, y, w, h, content, size=16, color=INK, bold=False, font=BODY, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, italic=False, name=None):
    """Add a text box. ``content`` may be a string or a list of strings / (text, opts) paragraphs."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    paras = content if isinstance(content, list) else [content]
    for i, p in enumerate(paras):
        opts = {}
        if isinstance(p, tuple):
            p, opts = p
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        run = para.add_run()
        run.text = p
        f = run.font
        f.size = Pt(opts.get("size", size))
        f.bold = opts.get("bold", bold)
        f.italic = opts.get("italic", italic)
        f.name = opts.get("font", font)
        f.color.rgb = opts.get("color", color)
        if opts.get("bullet"):
            pPr = para._p.get_or_add_pPr()
            pPr.set("marL", str(Emu(Inches(0.28))))
            pPr.set("indent", str(-Emu(Inches(0.22))))
            bu = pPr.makeelement(qn("a:buChar"), {"char": "•"})
            pPr.append(bu)
        para.space_after = Pt(opts.get("after", 6))
    return tb


def bullets(items, size=16, color=INK, after=8):
    return [(i, {"bullet": True, "size": size, "color": color, "after": after}) for i in items]


def title(slide, t, sub=None, dark=False):
    text(slide, 0.6, 0.38, 12.1, 0.8, t, size=34, bold=True, font=HEAD, color=WHITE if dark else NAVY, name="Title")
    if sub:
        text(slide, 0.6, 1.12, 12.1, 0.5, sub, size=16, color=RGBColor(0xC8, 0xD2, 0xE6) if dark else MUTED, name="Subtitle")


def box(slide, x, y, w, h, fill=TINT, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(1)
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = 0.08
    if name:
        s.name = name
    return s


def badge(slide, x, y, label, fill=NAVY, color=WHITE, d=0.55, size=16):
    """Numbered circle: the deck's visual motif."""
    c = box(slide, x, y, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(size), True, BODY, color
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    return c


def card(slide, x, y, w, h, num, head, body, fill=TINT, num_fill=NAVY, head_size=18, body_size=14):
    box(slide, x, y, w, h, fill=fill)
    badge(slide, x + 0.25, y + 0.25, num, fill=num_fill)
    text(slide, x + 0.95, y + 0.25, w - 1.15, 0.55, head, size=head_size, bold=True, color=NAVY, anchor=MSO_ANCHOR.MIDDLE)
    text(slide, x + 0.25, y + 0.95, w - 0.5, h - 1.1, body, size=body_size, color=INK)


def picture(slide, name, x, y, w=None, h=None):
    path = SEC / f"{name}.png"
    iw, ih = PILImage.open(path).size
    if w and not h:
        h = w * ih / iw
    elif h and not w:
        w = h * iw / ih
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))
    pic.line.color.rgb = RGBColor(0xD5, 0xDA, 0xE1)
    pic.line.width = Pt(0.75)
    return pic, w, h


def arrow(slide, x1, y1, x2, y2, color=MUTED):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(1.75)
    ln = c.line._get_or_add_ln()
    ln.append(ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"}))
    return c


def footer(slide, n, dark=False):
    col = RGBColor(0x9A, 0xA6, 0xBD) if dark else RGBColor(0x8A, 0x90, 0x99)
    text(slide, 0.6, 7.0, 9, 0.3, "StockVision AI  ·  " + config.DISCLAIMER, size=10, color=col, name="Footer")
    text(slide, 11.9, 7.0, 0.8, 0.3, str(n), size=10, color=col, align=PP_ALIGN.RIGHT, name="Slide number")


def new_slide(dark=False):
    s = prs.slides.add_slide(BLANK)
    bg(s, NAVY if dark else WHITE)
    return s


def run_pytest() -> str:
    r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT, capture_output=True, text=True)
    last = [l for l in r.stdout.strip().splitlines() if "passed" in l or "failed" in l]
    return last[-1] if last else ""


# ---------------------------------------------------------------------------
# slides
# ---------------------------------------------------------------------------
def main() -> None:
    mrows = metric_rows()
    manifest = json.loads(config.DATA_MANIFEST_JSON.read_text(encoding="utf-8"))
    test_summary = run_pytest()
    n_pass = int(re.search(r"(\d+) passed", test_summary).group(1))
    n = 0

    # 1 Title ---------------------------------------------------------------
    s = new_slide(dark=True); n += 1
    text(s, 0.9, 1.7, 11.5, 1.2, "StockVision AI", size=60, bold=True, font=HEAD, color=WHITE, name="Title")
    text(s, 0.9, 2.9, 11.5, 0.7, "AI-Powered Stock Market Analytics and Decision Support System", size=24, color=RGBColor(0xC8, 0xD2, 0xE6))
    text(s, 0.9, 3.75, 11.5, 0.6, "Explainable multi-factor BUY / HOLD / SELL signals", size=20, color=AMBER, italic=True)
    for i, (lab, col) in enumerate([("XGBoost", BLUE), ("Technical", GOOD), ("Sentiment", HOLD), ("Risk", BAD)]):
        box(s, 0.9 + i * 2.35, 4.75, 2.1, 0.6, fill=NAVY2)
        badge(s, 1.0 + i * 2.35, 4.8, str(i + 1), fill=col, d=0.5, size=14)
        text(s, 1.6 + i * 2.35, 4.78, 1.4, 0.55, lab, size=16, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 0.9, 6.0, 11, 0.4, "[Presenter name]  ·  Project presentation  ·  December 2026", size=14, color=RGBColor(0x9A, 0xA6, 0xBD))
    footer(s, n, dark=True)
    s.notes_slide.notes_text_frame.text = (
        "Introduce StockVision AI: a ticker goes in, an explainable BUY/HOLD/SELL signal comes out, built from four factors.")

    # 2 Problem -------------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "The problem", "Investors get signals without reasons, and from only one source of evidence")
    probs = [("Black-box signals", "Most AI tools show a number or a signal with no explanation the user can check."),
             ("Single source of evidence", "Price-only models ignore news and risk. News tools ignore price action."),
             ("Over-claimed accuracy", "Results are often shuffled or leaked, and never compared with a naive baseline."),
             ("Hard to use", "Research code needs setup, breaks offline, and has no portfolio or history.")]
    for i, (h, b) in enumerate(probs):
        card(s, 0.6 + (i % 2) * 6.15, 1.85 + (i // 2) * 2.45, 5.95, 2.2, str(i + 1), h, b, body_size=16)
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "Four gaps motivate the project: explainability, multiple factors, honest evaluation, usability."

    # 3 Objectives ----------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Objectives")
    objs = ["Predict the next-day close and direction with XGBoost, using a strict chronological split",
            "Add technical (RSI, MACD, Bollinger Bands, SMA), news-sentiment and risk factors",
            "Combine all factors in an explainable Multi-Factor Decision Engine",
            "Explain every signal in plain English, factor by factor",
            "Track a portfolio and check past predictions against actual prices",
            "Ship as a one-click, offline-capable package with tests and documentation"]
    for i, o in enumerate(objs):
        y = 1.55 + i * 0.86
        badge(s, 0.7, y, str(i + 1), fill=AMBER if i == 2 else NAVY, color=NAVY if i == 2 else WHITE)
        text(s, 1.45, y - 0.02, 7.0, 0.6, o, size=17, anchor=MSO_ANCHOR.MIDDLE)
    box(s, 8.9, 1.55, 3.85, 3.6, fill=NAVY)
    text(s, 9.15, 1.8, 3.4, 3.2, [("Core idea", {"size": 22, "bold": True, "color": AMBER, "font": HEAD, "after": 12}),
                                  ("Prediction is not enough.", {"size": 18, "color": WHITE, "after": 10}),
                                  ("A useful signal should say why, use more than one kind of evidence, and be "
                                   "honest about how well it works.", {"size": 16, "color": RGBColor(0xC8, 0xD2, 0xE6)})])
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "Six objectives. Objective 3, the explainable engine, is the main innovation."

    # 4 Existing system ------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Existing system: the base paper", "“Key Technical Indicators for Stock Market Prediction”")
    text(s, 0.6, 1.85, 6.2, 4.6, [("What it does", {"size": 20, "bold": True, "color": NAVY, "font": HEAD, "after": 10}),
                                  *bullets(["88 technical indicators on S&P 500 data",
                                            "Compares XGBoost, Random Forest, SVR and LSTM",
                                            "PCA for dimensionality reduction",
                                            "Measures prediction accuracy"], size=17)])
    box(s, 7.0, 1.85, 5.75, 4.6, fill=RGBColor(0xFD, 0xEE, 0xEE))
    text(s, 7.3, 2.05, 5.2, 4.2, [("What it lacks", {"size": 20, "bold": True, "color": BAD, "font": HEAD, "after": 10}),
                                  *bullets(["No news sentiment", "No risk analysis", "No portfolio tracking",
                                            "No explainable BUY / HOLD / SELL signal", "Prediction only, no decision support"], size=17)])
    footer(s, n)
    s.notes_slide.notes_text_frame.text = ("Base paper summary. Bibliographic details are marked VERIFY in the report. "
                                           "StockVision AI keeps its technical-indicator + XGBoost core and adds what is missing.")

    # 5 Proposed system ------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Proposed system: four factors, one explainable signal")
    w = config.ENGINE_WEIGHTS
    facs = [("XGBoost prediction", f"Next-day price and probability of a rise. Weight {w['model']:.2f}", BLUE),
            ("Technical indicators", f"RSI, MACD, Bollinger %B, SMA 20/50 trend. Weight {w['technical']:.2f}", GOOD),
            ("News sentiment", f"VADER on up to {config.NEWS_COUNT} headlines (Yahoo + Google News). Weight {w['sentiment']:.2f}", HOLD),
            ("Risk analysis", f"Volatility, max drawdown, beta → Low/Medium/High. Weight {w['risk']:.2f}", BAD)]
    for i, (h, b, col) in enumerate(facs):
        card(s, 0.6, 1.5 + i * 1.32, 6.6, 1.17, str(i + 1), h, "", num_fill=col)
        text(s, 0.95 + 2.9, 1.5 + i * 1.32 + 0.22, 3.25, 0.8, b, size=13, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
        arrow(s, 7.25, 1.5 + i * 1.32 + 0.58, 8.2, 4.05)
    box(s, 8.3, 2.55, 4.45, 3.0, fill=NAVY)
    text(s, 8.55, 2.75, 4.0, 2.7, [("Decision Engine", {"size": 22, "bold": True, "color": AMBER, "font": HEAD, "after": 8}),
                                   ("score = Σ weight × factor score", {"size": 16, "color": WHITE, "after": 8}),
                                   (f"BUY ≥ {config.BUY_THRESHOLD:+.2f}   ·   SELL ≤ {config.SELL_THRESHOLD:+.2f}   ·   else HOLD",
                                    {"size": 15, "color": RGBColor(0xC8, 0xD2, 0xE6), "after": 8}),
                                   ("+ confidence + one reason per factor", {"size": 15, "color": RGBColor(0xC8, 0xD2, 0xE6)})])
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "Each factor is turned into a score in [-1, 1], weighted and summed. Weights and thresholds are in config.py."

    # 6 Architecture ---------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "System architecture")
    def mod(x, y, w, h, head, sub, fill=TINT, hc=NAVY):
        box(s, x, y, w, h, fill=fill, line=RGBColor(0xC9, 0xD3, 0xE3))
        text(s, x + 0.1, y + 0.08, w - 0.2, 0.4, head, size=15, bold=True, color=hc, align=PP_ALIGN.CENTER)
        text(s, x + 0.1, y + 0.48, w - 0.2, h - 0.55, sub, size=12, color=MUTED, align=PP_ALIGN.CENTER)
    mod(0.6, 1.5, 2.3, 1.05, "User", "ticker, period", fill=RGBColor(0xFF, 0xF4, 0xDC))
    mod(3.5, 1.5, 2.7, 1.05, "app.py", "Streamlit, 5 tabs")
    mod(6.8, 1.5, 2.7, 1.05, "pipeline.py", "one analysis run")
    mod(10.1, 1.5, 2.6, 1.05, "SQLite", "holdings · history", fill=RGBColor(0xE8, 0xF6, 0xEC))
    arrow(s, 2.9, 2.02, 3.5, 2.02); arrow(s, 6.2, 2.02, 6.8, 2.02); arrow(s, 9.5, 2.02, 10.1, 2.02)
    lows = [("data.py", "yfinance · CSV cache\noffline fallback"), ("indicators.py", "RSI · MACD · BB\nSMA · EMA"),
            ("model.py", "XGBoost reg + clf\nchronological split"), ("sentiment.py", "Yahoo + Google News\nVADER"),
            ("risk.py", "volatility · drawdown\nbeta")]
    for i, (h, sub) in enumerate(lows):
        x = 0.6 + i * 2.47
        mod(x, 3.35, 2.25, 1.3, h, sub)
        arrow(s, 8.15, 2.55, x + 1.12, 3.35)
    mod(3.9, 5.45, 5.5, 1.25, "engine.py · Multi-Factor Decision Engine", "factor scores × weights → BUY / HOLD / SELL + reasons",
        fill=NAVY, hc=AMBER)
    for i in range(1, 5):
        arrow(s, 0.6 + i * 2.47 + 1.12, 4.65, 6.65, 5.45)
    mod(0.6, 5.45, 2.8, 1.25, "data/historical", "CSV + DATA_SOURCES.md", fill=RGBColor(0xF4, 0xF6, 0xF9))
    arrow(s, 1.72, 4.65, 1.9, 5.45)
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "Every box is a Python module. pipeline.py runs data → indicators → model → sentiment → risk → engine."

    # 7 Innovation -----------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Innovation: an explainable multi-factor signal")
    box(s, 0.6, 1.55, 12.15, 1.65, fill=NAVY)
    text(s, 0.95, 1.7, 11.5, 1.4, "“Recommendation: BUY. Predicted trend is positive. RSI shows a favorable condition. MACD indicates "
         "positive momentum. News sentiment is positive. Risk is moderate.”", size=20, italic=True, color=WHITE,
         anchor=MSO_ANCHOR.MIDDLE, font=HEAD)
    pts = [("Every factor explains itself", "The model, RSI, MACD, Bollinger Bands, SMA trend, news and risk each produce a sentence with real numbers."),
           ("Contribution chart", "A diverging bar chart shows how much each factor pushed the score up or down."),
           ("Confidence", "Half the distance past the threshold, half the share of factors that agree.")]
    for i, (h, b) in enumerate(pts):
        card(s, 0.6 + i * 4.1, 3.55, 3.9, 2.55, str(i + 1), h, b, body_size=16, head_size=17)
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "The example sentence format comes straight from engine.py; the app shows it for every analysis."

    # 8 Data sources ---------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Data sources", "Downloaded by the software and documented automatically in data/DATA_SOURCES.md")
    files = manifest["files"]
    order = sorted(files.items(), key=lambda kv: (kv[1]["kind"] != "stock", kv[0]))
    tbl = s.shapes.add_table(len(order) + 1, 5, Inches(0.6), Inches(1.85), Inches(8.2), Inches(0.42 * (len(order) + 1))).table
    widths = [1.55, 3.1, 1.25, 1.55, 0.75]
    for j, (hname, wd) in enumerate(zip(["Ticker", "Company", "Exchange", "From – to", "Rows"], widths)):
        tbl.columns[j].width = Inches(wd)
        tbl.cell(0, j).text = hname
    for i, (t, f) in enumerate(order, 1):
        vals = [t, f["company"], f["exchange"], f"{f['date_range_start'][:4]} – {f['date_range_end'][:4]}", str(f["rows"])]
        for j, v in enumerate(vals):
            tbl.cell(i, j).text = v
    for r in range(len(order) + 1):
        for j in range(5):
            c = tbl.cell(r, j)
            c.fill.solid()
            c.fill.fore_color.rgb = NAVY if r == 0 else (TINT if r % 2 else WHITE)
            for p in c.text_frame.paragraphs:
                for run in p.runs:
                    run.font.size, run.font.name = Pt(14), BODY
                    run.font.bold = r == 0
                    run.font.color.rgb = WHITE if r == 0 else INK
    box(s, 9.2, 1.85, 3.55, 4.75, fill=TINT)
    text(s, 9.45, 2.0, 3.1, 4.5, [("Provider", {"size": 17, "bold": True, "color": NAVY, "after": 2}),
                                  ("Yahoo Finance via yfinance, daily OHLCV", {"size": 14, "after": 10}),
                                  ("News", {"size": 17, "bold": True, "color": NAVY, "after": 2}),
                                  ("Yahoo Finance news, Google News RSS", {"size": 14, "after": 10}),
                                  ("Terms", {"size": 17, "bold": True, "color": BAD, "after": 2}),
                                  ("Personal, non-commercial use only. Use a licensed provider for commercial use.",
                                   {"size": 14})])
    text(s, 0.6, 6.45, 8.2, 0.4, f"Downloaded {next(iter(files.values()))['downloaded_at_utc'][:10]} · machine-readable copy: "
         "data/data_manifest.json", size=12, color=MUTED)
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "All rows and dates are read from data_manifest.json, which is written by data.py on every real download."

    # 9 Tech stack -----------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Technology stack")
    stack = [("Language", "Python 3.10+ (tested 3.12)"), ("Data", "yfinance · pandas · numpy"),
             ("Machine learning", "XGBoost · scikit-learn · joblib"), ("Sentiment", "vaderSentiment · feedparser"),
             ("Interface", "Streamlit · Plotly"), ("Storage", "CSV · SQLite (sqlite3) · JSON"),
             ("Testing", "pytest · Streamlit AppTest · Playwright"), ("Deliverables", "reportlab (PDF) · python-pptx")]
    for i, (h, b) in enumerate(stack):
        x, y = 0.6 + (i % 4) * 3.07, 1.6 + (i // 4) * 2.55
        box(s, x, y, 2.87, 2.25, fill=TINT)
        badge(s, x + 0.25, y + 0.25, str(i + 1), fill=AMBER if i == 2 else NAVY, color=NAVY if i == 2 else WHITE)
        text(s, x + 0.25, y + 0.95, 2.45, 0.45, h, size=17, bold=True, color=NAVY)
        text(s, x + 0.25, y + 1.4, 2.45, 0.8, b, size=14, color=INK)
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "Lightweight stack: no GPU or heavy NLP models. All versions are pinned in requirements.txt."

    # 10 Modules -------------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Modules")
    mods = [("data.py", "Download, clean, retry, CSV cache, offline fallback, provenance docs"),
            ("indicators.py", "RSI(14), MACD(12,26,9), Bollinger(20,2), SMA 20/50, EMA 12/26, volatility"),
            ("model.py", "23 features, chronological 80/20 split, early stopping, baselines, save/load"),
            ("sentiment.py", "Headlines from Yahoo + Google News, VADER labels, never crashes"),
            ("risk.py", "Annualised volatility, max drawdown, beta vs S&P 500 / NIFTY 50"),
            ("engine.py", "Factor scores, weights, thresholds, confidence, reasons"),
            ("portfolio.py", "SQLite holdings, P/L per currency, analysis history, actual vs predicted"),
            ("app.py", "Streamlit dashboard: Analysis, Model, Portfolio, History, About")]
    for i, (h, b) in enumerate(mods):
        x, y = 0.6 + (i % 2) * 6.15, 1.5 + (i // 2) * 1.32
        box(s, x, y, 5.95, 1.15, fill=TINT)
        text(s, x + 0.25, y + 0.12, 1.9, 0.9, h, size=16, bold=True, color=NAVY, anchor=MSO_ANCHOR.MIDDLE, font="Courier New")
        text(s, x + 2.2, y + 0.1, 3.6, 0.95, b, size=14, anchor=MSO_ANCHOR.MIDDLE)
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "Modular design: each factor is independent and unit-tested; pipeline.py wires them together."

    # 11 Workflow ------------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Workflow of one analysis")
    steps = [("Enter ticker", "AAPL, TCS.NS ..."), ("Get data", "stored CSV / download / offline fallback"),
             ("Indicators", "RSI, MACD, BB, SMA"), ("Predict", "load or auto-train XGBoost"),
             ("News + risk", "VADER · volatility · drawdown"), ("Decide", "weighted score → signal + reasons"),
             ("Save + show", "dashboard · history table")]
    for i, (h, b) in enumerate(steps):
        x = 0.6 + i * 1.78
        box(s, x, 2.3, 1.55, 2.8, fill=NAVY if i == 5 else TINT)
        badge(s, x + 0.5, 2.5, str(i + 1), fill=AMBER if i == 5 else NAVY, color=NAVY if i == 5 else WHITE)
        text(s, x + 0.08, 3.2, 1.4, 0.7, h, size=15, bold=True, color=AMBER if i == 5 else NAVY, align=PP_ALIGN.CENTER)
        text(s, x + 0.08, 3.9, 1.4, 1.15, b, size=12, color=WHITE if i == 5 else MUTED, align=PP_ALIGN.CENTER)
        if i < len(steps) - 1:
            arrow(s, x + 1.56, 3.7, x + 1.77, 3.7)
    text(s, 0.6, 5.6, 12.1, 0.9, "Later: once the next trading day closes, the History tab fills in the actual price and marks whether the "
         "predicted direction was right.", size=16, color=INK, italic=True)
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "A new ticker trains a model automatically on first use (about 6 seconds for INFY.NS in testing)."

    # 12 Dashboard 1 ---------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Dashboard: signal and explanation", "Real screenshot: AAPL")
    pic, pw, ph = picture(s, "aapl_signal", 0.6, 1.6, h=5.2)
    text(s, 0.6 + pw + 0.35, 1.7, 12.75 - (0.6 + pw + 0.35), 5.0,
         [("What the user sees", {"size": 19, "bold": True, "color": NAVY, "font": HEAD, "after": 10}),
          *bullets(["Large signal card with score and confidence", "Live price, open, high, low, volume",
                    "Predicted next close and model trend", "One reason per factor",
                    "Contribution chart: which factors pushed the score up or down"], size=15)])
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "Screenshot captured with Playwright from the running app (deliverables/screenshots)."

    # 13 Dashboard 2 ---------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Dashboard: charts, news and a second market", "Real screenshots: AAPL charts · TCS.NS (NSE) analysis")
    picture(s, "aapl_charts", 0.6, 1.65, h=5.05)
    picture(s, "tcs_signal", 6.85, 1.65, h=5.05)
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "The same pipeline handles US and Indian (.NS) tickers; beta uses S&P 500 or NIFTY 50 accordingly."

    # 14 Portfolio + history -------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Portfolio tracking and prediction history", "Real screenshots: demo holdings bought at real closing prices on 2025-01-02")
    picture(s, "portfolio", 0.6, 1.65, h=5.1)
    picture(s, "history", 6.75, 1.65, w=6.0)
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "Totals are per currency (no FX). Every analysis is saved; actual prices fill in after the next close."

    # 15 Results -------------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Results: honest evaluation on unseen data",
          f"Chronological test set ≈ last 2 years · {mrows[0]['n']}/{mrows[2]['n']} trading days · trained {mrows[0]['trained'][:10]}")
    cd = CategoryChartData()
    cd.categories = [x["ticker"] for x in mrows]
    cd.add_series("XGBoost accuracy", [round(x["acc"] * 100, 1) for x in mrows])
    cd.add_series("Always-up baseline", [round(x["acc_up"] * 100, 1) for x in mrows])
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.6), Inches(1.7), Inches(6.4), Inches(4.9), cd)
    ch = gf.chart
    ch.has_title = True
    ch.chart_title.text_frame.text = "Next-day direction accuracy (%)"
    ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(15)
    ch.chart_title.text_frame.paragraphs[0].runs[0].font.bold = True
    ch.has_legend = True
    ch.legend.position = XL_LEGEND_POSITION.BOTTOM
    ch.legend.include_in_layout = False
    ch.legend.font.size = Pt(12)
    va = ch.value_axis
    va.minimum_scale, va.maximum_scale = 0, 70
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = RGBColor(0xE3, 0xE7, 0xED)
    va.tick_labels.font.size = Pt(12)
    va.format.line.fill.background()
    ch.category_axis.tick_labels.font.size = Pt(12)
    plot = ch.plots[0]
    plot.gap_width = 60
    plot.overlap = -10
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format, dl.number_format_is_linked = '0.0"%"', False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size = Pt(11)
    for ser, col in zip(plot.series, (NAVY, RGBColor(0xB8, 0xC2, 0xD3))):
        ser.format.fill.solid()
        ser.format.fill.fore_color.rgb = col
    tb = s.shapes.add_table(5, 3, Inches(7.3), Inches(1.75), Inches(5.45), Inches(2.4)).table
    for j, (hname, wd) in enumerate(zip(["Ticker", "Price MAE", "Naive MAE"], [1.85, 1.8, 1.8])):
        tb.columns[j].width = Inches(wd)
        tb.cell(0, j).text = hname
    for i, x in enumerate(mrows, 1):
        for j, v in enumerate([x["ticker"], f"{x['mae']:.2f}", f"{x['mae_naive']:.2f}"]):
            tb.cell(i, j).text = v
    for r in range(5):
        for j in range(3):
            c = tb.cell(r, j)
            c.fill.solid()
            c.fill.fore_color.rgb = NAVY if r == 0 else (TINT if r % 2 else WHITE)
            for p in c.text_frame.paragraphs:
                for run in p.runs:
                    run.font.size, run.font.name, run.font.bold = Pt(14), BODY, r == 0
                    run.font.color.rgb = WHITE if r == 0 else INK
    box(s, 7.3, 4.4, 5.45, 2.2, fill=RGBColor(0xFF, 0xF4, 0xDC))
    text(s, 7.5, 4.5, 5.1, 2.0, [("Honest reading", {"size": 17, "bold": True, "color": NAVY, "after": 4}),
                                 ("Next-day accuracy is close to 50% and price error matches the naive baseline. Daily "
                                  "moves are mostly noise, so the forecast is one of four factors, not the answer.",
                                  {"size": 14})])
    footer(s, n)
    s.notes_slide.notes_text_frame.text = (
        "All numbers come from models/*_metrics.json. R² is about 0.97–0.995 for both model and naive baseline, "
        "so it is not evidence of skill. TCS.NS and RELIANCE.NS beat always-up slightly; AAPL and MSFT do not.")

    # 16 Testing -------------------------------------------------------------
    s = new_slide(); n += 1
    title(s, "Testing and verification")
    box(s, 0.6, 1.6, 3.6, 4.95, fill=NAVY)
    text(s, 0.6, 2.1, 3.6, 1.6, str(n_pass), size=72, bold=True, color=AMBER, align=PP_ALIGN.CENTER, font=HEAD)
    text(s, 0.8, 3.75, 3.2, 1.6, ["automated tests pass", ("offline-safe: no internet needed", {"size": 14, "color": RGBColor(0xC8, 0xD2, 0xE6)})],
         size=18, color=WHITE, align=PP_ALIGN.CENTER)
    checks = [("Unit tests", "RSI in 0–100 · Bollinger order · chronological split · no leakage · engine BUY/HOLD/SELL · portfolio math"),
              ("App tests", "Streamlit AppTest runs app.py headless: 5 tabs, disclaimer, invalid ticker, history saved"),
              ("End-to-end", "AAPL, MSFT, TCS.NS, RELIANCE.NS, an invalid ticker, and auto-training of a new ticker"),
              ("Offline", "Network cut via a dead proxy: stored CSV used and the user is told"),
              ("UI + install", "Playwright clicks every tab for 2 tickers · launcher tested · fresh unzip install")]
    for i, (h, b) in enumerate(checks):
        y = 1.6 + i * 1.0
        badge(s, 4.6, y + 0.12, str(i + 1))
        text(s, 5.35, y, 7.4, 0.42, h, size=16, bold=True, color=NAVY)
        text(s, 5.35, y + 0.4, 7.4, 0.55, b, size=13, color=INK)
    footer(s, n)
    s.notes_slide.notes_text_frame.text = f"pytest at build time: {test_summary}."

    # 17 Advantages vs limitations ------------------------------------------
    s = new_slide(); n += 1
    title(s, "Advantages and limitations")
    box(s, 0.6, 1.5, 5.95, 4.3, fill=RGBColor(0xE8, 0xF6, 0xEC))
    text(s, 0.9, 1.65, 5.4, 4.9, [("Advantages", {"size": 21, "bold": True, "color": GOOD, "font": HEAD, "after": 10}),
                                  *bullets(["Explains every signal in plain English", "Four independent kinds of evidence",
                                            "Honest metrics against baselines, no leakage", "Works offline from stored data",
                                            "US and Indian markets, any Yahoo ticker", "One-click install, tested, documented"], size=18, after=12)])
    box(s, 6.8, 1.5, 5.95, 4.3, fill=RGBColor(0xFD, 0xEE, 0xEE))
    text(s, 7.1, 1.65, 5.4, 4.9, [("Limitations", {"size": 21, "bold": True, "color": BAD, "font": HEAD, "after": 10}),
                                  *bullets(["Next-day forecasts ≈ naive baselines", "Engine weights not backtested",
                                            "VADER is not finance-specific", "Yahoo data: personal use only, may be delayed",
                                            "No fees, taxes, dividends or FX", "Not financial advice"], size=18, after=12)])
    footer(s, n)
    s.notes_slide.notes_text_frame.text = "Limitations are stated in the app's About tab, README and report."

    # 18 Future scope + conclusion + Q&A ------------------------------------
    s = new_slide(dark=True); n += 1
    title(s, "Future scope and conclusion", dark=True)
    fut = ["Walk-forward backtest to calibrate weights", "Finance-specific sentiment (Loughran–McDonald, FinBERT)",
           "SHAP explanations per prediction", "Longer horizons (5–20 days)", "Licensed real-time data, alerts"]
    for i, f in enumerate(fut):
        badge(s, 0.7, 1.6 + i * 0.82, str(i + 1), fill=AMBER, color=NAVY)
        text(s, 1.45, 1.58 + i * 0.82, 5.3, 0.6, f, size=16, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
    box(s, 7.1, 1.55, 5.65, 3.0, fill=NAVY2)
    text(s, 7.4, 1.7, 5.1, 2.8, [("Conclusion", {"size": 21, "bold": True, "color": AMBER, "font": HEAD, "after": 10}),
                                 ("StockVision AI turns a ticker into a transparent, multi-factor recommendation, and "
                                  "reports its model accuracy honestly. Its contribution over the base paper is "
                                  "explainable decision support, not accuracy claims.",
                                  {"size": 16, "color": WHITE})])
    text(s, 7.1, 5.0, 5.65, 1.0, "Questions?", size=40, bold=True, color=WHITE, font=HEAD, align=PP_ALIGN.CENTER)
    footer(s, n, dark=True)
    s.notes_slide.notes_text_frame.text = "Close with the main message, then open the floor for questions."

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.core_properties.title = "StockVision AI"
    prs.core_properties.author = "[Presenter name]"
    prs.save(OUT)
    print("wrote", OUT, "slides:", n, "| tests:", test_summary)


if __name__ == "__main__":
    main()
