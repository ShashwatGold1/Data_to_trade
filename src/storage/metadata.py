import json
import os
import logging
from datetime import datetime

from config.settings import STATUS_FILE, METADATA_DIR

logger = logging.getLogger(__name__)


def load_data_status():
    """Load dhan_data_status.json tracking file."""
    try:
        if os.path.exists(STATUS_FILE):
            with open(STATUS_FILE, 'r') as f:
                return json.load(f)
    except Exception as e:
        logger.error(f"Error loading status file: {e}")
    return {}


def save_data_status(status_data):
    """Save dhan_data_status.json tracking file."""
    os.makedirs(METADATA_DIR, exist_ok=True)
    with open(STATUS_FILE, 'w') as f:
        json.dump(status_data, f, indent=2)


def get_option_key(option_type, expiry_type, strike_offset):
    """
    Build flat key for options status.
    Example: CE_WEEK_ATM+0, PE_MONTH_ATM-3
    """
    otype = "CE" if option_type == "CALL" else "PE"
    strike = strike_offset.replace("ATM", "ATM")
    return f"{otype}_{expiry_type}_{strike}"


def update_status_entry(status_data, section, key, verification_result,
                        range_from, range_to, trading_days_count, retry_count=0, best_attempt=None):
    """
    Update a status entry with verification results.
    Matches fyers_data_status.json structure exactly.
    """
    if section not in status_data:
        status_data[section] = {}

    entry = {
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "date_range": {"from": range_from, "to": range_to},
        "trading_days_expected": trading_days_count,
        "expected_candles": int(verification_result['expected_candles']),
        "actual_candles": int(verification_result['actual_candles']),
        "missing_days": [str(d) for d in verification_result['missing_days']],
        "incomplete_days": [str(d) for d in verification_result['incomplete_days']],
        "missing_candles_details": [
            {
                "date": str(item['date']),
                "missing_count": int(item['missing_count']),
                "actual_candles": int(item['actual_candles']),
                "expected_candles": int(item['expected_candles']),
                "missing_timestamps": [str(ts) for ts in item['missing_timestamps']],
            }
            for item in verification_result.get('missing_candles_details', [])
        ],
        "status": verification_result['status'],
        "completeness_pct": float(verification_result['completeness_pct']),
    }

    if retry_count > 0:
        entry["retry_count"] = retry_count

    if best_attempt:
        entry["best_attempt"] = best_attempt

    status_data[section][key] = entry
    return status_data


def is_entry_complete(status_data, section, key):
    """Check if a status entry is marked as complete."""
    try:
        return status_data.get(section, {}).get(key, {}).get('status') == 'complete'
    except Exception:
        return False
