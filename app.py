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
import universe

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


@st.cache_data(ttl=3600, show_spinner=False)
def cached_resolve(query: str) -> tuple[str, list[dict[str, str]]]:
    return data_mod.resolve_symbol(query)


def run_and_store(query: str, period: str, save: bool) -> None:
    """Find the stock the user typed, analyze it, keep the result (and optionally save it to history)."""
    st.session_state.pop("error", None)
    try:
        ticker, matches = cached_resolve(query)
        st.session_state["matches"] = [m for m in matches if m["symbol"] != ticker][:5]
        with st.spinner(f"Analyzing {ticker} – fetching prices, running the model, reading the news..."):
            res = cached_analysis(ticker, period)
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
        st.session_state["error"] = ("error", f"Something went wrong while analyzing {query}: {exc}")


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
            "Stock name or ticker", key="ticker_box", placeholder="e.g. Apple, Infosys, HDFC Bank, TSLA",
            help="Type a company name (Apple, Tata Motors, HDFC Bank) or a ticker (AAPL, TCS.NS). "
                 "Indian NSE tickers end in .NS.",
        )
        period = st.selectbox("Chart period", config.PERIOD_OPTIONS, index=config.PERIOD_OPTIONS.index("1y"))
        go_btn = st.form_submit_button("🔍 Analyze", type="primary", width="stretch")
    st.caption("Quick picks")
    qcols = st.columns(2)
    for i, t in enumerate(config.SAMPLE_TICKERS):
        qcols[i % 2].button(t, key=f"q_{t}", width="stretch", on_click=_pick, args=(t,))

quick = st.session_state.pop("pending", None)
if quick:
    run_and_store(quick, period, save=True)
elif go_btn:
    run_and_store(ticker_in, period, save=True)
elif "result" not in st.session_state and "error" not in st.session_state:
    # First visit: show a stored sample immediately so the app is never empty.
    run_and_store("AAPL", period, save=False)

# Drawn after the analysis has run, so the matches belong to the stock on screen.
_others = st.session_state.get("matches") or []
if _others:
    with st.sidebar:
        st.caption("Not the right company? Other matches")
        for m in _others:
            st.button(f"{m['symbol']} · {m['name'][:28]}", key=f"m_{m['symbol']}", width="stretch",
                      on_click=_pick, args=(m["symbol"],))

# --------------------------------------------------------------------------
# Header
# --------------------------------------------------------------------------
st.markdown('<div class="sv-title">StockVision AI</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sv-sub">AI-powered stock analytics: XGBoost prediction + technical indicators + '
    "news sentiment + risk, combined into an explainable BUY / HOLD / SELL signal.</div>",
    unsafe_allow_html=True,
)

if "error" in st.session_state:
    kind, msg = st.session_state["error"]
    (st.warning if kind == "warning" else st.error)(msg)

res: dict[str, Any] | None = st.session_state.get("result")
tabs = st.tabs(["📊 Analysis", "📋 Stock List", "💼 Portfolio", "🕑 History", "ℹ️ About"])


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
        st.info("Type a stock name or ticker in the sidebar and press **Analyze**.")


# --------------------------------------------------------------------------
# Tab 2 - Stock List (analyze many stocks at once)
# --------------------------------------------------------------------------
def split_list(text: str) -> list[str]:
    """Split 'Apple, Infosys; TSLA' or one-per-line input into unique, non-empty entries."""
    seen, out = set(), []
    for part in text.replace(";", ",").replace("\n", ",").split(","):
        p = " ".join(part.split())
        if p and p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return out


@st.cache_data(ttl=3600, show_spinner=False)
def cached_universe(name: str) -> tuple[pd.DataFrame, str | None]:
    return universe.get_universe(name)


def estimate_seconds(symbols: list[str], include_news: bool) -> float:
    """Rough run time, measured on NIFTY 50 (4 workers): a stock seen for the first time
    (download + new model) costs ~2.5 worker-seconds, a known one ~0.5 s, news adds ~1 s."""
    new = sum(1 for s in symbols if not (config.MODELS_DIR / f"{s.replace('^', '_')}_model.joblib").exists())
    total = 2.5 * new + 0.5 * (len(symbols) - new) + (1.0 * len(symbols) if include_news else 0.0)
    return total / max(1, config.LIST_WORKERS)


def fmt_duration(sec: float) -> str:
    sec = int(round(sec))
    if sec < 60:
        return f"{sec} s"
    if sec < 3600:
        return f"{sec // 60} min {sec % 60:02d} s"
    return f"{sec // 3600} h {(sec % 3600) // 60:02d} min"


with tabs[1]:
    st.markdown("#### Analyze many stocks at once")
    src = st.radio("Choose stocks", ["📚 Ready-made list", "✍️ Type my own list"], horizontal=True,
                   key="list_src", label_visibility="collapsed")
    items: list[str] = []
    resolve_names = True
    sector_of: dict[str, str] = {}
    if src.startswith("📚"):
        resolve_names = False
        uc1, uc2 = st.columns([2, 3])
        uname = uc1.selectbox("Stock list", universe.list_names(), key="list_universe",
                              help="Lists are downloaded from NSE India, Wikipedia (S&P 500) and Yahoo Finance "
                                   "screeners, and saved in data/universes/.")
        try:
            udf, unote = cached_universe(uname)
        except universe.UniverseError as exc:
            udf, unote = pd.DataFrame(columns=universe.COLUMNS), None
            st.error(str(exc))
        if unote:
            st.info(unote, icon="ℹ️")
        sectors = sorted(s for s in udf["sector"].unique() if s)
        chosen = uc2.multiselect("Filter by sector / industry (empty = all)", sectors, key="list_sectors",
                                 disabled=not sectors)
        if chosen:
            udf = udf[udf["sector"].isin(chosen)]
        items = udf["symbol"].tolist()
        sector_of = dict(zip(udf["symbol"], udf["sector"]))
        with st.expander(f"See the {len(udf)} stocks in this list"):
            st.dataframe(udf.rename(columns=str.title), hide_index=True, width="stretch", height=260)
    else:
        list_text = st.text_area(
            "Stocks", key="list_box", height=110, label_visibility="collapsed",
            placeholder="Apple, Microsoft, Tesla, Infosys, HDFC Bank, Reliance, TCS.NS",
            help="Company names or tickers, separated by commas or new lines.",
        )
        items = split_list(list_text or "")

    oc1, oc2 = st.columns([1, 2])
    news_on = oc1.toggle("Include news sentiment", value=len(items) <= 500, key="list_news",
                         help="Reading the news adds time to every stock. Without it, sentiment counts as neutral.")
    if len(items) > config.MAX_LIST_SIZE:
        st.info(f"The first {config.MAX_LIST_SIZE:,} stocks will be analyzed.")
        items = items[: config.MAX_LIST_SIZE]
    if items:
        # Typed names are only turned into tickers when the run starts, so assume they are all new.
        est = (estimate_seconds(items, news_on) if not resolve_names
               else len(items) * (3.0 + (1.0 if news_on else 0.0)) / config.LIST_WORKERS)
        oc2.caption(f"**{len(items):,} stocks** · estimated time about **{fmt_duration(est)}** "
                    f"({config.LIST_WORKERS} at a time). Stocks seen for the first time get their own AI model; "
                    "after that they are much faster. Results stay on screen if you stop or switch tabs.")
    run_list = st.button(f"📋 Analyze {len(items):,} stocks" if items else "📋 Analyze list", type="primary",
                         disabled=not items, key="list_run")

    if run_list and items:
        rows: list[dict[str, Any]] = []
        failed: list[tuple[str, str]] = []
        st.session_state["list_rows"], st.session_state["list_failed"] = rows, failed
        st.session_state["list_total"] = len(items)
        st.button("⏹ Stop", key="list_stop", help="Stops the run; the stocks finished so far stay in the table.")
        bar = st.progress(0.0, text="Starting...")
        live = st.empty()
        t0 = pd.Timestamp.now()
        for i, (item, row, err) in enumerate(
            pipeline.analyze_many(items, "1y", include_news=news_on, resolve=resolve_names), 1
        ):
            if row:
                if not any(r["Ticker"] == row["Ticker"] for r in rows):
                    row["Sector"] = sector_of.get(row["Ticker"], "")
                    rows.append(row)
            else:
                failed.append((item, err or "unknown error"))
            el = (pd.Timestamp.now() - t0).total_seconds()
            left = el / i * (len(items) - i)
            sig = pd.Series([r["Signal"] for r in rows]).value_counts() if rows else {}
            bar.progress(i / len(items), text=f"{i:,} / {len(items):,} done · about {fmt_duration(left)} left")
            live.caption(f"BUY {int(sig.get('BUY', 0))} · HOLD {int(sig.get('HOLD', 0))} · "
                         f"SELL {int(sig.get('SELL', 0))} · failed {len(failed)} · last: {item}")
        bar.empty()
        live.empty()

    rows = st.session_state.get("list_rows")
    if rows:
        ldf = pd.DataFrame(rows).sort_values("Score", ascending=False).reset_index(drop=True)
        total = st.session_state.get("list_total", len(ldf))
        done = len(ldf) + len(st.session_state.get("list_failed") or [])
        if done < total:
            st.warning(f"The run stopped after {done:,} of {total:,} stocks; the results so far are shown.")
        counts = ldf["Signal"].value_counts()
        k = st.columns(5)
        k[0].metric("Stocks analyzed", f"{len(ldf):,}")
        k[1].metric("BUY", int(counts.get("BUY", 0)))
        k[2].metric("HOLD", int(counts.get("HOLD", 0)))
        k[3].metric("SELL", int(counts.get("SELL", 0)))
        k[4].metric("Could not analyze", len(st.session_state.get("list_failed") or []))

        fc1, fc2, fc3 = st.columns([2, 2, 1.2])
        show_sig = fc1.multiselect("Show signals", ["BUY", "HOLD", "SELL"], default=["BUY", "HOLD", "SELL"],
                                   key="list_show_sig")
        show_risk = fc2.multiselect("Show risk levels", ["Low", "Medium", "High"],
                                    default=["Low", "Medium", "High"], key="list_show_risk")
        min_conf = fc3.number_input("Min. confidence %", 0, 100, 0, step=5, key="list_min_conf")
        view = ldf[ldf["Signal"].isin(show_sig) & ldf["Risk"].isin(show_risk) & (ldf["Confidence %"] >= min_conf)]
        if "Sector" in view and not view["Sector"].astype(bool).any():
            view = view.drop(columns=["Sector"])

        def _color_signal(v: str) -> str:
            c = SIGNAL_COLORS.get(v)
            return f"color: white; background-color: {c}; font-weight: 650" if c else ""

        styled = view.style.map(_color_signal, subset=["Signal"]).format(
            {"Price": "{:,.2f}", "Predicted next close": "{:,.2f}", "Expected change %": "{:+.2f}%",
             "P(up) %": "{:.1f}%", "Score": "{:+.2f}", "Confidence %": "{:.0f}%", "RSI": "{:.0f}"}, na_rep="–")
        st.caption(f"Showing {len(view):,} of {len(ldf):,} · ranked from the strongest BUY to the strongest SELL "
                   "· click a column header to sort")
        st.dataframe(styled, hide_index=True, width="stretch", height=min(38 + 35 * len(view), 640))
        st.download_button("⬇️ Download all results as CSV", ldf.to_csv(index=False).encode("utf-8"),
                           file_name="stockvision_list.csv", mime="text/csv")
        if len(view):
            pc1, pc2 = st.columns([3, 1])
            names_by = dict(zip(view["Ticker"], view["Stock"]))
            pick = pc1.selectbox("Open the full analysis of", view["Ticker"].tolist(), key="list_open",
                                 format_func=lambda t: f"{t} – {names_by.get(t, '')}")
            pc2.button("Open in Analysis tab", on_click=_pick, args=(pick,), width="stretch",
                       help="Loads this stock in the Analysis tab (click the 📊 Analysis tab to see it).")
    failed_list = st.session_state.get("list_failed") or []
    if failed_list:
        with st.expander(f"⚠️ {len(failed_list)} stock(s) could not be analyzed"):
            st.dataframe(pd.DataFrame(failed_list, columns=["Stock", "Reason"]), hide_index=True, width="stretch")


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
- Next-day stock moves are mostly noise; the model's test accuracy is close to simple baselines.
- The decision-engine weights and thresholds are sensible defaults, **not** optimised or back-tested for profit.
- VADER is a general-purpose sentiment lexicon and can misread financial headlines; news coverage varies by stock.
- Yahoo Finance data can be delayed, revised or unavailable; it is licensed for personal, non-commercial use.
- No transaction costs, taxes, dividends or currency conversion are modelled.

"""
    )
    st.divider()
    st.markdown("### Data sources")
    if config.DATA_SOURCES_MD.exists():
        st.markdown(config.DATA_SOURCES_MD.read_text(encoding="utf-8").replace("# Data Sources", "", 1))
    else:
        st.caption("data/DATA_SOURCES.md not found.")

st.divider()
st.caption(f"StockVision AI · {config.DATA_NOTE}")
