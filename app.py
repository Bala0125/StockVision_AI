"""StockVision AI - Streamlit dashboard.

Run with:  streamlit run app.py   (or double-click run.bat / run.sh)
"""
from __future__ import annotations

import logging
import math
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
import data as data_mod
import model as model_mod
import pipeline
import portfolio

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger("stockvision.app")

# --------------------------------------------------------------------------
# Visual constants (validated categorical slots + reserved status colours)
# --------------------------------------------------------------------------
BLUE, ORANGE, AQUA, VIOLET = "#257de0", "#f47230", "#00b894", "#6a4ce2"
GOOD, BAD, WARN, NEUTRAL = "#008a17", "#d93a3b", "#c98a00", "#8a8f98"
GRID, TEXT2 = "#e6e8eb", "#5f6670"
SIGNAL_COLORS = {"BUY": GOOD, "SELL": BAD, "HOLD": WARN}
SENT_COLORS = {"Positive": GOOD, "Negative": BAD, "Neutral": NEUTRAL}
RISK_COLORS = {"Low": GOOD, "Medium": WARN, "High": BAD}

st.set_page_config(page_title="StockVision AI", page_icon="📈", layout="wide")

st.markdown(
    """
<style>
.block-container {padding-top: 3rem;}
[data-testid="stMetricValue"] {font-size: 1.55rem;}
.sv-title {font-size: 2.0rem; font-weight: 750; margin-bottom: 0; letter-spacing: -0.5px;}
.sv-sub {color: #5f6670; margin-top: 0.1rem;}
.sv-disclaimer {background: #fff7e6; border: 1px solid #f2d39b; color: #7a5200; padding: 0.45rem 0.8rem;
                border-radius: 8px; font-size: 0.88rem; margin: 0.4rem 0 0.8rem 0;}
.sv-card {border-radius: 14px; padding: 1.1rem 1.3rem; color: white; height: 100%;}
.sv-card .lbl {font-size: 0.85rem; opacity: 0.9; text-transform: uppercase; letter-spacing: 1px;}
.sv-card .sig {font-size: 3.0rem; font-weight: 800; line-height: 1.1;}
.sv-card .meta {font-size: 0.95rem; opacity: 0.95;}
.sv-badge {display: inline-block; padding: 2px 10px; border-radius: 999px; color: white; font-size: 0.78rem;
           font-weight: 650; margin-right: 6px;}
.sv-news {padding: 0.45rem 0; border-bottom: 1px solid #eceef1; font-size: 0.92rem;}
.sv-news small {color: #5f6670;}
.sv-panel {border: 1px solid #e6e8eb; border-radius: 12px; padding: 0.9rem 1.1rem; background: #fbfcfd;}
</style>
""",
    unsafe_allow_html=True,
)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def currency_symbol(cur: str | None) -> str:
    return {"USD": "$", "INR": "₹", "EUR": "€", "GBP": "£", "JPY": "¥"}.get((cur or "").upper(), "")


def fmt_money(x: float | None, sym: str = "") -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "–"
    return f"{sym}{x:,.2f}"


def fmt_volume(v: float | None) -> str:
    if v is None or not math.isfinite(v):
        return "–"
    for unit, div in (("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if abs(v) >= div:
            return f"{v / div:.2f}{unit}"
    return f"{v:,.0f}"


def badge(text: str, color: str) -> str:
    return f'<span class="sv-badge" style="background:{color}">{text}</span>'


def style_fig(fig: go.Figure, height: int = 360, title: str | None = None) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=40 if title else 10, b=60 if title else 10),
        title=dict(text=title, font=dict(size=15)) if title else None,
        plot_bgcolor="white", paper_bgcolor="white", hovermode="x unified",
        legend=(dict(orientation="h", yanchor="top", y=-0.12, xanchor="left", x=0) if title
                else dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0)),
        font=dict(color="#191919"),
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


@st.cache_data(ttl=900, show_spinner=False)
def cached_analysis(ticker: str, period: str) -> dict[str, Any]:
    """Run the pipeline without saving (saving happens once per button press)."""
    return pipeline.run_analysis(ticker, period, save=False)


@st.cache_data(ttl=600, show_spinner=False)
def cached_price(ticker: str) -> tuple[float | None, str]:
    return portfolio.current_price(ticker)


def run_and_store(ticker: str, period: str, save: bool) -> None:
    """Run an analysis, store it in session state and (optionally) in history."""
    st.session_state.pop("error", None)
    try:
        with st.spinner(f"Analyzing {ticker.upper()} – fetching data, running the model, reading the news..."):
            res = cached_analysis(data_mod.normalize_ticker(ticker), period)
        st.session_state["result"] = res
        if save:
            try:
                portfolio.save_analysis(res)
            except Exception as exc:
                logger.warning("History save failed: %s", exc)
    except data_mod.InvalidTickerError as exc:
        st.session_state.pop("result", None)  # don't leave another ticker's result on screen
        st.session_state["error"] = ("warning", str(exc))
    except (data_mod.StockDataError, model_mod.ModelError) as exc:
        st.session_state["error"] = ("error", str(exc))
    except Exception as exc:  # never crash the UI
        logger.exception("Unexpected analysis failure")
        st.session_state["error"] = ("error", f"Something went wrong while analyzing {ticker}: {exc}")


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
def _pick(t: str) -> None:
    """Quick-pick callback: runs before the rerun, so it may set the text box's state."""
    st.session_state["ticker_box"] = t
    st.session_state["pending"] = t


st.session_state.setdefault("ticker_box", "AAPL")

with st.sidebar:
    st.markdown("## 📈 StockVision AI")
    st.caption("Explainable multi-factor stock signals")
    with st.form("analyze_form", border=False):
        ticker_in = st.text_input(
            "Ticker symbol", key="ticker_box",
            help="US: AAPL, MSFT ... India (NSE): add .NS, e.g. TCS.NS, RELIANCE.NS",
        )
        period = st.selectbox("Chart period", config.PERIOD_OPTIONS, index=config.PERIOD_OPTIONS.index("1y"))
        go_btn = st.form_submit_button("🔍 Analyze", type="primary", width="stretch")
    st.caption("Quick picks")
    qcols = st.columns(2)
    for i, t in enumerate(config.SAMPLE_TICKERS):
        qcols[i % 2].button(t, key=f"q_{t}", width="stretch", on_click=_pick, args=(t,))
    st.divider()
    st.caption(config.DISCLAIMER)

quick = st.session_state.pop("pending", None)
if quick:
    run_and_store(quick, period, save=True)
elif go_btn:
    run_and_store(ticker_in, period, save=True)
elif "result" not in st.session_state and "error" not in st.session_state:
    # First visit: show a stored sample immediately so the app is never empty.
    run_and_store("AAPL", period, save=False)

# --------------------------------------------------------------------------
# Header
# --------------------------------------------------------------------------
st.markdown('<div class="sv-title">StockVision AI</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sv-sub">AI-powered stock analytics: XGBoost prediction + technical indicators + '
    "news sentiment + risk, combined into an explainable BUY / HOLD / SELL signal.</div>",
    unsafe_allow_html=True,
)
st.markdown(f'<div class="sv-disclaimer">⚠️ <b>{config.DISCLAIMER}</b> Signals are generated by a '
            "statistical model and simple rules; past performance does not predict future results.</div>",
            unsafe_allow_html=True)

if "error" in st.session_state:
    kind, msg = st.session_state["error"]
    (st.warning if kind == "warning" else st.error)(msg)

res: dict[str, Any] | None = st.session_state.get("result")
tabs = st.tabs(["📊 Analysis", "🤖 Model Performance", "💼 Portfolio", "🕑 History", "ℹ️ About"])


# --------------------------------------------------------------------------
# Tab 1 - Analysis
# --------------------------------------------------------------------------
def render_analysis(r: dict[str, Any]) -> None:
    info, pred, dec = r["info"], r["prediction"], r["decision"]
    sent, rsk, df = r["sentiment"], r["risk"], r["display_df"]
    sym = currency_symbol(info.get("currency"))

    st.subheader(f"{info.get('name', r['ticker'])} ({r['ticker']})")
    for n in r["notices"]:
        st.info(n, icon="ℹ️")

    # ---- signal card + key numbers
    c1, c2 = st.columns([1, 2.6])
    color = SIGNAL_COLORS[dec["signal"]]
    with c1:
        st.markdown(
            f"""<div class="sv-card" style="background:{color}">
            <div class="lbl">Recommendation</div><div class="sig">{dec['signal']}</div>
            <div class="meta">Score {dec['score']:+.2f} (BUY ≥ {config.BUY_THRESHOLD:+.2f}, SELL ≤ {config.SELL_THRESHOLD:+.2f})<br>
            Confidence {dec['confidence']}%</div></div>""",
            unsafe_allow_html=True,
        )
    with c2:
        price = info.get("price", pred["last_close"])
        prev = info.get("previous_close")
        delta = f"{(price / prev - 1) * 100:+.2f}%" if prev else None
        m = st.columns(5)
        m[0].metric("Current price", fmt_money(price, sym), delta)
        m[1].metric("Open", fmt_money(info.get("open"), sym))
        m[2].metric("Day high", fmt_money(info.get("high"), sym))
        m[3].metric("Day low", fmt_money(info.get("low"), sym))
        m[4].metric("Volume", fmt_volume(info.get("volume")))
        m2 = st.columns(5)
        m2[0].metric("Predicted next close", fmt_money(pred["predicted_price"], sym), f"{pred['change_pct']:+.2f}%")
        p_up = pred["probability_up"]
        trend = "FLAT" if abs(p_up - 0.5) < 0.02 else pred["direction"]
        m2[1].metric("Model trend", trend, f"P(up) {p_up:.1%}", delta_color="off",
                     help="FLAT when the model's probability of a rise is within 2 points of 50%.")
        m2[2].metric("Previous close", fmt_money(prev, sym))
        m2[3].metric("Last data", pd.Timestamp(pred["as_of"]).strftime("%d %b %Y"))
        src = {"download": "Downloaded", "stored": "Cached", "stored_fallback": "Offline copy"}
        m2[4].metric("Price history", src.get(r["data_source"], "Stored"),
                     help="Downloaded now from Yahoo Finance, re-used from a download made in the last 12 hours, "
                          "or read from data/historical because Yahoo could not be reached.")
        if info.get("source") == "stored":
            st.caption("Price details come from the last stored trading day (live quote unavailable).")

    st.markdown(f"**{dec['summary']}**")
    with st.expander("Why? – full explanation per factor", expanded=True):
        md = []
        for line in dec["reasons"]:
            md.append(("    - " if line.startswith("  -") else "- ") + line.strip().lstrip("- "))
        st.markdown("\n".join(md))

    # ---- factor contributions (diverging bars, one axis)
    f = dec["factors"]
    names = {"model": "XGBoost model", "technical": "Technical indicators", "sentiment": "News sentiment", "risk": "Risk"}
    fc = pd.DataFrame(
        [{"factor": names[k], "score": v["score"], "weight": v["weight"], "contribution": v["contribution"]} for k, v in f.items()]
    )
    fig = go.Figure(go.Bar(
        x=fc["contribution"], y=fc["factor"], orientation="h",
        marker=dict(color=[GOOD if v >= 0 else BAD for v in fc["contribution"]], cornerradius=4),
        customdata=fc[["score", "weight"]].values,
        hovertemplate="%{y}<br>factor score %{customdata[0]:+.2f} × weight %{customdata[1]:.2f}"
                      " = %{x:+.3f}<extra></extra>",
        text=[f"{v:+.3f}" for v in fc["contribution"]], textposition="outside",
    ))
    fig.add_vline(x=0, line_color=TEXT2, line_width=1)
    style_fig(fig, 230, "How each factor moved the score (weight × factor score)")
    fig.update_layout(hovermode="closest")
    lim = max(0.12, fc["contribution"].abs().max() * 1.4)
    fig.update_xaxes(range=[-lim, lim], zeroline=False, gridcolor=GRID, showgrid=True)
    st.plotly_chart(fig, width="stretch")

    # ---- price chart
    st.markdown("#### Price, Bollinger Bands and moving averages")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df.index, y=df["BB_Upper"], name="Bollinger upper", line=dict(color="#b8c4d6", width=1)))
    fig.add_trace(go.Scatter(x=df.index, y=df["BB_Lower"], name="Bollinger lower", line=dict(color="#b8c4d6", width=1),
                             fill="tonexty", fillcolor="rgba(37,125,224,0.06)"))
    fig.add_trace(go.Candlestick(
        x=df.index, open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], name="Price",
        increasing=dict(line=dict(color=GOOD), fillcolor=GOOD), decreasing=dict(line=dict(color=BAD), fillcolor=BAD),
    ))
    fig.add_trace(go.Scatter(x=df.index, y=df[f"SMA_{config.SMA_SHORT}"], name=f"SMA {config.SMA_SHORT}", line=dict(color=BLUE, width=2)))
    fig.add_trace(go.Scatter(x=df.index, y=df[f"SMA_{config.SMA_LONG}"], name=f"SMA {config.SMA_LONG}", line=dict(color=ORANGE, width=2)))
    style_fig(fig, 470)
    fig.update_layout(xaxis_rangeslider_visible=False)
    fig.update_yaxes(title_text=f"Price {sym}")
    st.plotly_chart(fig, width="stretch")

    cr, cm = st.columns(2)
    with cr:
        fig = go.Figure(go.Scatter(x=df.index, y=df["RSI"], name="RSI (14)", line=dict(color=VIOLET, width=2)))
        fig.add_hrect(y0=config.RSI_OVERBOUGHT, y1=100, fillcolor=BAD, opacity=0.07, line_width=0)
        fig.add_hrect(y0=0, y1=config.RSI_OVERSOLD, fillcolor=GOOD, opacity=0.07, line_width=0)
        fig.add_hline(y=config.RSI_OVERBOUGHT, line_dash="dot", line_color=BAD, annotation_text="Overbought 70")
        fig.add_hline(y=config.RSI_OVERSOLD, line_dash="dot", line_color=GOOD, annotation_text="Oversold 30")
        style_fig(fig, 300, "RSI (14)")
        fig.update_yaxes(range=[0, 100])
        st.plotly_chart(fig, width="stretch")
    with cm:
        fig = go.Figure()
        fig.add_trace(go.Bar(x=df.index, y=df["MACD_Hist"], name="Histogram",
                             marker_color=[GOOD if v >= 0 else BAD for v in df["MACD_Hist"].fillna(0)], opacity=0.55))
        fig.add_trace(go.Scatter(x=df.index, y=df["MACD"], name="MACD", line=dict(color=BLUE, width=2)))
        fig.add_trace(go.Scatter(x=df.index, y=df["MACD_Signal"], name="Signal", line=dict(color=ORANGE, width=2)))
        style_fig(fig, 300, "MACD (12, 26, 9)")
        st.plotly_chart(fig, width="stretch")

    # ---- news + risk
    cn, ck = st.columns([1.7, 1])
    with cn:
        st.markdown(
            f"#### News sentiment &nbsp; {badge(sent['overall'], SENT_COLORS[sent['overall']])}"
            f"<small style='color:{TEXT2}'>avg score {sent['average_score']:+.2f} · {sent['n']} headlines · "
            f"source: {sent['source']}</small>",
            unsafe_allow_html=True,
        )
        if sent.get("note"):
            st.caption(sent["note"])
        cnt = sent["counts"]
        st.markdown(
            badge(f"{cnt['Positive']} positive", GOOD) + badge(f"{cnt['Neutral']} neutral", NEUTRAL)
            + badge(f"{cnt['Negative']} negative", BAD), unsafe_allow_html=True,
        )
        html = []
        for h in sent["headlines"]:
            title = h["title"].replace("<", "&lt;")
            link = f'<a href="{h["link"]}" target="_blank">{title}</a>' if h.get("link") else title
            meta = " · ".join(x for x in [h.get("publisher", ""), str(h.get("published", ""))[:16]] if x)
            html.append(f'<div class="sv-news">{badge(h["label"], SENT_COLORS[h["label"]])}{link}'
                        f'<br><small>{meta} · VADER {h["score"]:+.2f}</small></div>')
        st.markdown("".join(html) or "_No headlines._", unsafe_allow_html=True)
    with ck:
        st.markdown(f"#### Risk &nbsp; {badge(rsk['level'] + ' risk', RISK_COLORS[rsk['level']])}", unsafe_allow_html=True)
        st.metric("Annualised volatility", f"{rsk['volatility']:.1%}")
        st.markdown(badge(rsk["volatility_level"], RISK_COLORS[rsk["volatility_level"]]), unsafe_allow_html=True)
        st.metric("Max drawdown (1 year)", f"{rsk['max_drawdown']:.1%}")
        st.markdown(badge(rsk["drawdown_level"], RISK_COLORS[rsk["drawdown_level"]]), unsafe_allow_html=True)
        if rsk.get("beta") is not None:
            st.metric(f"Beta vs {rsk['benchmark']}", f"{rsk['beta']:.2f}")
        elif rsk.get("note"):
            st.caption(rsk["note"])
        st.caption(
            f"Low ≤ {config.VOL_LOW_MAX:.0%} vol / {config.DD_LOW_MAX:.0%} drawdown; High > "
            f"{config.VOL_MEDIUM_MAX:.0%} / {config.DD_MEDIUM_MAX:.0%}. Overall = the higher of the two."
        )


with tabs[0]:
    if res:
        render_analysis(res)
    else:
        st.info("Enter a ticker in the sidebar and press **Analyze**.")


# --------------------------------------------------------------------------
# Tab 2 - Model performance
# --------------------------------------------------------------------------
def available_models() -> list[str]:
    return sorted(p.name.replace("_metrics.json", "") for p in config.MODELS_DIR.glob("*_metrics.json"))


with tabs[1]:
    models_av = available_models()
    if not models_av:
        st.info("No trained models yet. Analyze a ticker to train one.")
    else:
        default = res["ticker"] if res and res["ticker"] in models_av else models_av[0]
        # Follow the most recently analyzed ticker, but let the user pick another one afterwards.
        if st.session_state.get("perf_follow") != default or st.session_state.get("perf_ticker") not in models_av:
            st.session_state["perf_ticker"] = default
            st.session_state["perf_follow"] = default
        mt = st.selectbox("Model for ticker", models_av, key="perf_ticker")
        m = model_mod.load_metrics(mt)
        reg, clf = m["regression"], m["classification"]
        st.caption(
            f"Trained {m['trained_at_utc']} · {m['n_rows']} trading days · chronological split: "
            f"train {m['train_period'][0]} → {m['train_period'][1]} ({m['n_train_fit']} + {m['n_valid']} early-stopping rows), "
            f"**test {m['test_period'][0]} → {m['test_period'][1]} ({m['n_test']} days, never seen in training)**."
        )
        k = st.columns(4)
        k[0].metric("Direction accuracy", f"{clf['model']['accuracy']:.1%}",
                    f"{(clf['model']['accuracy'] - clf['always_up']['accuracy']) * 100:+.1f} pts vs always-up", delta_color="off")
        k[1].metric("F1 (up days)", f"{clf['model']['f1']:.3f}")
        k[2].metric("Price MAE", f"{reg['model']['MAE']:.2f}",
                    f"{(reg['model']['MAE'] / reg['naive_yesterday_price']['MAE'] - 1) * 100:+.1f}% vs naive", delta_color="off")
        k[3].metric("Price R²", f"{reg['model']['R2']:.4f}")

        better_mae = reg["model"]["MAE"] < reg["naive_yesterday_price"]["MAE"]
        better_acc = clf["model"]["accuracy"] > clf["always_up"]["accuracy"]
        st.info(
            "**Honest reading:** next-day prices are dominated by noise. "
            f"On the test period the model's price error is {'slightly lower' if better_mae else 'not lower'} than simply "
            f"assuming tomorrow = today, and its up/down accuracy is {'above' if better_acc else 'not above'} the "
            "'always predict up' baseline. That is why the model is only one of four factors in the decision engine "
            "rather than the whole answer. A high R² for prices is expected even for the naive baseline, because "
            "tomorrow's price is close to today's.",
            icon="🔎",
        )

        rows = [
            ("MAE (price)", reg["model"]["MAE"], reg["naive_yesterday_price"]["MAE"], "Naive: tomorrow = today"),
            ("RMSE (price)", reg["model"]["RMSE"], reg["naive_yesterday_price"]["RMSE"], "Naive: tomorrow = today"),
            ("R² (price)", reg["model"]["R2"], reg["naive_yesterday_price"]["R2"], "Naive: tomorrow = today"),
            ("MAPE % (price)", reg["model"]["MAPE_pct"], reg["naive_yesterday_price"]["MAPE_pct"], "Naive: tomorrow = today"),
            ("Accuracy (direction)", clf["model"]["accuracy"], clf["always_up"]["accuracy"], "Always predict UP"),
            ("Precision (up)", clf["model"]["precision"], clf["always_up"]["precision"], "Always predict UP"),
            ("Recall (up)", clf["model"]["recall"], clf["always_up"]["recall"], "Always predict UP"),
            ("F1 (up)", clf["model"]["f1"], clf["always_up"]["f1"], "Always predict UP"),
        ]
        st.markdown("#### Test-set metrics vs naive baselines")
        st.dataframe(
            pd.DataFrame(rows, columns=["Metric", "XGBoost", "Baseline", "Baseline used"]).style.format(
                {"XGBoost": "{:.4f}", "Baseline": "{:.4f}"}),
            hide_index=True, width="stretch",
        )

        preds = model_mod.load_test_predictions(mt)
        if preds is not None:
            # Predicted/actual refer to the next trading day after 'Date'.
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=preds["Date"], y=preds["Actual_next_close"], name="Actual next-day close",
                                     line=dict(color=BLUE, width=2)))
            fig.add_trace(go.Scatter(x=preds["Date"], y=preds["Predicted_next_close"], name="Predicted next-day close",
                                     line=dict(color=ORANGE, width=2, dash="dot")))
            style_fig(fig, 380, "Actual vs predicted next-day close (test period)")
            st.plotly_chart(fig, width="stretch")

        c1, c2 = st.columns(2)
        with c1:
            fi = pd.DataFrame(m["feature_importance"]).sort_values("classifier", ascending=True).tail(12)
            fig = go.Figure(go.Bar(x=fi["classifier"], y=fi["feature"], orientation="h",
                                   marker=dict(color=BLUE, cornerradius=4),
                                   hovertemplate="%{y}: %{x:.3f}<extra></extra>"))
            style_fig(fig, 420, "Top features (direction model, gain importance)")
            fig.update_layout(hovermode="closest")
            st.plotly_chart(fig, width="stretch")
        with c2:
            cmx = clf["model"]["confusion_matrix"]
            labels = ["Down", "Up"]
            fig = go.Figure(go.Heatmap(
                z=cmx, x=[f"Predicted {l}" for l in labels], y=[f"Actual {l}" for l in labels],
                colorscale=[[0, "#eef4fc"], [1, "#1f63b5"]], showscale=False,
                text=cmx, texttemplate="%{text}", textfont=dict(size=20),
                hovertemplate="%{y} / %{x}: %{z} days<extra></extra>",
            ))
            style_fig(fig, 420, "Confusion matrix (test period)")
            fig.update_layout(hovermode="closest")
            fig.update_yaxes(autorange="reversed")
            st.plotly_chart(fig, width="stretch")
        with st.expander("All saved model metrics (JSON)"):
            st.json({k: v for k, v in m.items() if k != "feature_importance"})


# --------------------------------------------------------------------------
# Tab 3 - Portfolio
# --------------------------------------------------------------------------
with tabs[2]:
    st.markdown("#### Add a holding")
    with st.form("add_holding", clear_on_submit=True):
        a1, a2, a3, a4 = st.columns([1.2, 1, 1, 1])
        h_t = a1.text_input("Ticker", placeholder="e.g. AAPL or TCS.NS")
        h_q = a2.number_input("Quantity", min_value=0.0, value=1.0, step=1.0, format="%.4f")
        h_p = a3.number_input("Buy price (per share)", min_value=0.0, value=100.0, step=1.0, format="%.2f")
        h_d = a4.date_input("Buy date", value=pd.Timestamp.today().date(), max_value=pd.Timestamp.today().date())
        if st.form_submit_button("➕ Add holding", type="primary"):
            try:
                portfolio.add_holding(h_t, h_q, h_p, h_d)
                cached_price.clear()
                st.success(f"Added {h_q:g} × {h_t.strip().upper()} at {h_p:,.2f}.")
            except portfolio.PortfolioError as exc:
                st.warning(str(exc))
            except Exception as exc:
                st.error(f"Could not add holding: {exc}")

    table, totals = portfolio.portfolio_summary(price_fn=cached_price)
    if table.empty:
        st.info("Your portfolio is empty. Add a holding above to track value, profit/loss and allocation.")
    else:
        for cur, tot in totals.items():
            csym = currency_symbol(cur)
            t = st.columns(4)
            t[0].metric(f"Total cost ({cur})", f"{csym}{tot['cost']:,.2f}")
            t[1].metric(f"Current value ({cur})", f"{csym}{tot['value']:,.2f}")
            sign = "+" if tot["pl"] >= 0 else "−"
            t[2].metric(f"Profit / loss ({cur})", f"{sign}{csym}{abs(tot['pl']):,.2f}", f"{tot['return_pct']:+.2f}%")
            t[3].metric(f"Holdings ({cur})", f"{int((table['currency'] == cur).sum())}")
        st.caption("Totals are shown per currency (no FX conversion). Prices are live quotes when available, "
                   "otherwise the last stored close.")
        show = table.rename(columns={
            "id": "ID", "ticker": "Ticker", "currency": "Currency", "quantity": "Qty", "buy_price": "Buy price", "buy_date": "Buy date",
            "current_price": "Current price", "price_source": "Price source", "cost": "Cost", "value": "Value",
            "pl": "P/L", "return_pct": "Return %", "allocation_pct": "Allocation %"})

        def _pl_color(v: float) -> str:
            return f"color: {GOOD}" if v > 0 else f"color: {BAD}" if v < 0 else ""

        st.dataframe(
            show.style.format({"Qty": "{:,.4g}", "Buy price": "{:,.2f}", "Current price": "{:,.2f}", "Cost": "{:,.2f}",
                               "Value": "{:,.2f}", "P/L": "{:+,.2f}", "Return %": "{:+.2f}%", "Allocation %": "{:.1f}%"})
            .map(_pl_color, subset=["P/L", "Return %"]),
            hide_index=True, width="stretch",
        )
        alloc = table.groupby(["currency", "ticker"], as_index=False)["value"].sum()
        alloc["pct"] = alloc["value"] / alloc.groupby("currency")["value"].transform("sum") * 100
        alloc = alloc.sort_values(["currency", "pct"], ascending=[False, True])
        alloc["label"] = alloc["ticker"] + " (" + alloc["currency"] + ")"
        fig = go.Figure(go.Bar(x=alloc["pct"], y=alloc["label"], orientation="h",
                               marker=dict(color=BLUE, cornerradius=4),
                               text=[f"{p:.1f}%" for p in alloc["pct"]], textposition="outside",
                               hovertemplate="%{y}: %{x:.1f}% of the value held in this currency<extra></extra>"))
        style_fig(fig, 120 + 45 * len(alloc), "Allocation by current value (within each currency)")
        fig.update_layout(hovermode="closest")
        fig.update_xaxes(range=[0, 115], ticksuffix="%")
        st.plotly_chart(fig, width="stretch")

        r1, r2 = st.columns([1, 3])
        rid = r1.selectbox("Remove holding (ID)", table["id"].tolist(),
                           format_func=lambda i: f"{i} – {table.set_index('id').loc[i, 'ticker']}")
        if r2.button("🗑️ Remove selected holding"):
            portfolio.remove_holding(rid)
            st.rerun()


# --------------------------------------------------------------------------
# Tab 4 - History
# --------------------------------------------------------------------------
with tabs[3]:
    st.markdown("#### Past analyses")
    st.caption("Every analysis you run is saved. Once the next trading day has closed, its actual price is filled "
               "in so you can see whether the earlier prediction was right.")
    if "actuals_checked" not in st.session_state:
        try:
            portfolio.update_actuals()
        except Exception as exc:
            logger.warning("update_actuals failed: %s", exc)
        st.session_state["actuals_checked"] = True
    if st.button("🔄 Check for actual prices now"):
        n = portfolio.update_actuals()
        st.success(f"Updated {n} past analyses with actual prices.")
    hist = portfolio.get_history()
    if hist.empty:
        st.info("No analyses yet. Press **Analyze** in the sidebar.")
    else:
        tick_filter = st.multiselect("Filter tickers", sorted(hist["ticker"].unique()))
        if tick_filter:
            hist = hist[hist["ticker"].isin(tick_filter)]
        done = hist.dropna(subset=["actual_price"])
        s = st.columns(4)
        s[0].metric("Analyses saved", len(hist))
        s[1].metric("With actual price known", len(done))
        s[2].metric("Direction correct", f"{done['direction_correct'].mean():.0%}" if len(done) else "pending")
        s[3].metric("Mean abs. price error", f"{done['abs_error_pct'].mean():.2f}%" if len(done) else "pending")
        view = hist[["analyzed_at", "ticker", "as_of_date", "signal", "score", "confidence", "last_close",
                     "predicted_price", "predicted_direction", "actual_date", "actual_price", "direction_correct",
                     "abs_error_pct", "risk", "sentiment"]].copy()
        view["direction_correct"] = view["direction_correct"].map({1: "✅ yes", 0: "❌ no"}).fillna("⏳ pending")
        view["actual_date"] = view["actual_date"].fillna("–")
        # Pre-format as text: Streamlit shows numeric NaN as "None" even with a Styler na_rep.
        for col, fmt in (("actual_price", "{:,.2f}"), ("abs_error_pct", "{:.2f}")):
            view[col] = [fmt.format(v) if pd.notna(v) else "–" for v in pd.to_numeric(view[col], errors="coerce")]
        st.dataframe(
            view.rename(columns={
                "analyzed_at": "Analyzed at", "ticker": "Ticker", "as_of_date": "Data as of", "signal": "Signal",
                "score": "Score", "confidence": "Conf. %", "last_close": "Close then", "predicted_price": "Predicted",
                "predicted_direction": "Pred. dir.", "actual_date": "Actual date", "actual_price": "Actual",
                "direction_correct": "Direction right?", "abs_error_pct": "Abs error %", "risk": "Risk",
                "sentiment": "Sentiment"}).style.format(
                {"Score": "{:+.3f}", "Close then": "{:,.2f}", "Predicted": "{:,.2f}"}, na_rep="–"),
            hide_index=True, width="stretch",
        )
        if len(done):
            d = done.sort_values("as_of_date")
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=d["actual_date"], y=d["actual_price"], mode="markers+lines", name="Actual",
                                     marker=dict(size=9, color=BLUE), line=dict(color=BLUE, width=2)))
            fig.add_trace(go.Scatter(x=d["actual_date"], y=d["predicted_price"], mode="markers", name="Predicted",
                                     marker=dict(size=9, color=ORANGE, symbol="diamond")))
            style_fig(fig, 340, "Predicted vs actual price for checked analyses")
            st.plotly_chart(fig, width="stretch")
        else:
            st.caption("Actual prices appear here after the next trading day closes.")
        st.download_button("⬇️ Download history (CSV)", hist.to_csv(index=False).encode("utf-8"),
                           "stockvision_history.csv", "text/csv")


# --------------------------------------------------------------------------
# Tab 5 - About
# --------------------------------------------------------------------------
with tabs[4]:
    w = config.ENGINE_WEIGHTS
    st.markdown(
        f"""
### How StockVision AI works
1. **Data** – daily prices from Yahoo Finance (via `yfinance`), stored in `data/historical/` and reused when offline.
2. **Technical indicators** – RSI(14), MACD(12,26,9), Bollinger Bands(20,2), SMA 20/50, EMA 12/26, returns, volatility.
3. **XGBoost model** – trained per ticker on up to 10 years with a strict chronological 80/20 split
   (no shuffling; early stopping on a slice at the end of the training data). It predicts the next-day close
   (via the next-day return) and the probability that the price goes up.
4. **News sentiment** – up to {config.NEWS_COUNT} recent headlines (Yahoo Finance, Google News RSS fallback) scored with
   VADER: ≥ 0.05 Positive, ≤ −0.05 Negative, otherwise Neutral.
5. **Risk** – annualised volatility and 1-year maximum drawdown → Low / Medium / High; beta vs S&P 500 or NIFTY 50.
6. **Decision engine** – each factor becomes a score in [−1, 1]; weighted sum
   (model {w['model']:.0%}, technical {w['technical']:.0%}, sentiment {w['sentiment']:.0%}, risk {w['risk']:.0%});
   BUY if ≥ {config.BUY_THRESHOLD:+.2f}, SELL if ≤ {config.SELL_THRESHOLD:+.2f}, otherwise HOLD. Every factor
   produces a plain-English reason.

### Limitations
- Next-day stock moves are mostly noise; the model's test accuracy is close to simple baselines (see *Model Performance*).
- The decision-engine weights and thresholds are sensible defaults, **not** optimised or back-tested for profit.
- VADER is a general-purpose sentiment lexicon and can misread financial headlines; news coverage varies by stock.
- Yahoo Finance data can be delayed, revised or unavailable; it is licensed for personal, non-commercial use.
- No transaction costs, taxes, dividends or currency conversion are modelled.

**{config.DISCLAIMER}**
"""
    )
    st.divider()
    st.markdown("### Data sources")
    if config.DATA_SOURCES_MD.exists():
        st.markdown(config.DATA_SOURCES_MD.read_text(encoding="utf-8").replace("# Data Sources", "", 1))
    else:
        st.caption("data/DATA_SOURCES.md not found.")

st.divider()
st.caption(f"StockVision AI · {config.DISCLAIMER}")
