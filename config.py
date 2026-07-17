# ================================================================
# TRAFFIC LIGHT STRATEGY — Configuration Constants
# ================================================================

PRODUCTION_URL = "https://api.india.delta.exchange"
TESTNET_URL    = "https://cdn-ind.testnet.deltaex.org"

SUPPORTED_ASSETS = ["BTC", "ETH", "SOL", "XRP", "BNB"]

DEFAULT_SIZE           = 1
DEFAULT_OTM_DISTANCE   = 1
DEFAULT_TARGET_PROFIT  = 0.50
DEFAULT_STOP_LOSS      = 1.00

YELLOW_DISTANCE_PCT     = 0.02
YELLOW_DELTA_THRESHOLD  = 0.30
YELLOW_PREMIUM_INCREASE = 0.20
RED_DELTA_THRESHOLD     = 0.45
RED_PREMIUM_INCREASE    = 1.00

SIGNAL_GREEN  = "GREEN"
SIGNAL_YELLOW = "YELLOW"
SIGNAL_RED    = "RED"

COLOR_GREEN  = "#4CAF50"
COLOR_YELLOW = "#FF9800"
COLOR_RED    = "#F44336"
COLOR_BLUE   = "#2196F3"
COLOR_GREY   = "#9E9E9E"

RESO_OPTIONS = {"1 Minute": 60, "5 Minutes": 300, "1 Hour": 3600, "1 Day": 86400}

MIN_REFRESH_INTERVAL     = 15
DEFAULT_REFRESH_INTERVAL = 30
DEFAULT_VIRTUAL_BALANCE  = 10000.0

MARGIN_ESTIMATE_PCT = 0.10

DATA_DIR = "data"
PAPER_TRADES_FILE     = "data/paper_trades.json"
BACKTEST_RESULTS_FILE = "data/backtest_results.json"
SETTINGS_FILE         = "data/settings.json"

# Spot perpetual symbols used as proxy for spot price
SPOT_PROXY = {
    "BTC": "BTCUSD",
    "ETH": "ETHUSD",
    "SOL": "SOLUSD",
    "XRP": "XRPUSD",
    "BNB": "BNBUSD",
}

RISK_DISCLAIMER = (
    "I understand that options selling carries unlimited risk potential "
    "and this tool is for educational purposes only. "
    "Past performance does not guarantee future results."
)

BACKTEST_DISCLAIMER = (
    "⚠️ Backtest results are based on historical data and may not reflect "
    "real trading conditions. Past performance does not guarantee future results."
)
