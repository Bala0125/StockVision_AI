# StockVision AI – Build Progress

## Checklist

### Part A – Working app
- [x] Phase 1 – Setup (folders, venv, pinned deps, git, this file)
- [ ] Phase 2 – data.py + indicators.py (+ stored CSVs, DATA_SOURCES.md, manifest)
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
