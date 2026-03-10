import sys
import os
import logging
from datetime import datetime

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.settings import DATE_RANGE, LOGS_DIR, DATA_DIR
from src.api.dhan_client import get_dhan_client
from src.api.security_master import validate_security_config
from src.downloaders.download_manager import master_download_spot, master_download_options
from src.processing.greeks import add_greeks_to_dataframe
from src.processing.data_cleaner import clean_spot_data, clean_option_data
from src.storage.parquet_store import load_spot_data, load_option_data, save_option_data, get_spot_filename, get_option_filename
from src.storage.metadata import load_data_status
from src.validation.bias_checks import check_lookahead_bias
from config.settings import OPTION_TYPES, EXPIRY_TYPES, STRIKE_OFFSETS


def setup_logging():
    """Configure logging to file and console."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    log_file = LOGS_DIR / f"app_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)-5s %(name)s: %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler(),
        ]
    )
    logging.info(f"Logging to {log_file}")


def cmd_download_spot():
    """Download Nifty 50 spot index data."""
    client = get_dhan_client()
    master_download_spot(client)


def cmd_download_options():
    """Download all expired options data."""
    client = get_dhan_client()
    master_download_options(client)


def cmd_download_all():
    """Download spot + all options data."""
    client = get_dhan_client()
    master_download_spot(client)
    master_download_options(client)


def cmd_compute_greeks():
    """Compute Black-76 Greeks for all downloaded option data."""
    print(f"\n{'='*90}")
    print(f"{' COMPUTING GREEKS ':=^90}")
    print(f"{'='*90}\n")

    processed = 0
    for option_type in OPTION_TYPES:
        for expiry_type in EXPIRY_TYPES:
            for strike_offset in STRIKE_OFFSETS:
                filename = get_option_filename(option_type, expiry_type, strike_offset)
                df = load_option_data(filename)

                if df is None or df.empty:
                    continue

                otype_label = "CE" if option_type == "CALL" else "PE"
                print(f"  Processing {otype_label} {expiry_type} {strike_offset}...", end="")

                df = clean_option_data(df)
                df = add_greeks_to_dataframe(df)
                save_option_data(df, filename)

                processed += 1
                print(f" done ({len(df)} rows)")

    print(f"\n  Processed {processed} option files.")
    print(f"{'='*90}\n")


def cmd_validate():
    """Run data quality and look-ahead bias checks."""
    print(f"\n{'='*90}")
    print(f"{' DATA VALIDATION ':=^90}")
    print(f"{'='*90}\n")

    # Check spot data
    spot_file = get_spot_filename()
    spot_df = load_spot_data(spot_file)
    if spot_df is not None:
        print("── Spot Data ──")
        check_lookahead_bias(spot_df, data_type="spot")
    else:
        print("  No spot data found.")

    # Check a sample of option data
    sample_checked = 0
    for option_type in OPTION_TYPES:
        for expiry_type in EXPIRY_TYPES:
            filename = get_option_filename(option_type, expiry_type, "ATM")
            df = load_option_data(filename)
            if df is not None and not df.empty:
                otype_label = "CE" if option_type == "CALL" else "PE"
                print(f"── {otype_label} {expiry_type} ATM ──")
                check_lookahead_bias(df, data_type="option")
                sample_checked += 1

    if sample_checked == 0:
        print("  No option data found to validate.")

    # Print status summary
    status = load_data_status()
    print(f"\n{'── STATUS FILE SUMMARY ──':─^60}")
    for section, entries in status.items():
        if isinstance(entries, dict):
            for key, entry in entries.items():
                if isinstance(entry, dict) and 'status' in entry:
                    pct = entry.get('completeness_pct', 0)
                    st = entry.get('status', 'unknown')
                    print(f"  {section}/{key}: {st} ({pct}%)")

    print(f"\n{'='*90}\n")


def cmd_status():
    """Print download status summary."""
    status = load_data_status()

    if not status:
        print("No download status found. Run 'download' first.")
        return

    print(f"\n{'='*90}")
    print(f"{' DOWNLOAD STATUS ':=^90}")
    print(f"{'='*90}\n")

    total = 0
    complete = 0
    incomplete = 0
    failed = 0

    for section, entries in status.items():
        if isinstance(entries, dict):
            for key, entry in entries.items():
                if isinstance(entry, dict) and 'status' in entry:
                    total += 1
                    st = entry.get('status', 'unknown')
                    pct = entry.get('completeness_pct', 0)
                    actual = entry.get('actual_candles', 0)
                    expected = entry.get('expected_candles', 0)

                    if st == 'complete':
                        complete += 1
                    elif st == 'incomplete':
                        incomplete += 1
                        print(f"  INCOMPLETE: {section}/{key} - {pct}% ({actual:,}/{expected:,})")
                    else:
                        failed += 1
                        print(f"  FAILED:     {section}/{key}")

    print(f"\n  Total: {total} | Complete: {complete} | Incomplete: {incomplete} | Failed: {failed}")
    print(f"{'='*90}\n")


def print_usage():
    """Print usage instructions."""
    print("""
Usage: python main.py <command>

Commands:
  download --spot       Download Nifty 50 index 1-min data
  download --options    Download all expired options data
  download --all        Download spot + all options data
  compute-greeks        Compute Black-76 Greeks on downloaded options
  validate              Run quality checks and look-ahead bias verification
  status                Print download progress summary
    """)


if __name__ == '__main__':
    setup_logging()

    # Ensure data directories exist
    for d in [DATA_DIR, DATA_DIR / "raw", DATA_DIR / "processed",
              DATA_DIR / "processed" / "spot", DATA_DIR / "processed" / "options",
              DATA_DIR / "metadata"]:
        os.makedirs(d, exist_ok=True)

    if len(sys.argv) < 2:
        print_usage()
        sys.exit(0)

    command = sys.argv[1].lower()

    if command == 'download':
        if len(sys.argv) < 3:
            print("Specify: --spot, --options, or --all")
            sys.exit(1)
        flag = sys.argv[2].lower()
        validate_security_config()
        if flag == '--spot':
            cmd_download_spot()
        elif flag == '--options':
            cmd_download_options()
        elif flag == '--all':
            cmd_download_all()
        else:
            print(f"Unknown flag: {flag}")
            print_usage()

    elif command == 'compute-greeks':
        cmd_compute_greeks()

    elif command == 'validate':
        cmd_validate()

    elif command == 'status':
        cmd_status()

    else:
        print(f"Unknown command: {command}")
        print_usage()
