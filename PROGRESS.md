# StockVision AI – Build Progress

## Checklist

### Part A – Working app
- [x] Phase 1 – Setup (folders, venv, pinned deps, git, this file)
- [x] Phase 2 – data.py + indicators.py (+ stored CSVs, DATA_SOURCES.md, manifest)
- [x] Phase 3 – model.py (XGBoost, chronological split, baselines)
- [x] Phase 4 – sentiment.py + risk.py
- [x] Phase 5 – engine.py (multi-factor decision engine)
- [x] Phase 6 – portfolio.py + analysis history (SQLite)
- [x] Phase 7 – app.py (Streamlit, 5 tabs)
- [x] Phase 8 – launchers + end-to-end testing

### Part B – Deliverables
- [x] Phase 9 – README, USER_GUIDE, LICENSE, screenshots, PDF report, PPTX deck
- [x] Phase 10 – zip packaging + fresh-install test

## Decisions log
- **Python**: developed and tested on Python 3.12.10 (Windows 11). Code targets 3.10+.
- **Two requirement files**: `requirements.txt` holds only what the app and tests need
  (installed by the launchers). `requirements-dev.txt` adds Playwright, python-pptx and
  reportlab, which are only needed to regenerate the screenshots/report/deck. This keeps
  the buyer's install small and fast.
- **Config**: every path is derived from `config.py`'s location (`Path(__file__)`), and all
  thresholds/weights live in `config.py`.
- **Helper scripts** for building deliverables live in `tools/` (not needed at runtime).
- **Stored history = 10 years** for the 4 sample tickers and both benchmarks (^GSPC, ^NSEI),
  downloaded 2026-12-15 (see `data/DATA_SOURCES.md`). More rows give the model a longer
  training window; the app's period selector only changes what is displayed.
- **Cache policy**: a stored CSV downloaded < 12 h ago (`CACHE_MAX_AGE_HOURS`) is used directly;
  otherwise the app downloads, merges the new rows into the CSV and regenerates the docs;
  if the download fails it falls back to the CSV and shows a notice.
- **Unadjusted Close** (`auto_adjust=False`, which Yahoo still split-adjusts) is the price we
  predict, because it is the price a user sees. `Adj Close` is stored too.
- The last stored row can be an intraday (partial) bar if data is downloaded while the market is
  open. Training never uses it as a target (target is shifted), but predictions start from it.
- Offline fallback verified two ways: a pytest with a mocked download, and a manual run with
  `HTTPS_PROXY` pointed at a dead port (MSFT served from CSV with notice; unknown ticker gave
  the "could not reach Yahoo" error).
- **Regressor predicts next-day return, converted to next-day close** (trees cannot
  extrapolate price levels; AAPL's test prices are above its training maximum). Metrics are
  computed on the price level against the naive "tomorrow = today" price.
- **Production refit**: after evaluation on the held-out 20%, the shipped model is refit on all
  labelled rows with the tree count found by early stopping. Reported metrics always come from
  the evaluation model on the untouched test set.
- **Class balancing** (`scale_pos_weight` = down/up count on training rows only): without it, the
  classifier's probabilities all sat above 0.5 (the up-day base rate), so it answered "UP" for
  every test day (accuracy = always-up baseline, 0 down-day recall). With balancing it makes
  real up/down calls. This was decided from the degenerate confusion matrix, not by tuning for
  test accuracy, and no further tuning was done against the test set.
- **Honest result (first real run, 2026-12-15, test = last ~2 years):** the model is roughly as
  good as the naive baselines, not better. Next-day direction accuracy is 46-50% (always-up
  44-51%); price MAE is within ~1% of the naive baseline. See `models/*_metrics.json`.
  The product therefore presents the ML factor as one weak input among four, not as a forecast.
- **News**: Yahoo (yfinance) returns about 10 items, so the list is topped up to 15 from
  Google News RSS (also the full fallback). Yahoo tags loosely related stories with a
  ticker (e.g. a Best Buy article tagged TCS.NS), so headlines whose title names the company
  are ranked first. VADER is a general-purpose lexicon and sometimes mislabels finance
  headlines (e.g. "Apple Loses at the Supreme Court..." scored Positive). This is a documented limitation.
- **Risk level** = the more conservative (higher) of the volatility level and the drawdown level,
  over the last 252 trading days. Beta uses the stored/downloaded benchmark over the same window.
- **Engine scoring** (all constants in `config.py`): model = 1/2 x scaled P(up) + 1/2 x scaled
  predicted % change; technical = mean of RSI (mean-reversion: 30 -> +1, 70 -> -1), MACD
  (above/below signal, rising/falling histogram), Bollinger %B (lower band +1, upper band -1)
  and SMA trend; sentiment = average VADER / 0.30, damped when fewer than 5 headlines;
  risk Low +0.5 / Medium 0 / High -0.8. Weights 0.35/0.30/0.20/0.15, BUY >= +0.15, SELL <= -0.15.
  Confidence = 1/2 distance past the threshold + 1/2 weighted share of factors that agree.
  These are design choices; the engine has not been backtested (documented as a limitation).
- `pipeline.py` added: one `run_analysis()` used by the app, the CLI and the tests.
- **History check** (`update_actuals`): an analysis made on day *t* (its last close) is checked
  against the first *completed* trading day after *t*: actual close, whether the direction call
  was right, and the absolute % error of the predicted price.
- First real end-to-end run (2026-12-15): AAPL, MSFT, TCS.NS and RELIANCE.NS all HOLD (scores
  +0.02 to +0.13), and INVALIDXYZ gave the friendly "No data found" error. Those 4 analyses are the first
  rows of `analysis_history`.
- **App UI checks**: `tools/screenshots.py` drives the running app with Playwright, clicks every tab
  for each ticker, fails if Streamlit shows an exception, and checks an invalid ticker gets a
  friendly message. Bugs found and fixed this way: truncated metric values, flat nested reasons,
  misleading "UP" at P(up)=50.0% (now "FLAT" within +/-2 points), a stale Model-tab selection,
  typed ticker lost on rerun (widget now keyed; quick picks use callbacks), "None" in History.
- **Google News** sometimes answers HTTP 429. The app now retries with a second query
  (the ticker symbol) after 1 s. If both fail, sentiment uses the Yahoo headlines only.
- **Demo database**: `tools/seed_demo.py` resets the DB to 4 demo holdings bought on 2025-01-02
  at the real stored closing prices (P/L shown is genuine) plus one real analysis per sample.
- Theme lives in `.streamlit/config.toml` (blue primary, light, usage stats off, toolbar "viewer").
- **Launchers**: `run.bat` / `run.sh` check for Python 3.10+ (with a helpful message if it is missing),
  create `venv/` on first run, reinstall requirements only when `requirements.txt` changes (copy kept
  in `venv/.requirements_installed`), then call `launch.py`, which picks a free port from 8501,
  starts Streamlit headless (avoiding Streamlit's first-run e-mail prompt) and opens the browser
  once `/_stcore/health` answers.
- **Phase 8 verification (2026-12-15)**:
  - `run.bat` really run: installed requirements, app healthy on :8501.
  - `run.sh` syntax-checked and run on Arch Linux (WSL) with no Python: it printed the install
    help and hit `exit 1`. The happy path of run.sh was NOT run on a real Mac/Linux box with Python
    (no such machine available; WSL distro lacks Python, and installing it there would modify the
    user's system).
  - Pipeline on AAPL, MSFT, TCS.NS, RELIANCE.NS: all HOLD. INVALIDXYZ: friendly error.
  - Offline (proxy to a dead port, cache bypassed): MSFT and RELIANCE.NS served from stored CSVs with
    notice, news Neutral with note, beta from stored benchmark. Unknown ticker offline: "could not
    reach Yahoo" error.
  - New ticker INFY.NS auto-trained on first use in ~6 s (artifacts removed afterwards so the package
    ships only the 4 documented samples).
  - `tests/test_app.py` runs the real app.py headless with Streamlit AppTest (network mocked off,
    DB copied to a temp file): loads, 5 tabs, disclaimer, invalid ticker message, analysis saved.
  - pytest: 74 passed.
- **Phase 9 deliverables** (all generated by scripts in `tools/`, every number read from real artefacts):
  - `tools/screenshots.py`: 10 full-page tab screenshots (AAPL, TCS.NS) + invalid-ticker screenshot;
    `tools/crop_screens.py` cuts readable sections for the report/deck.
  - `tools/build_report.py` produces `deliverables/StockVision_AI_Report.pdf` (20 pages, 11 images; pytest is
    run at build time and its summary is embedded). Verified with pypdf (pages, images, text) and by
    rendering pages with pypdfium2. Fixed: base-14 fonts lack the ≥ ≤ − → Σ Δ glyphs (now mapped to
    ASCII), and an unescaped "&" in "S&P 500".
  - `tools/build_presentation.py` produces `deliverables/StockVision_AI_Presentation.pptx` (18 slides, python-pptx
    as specified, 5 real screenshots, 1 native chart, notes on every slide). Rendered through
    PowerPoint 16 COM for visual QA. Fixed: a wrapped title overlapping a box, screenshots running into
    the footer, a caption overlapping an image, and oversized boxes.
  - The literature review cites only well-known papers. The base paper's bibliographic details are
    unknown and marked **VERIFY**.
  - `LICENSE.txt` is a clearly marked DRAFT with [PLACEHOLDERS] for the seller.
- Found and fixed during Phase 9: portfolio totals added USD and INR together. Totals and allocation
  are now per currency.
- **Phase 10: packaging and fresh-install test (2026-12-15)**
  - `tools/make_zip.py` builds `StockVision_AI_Project.zip` (84 files, 6.3 MB, top folder `StockVision_AI/`,
    no venv/.git/caches; run.sh keeps its executable bit).
  - Fresh install #1: unzipped to a new empty folder on drive C: (the project lives on D:), followed only
    the README's Windows step (`run.bat`). It created a new venv, installed all pinned packages from PyPI and
    the app answered `/_stcore/health`. pytest in the fresh venv: 75 passed. Playwright UI check (MSFT,
    RELIANCE.NS): no exceptions. The copy wrote to its own `database/` (relative paths confirmed).
  - Fixed: the launcher's "is running at" message was not flushed when output is piped.
  - Fresh install #2 with the rebuilt zip, in another new folder: run.bat installed, started, printed the URL;
    pytest 75 passed; UI check passed; a second launch skipped the install step as designed.
  - Not tested: run.sh on a real macOS/Linux machine with Python (no such machine available).

## Update 2026-12-15: product polish
- Removed the "For educational purposes only. Not financial advice." banner, sidebar text and footer from the
  app, README, USER_GUIDE, LICENSE and CLI output. `config.DISCLAIMER` is replaced by `config.DATA_NOTE`
  ("Market data by Yahoo Finance; quotes may be delayed."). The honest Limitations section in About stays.
- **Search by company name**: `data.search_stocks()` / `data.resolve_symbol()` use Yahoo Finance search
  (`yf.Search`). Equities, ETFs and indices only; Yahoo's ranking is kept, so "TCS" gives TCS.NS and
  "hdfc bank" gives HDFCBANK.NS. Inputs with an exchange suffix, or stocks already stored, skip the search.
  Offline, ticker-like input is used as typed. Other matches are shown as sidebar buttons.
- **New 📋 Stock List tab** (now 6 tabs): analyze up to `MAX_LIST_SIZE` (15) names or tickers at once and get a
  ranked table (by score) with signal colours, BUY/HOLD/SELL counts, CSV download and "open in Analysis tab".
  Failures are listed per stock and never stop the rest of the list.
- `KARTHIKA.md`: step-by-step explanation of how the software works, for non-technical readers.
- Verified: pytest 79 passed (new tests for name resolution, unknown name, list tab). Live run: apple → AAPL,
  TCS → TCS.NS, hdfc bank → HDFCBANK.NS, tata motors → TMPV.NS; "tesla" auto-trained a TSLA model and returned HOLD
  (test artefacts removed afterwards).
- Not regenerated: the PDF report, PPTX deck and screenshots still show the old 5-tab UI and disclaimer text.
  Rebuild with `tools/screenshots.py`, `tools/build_report.py`, `tools/build_presentation.py`.

## Phase 9c: Literature folder (2026-12-15)
- Created `literature/` with `papers/README.txt` (required PDF file names P1–P5), `REFERENCES.md` (IEEE-style list +
  per-paper details), `references.bib` and `LITERATURE_SURVEY.md` (comparison table template).
- P1 (Rosati et al., IEEE Access 2020) has full details as provided by the user; still to be checked against the PDF.
  P2: authors and DOI marked [VERIFY]. P3–P5: only title and link known; everything else marked [VERIFY].
- No paper content was written: every survey cell is "TO FILL after reading the PDF". PDFs were not downloaded.
- Pending: once the details are verified, put the references in the IEEE paper, report (`tools/build_report.py`)
  and deck (`tools/build_presentation.py`) and rebuild them.

## Update 2026-12-15: analyze everything (Stock List)
- `universe.py`: 26 ready-made lists, all downloaded from primary sources (none typed by hand): NSE index CSVs
  (NIFTY 50/Next 50/100/Midcap 100/150/Smallcap 100/250/500 and 9 sector indices), NSE `EQUITY_L.csv` (series EQ,
  2,444 stocks), Wikipedia S&P 500 table (503; BRK.B -> BRK-B), Yahoo screeners (most active, gainers, losers,
  undervalued large caps, growth tech), plus local stocks and portfolio. Cached in `data/universes/`
  (24 h / 1 h for screeners); a stale cached copy is used with a notice if a download fails.
- `pipeline.analyze_many()`: 4 parallel workers (`config.LIST_WORKERS`), one failure never stops the run, the
  benchmarks are pre-fetched, queued work is cancelled when the user stops. `data.py` now serialises CSV and
  manifest writes with a lock and writes them atomically.
- List limit raised from 15 to `MAX_LIST_SIZE` = 3,000. New UI: list picker, sector filter, time estimate,
  progress with time left, Stop button, filters (signal / risk / min confidence), extra columns (P(up), RSI, sector).
- Measured live: NIFTY IT 10 stocks in 10 s; NIFTY 50 (44 new models, with news) in 36 s, 50/50 succeeded,
  manifest valid afterwards; repeat run without news 6 s; NIFTY Bank via the app UI: 14/14.
- pytest: 84 passed (new `tests/test_universe.py` + list tests in `test_app.py`).
- The NIFTY 50 / NIFTY IT / NIFTY Bank test runs left their CSVs and models in `data/historical/` and `models/`
  (kept: they make the next run faster). The zip built by `tools/make_zip.py` will now be larger.
