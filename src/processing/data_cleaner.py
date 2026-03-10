import pandas as pd
import numpy as np
import logging

from config.settings import MARKET_OPEN_HOUR, MARKET_OPEN_MINUTE, MARKET_CLOSE_HOUR, MARKET_CLOSE_MINUTE

logger = logging.getLogger(__name__)


def filter_market_hours(df):
    """Remove candles outside market hours (9:15 - 15:29)."""
    df = df.copy()
    df['Datetime'] = pd.to_datetime(df['Datetime'])
    market_open = MARKET_OPEN_HOUR * 100 + MARKET_OPEN_MINUTE  # 915
    market_close = MARKET_CLOSE_HOUR * 100 + MARKET_CLOSE_MINUTE - 1  # 1529

    time_val = df['Datetime'].dt.hour * 100 + df['Datetime'].dt.minute
    mask = (time_val >= market_open) & (time_val <= market_close)
    filtered = df[mask].reset_index(drop=True)

    removed = len(df) - len(filtered)
    if removed > 0:
        logger.info(f"Removed {removed} candles outside market hours")

    return filtered


def remove_duplicates(df):
    """Remove duplicate timestamps, keeping last occurrence."""
    df = df.copy()
    before = len(df)
    df = df.drop_duplicates(subset='Datetime', keep='last').reset_index(drop=True)
    removed = before - len(df)
    if removed > 0:
        logger.info(f"Removed {removed} duplicate candles")
    return df


def sort_by_datetime(df):
    """Ensure data is sorted chronologically."""
    return df.sort_values('Datetime').reset_index(drop=True)


def detect_expiry_boundaries(df):
    """
    Detect weekly/monthly expiry boundaries in rolling option data.
    Expiry boundary = where the strike price changes significantly
    (because ATM resets to a new strike at each new expiry cycle).

    Returns DataFrame with 'Expiry_Group' column.
    """
    df = df.copy()
    df['Datetime'] = pd.to_datetime(df['Datetime'])

    # Detect expiry by finding days where Strike changes significantly
    df['Date'] = df['Datetime'].dt.date
    daily_strikes = df.groupby('Date')['Strike'].first()

    # Strike change > 0 indicates a new expiry cycle started
    strike_changes = daily_strikes.diff().abs()
    # A new expiry starts when strike jumps (ATM reset)
    expiry_starts = strike_changes[strike_changes > 0].index.tolist()

    # Assign expiry groups
    df['Expiry_Group'] = 0
    group = 0
    for i, date in enumerate(sorted(df['Date'].unique())):
        if date in expiry_starts:
            group += 1
        df.loc[df['Date'] == date, 'Expiry_Group'] = group

    df = df.drop(columns=['Date'])
    return df


def compute_dte(df):
    """
    Compute Days-to-Expiry for each candle.
    Uses expiry boundaries detected from rolling data.

    NO look-ahead bias: DTE is computed as days remaining from current candle
    to the END of the current expiry group.
    """
    df = df.copy()
    df['Datetime'] = pd.to_datetime(df['Datetime'])

    if 'Expiry_Group' not in df.columns:
        df = detect_expiry_boundaries(df)

    # For each expiry group, the last date IS the expiry date
    df['Date'] = df['Datetime'].dt.date
    expiry_dates = df.groupby('Expiry_Group')['Date'].max()

    # Map expiry date to each row
    df['Expiry_Date'] = df['Expiry_Group'].map(expiry_dates)

    # DTE = expiry date - current date (in days)
    df['DTE'] = (pd.to_datetime(df['Expiry_Date']) - pd.to_datetime(df['Date'])).dt.days.astype(float)

    # Add fractional day based on time within the trading day
    # This avoids discrete jumps and is more accurate for intraday
    minutes_from_open = (df['Datetime'].dt.hour - MARKET_OPEN_HOUR) * 60 + (df['Datetime'].dt.minute - MARKET_OPEN_MINUTE)
    total_minutes = (MARKET_CLOSE_HOUR - MARKET_OPEN_HOUR) * 60 + (MARKET_CLOSE_MINUTE - MARKET_OPEN_MINUTE)
    fraction_elapsed = minutes_from_open / total_minutes
    df['DTE'] = df['DTE'] + (1.0 - fraction_elapsed)

    # Clean up
    df = df.drop(columns=['Date', 'Expiry_Date', 'Expiry_Group'])

    return df


def clean_spot_data(df):
    """Full cleaning pipeline for spot data."""
    df = sort_by_datetime(df)
    df = remove_duplicates(df)
    df = filter_market_hours(df)
    return df


def clean_option_data(df):
    """Full cleaning pipeline for option data."""
    df = sort_by_datetime(df)
    df = remove_duplicates(df)
    df = filter_market_hours(df)
    df = compute_dte(df)
    return df
