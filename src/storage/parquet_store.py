import pandas as pd
import os
import logging

from config.settings import SPOT_DIR, OPTIONS_DIR

logger = logging.getLogger(__name__)


def save_spot_data(df, filename):
    """Save spot index data to Parquet."""
    os.makedirs(SPOT_DIR, exist_ok=True)
    filepath = SPOT_DIR / filename
    df.to_parquet(filepath, index=False, engine='pyarrow')
    logger.info(f"Saved spot data: {filepath} ({len(df)} rows)")
    return filepath


def load_spot_data(filename):
    """Load spot index data from Parquet."""
    filepath = SPOT_DIR / filename
    if os.path.exists(filepath):
        return pd.read_parquet(filepath, engine='pyarrow')
    return None


def save_option_data(df, filename):
    """Save option data to Parquet."""
    os.makedirs(OPTIONS_DIR, exist_ok=True)
    filepath = OPTIONS_DIR / filename
    df.to_parquet(filepath, index=False, engine='pyarrow')
    logger.info(f"Saved option data: {filepath} ({len(df)} rows)")
    return filepath


def load_option_data(filename):
    """Load option data from Parquet."""
    filepath = OPTIONS_DIR / filename
    if os.path.exists(filepath):
        return pd.read_parquet(filepath, engine='pyarrow')
    return None


def get_spot_filename():
    """Get standard filename for Nifty 50 spot data."""
    return "NIFTY50_spot_1min.parquet"


def get_option_filename(option_type, expiry_type, strike_offset):
    """
    Get standard filename for option data.
    Example: CE_WEEK_ATM+0.parquet
    """
    otype = "CE" if option_type == "CALL" else "PE"
    return f"{otype}_{expiry_type}_{strike_offset}.parquet"
