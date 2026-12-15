"""News sentiment module (VADER).

Headlines come from Yahoo Finance via ``yfinance`` (primary) and Google News RSS
(fallback). Each headline is classified with VADER's compound score:
``>= 0.05`` Positive, ``<= -0.05`` Negative, otherwise Neutral.
The public function :func:`analyze_sentiment` never raises.
"""
from __future__ import annotations

import logging
import time
import urllib.parse
from datetime import datetime, timezone
from typing import Any

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

import config

logger = logging.getLogger(__name__)
_analyzer = SentimentIntensityAnalyzer()

LABELS = ("Positive", "Neutral", "Negative")


def label_for(score: float) -> str:
    """Map a VADER compound score to Positive / Negative / Neutral."""
    if score >= config.SENTIMENT_POS_THRESHOLD:
        return "Positive"
    if score <= config.SENTIMENT_NEG_THRESHOLD:
        return "Negative"
    return "Neutral"


def score_text(text: str) -> float:
    """VADER compound score in [-1, 1] for a piece of text."""
    return float(_analyzer.polarity_scores(text or "")["compound"])


def _parse_yf_item(item: dict[str, Any]) -> dict[str, Any] | None:
    """Normalise one yfinance news item (supports the old flat and new nested formats)."""
    c = item.get("content") if isinstance(item.get("content"), dict) else item
    title = (c.get("title") or "").strip()
    if not title:
        return None
    provider = c.get("provider")
    publisher = provider.get("displayName") if isinstance(provider, dict) else (c.get("publisher") or "")
    link = ""
    for key in ("canonicalUrl", "clickThroughUrl"):
        if isinstance(c.get(key), dict) and c[key].get("url"):
            link = c[key]["url"]
            break
    link = link or c.get("link") or ""
    published = c.get("pubDate") or ""
    if not published and c.get("providerPublishTime"):
        try:
            published = datetime.fromtimestamp(int(c["providerPublishTime"]), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            published = ""
    tickers = []
    fin = c.get("finance") if isinstance(c.get("finance"), dict) else {}
    for st in fin.get("stockTickers") or []:
        if isinstance(st, dict) and st.get("symbol"):
            tickers.append(str(st["symbol"]).upper())
    return {"title": title, "publisher": publisher or "", "link": link, "published": str(published), "_tickers": tickers}


def _keywords(ticker: str, company: str | None) -> list[str]:
    """Words that indicate a headline is about this company (ticker base, company's first word)."""
    words = [ticker.upper().split(".")[0].lower()]
    if company and company.upper() != ticker.upper():
        first = company.replace(",", " ").split()[0].lower()
        if len(first) > 2:
            words.append(first)
    return words


def _yahoo_news(ticker: str, n: int, company: str | None = None) -> list[dict[str, Any]]:
    import yfinance as yf

    items = yf.Ticker(ticker).news or []
    out = [p for p in (_parse_yf_item(i) for i in items) if p]
    t = ticker.upper()
    base = t.split(".")[0]
    kws = _keywords(ticker, company)

    # Rank: title names the company > tagged with the ticker by Yahoo > untagged > other tickers.
    def rank(p: dict[str, Any]) -> int:
        tags = [x.split(".")[0] for x in p.pop("_tickers", [])]
        if any(k in p["title"].lower() for k in kws):
            return 0
        if base in tags:
            return 1
        return 2 if not tags else 3
    out = sorted(out, key=rank)  # sorted() is stable: keeps recency order within a rank
    return out[:n]


def _google_news(query: str, n: int, india: bool = False) -> list[dict[str, Any]]:
    import feedparser
    import requests

    region = "hl=en-IN&gl=IN&ceid=IN:en" if india else "hl=en-US&gl=US&ceid=US:en"
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&{region}"
    resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0 (StockVisionAI)"})
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    out = []
    for e in feed.entries[:n]:
        title = (e.get("title") or "").strip()
        src = e.get("source", {}).get("title", "") if isinstance(e.get("source"), dict) else ""
        if src and title.endswith(f" - {src}"):
            title = title[: -len(src) - 3]
        if title:
            out.append({"title": title, "publisher": src, "link": e.get("link", ""), "published": e.get("published", "")})
    return out


def get_news(ticker: str, n: int = config.NEWS_COUNT, company: str | None = None) -> tuple[list[dict[str, Any]], str]:
    """Fetch up to ``n`` recent headlines. Returns ``(headlines, source_name)``; never raises."""
    items: list[dict[str, Any]] = []
    sources: list[str] = []
    try:
        items = _yahoo_news(ticker, n, company)
        if items:
            sources.append("Yahoo Finance")
    except Exception as exc:
        logger.info("Yahoo news failed for %s: %s", ticker, exc)
    if len(items) < n:  # fallback / top-up from Google News RSS
        base = ticker.split(".")[0]
        queries = [f"{company} stock"] if company and company != ticker else []
        queries.append(f"{base} stock")
        india = ticker.upper().endswith((".NS", ".BO"))
        for attempt, query in enumerate(queries):
            try:
                if attempt:
                    time.sleep(1.0)  # Google News occasionally rate-limits (HTTP 429)
                seen = {i["title"].lower() for i in items}
                extra = [g for g in _google_news(query, n, india=india) if g["title"].lower() not in seen]
                if extra:
                    items = items + extra[: n - len(items)]
                    sources.append("Google News RSS")
                break
            except Exception as exc:
                logger.info("Google News failed for %s (%s): %s", ticker, query, exc)
    return items, (" + ".join(sources) if sources else "none")


def summarize(headlines: list[dict[str, Any]]) -> dict[str, Any]:
    """Score a list of headline dicts (must have ``title``) and aggregate the result."""
    scored = []
    for h in headlines:
        s = score_text(h.get("title", ""))
        scored.append({**h, "score": round(s, 4), "label": label_for(s)})
    counts = {lab: sum(1 for h in scored if h["label"] == lab) for lab in LABELS}
    avg = float(sum(h["score"] for h in scored) / len(scored)) if scored else 0.0
    return {
        "overall": label_for(avg) if scored else "Neutral",
        "average_score": round(avg, 4),
        "counts": counts,
        "headlines": scored,
        "n": len(scored),
    }


def analyze_sentiment(
    ticker: str,
    n: int = config.NEWS_COUNT,
    company: str | None = None,
    headlines: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Fetch (unless ``headlines`` given) and score news for ``ticker``. Never raises.

    Returns a dict with ``overall`` label, ``average_score``, ``counts`` per label,
    per-headline ``headlines`` (title, publisher, link, published, score, label),
    ``source`` and a ``note`` (non-empty when no news was found).
    """
    try:
        source = "provided"
        if headlines is None:
            headlines, source = get_news(ticker, n, company)
        res = summarize(headlines)
        res["source"] = source
        res["note"] = "" if headlines else (
            "No recent news could be retrieved (no internet connection or no coverage); sentiment treated as Neutral."
        )
        return res
    except Exception as exc:  # absolutely never crash the app
        logger.warning("Sentiment analysis failed for %s: %s", ticker, exc)
        return {
            "overall": "Neutral", "average_score": 0.0, "counts": {lab: 0 for lab in LABELS},
            "headlines": [], "n": 0, "source": "none",
            "note": "News sentiment unavailable right now; treated as Neutral.",
        }
