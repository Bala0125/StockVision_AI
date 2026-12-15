# StockVision AI – Build Progress

## Checklist

### Part A – Working app
- [x] Phase 1 – Setup (folders, venv, pinned deps, git, this file)
- [x] Phase 2 – data.py + indicators.py (+ stored CSVs, DATA_SOURCES.md, manifest)
- [ ] Phase 3 – model.py (XGBoost, chronological split, baselines)
- [ ] Phase 4 – sentiment.py + risk.py
- [ ] Phase 5 – engine.py (multi-factor decision engine)
- [ ] Phase 6 – portfolio.py + analysis history (SQLite)
- [ ] Phase 7 – app.py (Streamlit, 5 tabs)
- [ ] Phase 8 – launchers + end-to-end testing

### Part B – Deliverables
- [ ] Phase 9 – README, USER_GUIDE, LICENSE, screenshots, PDF report, PPTX deck
- [ ] Phase 10 – zip packaging + fresh-install test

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
