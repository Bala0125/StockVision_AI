# How StockVision AI Works: Step by Step

This file explains in plain words what happens inside StockVision AI, from the moment you type a
stock name to the moment you see **BUY / HOLD / SELL**.

---

## Part 1: How to use it (5 steps)

1. **Start the app.** Double-click `run.bat` (Windows) or run `./run.sh` (Mac/Linux).
   The first start installs everything it needs, which takes a few minutes. After that it starts in seconds.
   Your browser opens the app at `http://localhost:8501`.
2. **Type a stock** in the box on the left. You can type it either way:
   - by **company name**: `Apple`, `Tesla`, `Infosys`, `HDFC Bank`, `Tata Motors`, `Reliance`
   - by **ticker**: `AAPL`, `MSFT`, `TSLA`, `TCS.NS`, `RELIANCE.NS`
3. **Press 🔍 Analyze.** In a few seconds you see the recommendation card, the predicted price,
   the charts, the news and the risk.
4. **Wrong company?** If a name matches more than one company, the left panel shows
   **"Not the right company? Other matches"**. Click the one you want.
5. **Many stocks at once:** open the **📋 Stock List** tab. Either
   - pick a **ready-made list** (26 lists: NIFTY 50, NIFTY 500, NIFTY Bank / IT / Pharma / Auto and other
     sectors, **all ~2,400 NSE stocks**, the S&P 500, and today's most active / top gainers / top losers in the US), or
   - **type your own list**, for example `Apple, Microsoft, Infosys, Reliance, HDFC Bank`.

   Press **Analyze**. The app runs 4 stocks at a time and shows the time left. You get one table ranked
   from the strongest BUY to the strongest SELL, which you can filter by signal, risk and confidence,
   download as a CSV file, or open any stock in full. **⏹ Stop** keeps the results finished so far.

---

## Part 2: What happens inside (8 steps)

```
You type "hdfc bank"
      │
      ▼
 1. Find the stock ───────── data.py  (Yahoo Finance search → HDFCBANK.NS)
      ▼
 2. Get price history ────── data.py  (10 years of daily prices, saved as a CSV)
      ▼
 3. Calculate indicators ─── indicators.py  (RSI, MACD, Bollinger Bands, averages)
      ▼
 4. AI prediction ────────── model.py  (XGBoost: tomorrow's price + chance of going up)
      ▼
 5. Read the news ────────── sentiment.py  (15 headlines → Positive / Neutral / Negative)
      ▼
 6. Measure risk ─────────── risk.py  (volatility, biggest fall, beta → Low / Medium / High)
      ▼
 7. Make the decision ────── engine.py  (combine 4 scores → BUY / HOLD / SELL + reasons)
      ▼
 8. Show and save ────────── app.py + portfolio.py  (dashboard + history database)
```

### Step 1: Find the stock (`data.py`)
- If you typed a ticker with an exchange ending (`TCS.NS`) or a stock already stored, it is used directly.
- Otherwise the app asks **Yahoo Finance search** for the name. `apple` becomes `AAPL`, `hdfc bank`
  becomes `HDFCBANK.NS`, `tesla` becomes `TSLA`. The best match is used and the others are offered as buttons.
- If nothing matches, you see a friendly message: *"No stock found for '...'"*.

### Step 2: Get the price history (`data.py`)
- Downloads up to **10 years of daily prices** (Open, High, Low, Close, Volume) from Yahoo Finance.
- Cleans the data: removes duplicates and empty rows and sorts by date.
- Saves it in `data/historical/<TICKER>.csv`. If you analyze the same stock again within 12 hours,
  the saved copy is used, which is faster.
- **No internet?** The app uses the saved copy and shows a small notice.

### Step 3: Calculate the technical indicators (`indicators.py`)
| Indicator | What it tells you |
|---|---|
| **RSI (14 days)** | Below 30 the stock may be "oversold" (cheap); above 70 it may be "overbought" (expensive) |
| **MACD (12, 26, 9)** | Whether the price momentum is getting stronger or weaker |
| **Bollinger Bands (20, 2)** | Whether the price is near the top or the bottom of its normal range |
| **SMA 20 / 50, EMA 12 / 26** | The trend: is the price above or below its average? |

### Step 4: The AI prediction (`model.py`)
- One **XGBoost** model is trained for each stock. A new stock gets its own model automatically the
  first time, in about 5–10 seconds. The model is saved in `models/`.
- Training uses the **older 80%** of the history. The **newest 20%** is kept hidden and used only to
  test the model fairly, like an exam the model has never seen.
- It predicts two things:
  1. **tomorrow's closing price**, and
  2. **the probability that the price goes up**.

### Step 5: Read the news (`sentiment.py`)
- Collects about **15 recent headlines** from Yahoo Finance and Google News.
- Each headline gets a mood score with **VADER**, a sentiment tool:
  score ≥ +0.05 means **Positive**, ≤ −0.05 means **Negative**, anything in between is **Neutral**.
- The average of all headlines gives the overall news mood.

### Step 6: Measure the risk (`risk.py`)
- **Volatility**: how much the price jumps around in a year.
- **Maximum drawdown**: the biggest fall from a peak in the last year.
- **Beta**: how strongly the stock moves compared with the market (S&P 500 for US stocks, NIFTY 50 for Indian stocks).
- These give **Low / Medium / High** risk. The app always picks the safer (higher) level.

### Step 7: Make the decision (`engine.py`)
Each of the 4 factors becomes a score from **−1 (bad)** to **+1 (good)**. Then:

| Factor | Weight |
|---|---|
| AI model | 35% |
| Technical indicators | 30% |
| News sentiment | 20% |
| Risk | 15% |

**Final score** = sum of (factor score × weight)

- Score **≥ +0.15** → **BUY** (green)
- Score **≤ −0.15** → **SELL** (red)
- In between → **HOLD** (amber)

**Confidence** shows how far the score is past the line and how many factors agree.
Every factor also writes a sentence for the **"Why?"** box, so you always see the reason behind the signal.

Example (real result for Tesla):
> Recommendation: **HOLD**. Predicted trend is flat. RSI shows a favorable condition. MACD indicates
> negative momentum. News sentiment is positive. Risk is high.

### Step 8: Show and save (`app.py`, `portfolio.py`)
- `app.py` draws the dashboard: the signal card, charts, news and risk.
- Every analysis is saved in the database (`database/stockvision.db`).
- The next trading day, the **🕑 History** tab fills in the real closing price, so you can see whether
  the earlier prediction was right.
- The **💼 Portfolio** tab tracks the stocks you own: value, profit/loss and allocation.

---

## Part 3: The five tabs

| Tab | What you see |
|---|---|
| 📊 **Analysis** | Signal card, price, predicted price, reasons, charts, news, risk for one stock |
| 📋 **Stock List** | Whole lists (NIFTY 50 … all NSE stocks, S&P 500, US screeners) or your own list, in one ranked table with filters and CSV download |
| 💼 **Portfolio** | Your holdings with live value and profit/loss |
| 🕑 **History** | Past analyses checked against what really happened |
| ℹ️ **About** | Method, limits and data sources |

---

## Part 4: Files in the project

| File | Job |
|---|---|
| `app.py` | The screen you see (Streamlit dashboard) |
| `pipeline.py` | Runs steps 2–7 in order for one stock |
| `data.py` | Finds stocks by name, downloads and saves prices |
| `universe.py` | Downloads the ready-made stock lists (NSE India, S&P 500, Yahoo screeners) |
| `indicators.py` | RSI, MACD, Bollinger Bands, moving averages |
| `model.py` | Trains and runs the XGBoost model |
| `sentiment.py` | News headlines and their mood |
| `risk.py` | Volatility, drawdown, beta |
| `engine.py` | Combines everything into BUY / HOLD / SELL |
| `portfolio.py` | Database for portfolio and history |
| `config.py` | All settings (weights, thresholds, periods) in one place |
| `run.bat` / `run.sh` / `launch.py` | One-click start |
| `tests/` | 84 automatic checks (`python -m pytest`) |

---

## Part 5: Good to know

- Predicting tomorrow's price is hard for any system. The model's test accuracy is close to simple rules
  such as "tomorrow = today", which is why the AI is only **one of four** factors, not the whole answer.
- Prices come from Yahoo Finance and may be delayed by about 15 minutes.
- Indian NSE tickers end in **.NS**, and BSE tickers end in **.BO**. When you type the company name, the
  app finds the ending for you.
- **How long does a big list take?** Measured: NIFTY 50 for the first time (44 new models, with news) took
  36 seconds; the same 50 again took 6 seconds. All ~2,400 NSE stocks the first time take roughly 30–40
  minutes; after that, much less. Turning news off makes it faster.
- To analyze more stocks at the same time, raise `LIST_WORKERS` in `config.py` (Yahoo may slow you down above ~8).
- To change how strict BUY / SELL is, edit `BUY_THRESHOLD`, `SELL_THRESHOLD` and `ENGINE_WEIGHTS` in `config.py`.
