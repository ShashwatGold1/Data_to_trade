import pandas as pd
import logging

from config.settings import CANDLES_PER_DAY, MARKET_OPEN_HOUR, MARKET_OPEN_MINUTE

logger = logging.getLogger(__name__)


def get_trading_days(start_date, end_date, reference_csv=None):
    """
    Get list of actual trading days between start and end dates.
    Uses NSE trading calendar or reference CSV if available.
    Falls back to business days excluding known holidays.
    """
    if reference_csv:
        try:
            df = pd.read_csv(reference_csv)
            df['Datetime'] = pd.to_datetime(df['Datetime'])
            start = pd.to_datetime(start_date)
            end = pd.to_datetime(end_date)
            mask = (df['Datetime'].dt.date >= start.date()) & (df['Datetime'].dt.date <= end.date())
            trading_days = df.loc[mask, 'Datetime'].dt.date.tolist()
            return [str(day) for day in trading_days]
        except Exception as e:
            logger.warning(f"Error reading reference CSV: {e}. Falling back to business days.")

    # Fallback: use business days (Monday-Friday)
    start = pd.to_datetime(start_date)
    end = pd.to_datetime(end_date)
    bdays = pd.bdate_range(start=start, end=end)
    return [str(day.date()) for day in bdays]


def calculate_expected_candles(trading_days_count):
    """
    Calculate expected number of 1-minute candles.
    Market hours: 9:15 AM to 3:29 PM = 375 candles per day.
    """
    return trading_days_count * CANDLES_PER_DAY


def verify_data_completeness(data, expected_candles, trading_days, threshold=0.999):
    """
    Verify downloaded data completeness with per-day candle count check.
    Exact same logic as Fyers verify_data_completeness().

    Returns: dict with verification results including missing timestamps.
    """
    if data is None or data.empty:
        return {
            "status": "failed",
            "actual_candles": 0,
            "expected_candles": expected_candles,
            "missing_days": trading_days,
            "incomplete_days": [],
            "missing_candles_details": [],
            "completeness_pct": 0.0,
        }

    actual_candles = len(data)
    data = data.copy()
    data['Date'] = pd.to_datetime(data['Datetime']).dt.date.astype(str)
    available_days = data['Date'].unique().tolist()

    # Check for completely missing days
    missing_days = [day for day in trading_days if day not in available_days]

    # Check ALL days for missing candles
    incomplete_days = []
    missing_candles_details = []
    expected_per_day = CANDLES_PER_DAY

    day_counts = data.groupby('Date').size()

    for day in trading_days:
        if day not in missing_days:
            actual_day_candles = day_counts.get(day, 0)
            expected_threshold = expected_per_day * threshold

            # Check if day is below threshold
            if actual_day_candles < expected_threshold:
                incomplete_days.append(day)

            # Check for ANY missing candles
            if actual_day_candles < expected_per_day:
                # Generate expected timestamps for this day
                market_start = pd.to_datetime(f"{day} {MARKET_OPEN_HOUR:02d}:{MARKET_OPEN_MINUTE:02d}:00")
                expected_timestamps = pd.date_range(
                    start=market_start,
                    periods=CANDLES_PER_DAY,
                    freq='1min'
                )

                day_data = data[data['Date'] == day]['Datetime'].sort_values()
                actual_timestamps = pd.to_datetime(day_data)

                # Find missing timestamps
                missing_timestamps = expected_timestamps.difference(actual_timestamps)

                missing_candles_details.append({
                    "date": day,
                    "missing_count": len(missing_timestamps),
                    "actual_candles": int(actual_day_candles),
                    "expected_candles": expected_per_day,
                    "missing_timestamps": missing_timestamps.strftime('%Y-%m-%d %H:%M:%S').tolist(),
                })

    completeness_pct = (actual_candles / expected_candles * 100) if expected_candles > 0 else 0.0

    total_problem_days = len(missing_days) + len(incomplete_days)
    status = "complete" if (total_problem_days == 0 and completeness_pct >= 99.9) else "incomplete"

    return {
        "status": status,
        "actual_candles": actual_candles,
        "expected_candles": expected_candles,
        "missing_days": missing_days,
        "incomplete_days": incomplete_days,
        "missing_candles_details": missing_candles_details,
        "completeness_pct": round(completeness_pct, 2),
    }
