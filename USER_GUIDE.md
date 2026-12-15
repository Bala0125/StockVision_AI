# StockVision AI – User Guide

This guide is for non-technical users. No programming is needed.

> ⚠️ **For educational purposes only. Not financial advice.**

---

## 1. Install (one time)

1. **Install Python** (free):
   - Windows: go to <https://www.python.org/downloads/>, download the installer, and on the first
     screen **tick "Add python.exe to PATH"** before clicking *Install Now*.
   - Mac: download the macOS installer from the same page and run it.
   - Linux (Ubuntu/Debian): `sudo apt install python3 python3-venv`
2. **Unzip** `StockVision_AI_Project.zip` anywhere, e.g. your Desktop or Documents.

## 2. Start the app

- **Windows:** open the `StockVision_AI` folder and double-click **`run.bat`**.
- **Mac / Linux:** open Terminal in the `StockVision_AI` folder and type `./run.sh`
  (first time only: `chmod +x run.sh`).

The first start takes a few minutes because it downloads the required components. A black window
shows progress. Your web browser then opens StockVision AI automatically. Keep the black window open
while you use the app, and close it when you are done.

## 3. Using the app

### Sidebar
- **Ticker symbol** – the stock's code. US stocks: `AAPL`, `MSFT`, `GOOGL`.
  Indian NSE stocks: add `.NS`, e.g. `TCS.NS`, `RELIANCE.NS`, `INFY.NS`.
- **Chart period** – how much history the charts show (1 year by default).
- **Analyze** – runs the analysis. **Quick picks** run a sample stock with one click.

### Tab 1 – Analysis
- The coloured **recommendation card**: green BUY, amber HOLD, red SELL, with a score and confidence.
- Price details: current price, open, high, low, volume, and the **predicted next close**.
- **Why?** lists the reason from every factor (model, RSI, MACD, Bollinger Bands, moving averages,
  news, risk). The bar chart shows how much each factor pushed the score up (green) or down (red).
- Charts: candlesticks with Bollinger Bands and moving averages, RSI, MACD.
- **News sentiment**: recent headlines, each marked Positive / Neutral / Negative.
- **Risk**: volatility, maximum drawdown and beta, summarised as Low / Medium / High.

### Tab 2 – Model Performance
How well the AI model did on the most recent ~2 years of data it never saw during training,
compared with simple "rule of thumb" baselines. The results are reported honestly: next-day moves
are very hard to predict, and the model is roughly as good as the baselines.

### Tab 3 – Portfolio
Add stocks you own (ticker, quantity, buy price, buy date) to see current value, profit/loss and
allocation. Totals are shown separately for each currency (USD, INR, ...). The app ships with **four
demo holdings** (bought on 2025-01-02 at that day's real closing prices). Remove them with
*Remove selected holding*.

### Tab 4 – History
Every analysis you run is saved here. After the next trading day closes, the app fills in the
**actual price** and shows whether the predicted direction was right. Press *Check for actual prices
now* to update, or *Download history (CSV)* to export.

### Tab 5 – About
How the system works, its limitations, and where all the data comes from.

## 4. Troubleshooting

| Problem | What to do |
|---|---|
| "Python 3.10 or newer was not found" | Install Python (step 1). On Windows, re-run the installer, choose *Modify*, and make sure "Add to PATH" is ticked. |
| Package installation failed | Check the internet connection and double-click `run.bat` again. Company networks sometimes block downloads; try another network. |
| Browser does not open | Open your browser and go to `http://localhost:8501` (the black window shows the exact address). |
| "No data found for ..." | The ticker is wrong. Indian stocks need `.NS` (NSE) or `.BO` (BSE). |
| Blue note "showing stored data" | You are offline or Yahoo Finance is unavailable. The app is using saved data, so this is safe. |
| "No recent news could be retrieved" | Offline, or no news found. Sentiment counts as Neutral. |
| A new stock takes a few seconds | The app is training a model for it the first time. Later analyses are fast. |
| Start again from scratch | Delete the `venv` folder and run `run.bat` / `run.sh` again. |

## 5. Important

StockVision AI is a learning and decision-support tool. It **does not give investment advice** and
can be wrong. Market data comes from Yahoo Finance and is meant for personal, non-commercial use.
