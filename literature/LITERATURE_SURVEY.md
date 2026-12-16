# Literature Survey: StockVision AI

**Status:** template. Nothing about the content of these papers has been filled in yet. Every cell marked
**TO FILL after reading the PDF** must be completed from the paper itself (`papers/`). Do not fill a cell from
memory or from the title alone.

References and links: see [`REFERENCES.md`](REFERENCES.md) and [`references.bib`](references.bib).

---

## 1. Comparison table

| # | Paper | Method | Data | Metrics | Research gap | Relevance to StockVision AI |
|---|---|---|---|---|---|---|
| P1 | Rosati et al., "Machine Learning in Capital Markets: Decision Support System for Outcome Analysis," IEEE Access, 2020 | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF |
| P2 | "A Deep Reinforcement Learning-Based Decision Support System for Automated Stock Market Trading," IEEE Access, 2022 [VERIFY: authors] | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF |
| P3 | "Stock Market Prediction: XGBoost and LSTM Comparative Analysis" [VERIFY: authors/year/venue] | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF |
| P4 | "Sentiment Analysis for Stock Price Prediction" [VERIFY: authors/year/venue] | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF |
| P5 | "Can News Sentiment Improve Deep Learning Models for Nifty 50 Index Forecasting?" [VERIFY: authors/year/venue] | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF | TO FILL after reading the PDF |

### What to write in each column
- **Method:** the model(s) or technique the authors used (algorithm names, architecture, features).
- **Data:** market(s), stocks or index, date range, data frequency, news/text source if any.
- **Metrics:** the evaluation measures reported and the headline results (with numbers exactly as in the paper).
- **Research gap:** a limitation the authors state, or one you can show from the paper's own setup.
- **Relevance to StockVision AI:** what StockVision AI takes from it, or does differently.

---

## 2. StockVision AI component each paper is expected to inform

This mapping is a reading plan based on **our own** design and the paper titles only. It says nothing about the
papers' content. Confirm or correct it after reading.

| # | StockVision AI component (file) | Check in the paper |
|---|---|---|
| P1 | Decision engine (`engine.py`), overall decision-support design | TO FILL after reading the PDF |
| P2 | Decision engine (`engine.py`): rule-based multi-factor scoring vs a learned trading policy | TO FILL after reading the PDF |
| P3 | Prediction model (`model.py`, XGBoost) | TO FILL after reading the PDF |
| P4 | News sentiment (`sentiment.py`, VADER) | TO FILL after reading the PDF |
| P5 | News sentiment for Indian stocks (`sentiment.py`; NIFTY 50 benchmark in `risk.py`) | TO FILL after reading the PDF |

---

## 3. Summary of findings

TO FILL after reading the PDFs: common methods, common datasets, typical results, and the overall gap that
StockVision AI addresses.

---

## 4. Checklist before using this survey in the IEEE paper, report and presentation

- [ ] All five PDFs saved in `papers/` with the required file names
- [ ] No `[VERIFY: ...]` marker left in `REFERENCES.md` or `references.bib`
- [ ] No "TO FILL" cell left in this file
- [ ] Every number in the table checked against the PDF (page number noted where useful)
- [ ] References copied into the IEEE paper, `tools/build_report.py` and `tools/build_presentation.py`, and the
      PDF report and PPTX deck rebuilt
