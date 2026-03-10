from pathlib import Path

# ============================================
# ---------------- CREDENTIALS ---------------
# ============================================

DHAN = {
    'client_id': '1100605239',
    'access_token': 'eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzUxMiJ9.eyJpc3MiOiJkaGFuIiwicGFydG5lcklkIjoiIiwiZXhwIjoxNzczMTYxMzUyLCJpYXQiOjE3NzMwNzQ5NTIsInRva2VuQ29uc3VtZXJUeXBlIjoiU0VMRiIsIndlYmhvb2tVcmwiOiIiLCJkaGFuQ2xpZW50SWQiOiIxMTAwNjA1MjM5In0.1CKbO5KICSUOkmhHmnKx-3ZKXjeRPF31FxdX0GCkaWf01ozijjvad6oIYu5t9dgUBQJKBgL2dbjwLuvSfBpNsw',
}

# ============================================
# ------------------ PATHS -------------------
# ============================================

PROJECT_ROOT = Path(__file__).parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
SPOT_DIR = PROCESSED_DIR / "spot"
OPTIONS_DIR = PROCESSED_DIR / "options"
METADATA_DIR = DATA_DIR / "metadata"
LOGS_DIR = PROJECT_ROOT / "logs"

STATUS_FILE = METADATA_DIR / "dhan_data_status.json"

# ============================================
# --------------- CONSTANTS ------------------
# ============================================

# Nifty 50 security ID on Dhan (NSE index)
NIFTY50_SECURITY_ID = "13"
NIFTY50_EXCHANGE_SEGMENT = "NSE_FNO"
NIFTY50_INSTRUMENT = "OPTIDX"
NIFTY50_INDEX_SEGMENT = "IDX_I"
NIFTY50_INDEX_INSTRUMENT = "INDEX"

# Download settings
DATE_RANGE = {
    'from': '2021-03-11',
    'to': '2026-03-10',
}

RESOLUTION = 1  # 1-minute candles
CHUNK_DAYS = 30  # Dhan expired options limit: 30 days per request
SPOT_CHUNK_DAYS = 90  # Dhan intraday limit: 90 days per request

# Market hours (IST)
MARKET_OPEN_HOUR = 9
MARKET_OPEN_MINUTE = 15
MARKET_CLOSE_HOUR = 15
MARKET_CLOSE_MINUTE = 30
CANDLES_PER_DAY = 375  # 9:15 to 15:29 = 375 one-minute candles

# Strike offsets to download
STRIKE_OFFSETS = [
    "ATM-10", "ATM-9", "ATM-8", "ATM-7", "ATM-6",
    "ATM-5", "ATM-4", "ATM-3", "ATM-2", "ATM-1",
    "ATM",
    "ATM+1", "ATM+2", "ATM+3", "ATM+4", "ATM+5",
    "ATM+6", "ATM+7", "ATM+8", "ATM+9", "ATM+10",
]

OPTION_TYPES = ["CALL", "PUT"]
EXPIRY_TYPES = ["WEEK", "MONTH"]

# Rate limiting
API_DELAY_SECONDS = 1  # Delay between API calls
RETRY_DELAY_SECONDS = 5  # Delay before retry on failure
MAX_RETRIES = 3

# Required data fields for expired options API
REQUIRED_DATA_FIELDS = ["open", "high", "low", "close", "iv", "volume", "oi", "spot", "strike"]

# Risk-free rate for Black-76 Greeks (annual, RBI repo rate approximate)
RISK_FREE_RATE = 0.065
