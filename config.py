"""Central configuration for StockVision AI.

All paths are computed relative to this file so the project folder can be
copied anywhere (no absolute paths). All tunable thresholds and weights for
the risk module and the decision engine live here.
"""
from __future__ import annotations

from pathlib import Path

# --------------------------------------------------------------------------
# Paths (relative to the project root, resolved at runtime)
# --------------------------------------------------------------------------
ROOT_DIR: Path = Path(__file__).resolve().parent
DATA_DIR: Path = ROOT_DIR / "data"
HISTORICAL_DIR: Path = DATA_DIR / "historical"
DATA_SOURCES_MD: Path = DATA_DIR / "DATA_SOURCES.md"
DATA_MANIFEST_JSON: Path = DATA_DIR / "data_manifest.json"
DATABASE_DIR: Path = ROOT_DIR / "database"
DATABASE_PATH: Path = DATABASE_DIR / "stockvision.db"
MODELS_DIR: Path = ROOT_DIR / "models"
DELIVERABLES_DIR: Path = ROOT_DIR / "deliverables"

for _d in (HISTORICAL_DIR, DATABASE_DIR, MODELS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
SAMPLE_TICKERS: list[str] = ["AAPL", "MSFT", "TCS.NS", "RELIANCE.NS"]
DEFAULT_PERIOD: str = "5y"
PERIOD_OPTIONS: list[str] = ["1y", "2y", "5y", "10y", "max"]
REQUIRED_COLUMNS: list[str] = ["Open", "High", "Low", "Close", "Volume"]
DOWNLOAD_RETRIES: int = 3
RETRY_DELAY_SECONDS: float = 1.5
# A stored CSV younger than this is considered fresh enough to skip a download.
CACHE_MAX_AGE_HOURS: float = 12.0

# Benchmarks used for beta calculation
BENCHMARK_US: str = "^GSPC"
BENCHMARK_INDIA: str = "^NSEI"

# --------------------------------------------------------------------------
# Technical indicator parameters
# --------------------------------------------------------------------------
RSI_PERIOD: int = 14
MACD_FAST: int = 12
MACD_SLOW: int = 26
MACD_SIGNAL: int = 9
BB_PERIOD: int = 20
BB_STD: float = 2.0
SMA_SHORT: int = 20
SMA_LONG: int = 50
VOLATILITY_WINDOW: int = 20

# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------
TEST_FRACTION: float = 0.20          # last 20% of rows = test set
VALIDATION_FRACTION: float = 0.15    # last 15% of the TRAIN rows = early-stopping slice
RANDOM_STATE: int = 42
MIN_ROWS_FOR_TRAINING: int = 300

# --------------------------------------------------------------------------
# Sentiment (VADER compound thresholds)
# --------------------------------------------------------------------------
SENTIMENT_POS_THRESHOLD: float = 0.05
SENTIMENT_NEG_THRESHOLD: float = -0.05
NEWS_COUNT: int = 15

# --------------------------------------------------------------------------
# Risk thresholds
# --------------------------------------------------------------------------
# Annualised volatility (fraction, e.g. 0.25 = 25%)
VOL_LOW_MAX: float = 0.25
VOL_MEDIUM_MAX: float = 0.40
# Maximum drawdown over the analysed window (positive fraction)
DD_LOW_MAX: float = 0.20
DD_MEDIUM_MAX: float = 0.35
RISK_LOOKBACK_DAYS: int = 252  # one trading year

# --------------------------------------------------------------------------
# Decision engine
# --------------------------------------------------------------------------
ENGINE_WEIGHTS: dict[str, float] = {
    "model": 0.35,
    "technical": 0.30,
    "sentiment": 0.20,
    "risk": 0.15,
}
BUY_THRESHOLD: float = 0.15    # score >= this -> BUY
SELL_THRESHOLD: float = -0.15  # score <= this -> SELL

# Short data note shown in the footer (market data comes from Yahoo Finance).
DATA_NOTE: str = "Market data by Yahoo Finance; quotes may be delayed."
MAX_LIST_SIZE: int = 3000  # safety cap for one Stock List run (all NSE stocks fit)
LIST_WORKERS: int = 4      # stocks analysed in parallel on the Stock List tab (more = faster, but Yahoo may throttle)

# Risk level -> factor score (high risk lowers the overall score)
RISK_SCORES: dict[str, float] = {"Low": 0.5, "Medium": 0.0, "High": -0.8}
# Scaling used to turn raw values into [-1, 1] factor scores
MODEL_PROB_SCALE: float = 0.10     # P(up) of 0.60 -> +1, 0.40 -> -1
MODEL_CHANGE_SCALE_PCT: float = 1.0  # predicted move of +1% -> +1
SENTIMENT_SCALE: float = 0.30      # average VADER score of +0.30 -> +1
SENTIMENT_FULL_COUNT: int = 5      # fewer headlines -> proportionally weaker sentiment score
RSI_OVERSOLD: float = 30.0
RSI_OVERBOUGHT: float = 70.0
