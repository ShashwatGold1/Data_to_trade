import pandas as pd
import time
import logging
from datetime import datetime

from config.settings import (
    DATE_RANGE, STRIKE_OFFSETS, OPTION_TYPES, EXPIRY_TYPES,
    MAX_RETRIES, RETRY_DELAY_SECONDS,
)
from src.storage.metadata import (
    load_data_status, save_data_status, get_option_key,
    update_status_entry, is_entry_complete,
)
from src.storage.parquet_store import (
    save_spot_data, load_spot_data, get_spot_filename,
    save_option_data, load_option_data, get_option_filename,
)
from src.validation.quality_checks import (
    get_trading_days, calculate_expected_candles, verify_data_completeness,
)
from src.downloaders.spot_downloader import download_spot_data, download_spot_for_days
from src.downloaders.options_downloader import download_option_data, download_option_for_days

logger = logging.getLogger(__name__)


def fill_problem_days(download_func, problem_days, existing_data, **kwargs):
    """
    Download data for missing or incomplete days and merge with existing data.
    Same pattern as Fyers fill_problem_days().
    """
    if not problem_days:
        return existing_data

    print(f"  -> Downloading {len(problem_days)} problem days: "
          f"{problem_days[:5]}{'...' if len(problem_days) > 5 else ''}")

    new_data = download_func(problem_days=problem_days, **kwargs)

    if new_data is not None and not new_data.empty:
        if existing_data is not None and not existing_data.empty:
            existing_data = existing_data.copy()
            existing_data['Datetime'] = pd.to_datetime(existing_data['Datetime'])
            new_data['Datetime'] = pd.to_datetime(new_data['Datetime'])

            existing_data['Date'] = existing_data['Datetime'].dt.date.astype(str)
            # Remove old data for problem days before merging
            existing_data = existing_data[~existing_data['Date'].isin(problem_days)].drop(columns=['Date'])
            # Merge with new data
            merged = pd.concat([existing_data, new_data], ignore_index=True)
            merged = merged.sort_values('Datetime').drop_duplicates(subset='Datetime').reset_index(drop=True)
            print(f"  -> Total candles after merge: {len(merged)}")
            return merged
        else:
            return new_data

    return existing_data


def download_with_verification(download_func, fill_func, trading_days,
                               expected_candles, retries=None, **kwargs):
    """
    Download with retry on failure. Exact same pattern as Fyers download_with_verification().
    Attempt 1: Download full range.
    Attempt 2+: Download ONLY missing/incomplete days and merge.
    """
    retries = retries or MAX_RETRIES
    current_data = None
    current_verification = None

    for attempt in range(retries):
        print(f"\n  {'─'*50}")
        print(f"  Attempt {attempt + 1}/{retries}")
        print(f"  {'─'*50}")

        if attempt == 0:
            # First attempt: download full range
            current_data = download_func(**kwargs)
            current_verification = verify_data_completeness(current_data, expected_candles, trading_days)
        else:
            # Subsequent attempts: download only missing/incomplete days
            if current_verification:
                problem_days = current_verification['missing_days'] + current_verification['incomplete_days']

                if len(problem_days) > 0:
                    print(f"  Fixing {len(problem_days)} problem days:")
                    print(f"    Missing: {len(current_verification['missing_days'])} days")
                    print(f"    Incomplete: {len(current_verification['incomplete_days'])} days")

                    current_data = fill_problem_days(
                        fill_func, problem_days, current_data, **kwargs
                    )
                    current_verification = verify_data_completeness(
                        current_data, expected_candles, trading_days
                    )
                else:
                    print("  -> No problem days to fix")

        # Display results
        if current_verification:
            print(f"\n  Result: {current_verification['actual_candles']}/{current_verification['expected_candles']} "
                  f"candles ({current_verification['completeness_pct']}%)")
            print(f"  Status: {current_verification['status']}")
            print(f"  Missing days: {len(current_verification['missing_days'])}")
            print(f"  Incomplete days: {len(current_verification['incomplete_days'])}")

            if current_verification['status'] == 'complete':
                print(f"  COMPLETE on attempt {attempt + 1}")
                return current_data, current_verification, {
                    "candles": current_verification['actual_candles'],
                    "attempt": attempt + 1,
                }
        else:
            print("  Download failed")

        problem_count = 0
        if current_verification:
            problem_count = len(current_verification['missing_days']) + len(current_verification['incomplete_days'])

        if attempt < retries - 1 and problem_count > 0:
            print(f"\n  -> Retrying to fix {problem_count} remaining problem days...")
            time.sleep(RETRY_DELAY_SECONDS)

    # After all retries
    if current_verification:
        return current_data, current_verification, {
            "candles": current_verification['actual_candles'],
            "attempt": retries,
        }

    failed_verification = verify_data_completeness(None, expected_candles, trading_days)
    return None, failed_verification, {"candles": 0, "attempt": retries}


def _process_single_download(client, status_data, section, key, filename,
                              load_func, save_func, download_full_func, download_days_func,
                              trading_days, expected_candles, range_from, range_to,
                              download_kwargs, fill_kwargs):
    """
    Process a single download target (spot or one option combo).
    Handles: skip-if-complete, verify existing, fix gaps, fresh download.
    Same logic as inside Fyers master_download() loop.
    """
    # Check if already marked complete in status
    if is_entry_complete(status_data, section, key):
        existing = load_func(filename)
        if existing is not None and not existing.empty:
            print(f"  Data complete ({len(existing)} candles). Skipping.")
            return "successful", status_data

    # Check if file exists
    existing = load_func(filename)
    if existing is not None and not existing.empty:
        print(f"  Existing file found: {len(existing)} candles")
        verification = verify_data_completeness(existing, expected_candles, trading_days)

        print(f"    Status: {verification['completeness_pct']}% complete")
        print(f"    Candles: {verification['actual_candles']}/{verification['expected_candles']}")
        print(f"    Missing days: {len(verification['missing_days'])}")
        print(f"    Incomplete days: {len(verification['incomplete_days'])}")

        for detail in verification['missing_candles_details']:
            print(f"      Date: {detail['date']} | Missing: {detail['missing_count']} candles")
            if detail['missing_timestamps']:
                print(f"        Timestamps: {detail['missing_timestamps'][:5]}")

        if verification['status'] == 'complete':
            print("  Data is complete. Skipping.\n")
            status_data = update_status_entry(
                status_data, section, key, verification,
                range_from, range_to, len(trading_days),
            )
            save_data_status(status_data)
            return "successful", status_data

        # Fix problem days
        problem_days = verification['missing_days'] + verification['incomplete_days']
        if len(problem_days) > 0:
            print(f"  Total problem days: {len(problem_days)}")

            fixed_data = fill_problem_days(
                download_days_func, problem_days, existing, **fill_kwargs
            )

            if fixed_data is not None and not fixed_data.empty:
                final_verification = verify_data_completeness(fixed_data, expected_candles, trading_days)
                save_func(fixed_data, filename)
                status_data = update_status_entry(
                    status_data, section, key, final_verification,
                    range_from, range_to, len(trading_days),
                )
                save_data_status(status_data)

                if final_verification['status'] == 'complete':
                    print(f"  Successfully fixed all problem days!")
                    return "successful", status_data
                else:
                    print(f"  Still incomplete: {final_verification['completeness_pct']}%")
                    return "incomplete", status_data

    # Fresh download with verification
    data, verification, best_attempt = download_with_verification(
        download_func=download_full_func,
        fill_func=download_days_func,
        trading_days=trading_days,
        expected_candles=expected_candles,
        **download_kwargs,
    )

    status_data = update_status_entry(
        status_data, section, key, verification,
        range_from, range_to, len(trading_days),
        retry_count=best_attempt['attempt'],
        best_attempt=best_attempt,
    )

    if verification['status'] == 'complete':
        save_func(data, filename)
        save_data_status(status_data)
        print(f"\n  SUCCESS: saved")
        return "successful", status_data

    elif data is not None and not data.empty:
        save_func(data, filename)
        save_data_status(status_data)

        print(f"\n  INCOMPLETE:")
        print(f"    Completeness: {verification['completeness_pct']}%")
        print(f"    Missing days: {len(verification['missing_days'])}")
        print(f"    Incomplete days: {len(verification['incomplete_days'])}")

        for detail in verification.get('missing_candles_details', []):
            print(f"      Date: {detail['date']} | Missing: {detail['missing_count']} candles")
            if detail['missing_timestamps']:
                print(f"        Timestamps: {detail['missing_timestamps'][:5]}")

        print(f"  Using best available data: {verification['actual_candles']} candles")
        return "incomplete", status_data

    else:
        save_data_status(status_data)
        print(f"\n  FAILED")
        return "failed", status_data


def master_download_spot(client, range_from=None, range_to=None):
    """Download Nifty 50 spot index data."""
    range_from = range_from or DATE_RANGE['from']
    range_to = range_to or DATE_RANGE['to']

    status_data = load_data_status()
    trading_days = get_trading_days(range_from, range_to)
    expected_candles = calculate_expected_candles(len(trading_days))
    filename = get_spot_filename()

    print(f"\n{'='*90}")
    print(f"{' NIFTY 50 SPOT DATA DOWNLOAD ':=^90}")
    print(f"{'='*90}")
    print(f"  Date Range: {range_from} to {range_to}")
    print(f"  Trading Days: {len(trading_days)}")
    print(f"  Expected Candles: {expected_candles:,}")
    print(f"{'='*90}\n")

    result, status_data = _process_single_download(
        client=client,
        status_data=status_data,
        section="NIFTY",
        key="spot_1min",
        filename=filename,
        load_func=load_spot_data,
        save_func=save_spot_data,
        download_full_func=lambda **kw: download_spot_data(client, range_from, range_to),
        download_days_func=lambda problem_days, **kw: download_spot_for_days(client, problem_days),
        trading_days=trading_days,
        expected_candles=expected_candles,
        range_from=range_from,
        range_to=range_to,
        download_kwargs={},
        fill_kwargs={},
    )

    print(f"\n{'='*90}")
    print(f"  Spot Download Result: {result.upper()}")
    print(f"{'='*90}\n")

    return result


def master_download_options(client, range_from=None, range_to=None):
    """
    Download all expired options data.
    Loops through all strike offsets x option types x expiry types.
    Same pattern as Fyers master_download().
    """
    range_from = range_from or DATE_RANGE['from']
    range_to = range_to or DATE_RANGE['to']

    status_data = load_data_status()
    trading_days = get_trading_days(range_from, range_to)
    expected_candles = calculate_expected_candles(len(trading_days))

    # Build list of all download targets
    targets = []
    for option_type in OPTION_TYPES:
        for expiry_type in EXPIRY_TYPES:
            for strike_offset in STRIKE_OFFSETS:
                targets.append((option_type, expiry_type, strike_offset))

    successful = []
    incomplete = []
    failed = []

    print(f"\n{'='*120}")
    print(f"{' NIFTY OPTIONS DATA DOWNLOAD ':=^120}")
    print(f"{'='*120}")
    print(f"  Date Range: {range_from} to {range_to}")
    print(f"  Trading Days: {len(trading_days)}")
    print(f"  Expected Candles per target: {expected_candles:,}")
    print(f"  Total targets: {len(targets)} ({len(STRIKE_OFFSETS)} strikes x {len(OPTION_TYPES)} types x {len(EXPIRY_TYPES)} expiries)")
    print(f"{'='*120}\n")

    for i, (option_type, expiry_type, strike_offset) in enumerate(targets, 1):
        key = get_option_key(option_type, expiry_type, strike_offset)
        filename = get_option_filename(option_type, expiry_type, strike_offset)
        otype_label = "CE" if option_type == "CALL" else "PE"

        print(f"\n{'='*90}")
        print(f" [{i}/{len(targets)}] {otype_label} {expiry_type} {strike_offset} ".center(90, '─'))
        print(f"{'='*90}")

        result, status_data = _process_single_download(
            client=client,
            status_data=status_data,
            section="options",
            key=key,
            filename=filename,
            load_func=load_option_data,
            save_func=save_option_data,
            download_full_func=lambda **kw: download_option_data(
                client, option_type, expiry_type, strike_offset, range_from, range_to
            ),
            download_days_func=lambda problem_days, **kw: download_option_for_days(
                client, option_type, expiry_type, strike_offset, problem_days
            ),
            trading_days=trading_days,
            expected_candles=expected_candles,
            range_from=range_from,
            range_to=range_to,
            download_kwargs={},
            fill_kwargs={},
        )

        if result == "successful":
            successful.append(key)
        elif result == "incomplete":
            incomplete.append(key)
        else:
            failed.append(key)

        time.sleep(1)

    # ─── Final Summary ───
    print(f"\n{'='*120}")
    print(f"{'── OPTIONS DOWNLOAD SUMMARY ──':─^120}")
    print(f"{'='*120}")
    print(f"  Successful: {len(successful)}/{len(targets)}")
    print(f"  Incomplete: {len(incomplete)}/{len(targets)}")
    print(f"  Failed:     {len(failed)}/{len(targets)}")

    # Aggregate statistics
    total_expected = 0
    total_actual = 0
    total_missing_days = 0
    total_incomplete_days = 0

    options_status = status_data.get('options', {})
    for key_name, entry in options_status.items():
        total_expected += entry.get('expected_candles', 0)
        total_actual += entry.get('actual_candles', 0)
        total_missing_days += len(entry.get('missing_days', []))
        total_incomplete_days += len(entry.get('incomplete_days', []))

    total_missing = total_expected - total_actual

    print(f"\n{'── AGGREGATE STATISTICS ──':─^60}")
    print(f"  Total Expected Candles: {total_expected:,}")
    print(f"  Total Actual Candles:   {total_actual:,}")
    print(f"  Total Missing Candles:  {total_missing:,}")
    if total_expected > 0:
        print(f"  Overall Completeness:   {(total_actual / total_expected * 100):.2f}%")
    print(f"  Total Missing Days:     {total_missing_days}")
    print(f"  Total Incomplete Days:  {total_incomplete_days}")

    if successful:
        print(f"\n  Complete ({len(successful)}):")
        for key_name in successful[:10]:
            print(f"    {key_name}")
        if len(successful) > 10:
            print(f"    ... and {len(successful) - 10} more")

    if incomplete:
        print(f"\n  Incomplete ({len(incomplete)}):")
        for key_name in incomplete:
            pct = options_status.get(key_name, {}).get('completeness_pct', 0)
            print(f"    {key_name} ({pct}%)")

    if failed:
        print(f"\n  Failed ({len(failed)}):")
        for key_name in failed:
            print(f"    {key_name}")

    print(f"\n{'='*120}\n")

    return successful, incomplete, failed
