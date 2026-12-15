"""Reset the shipped database to a clean demo state.

* Clears holdings and analysis history.
* Adds four demo holdings whose buy prices are the REAL stored closing prices on
  BUY_DATE (taken from data/historical), so the portfolio P/L shown is genuine.
* Optionally runs one real analysis per sample ticker (``--analyze``) so the History
  tab is not empty.

Usage:  python tools/seed_demo.py [--analyze]
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402

import config  # noqa: E402
import data  # noqa: E402
import portfolio  # noqa: E402

BUY_DATE = "2025-01-02"
DEMO = {"AAPL": 10, "MSFT": 5, "TCS.NS": 20, "RELIANCE.NS": 40}


def main() -> None:
    with portfolio.connect() as con:
        con.execute("DELETE FROM holdings")
        con.execute("DELETE FROM analysis_history")
        con.execute("DELETE FROM sqlite_sequence")
        con.commit()
    for t, qty in DEMO.items():
        df = data.load_stored(t)
        row = df[df.index >= pd.Timestamp(BUY_DATE)].iloc[0]
        portfolio.add_holding(t, qty, round(float(row["Close"]), 2), row.name.date())
        print(f"demo holding {t}: {qty} @ {row['Close']:.2f} on {row.name.date()} (stored close)")
    if "--analyze" in sys.argv:
        import pipeline

        for t in config.SAMPLE_TICKERS:
            r = pipeline.run_analysis(t, save=True)
            print(f"analysis {t}: {r['decision']['signal']} {r['decision']['score']:+.3f}")
    with portfolio.connect() as con:
        con.execute("VACUUM")


if __name__ == "__main__":
    main()
