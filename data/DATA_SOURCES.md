# Data Sources

_This file is generated automatically by `data.py` from real downloads and is updated every time new data is downloaded. Do not edit by hand; the machine-readable copy is `data/data_manifest.json`._

Last updated: **2026-12-15 16:02:07 UTC**

## Terms of use

Data is retrieved from Yahoo Finance through the open-source `yfinance` library. Yahoo Finance data is intended for personal, non-commercial use only and is subject to Yahoo's Terms of Service (https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html). `yfinance` is not affiliated with or endorsed by Yahoo. For any commercial use or redistribution of market data, obtain a license from a licensed market-data provider.

## Historical price files (`data/historical/`)

| Ticker | Company | Exchange | Type | Date range | Rows | Downloaded (UTC) |
|---|---|---|---|---|---|---|
| AAPL | Apple Inc. | NasdaqGS | stock | 2016-12-15 to 2026-12-15 | 2513 | 2026-12-15 16:02:01 UTC |
| MSFT | Microsoft Corporation | NasdaqGS | stock | 2016-12-15 to 2026-12-15 | 2513 | 2026-12-15 16:02:02 UTC |
| RELIANCE.NS | Reliance Industries Limited | NSE | stock | 2016-12-15 to 2026-12-15 | 2471 | 2026-12-15 16:02:04 UTC |
| TCS.NS | Tata Consultancy Services Limited | NSE | stock | 2016-12-15 to 2026-12-15 | 2471 | 2026-12-15 16:02:03 UTC |
| ^GSPC | S&P 500 | SNP | benchmark | 2016-12-15 to 2026-12-15 | 2513 | 2026-12-15 16:02:05 UTC |
| ^NSEI | NIFTY 50 | NSE | benchmark | 2016-12-15 to 2026-12-15 | 2466 | 2026-12-15 16:02:07 UTC |

## Per-file details

### AAPL – Apple Inc.

- **File:** `data/historical/AAPL.csv`
- **Exchange:** NasdaqGS (currency: USD)
- **Data provider:** Yahoo Finance (via the yfinance Python library)
- **Retrieval method:** yfinance.Ticker('AAPL').history(period='10y', interval='1d', auto_adjust=False); cleaned (duplicates removed, sorted, gaps forward-filled) and merged with any previously stored rows
- **Date range:** 2016-12-15 to 2026-12-15
- **Rows:** 2513
- **Columns:** Date, Open, High, Low, Close, Volume, Adj Close
- **Downloaded:** 2026-12-15 16:02:01 UTC (yfinance 1.8.0)
- **Terms:** personal / non-commercial use (Yahoo Finance). Use a licensed provider for commercial use.

### MSFT – Microsoft Corporation

- **File:** `data/historical/MSFT.csv`
- **Exchange:** NasdaqGS (currency: USD)
- **Data provider:** Yahoo Finance (via the yfinance Python library)
- **Retrieval method:** yfinance.Ticker('MSFT').history(period='10y', interval='1d', auto_adjust=False); cleaned (duplicates removed, sorted, gaps forward-filled) and merged with any previously stored rows
- **Date range:** 2016-12-15 to 2026-12-15
- **Rows:** 2513
- **Columns:** Date, Open, High, Low, Close, Volume, Adj Close
- **Downloaded:** 2026-12-15 16:02:02 UTC (yfinance 1.8.0)
- **Terms:** personal / non-commercial use (Yahoo Finance). Use a licensed provider for commercial use.

### RELIANCE.NS – Reliance Industries Limited

- **File:** `data/historical/RELIANCE.NS.csv`
- **Exchange:** NSE (currency: INR)
- **Data provider:** Yahoo Finance (via the yfinance Python library)
- **Retrieval method:** yfinance.Ticker('RELIANCE.NS').history(period='10y', interval='1d', auto_adjust=False); cleaned (duplicates removed, sorted, gaps forward-filled) and merged with any previously stored rows
- **Date range:** 2016-12-15 to 2026-12-15
- **Rows:** 2471
- **Columns:** Date, Open, High, Low, Close, Volume, Adj Close
- **Downloaded:** 2026-12-15 16:02:04 UTC (yfinance 1.8.0)
- **Terms:** personal / non-commercial use (Yahoo Finance). Use a licensed provider for commercial use.

### TCS.NS – Tata Consultancy Services Limited

- **File:** `data/historical/TCS.NS.csv`
- **Exchange:** NSE (currency: INR)
- **Data provider:** Yahoo Finance (via the yfinance Python library)
- **Retrieval method:** yfinance.Ticker('TCS.NS').history(period='10y', interval='1d', auto_adjust=False); cleaned (duplicates removed, sorted, gaps forward-filled) and merged with any previously stored rows
- **Date range:** 2016-12-15 to 2026-12-15
- **Rows:** 2471
- **Columns:** Date, Open, High, Low, Close, Volume, Adj Close
- **Downloaded:** 2026-12-15 16:02:03 UTC (yfinance 1.8.0)
- **Terms:** personal / non-commercial use (Yahoo Finance). Use a licensed provider for commercial use.

### ^GSPC – S&P 500

- **File:** `data/historical/_GSPC.csv`
- **Exchange:** SNP (currency: USD)
- **Data provider:** Yahoo Finance (via the yfinance Python library)
- **Retrieval method:** yfinance.Ticker('^GSPC').history(period='10y', interval='1d', auto_adjust=False); cleaned (duplicates removed, sorted, gaps forward-filled) and merged with any previously stored rows
- **Date range:** 2016-12-15 to 2026-12-15
- **Rows:** 2513
- **Columns:** Date, Open, High, Low, Close, Volume, Adj Close
- **Downloaded:** 2026-12-15 16:02:05 UTC (yfinance 1.8.0)
- **Terms:** personal / non-commercial use (Yahoo Finance). Use a licensed provider for commercial use.

### ^NSEI – NIFTY 50

- **File:** `data/historical/_NSEI.csv`
- **Exchange:** NSE (currency: INR)
- **Data provider:** Yahoo Finance (via the yfinance Python library)
- **Retrieval method:** yfinance.Ticker('^NSEI').history(period='10y', interval='1d', auto_adjust=False); cleaned (duplicates removed, sorted, gaps forward-filled) and merged with any previously stored rows
- **Date range:** 2016-12-15 to 2026-12-15
- **Rows:** 2466
- **Columns:** Date, Open, High, Low, Close, Volume, Adj Close
- **Downloaded:** 2026-12-15 16:02:07 UTC (yfinance 1.8.0)
- **Terms:** personal / non-commercial use (Yahoo Finance). Use a licensed provider for commercial use.

## News sources

- **Yahoo Finance news (via yfinance `Ticker.news`)** – Latest headlines per ticker for sentiment scoring (primary source). _Personal, non-commercial use; headlines are not redistributed in bulk._
- **Google News RSS (https://news.google.com/rss/search)** – Fallback headline source when Yahoo returns no news. _Subject to Google News terms; used for headline text only, links to original publishers._

## Benchmark indices

- **^GSPC** – S&P 500 index - benchmark for US tickers (beta)
- **^NSEI** – NIFTY 50 index - benchmark for NSE (.NS) tickers (beta)
