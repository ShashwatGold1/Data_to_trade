import pandas as pd
import time
import logging
from datetime import datetime, timedelta

from config.settings import (
    CHUNK_DAYS, RESOLUTION, API_DELAY_SECONDS,
    REQUIRED_DATA_FIELDS, NIFTY50_SECURITY_ID,
    NIFTY50_EXCHANGE_SEGMENT, NIFTY50_INSTRUMENT,
)
from src.api.security_master import get_options_config

logger = logging.getLogger(__name__)


def download_option_data(client, option_type, expiry_type, strike_offset,
                         range_from, range_to, expiry_code=0):
    """
    Download expired option data in chunks (max 30 days per request).
    Same pattern as Fyers download_stock_data() but for options.
    """
    config = get_options_config()
    start_date = datetime.strptime(range_from, "%Y-%m-%d")
    end_date = datetime.strptime(range_to, "%Y-%m-%d")

    all_data = []

    # Build 30-day chunks
    chunks = []
    current_start = start_date
    while current_start <= end_date:
        current_end = min(current_start + timedelta(days=CHUNK_DAYS), end_date)
        chunks.append((
            current_start.strftime("%Y-%m-%d"),
            current_end.strftime("%Y-%m-%d")
        ))
        current_start = current_end + timedelta(days=1)

    otype_label = "CE" if option_type == "CALL" else "PE"
    print(f"  Downloading {otype_label} {expiry_type} {strike_offset} in {len(chunks)} chunks ({CHUNK_DAYS}-day windows)")

    for i, (chunk_from, chunk_to) in enumerate(chunks, 1):
        print(f"    Chunk {i}/{len(chunks)}: {chunk_from} to {chunk_to}", end="")

        response = client.get_expired_option_data(
            security_id=config['security_id'],
            exchange_segment=config['exchange_segment'],
            instrument_type=config['instrument_type'],
            interval=RESOLUTION,
            expiry_code=expiry_code,
            expiry_flag=expiry_type,
            strike=strike_offset,
            option_type=option_type,
            required_data=REQUIRED_DATA_FIELDS,
            from_date=chunk_from,
            to_date=chunk_to,
        )

        if response['status'] == 'success' and response['data']:
            data = response['data']
            df = _parse_option_response(data, option_type, expiry_type, strike_offset)
            if df is not None and not df.empty:
                all_data.append(df)
                print(f" -> {len(df)} candles")
            else:
                print(f" -> No candles in response")
        else:
            error = response.get('error', 'Unknown error')
            print(f" -> FAILED: {error}")
            logger.error(f"Option download failed for {otype_label} {expiry_type} {strike_offset} "
                         f"{chunk_from}-{chunk_to}: {error}")

        time.sleep(API_DELAY_SECONDS)

    if all_data:
        combined = pd.concat(all_data, ignore_index=True)
        combined = combined.sort_values('Datetime').drop_duplicates(subset='Datetime').reset_index(drop=True)
        print(f"  Total candles for {otype_label} {expiry_type} {strike_offset}: {len(combined)}")
        return combined

    print(f"  No data downloaded for {otype_label} {expiry_type} {strike_offset}.")
    return None


def download_option_for_days(client, option_type, expiry_type, strike_offset,
                             problem_days, expiry_code=0):
    """
    Download option data for specific problem days only.
    Same pattern as Fyers fill_problem_days().
    """
    config = get_options_config()
    all_data = []
    otype_label = "CE" if option_type == "CALL" else "PE"

    print(f"  -> Downloading {len(problem_days)} problem days for {otype_label} {expiry_type} {strike_offset}")

    for day in problem_days:
        # For single day: from=day, to=next day (non-inclusive)
        next_day = (datetime.strptime(day, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")

        response = client.get_expired_option_data(
            security_id=config['security_id'],
            exchange_segment=config['exchange_segment'],
            instrument_type=config['instrument_type'],
            interval=RESOLUTION,
            expiry_code=expiry_code,
            expiry_flag=expiry_type,
            strike=strike_offset,
            option_type=option_type,
            required_data=REQUIRED_DATA_FIELDS,
            from_date=day,
            to_date=next_day,
        )

        if response['status'] == 'success' and response['data']:
            data = response['data']
            df = _parse_option_response(data, option_type, expiry_type, strike_offset)
            if df is not None and not df.empty:
                all_data.append(df)
                print(f"    {day}: {len(df)} candles")
            else:
                print(f"    {day}: No data")
        else:
            print(f"    {day}: FAILED")

        time.sleep(API_DELAY_SECONDS)

    if all_data:
        return pd.concat(all_data, ignore_index=True)
    return None


def _parse_option_response(data, option_type, expiry_type, strike_offset):
    """
    Parse the rolling option API response into a DataFrame.
    Response format: dict with arrays for each requested field.
    """
    try:
        # API returns arrays: open, high, low, close, iv, volume, oi, spot, strike, timestamp
        if 'open' not in data or len(data.get('open', [])) == 0:
            return None

        df = pd.DataFrame({
            'timestamp': data.get('timestamp', []),
            'Open': data.get('open', []),
            'High': data.get('high', []),
            'Low': data.get('low', []),
            'Close': data.get('close', []),
            'Volume': data.get('volume', []),
            'OI': data.get('oi', []),
            'IV': data.get('iv', []),
            'Spot': data.get('spot', []),
            'Strike': data.get('strike', []),
        })

        # Convert epoch to IST datetime
        df['Datetime'] = pd.to_datetime(df['timestamp'], unit='s', utc=True)
        df['Datetime'] = df['Datetime'].dt.tz_convert('Asia/Kolkata').dt.tz_localize(None)

        # Add metadata columns
        df['Option_Type'] = "CE" if option_type == "CALL" else "PE"
        df['Expiry_Type'] = expiry_type
        df['Strike_Offset'] = strike_offset

        # Select final columns
        df = df[['Datetime', 'Open', 'High', 'Low', 'Close', 'Volume', 'OI',
                 'IV', 'Spot', 'Strike', 'Option_Type', 'Expiry_Type', 'Strike_Offset']]

        return df

    except Exception as e:
        logger.error(f"Error parsing option response: {e}")
        return None
