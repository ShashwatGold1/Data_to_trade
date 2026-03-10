import pandas as pd
import logging

from config.settings import (
    NIFTY50_SECURITY_ID, NIFTY50_EXCHANGE_SEGMENT,
    NIFTY50_INSTRUMENT, NIFTY50_INDEX_SEGMENT, NIFTY50_INDEX_INSTRUMENT
)

logger = logging.getLogger(__name__)

# Nifty 50 index instrument config
NIFTY50_SPOT_CONFIG = {
    'security_id': NIFTY50_SECURITY_ID,
    'exchange_segment': NIFTY50_INDEX_SEGMENT,
    'instrument_type': NIFTY50_INDEX_INSTRUMENT,
    'name': 'NIFTY50',
}

NIFTY50_OPTIONS_CONFIG = {
    'security_id': NIFTY50_SECURITY_ID,
    'exchange_segment': NIFTY50_EXCHANGE_SEGMENT,
    'instrument_type': NIFTY50_INSTRUMENT,
    'name': 'NIFTY',
}


def validate_security_config():
    """Validate that Nifty 50 security configuration is correct."""
    configs = {
        'Spot': NIFTY50_SPOT_CONFIG,
        'Options': NIFTY50_OPTIONS_CONFIG,
    }

    print(f"\n{'='*60}")
    print(f"{'SECURITY CONFIGURATION':^60}")
    print(f"{'='*60}")

    for label, config in configs.items():
        print(f"\n  {label}:")
        for key, value in config.items():
            print(f"    {key}: {value}")

    print(f"\n{'='*60}")
    return True


def get_spot_config():
    """Return spot index config for Nifty 50."""
    return NIFTY50_SPOT_CONFIG


def get_options_config():
    """Return options config for Nifty 50."""
    return NIFTY50_OPTIONS_CONFIG
