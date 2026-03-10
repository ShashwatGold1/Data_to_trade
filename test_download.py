"""
TEST SCRIPT - Download 1 month of data to verify everything works.

What this does:
  1. Connects to Dhan API (verifies your credentials)
  2. Downloads 1 month of Nifty 50 SPOT data (1-min candles)
  3. Downloads 1 month of 1 option: CE WEEK ATM (1-min candles)
  4. Shows you what the data looks like
  5. Verifies completeness (same as your Fyers verification)

How to run:
  python test_download.py
"""

import sys
import os
import logging

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.settings import LOGS_DIR, DATA_DIR, REQUIRED_DATA_FIELDS
from src.api.dhan_client import DhanClient
from src.api.security_master import get_spot_config, get_options_config
from src.validation.quality_checks import get_trading_days, calculate_expected_candles, verify_data_completeness
from src.downloaders.spot_downloader import download_spot_data
from src.downloaders.options_downloader import download_option_data

# ─── TEST SETTINGS (change these to test different periods) ───
TEST_FROM = "2025-01-01"
TEST_TO = "2025-01-31"


def main():
    # Setup
    os.makedirs(LOGS_DIR, exist_ok=True)
    os.makedirs(DATA_DIR / "processed" / "spot", exist_ok=True)
    os.makedirs(DATA_DIR / "processed" / "options", exist_ok=True)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s: %(message)s')

    print(f"\n{'='*70}")
    print(f"{'TEST DOWNLOAD':^70}")
    print(f"{'='*70}")
    print(f"  Period:  {TEST_FROM} to {TEST_TO}")
    print(f"  Spot:    Nifty 50 index (1-min candles)")
    print(f"  Option:  CE WEEK ATM (1-min candles)")
    print(f"{'='*70}\n")

    # ─── Step 1: Connect to Dhan ───
    print("Step 1: Connecting to Dhan API...")
    try:
        client = DhanClient()
        connected = client.verify_connection()
        if not connected:
            print("\nConnection FAILED. Check your credentials in config/settings.py")
            print("  - client_id and access_token must be correct")
            print("  - access_token expires every 24 hours")
            return
    except Exception as e:
        print(f"\nConnection FAILED: {e}")
        print("Check your credentials in config/settings.py")
        return

    # ─── Step 2: Download Spot Data ───
    print(f"\n{'─'*70}")
    print("Step 2: Downloading Nifty 50 SPOT data...")
    print(f"{'─'*70}")

    spot_df = download_spot_data(client, TEST_FROM, TEST_TO)

    if spot_df is not None and not spot_df.empty:
        print(f"\n  SPOT data preview (first 5 rows):")
        print(spot_df.head().to_string(index=False))
        print(f"\n  SPOT data preview (last 5 rows):")
        print(spot_df.tail().to_string(index=False))
        print(f"\n  Shape: {spot_df.shape}")
        print(f"  Date range: {spot_df['Datetime'].min()} to {spot_df['Datetime'].max()}")

        # Verify completeness
        trading_days = get_trading_days(TEST_FROM, TEST_TO)
        expected = calculate_expected_candles(len(trading_days))
        verification = verify_data_completeness(spot_df, expected, trading_days)

        print(f"\n  Verification:")
        print(f"    Status:        {verification['status']}")
        print(f"    Completeness:  {verification['completeness_pct']}%")
        print(f"    Actual/Expected: {verification['actual_candles']:,}/{verification['expected_candles']:,}")
        print(f"    Missing days:  {len(verification['missing_days'])}")
        print(f"    Incomplete days: {len(verification['incomplete_days'])}")

        if verification['missing_candles_details']:
            print(f"\n  Missing candle details:")
            for detail in verification['missing_candles_details'][:3]:
                print(f"    {detail['date']}: {detail['missing_count']} missing")
                if detail['missing_timestamps']:
                    print(f"      First few: {detail['missing_timestamps'][:5]}")

        # Save test file
        filepath = DATA_DIR / "processed" / "spot" / "NIFTY50_spot_1min_TEST.parquet"
        spot_df.to_parquet(filepath, index=False, engine='pyarrow')
        print(f"\n  Saved to: {filepath}")
    else:
        print("  No spot data received. Check API response above for errors.")

    # ─── Step 3: Download Option Data ───
    print(f"\n{'─'*70}")
    print("Step 3: Downloading CE WEEK ATM option data...")
    print(f"{'─'*70}")

    option_df = download_option_data(
        client=client,
        option_type="CALL",
        expiry_type="WEEK",
        strike_offset="ATM",
        range_from=TEST_FROM,
        range_to=TEST_TO,
    )

    if option_df is not None and not option_df.empty:
        print(f"\n  OPTION data preview (first 5 rows):")
        print(option_df.head().to_string(index=False))
        print(f"\n  OPTION data preview (last 5 rows):")
        print(option_df.tail().to_string(index=False))
        print(f"\n  Shape: {option_df.shape}")
        print(f"  Columns: {list(option_df.columns)}")
        print(f"  Date range: {option_df['Datetime'].min()} to {option_df['Datetime'].max()}")
        print(f"  Strike range: {option_df['Strike'].min()} - {option_df['Strike'].max()}")
        print(f"  IV range: {option_df['IV'].min():.2f} - {option_df['IV'].max():.2f}")
        print(f"  Spot range: {option_df['Spot'].min()} - {option_df['Spot'].max()}")

        # Verify completeness
        trading_days = get_trading_days(TEST_FROM, TEST_TO)
        expected = calculate_expected_candles(len(trading_days))
        verification = verify_data_completeness(option_df, expected, trading_days)

        print(f"\n  Verification:")
        print(f"    Status:        {verification['status']}")
        print(f"    Completeness:  {verification['completeness_pct']}%")
        print(f"    Actual/Expected: {verification['actual_candles']:,}/{verification['expected_candles']:,}")
        print(f"    Missing days:  {len(verification['missing_days'])}")
        print(f"    Incomplete days: {len(verification['incomplete_days'])}")

        if verification['missing_candles_details']:
            print(f"\n  Missing candle details:")
            for detail in verification['missing_candles_details'][:3]:
                print(f"    {detail['date']}: {detail['missing_count']} missing")
                if detail['missing_timestamps']:
                    print(f"      First few: {detail['missing_timestamps'][:5]}")

        # Save test file
        filepath = DATA_DIR / "processed" / "options" / "CE_WEEK_ATM_TEST.parquet"
        option_df.to_parquet(filepath, index=False, engine='pyarrow')
        print(f"\n  Saved to: {filepath}")
    else:
        print("  No option data received. Check API response above for errors.")

    # ─── Summary ───
    print(f"\n{'='*70}")
    print(f"{'TEST COMPLETE':^70}")
    print(f"{'='*70}")
    print(f"  Spot data:   {'YES' if (spot_df is not None and not spot_df.empty) else 'NO'}")
    print(f"  Option data: {'YES' if (option_df is not None and not option_df.empty) else 'NO'}")
    print(f"\n  If both say YES, your setup is working correctly.")
    print(f"  Next: run 'python main.py download --all' for the full 5-year download.")
    print(f"{'='*70}\n")


if __name__ == '__main__':
    main()
