# StockVision AI

**AI-Powered Stock Market Analytics and Decision Support System**

Type a company name (Apple, Infosys, HDFC Bank, ...) or a ticker (AAPL, TCS.NS, ...), or a whole list of them, and StockVision AI returns a **BUY / HOLD / SELL**
signal with a plain-English explanation of *why*. Four independent factors feed it:

1. an **XGBoost** model (next-day price and probability of a rise),
2. **technical indicators** (RSI, MACD, Bollinger Bands, moving averages),
3. **news sentiment** (VADER on recent headlines: Positive / Negative / Neutral),
4. **risk analysis** (volatility and drawdown: Low / Medium / High, plus beta).

> Example output (real run on AAPL, 2026-12-15):
> *"Recommendation: HOLD. Predicted trend is flat. RSI shows a favorable condition. MACD indicates
> negative momentum. News sentiment is neutral. Risk is moderate."*

---

## Features

| Area | What you get |
|---|---|
| Analysis | Live/stored price details, predicted next close and trend, candlestick chart with Bollinger Bands and SMA 20/50, RSI and MACD charts, news with sentiment badges, risk badge, large signal card with per-factor reasons and a factor-contribution chart |
| Stock List | Analyze whole lists in parallel: 26 ready-made lists (NIFTY 50 … NIFTY 500, sector indices, all ~2,400 NSE stocks, S&P 500, live US screeners, your portfolio) or your own typed list; ranked table with filters, progress/time estimate, stop button and CSV export |
| Portfolio | Add/remove holdings, current value, profit/loss, return %, allocation (totals per currency) |
| History | Every analysis is saved; once the next trading day closes the actual price is filled in and the earlier prediction is checked |
| About | Methodology, limitations, and the full data-source documentation |
| Offline mode | If Yahoo Finance is unreachable, the app uses the CSVs in `data/historical/` and tells you so |
| Search by name | Type a company name; Yahoo Finance search finds the ticker, and other matches are offered in the sidebar |
| New tickers | Any Yahoo ticker works; a model is trained automatically on first use (a few seconds) |

## Architecture

```mermaid
flowchart LR
    U[User: ticker] --> APP[app.py<br/>Streamlit UI]
    APP --> PIPE[pipeline.py]
    PIPE --> DATA[data.py<br/>yfinance + CSV cache]
    DATA <--> CSV[(data/historical/*.csv<br/>DATA_SOURCES.md)]
    PIPE --> IND[indicators.py<br/>RSI, MACD, BB, SMA, EMA]
    PIPE --> MOD[model.py<br/>XGBoost reg + clf]
    MOD <--> MDIR[(models/*.joblib<br/>*_metrics.json)]
    PIPE --> SEN[sentiment.py<br/>Yahoo news / Google News RSS + VADER]
    PIPE --> RISK[risk.py<br/>volatility, drawdown, beta]
    IND --> ENG[engine.py<br/>Multi-Factor Decision Engine]
    MOD --> ENG
    SEN --> ENG
    RISK --> ENG
    ENG --> APP
    APP <--> DB[(database/stockvision.db<br/>holdings, analysis_history)]
    PORT[portfolio.py] <--> DB
    APP --> PORT
```

ASCII version:

```
 ticker ─► app.py (Streamlit) ─► pipeline.py
                                   ├─ data.py ───────► data/historical/*.csv (+ DATA_SOURCES.md)
                                   ├─ indicators.py ─┐
                                   ├─ model.py ──────┤ (models/*.joblib)
                                   ├─ sentiment.py ──┼─► engine.py ─► BUY / HOLD / SELL + reasons
                                   └─ risk.py ───────┘
            portfolio.py ◄──────► database/stockvision.db (holdings, analysis_history)
```

## Folder structure

```
StockVision_AI/
  app.py            Streamlit dashboard (5 tabs)
  pipeline.py       end-to-end analysis used by the app, CLI and tests
  config.py         all paths (relative), thresholds and weights
  data.py           download / clean / store / fall back; writes DATA_SOURCES.md
  indicators.py     RSI, MACD, Bollinger Bands, SMA, EMA, returns, volatility (pandas/numpy)
  model.py          XGBoost training, evaluation, saving, prediction
  sentiment.py      news fetching + VADER scoring
  risk.py           volatility, max drawdown, beta
  engine.py         explainable multi-factor decision engine
  portfolio.py      SQLite holdings + analysis history
  launch.py         starts the app on a free port and opens the browser
  run.bat / run.sh  one-click launchers (Windows / macOS + Linux)
  data/historical/  stored daily prices (AAPL, MSFT, TCS.NS, RELIANCE.NS, ^GSPC, ^NSEI)
  data/DATA_SOURCES.md, data/data_manifest.json   data provenance (auto-generated)
  database/stockvision.db   SQLite database (demo holdings + analysis history)
  models/           pre-trained models + metrics for the 4 sample tickers
  tests/            pytest suite (offline-safe)
  tools/            scripts to rebuild screenshots, report, deck, demo DB, metrics table
  deliverables/     report (PDF), presentation (PPTX), screenshots/
  README.md, USER_GUIDE.md, LICENSE.txt, PROGRESS.md, requirements.txt, requirements-dev.txt
```

## Install and run

You need **Python 3.10 or newer** (tested with 3.12) and an internet connection for the first
install. After that the app also works offline with the stored data.

### Windows
1. Install Python from <https://www.python.org/downloads/> and tick **"Add python.exe to PATH"**.
2. Unzip `StockVision_AI_Project.zip`.
3. Double-click **`run.bat`** inside the `StockVision_AI` folder.

### macOS / Linux
1. Install Python 3.10+ (macOS: python.org installer or `brew install python`;
   Ubuntu/Debian: `sudo apt install python3 python3-venv`).
2. Unzip the project, open a terminal in the `StockVision_AI` folder and run:
   ```bash
   chmod +x run.sh   # only needed once
   ./run.sh
   ```

The first start creates a virtual environment in `venv/` and installs the packages (a few minutes).
Later starts take seconds. The browser opens automatically at `http://localhost:8501` (or the next
free port). Close the terminal window to stop the app.

### Manual start (developers)
```bash
python -m venv venv
venv\Scripts\activate          # Windows   (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
streamlit run app.py
```

### Tests
```bash
venv\Scripts\python -m pytest -q        # macOS/Linux: venv/bin/python -m pytest -q
```
The suite (75 tests) needs no internet: downloads are mocked and stored CSVs are used.

### Command-line report
```bash
venv\Scripts\python pipeline.py AAPL TCS.NS
```

## How the decision engine works

Each factor becomes a score between −1 (bearish) and +1 (bullish):

| Factor | Weight | How the score is computed |
|---|---|---|
| XGBoost model | 0.35 | ½ × (P(up) − 0.5) / 0.10 + ½ × (predicted % change) / 1%, each clipped to ±1 |
| Technical | 0.30 | mean of four sub-scores: RSI (30 → +1, 70 → −1), MACD vs signal line and histogram direction, Bollinger %B (lower band +1, upper band −1), SMA 20/50 trend |
| Sentiment | 0.20 | average VADER compound score / 0.30 (clipped), scaled down if fewer than 5 headlines |
| Risk | 0.15 | Low +0.5, Medium 0, High −0.8 |

`score = Σ weight × factor score`. **BUY if score ≥ +0.15, SELL if score ≤ −0.15, otherwise HOLD.**
Confidence combines how far the score is past the threshold and how many factors agree.
Every factor also produces a sentence explaining its contribution. All weights and thresholds are in
`config.py`.

## Model and honest results

* Data: up to 10 years of daily prices per ticker.
* Features: RSI, normalised MACD/signal/histogram, Bollinger %B and width, price/SMA and SMA/SMA ratios,
  EMA ratio, daily return and 5 lags, 5- and 10-day returns, volatility, volume change, volume ratio,
  high-low range, open-close change.
* Targets: next-day close (learned as next-day return, then converted to a price) and next-day direction.
* **Strict chronological split:** first 80 % train (its last 15 % used only for early stopping), last
  20 % test; no shuffling; scaler fit on training rows only.

Real test-set results of the shipped models (trained 2026-12-15; numbers from `models/*_metrics.json`,
regenerate with `python tools/metrics_table.py`). Baselines in brackets: *naive* = tomorrow's price
equals today's; *always-up* = always predict a rise.

| Ticker | Test period (days) | MAE (naive) | RMSE (naive) | R² (naive) | Accuracy (always-up) | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|---|
| AAPL | 2024-12-26 to 2026-12-14 (493) | 3.23 (3.21) | 4.60 (4.60) | 0.9900 (0.9901) | 48.9% (51.3%) | 0.506 | 0.162 | 0.246 |
| MSFT | 2024-12-26 to 2026-12-14 (493) | 5.75 (5.73) | 8.32 (8.30) | 0.9753 (0.9754) | 49.5% (50.7%) | 0.502 | 0.480 | 0.491 |
| TCS.NS | 2024-11-12 to 2026-12-14 (476) | 33.57 (33.14) | 46.45 (46.23) | 0.9950 (0.9951) | 46.2% (43.7%) | 0.405 | 0.490 | 0.443 |
| RELIANCE.NS | 2024-11-12 to 2026-12-14 (476) | 13.43 (13.34) | 18.40 (18.40) | 0.9665 (0.9665) | 50.2% (49.4%) | 0.495 | 0.460 | 0.477 |

**What this means:** the model does *not* beat the naive baselines in a meaningful way. Next-day
moves of large, liquid stocks are close to unpredictable from past prices alone, which is consistent with
the efficient-market literature. The high R² comes from tomorrow's price being close to today's,
and the naive baseline gets the same R². This is why the ML prediction is only one of four factors,
and why the product's value lies in **explainable, multi-factor decision support**, not forecasting accuracy.

## Data sources and licensing

All historical data was downloaded from **Yahoo Finance via the open-source `yfinance` library**.
Full provenance for every file (ticker, company, exchange, method, date range, rows, columns,
download time) is in [`data/DATA_SOURCES.md`](data/DATA_SOURCES.md) and `data/data_manifest.json`,
both regenerated automatically on every download. News comes from Yahoo Finance (via yfinance) and
Google News RSS. Benchmarks: ^GSPC (S&P 500) and ^NSEI (NIFTY 50).

> **Yahoo Finance data is for personal, non-commercial use.** If you use or redistribute this product
> commercially, connect it to a **licensed market-data provider** and review the terms of every
> data and news source.

## Limitations

* Next-day predictions are close to naive baselines (see the table above). Do not treat them as forecasts.
* Engine weights and thresholds are reasonable defaults. They have **not** been optimised or backtested
  for trading performance.
* VADER is a general-purpose lexicon and can mislabel financial headlines (e.g. a legal loss scored Positive).
  News coverage differs by stock, and Yahoo sometimes tags loosely related stories.
* Yahoo data can be delayed, revised or briefly unavailable. If the app runs during market hours,
  the last bar is intraday.
* Portfolio totals are per currency. There is no FX conversion, and dividends, fees and taxes are not modelled.
* Models are retrained only for new tickers. To refresh a shipped model, delete its files in
  `models/` (it retrains on the next analysis) or run `python model.py`.

## Important note

StockVision AI is a decision-support tool. Its signals come from a statistical model and simple rules,
and it does not know your personal finances, so use them alongside your own research.

## License

See [`LICENSE.txt`](LICENSE.txt).
