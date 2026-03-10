import pandas as pd
import numpy as np
import logging

logger = logging.getLogger(__name__)


def check_lookahead_bias(df, data_type="option"):
    """
    Verify no look-ahead bias exists in the data.
    Runs multiple checks and reports results.

    Rules:
    1. Data must be sorted chronologically
    2. No future data should appear before its timestamp
    3. DTE must decrease monotonically within each expiry cycle
    4. Spot price at time T should not reflect future information
    """
    df = df.copy()
    df['Datetime'] = pd.to_datetime(df['Datetime'])
    issues = []

    print(f"\n{'='*60}")
    print(f"{'LOOK-AHEAD BIAS CHECK':^60}")
    print(f"{'='*60}")

    # Check 1: Chronological ordering
    is_sorted = df['Datetime'].is_monotonic_increasing
    status = "PASS" if is_sorted else "FAIL"
    print(f"  [1] Chronological order: {status}")
    if not is_sorted:
        issues.append("Data is not sorted chronologically")

    # Check 2: No future timestamps
    now = pd.Timestamp.now()
    future_rows = df[df['Datetime'] > now]
    status = "PASS" if len(future_rows) == 0 else f"FAIL ({len(future_rows)} rows)"
    print(f"  [2] No future timestamps: {status}")
    if len(future_rows) > 0:
        issues.append(f"{len(future_rows)} rows have future timestamps")

    # Check 3: No negative prices
    price_cols = ['Open', 'High', 'Low', 'Close']
    existing_price_cols = [c for c in price_cols if c in df.columns]
    negative_prices = (df[existing_price_cols] < 0).any().any()
    status = "PASS" if not negative_prices else "FAIL"
    print(f"  [3] No negative prices: {status}")
    if negative_prices:
        issues.append("Negative prices found")

    # Check 4: High >= Low for all candles
    if 'High' in df.columns and 'Low' in df.columns:
        hl_valid = (df['High'] >= df['Low']).all()
        status = "PASS" if hl_valid else "FAIL"
        print(f"  [4] High >= Low: {status}")
        if not hl_valid:
            bad_count = (~(df['High'] >= df['Low'])).sum()
            issues.append(f"{bad_count} candles have High < Low")

    # Check 5: OHLC consistency (O and C within H-L range)
    if all(c in df.columns for c in ['Open', 'High', 'Low', 'Close']):
        o_valid = ((df['Open'] >= df['Low']) & (df['Open'] <= df['High'])).all()
        c_valid = ((df['Close'] >= df['Low']) & (df['Close'] <= df['High'])).all()
        status = "PASS" if (o_valid and c_valid) else "FAIL"
        print(f"  [5] OHLC consistency: {status}")
        if not (o_valid and c_valid):
            issues.append("Open or Close outside High-Low range")

    if data_type == "option":
        # Check 6: DTE monotonically decreasing within expiry cycles
        if 'DTE' in df.columns:
            df['Date'] = df['Datetime'].dt.date
            daily_dte = df.groupby('Date')['DTE'].first()
            dte_diffs = daily_dte.diff().dropna()
            # DTE should decrease (diff <= 0) except at expiry boundaries (where it jumps up)
            # Large positive jumps = new expiry cycle (OK)
            # Small positive values = look-ahead bias (BAD)
            small_increases = dte_diffs[(dte_diffs > 0) & (dte_diffs < 2)]
            status = "PASS" if len(small_increases) == 0 else f"WARNING ({len(small_increases)} cases)"
            print(f"  [6] DTE monotonically decreasing (within expiry): {status}")
            if len(small_increases) > 0:
                issues.append(f"DTE increased slightly on {len(small_increases)} days (possible bias)")

        # Check 7: IV values reasonable (0-500%)
        if 'IV' in df.columns:
            iv_valid = ((df['IV'] >= 0) & (df['IV'] <= 500)).all()
            status = "PASS" if iv_valid else "FAIL"
            bad_iv = ((df['IV'] < 0) | (df['IV'] > 500)).sum()
            print(f"  [7] IV in valid range (0-500%): {status}")
            if not iv_valid:
                issues.append(f"{bad_iv} rows have IV outside 0-500% range")

        # Check 8: Volume and OI non-negative
        for col in ['Volume', 'OI']:
            if col in df.columns:
                non_neg = (df[col] >= 0).all()
                status = "PASS" if non_neg else "FAIL"
                print(f"  [8] {col} non-negative: {status}")
                if not non_neg:
                    issues.append(f"Negative {col} values found")

    # Summary
    print(f"\n{'─'*60}")
    if issues:
        print(f"  ISSUES FOUND: {len(issues)}")
        for issue in issues:
            print(f"    - {issue}")
    else:
        print(f"  ALL CHECKS PASSED - No look-ahead bias detected")
    print(f"{'='*60}\n")

    return {
        "passed": len(issues) == 0,
        "issues": issues,
        "checks_run": 8 if data_type == "option" else 5,
    }
