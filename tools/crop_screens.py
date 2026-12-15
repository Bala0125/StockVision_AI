"""Cut readable sections out of the full-page screenshots for the report and slides.

Writes deliverables/screenshots/sections/*.png (all crops come from the real screenshots).
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "deliverables" / "screenshots"
OUT = SHOTS / "sections"

X0, X1 = 360, 1385  # main content column (sidebar excluded)
CROPS: dict[str, tuple[str, tuple[int, int, int, int]]] = {
    "aapl_signal": ("AAPL_1_analysis.png", (X0, 300, X1, 1180)),
    "aapl_charts": ("AAPL_1_analysis.png", (X0, 1200, X1, 2060)),
    "aapl_news_risk": ("AAPL_1_analysis.png", (X0, 2060, X1, 2800)),
    "tcs_signal": ("TCS_NS_1_analysis.png", (X0, 300, X1, 1180)),
    "tcs_charts": ("TCS_NS_1_analysis.png", (X0, 1200, X1, 2060)),
    "aapl_model_top": ("AAPL_2_model_performance.png", (X0, 290, X1, 1080)),
    "aapl_model_charts": ("AAPL_2_model_performance.png", (X0, 1080, X1, 1900)),
    "tcs_model_top": ("TCS_NS_2_model_performance.png", (X0, 290, X1, 1080)),
    "portfolio": ("TCS_NS_3_portfolio.png", (X0, 300, X1, 1260)),
    "history": ("TCS_NS_4_history.png", (X0, 300, X1, 1120)),
    "about": ("AAPL_5_about.png", (X0, 290, X1, 1300)),
    "full_ui": ("AAPL_1_analysis.png", (0, 0, 1440, 1000)),
    "invalid": ("invalid_ticker_message.png", (X0, 40, X1, 560)),
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (src, box) in CROPS.items():
        im = Image.open(SHOTS / src)
        x0, y0, x1, y1 = box
        im.crop((x0, y0, min(x1, im.width), min(y1, im.height))).save(OUT / f"{name}.png", optimize=True)
        print("wrote", name)


if __name__ == "__main__":
    main()
