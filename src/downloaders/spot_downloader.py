import pandas as pd
import time
import logging
from datetime import datetime, timedelta

from config.settings import SPOT_CHUNK_DAYS, RESOLUTION, API_DELAY_SECONDS
from src.api.security_master import get_spot_config

logger = logging.getLogger(__name__)


def download_spot_data(client, range_from, range_to):
    """
    Download Nifty 50 index 1-min candles in chunks (max 90 days per request).
    Same pattern as Fyers download_stock_data().
    """
    config = get_spot_config()
    start_date = datetime.strptime(range_from, "%Y-%m-%d")
    end_date = datetime.strptime(range_to, "%Y-%m-%d")

    all_data = []

    # Build 90-day chunks
    chunks = []
    current_start = start_date
    while current_start <= end_date:
        current_end = min(current_start + timedelta(days=SPOT_CHUNK_DAYS), end_date)
        chunks.append((
            current_start.strftime("%Y-%m-%d"),
            current_end.strftime("%Y-%m-%d")
        ))
        current_start = current_end + timedelta(days=1)

    print(f"  Downloading spot data in {len(chunks)} chunks ({SPOT_CHUNK_DAYS}-day windows)")

    for i, (chunk_from, chunk_to) in enumerate(chunks, 1):
        print(f"    Chunk {i}/{len(chunks)}: {chunk_from} to {chunk_to}", end="")

        response = client.get_intraday_data(
            security_id=config['security_id'],
            exchange_segment=config['exchange_segment'],
            instrument_type=config['instrument_type'],
            from_date=chunk_from,
            to_date=chunk_to,
            interval=RESOLUTION,
            oi=True,
        )

        if response['status'] == 'success' and response['data']:
            data = response['data']
            # Response comes as dict with arrays: open, high, low, close, volume, timestamp, open_interest
            if 'open' in data and len(data['open']) > 0:
                df = pd.DataFrame({
                    'timestamp': data.get('timestamp', []),
                    'Open': data.get('open', []),
                    'High': data.get('high', []),
                    'Low': data.get('low', []),
                    'Close': data.get('close', []),
                    'Volume': data.get('volume', []),
                    'OI': data.get('open_interest', [0] * len(data.get('open', []))),
                })
                all_data.append(df)
                print(f" -> {len(df)} candles")
            else:
                print(f" -> No candles in response")
        else:
            error = response.get('error', 'Unknown error')
            print(f" -> FAILED: {error}")
            logger.error(f"Spot download failed for {chunk_from}-{chunk_to}: {error}")

        time.sleep(API_DELAY_SECONDS)

    if all_data:
        combined = pd.concat(all_data, ignore_index=True)

        # Convert epoch to IST datetime
        combined['Datetime'] = pd.to_datetime(combined['timestamp'], unit='s', utc=True)
        combined['Datetime'] = combined['Datetime'].dt.tz_convert('Asia/Kolkata').dt.tz_localize(None)
        combined = combined[['Datetime', 'Open', 'High', 'Low', 'Close', 'Volume', 'OI']]
        combined = combined.sort_values('Datetime').drop_duplicates(subset='Datetime').reset_index(drop=True)

        print(f"  Total spot candles: {len(combined)}")
        return combined

    print("  No spot data downloaded.")
    return None


def download_spot_for_days(client, problem_days):
    """
    Download spot data for specific problem days only.
    Same pattern as Fyers fill_problem_days().
    """
    config = get_spot_config()
    all_data = []

    for day in problem_days:
        response = client.get_intraday_data(
            security_id=config['security_id'],
            exchange_segment=config['exchange_segment'],
            instrument_type=config['instrument_type'],
            from_date=day,
            to_date=day,
            interval=RESOLUTION,
            oi=True,
        )

        if response['status'] == 'success' and response['data']:
            data = response['data']
            if 'open' in data and len(data['open']) > 0:
                df = pd.DataFrame({
                    'timestamp': data.get('timestamp', []),
                    'Open': data.get('open', []),
                    'High': data.get('high', []),
                    'Low': data.get('low', []),
                    'Close': data.get('close', []),
                    'Volume': data.get('volume', []),
                    'OI': data.get('open_interest', [0] * len(data.get('open', []))),
                })
                df['Datetime'] = pd.to_datetime(df['timestamp'], unit='s', utc=True)
                df['Datetime'] = df['Datetime'].dt.tz_convert('Asia/Kolkata').dt.tz_localize(None)
                df = df[['Datetime', 'Open', 'High', 'Low', 'Close', 'Volume', 'OI']]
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
