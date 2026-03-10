import numpy as np
import pandas as pd
import logging
from math import log, sqrt, exp

from config.settings import RISK_FREE_RATE

logger = logging.getLogger(__name__)

try:
    from numba import njit, prange
    HAS_NUMBA = True
except ImportError:
    HAS_NUMBA = False
    logger.warning("Numba not installed. Greeks computation will be slower.")


# ─── Normal Distribution (Numba-compatible) ───

def _norm_cdf_python(x):
    """Standard normal CDF using Abramowitz & Stegun approximation."""
    a1 = 0.254829592
    a2 = -0.284496736
    a3 = 1.421413741
    a4 = -1.453152027
    a5 = 1.061405429
    p = 0.3275911

    sign = 1.0 if x >= 0 else -1.0
    x = abs(x)
    t = 1.0 / (1.0 + p * x)
    y = 1.0 - (((((a5 * t + a4) * t) + a3) * t + a2) * t + a1) * t * exp(-x * x / 2.0)
    return 0.5 * (1.0 + sign * y)


def _norm_pdf_python(x):
    """Standard normal PDF."""
    return exp(-0.5 * x * x) / sqrt(2.0 * 3.141592653589793)


if HAS_NUMBA:
    @njit(cache=True)
    def norm_cdf(x):
        a1 = 0.254829592
        a2 = -0.284496736
        a3 = 1.421413741
        a4 = -1.453152027
        a5 = 1.061405429
        p = 0.3275911
        sign = 1.0 if x >= 0 else -1.0
        x = abs(x)
        t = 1.0 / (1.0 + p * x)
        y = 1.0 - (((((a5 * t + a4) * t) + a3) * t + a2) * t + a1) * t * exp(-x * x / 2.0)
        return 0.5 * (1.0 + sign * y)

    @njit(cache=True)
    def norm_pdf(x):
        return exp(-0.5 * x * x) / sqrt(2.0 * 3.141592653589793)

    @njit(cache=True)
    def _black76_greeks_single(spot, strike, dte_years, iv, r, is_call):
        """Compute Black-76 Greeks for a single option."""
        if dte_years <= 0.0 or iv <= 0.0 or spot <= 0.0 or strike <= 0.0:
            return 0.0, 0.0, 0.0, 0.0

        # Forward price
        F = spot * exp(r * dte_years)
        sqrt_t = sqrt(dte_years)
        d1 = (log(F / strike) + 0.5 * iv * iv * dte_years) / (iv * sqrt_t)
        d2 = d1 - iv * sqrt_t

        discount = exp(-r * dte_years)

        if is_call:
            delta = discount * norm_cdf(d1)
        else:
            delta = -discount * norm_cdf(-d1)

        gamma = discount * norm_pdf(d1) / (F * iv * sqrt_t)

        vega = F * discount * norm_pdf(d1) * sqrt_t / 100.0  # per 1% IV change

        if is_call:
            theta = ((-F * discount * norm_pdf(d1) * iv / (2.0 * sqrt_t))
                     - r * strike * discount * norm_cdf(d2)
                     + r * F * discount * norm_cdf(d1)) / 365.0  # per day
        else:
            theta = ((-F * discount * norm_pdf(d1) * iv / (2.0 * sqrt_t))
                     + r * strike * discount * norm_cdf(-d2)
                     - r * F * discount * norm_cdf(-d1)) / 365.0

        return delta, gamma, theta, vega

    @njit(parallel=True, cache=True)
    def compute_greeks_vectorized(spot_arr, strike_arr, dte_arr, iv_arr, is_call_arr, r):
        """Compute Greeks for arrays of options using Numba parallel."""
        n = len(spot_arr)
        delta = np.empty(n, dtype=np.float64)
        gamma = np.empty(n, dtype=np.float64)
        theta = np.empty(n, dtype=np.float64)
        vega = np.empty(n, dtype=np.float64)

        for i in prange(n):
            d, g, t, v = _black76_greeks_single(
                spot_arr[i], strike_arr[i], dte_arr[i], iv_arr[i], r, is_call_arr[i]
            )
            delta[i] = d
            gamma[i] = g
            theta[i] = t
            vega[i] = v

        return delta, gamma, theta, vega

else:
    # Fallback without Numba
    norm_cdf = _norm_cdf_python
    norm_pdf = _norm_pdf_python

    def _black76_greeks_single(spot, strike, dte_years, iv, r, is_call):
        if dte_years <= 0.0 or iv <= 0.0 or spot <= 0.0 or strike <= 0.0:
            return 0.0, 0.0, 0.0, 0.0

        F = spot * exp(r * dte_years)
        sqrt_t = sqrt(dte_years)
        d1 = (log(F / strike) + 0.5 * iv * iv * dte_years) / (iv * sqrt_t)
        d2 = d1 - iv * sqrt_t

        discount = exp(-r * dte_years)

        if is_call:
            delta = discount * norm_cdf(d1)
        else:
            delta = -discount * norm_cdf(-d1)

        gamma = discount * norm_pdf(d1) / (F * iv * sqrt_t)
        vega = F * discount * norm_pdf(d1) * sqrt_t / 100.0

        if is_call:
            theta = ((-F * discount * norm_pdf(d1) * iv / (2.0 * sqrt_t))
                     - r * strike * discount * norm_cdf(d2)
                     + r * F * discount * norm_cdf(d1)) / 365.0
        else:
            theta = ((-F * discount * norm_pdf(d1) * iv / (2.0 * sqrt_t))
                     + r * strike * discount * norm_cdf(-d2)
                     - r * F * discount * norm_cdf(-d1)) / 365.0

        return delta, gamma, theta, vega

    def compute_greeks_vectorized(spot_arr, strike_arr, dte_arr, iv_arr, is_call_arr, r):
        n = len(spot_arr)
        delta = np.empty(n, dtype=np.float64)
        gamma = np.empty(n, dtype=np.float64)
        theta = np.empty(n, dtype=np.float64)
        vega = np.empty(n, dtype=np.float64)

        for i in range(n):
            d, g, t, v = _black76_greeks_single(
                spot_arr[i], strike_arr[i], dte_arr[i], iv_arr[i], r, is_call_arr[i]
            )
            delta[i] = d
            gamma[i] = g
            theta[i] = t
            vega[i] = v

        return delta, gamma, theta, vega


def add_greeks_to_dataframe(df, r=None):
    """
    Add Black-76 Greeks columns to an options DataFrame.
    Requires: Datetime, Spot, Strike, IV, Option_Type columns.
    DTE is computed from Datetime (no look-ahead bias - uses only current candle info).
    """
    r = r or RISK_FREE_RATE
    df = df.copy()

    # Compute DTE: This is an approximation using IV's time structure.
    # For expired options on rolling basis, we estimate DTE from the data.
    # The Dhan API provides rolling data relative to expiry, so DTE decreases within each expiry cycle.
    # We compute fractional DTE as trading minutes remaining / total trading minutes per year.
    # This avoids look-ahead bias: we only use the current candle's timestamp.

    df['Datetime'] = pd.to_datetime(df['Datetime'])

    # DTE estimation: for rolling option data, we need the expiry date.
    # Since Dhan rolling data resets at each expiry, we detect expiry boundaries
    # by finding where DTE would reset (strike offset resets to ATM).
    # For now, we use IV-implied DTE approximation or set from expiry metadata.
    # Placeholder: set DTE = 0 for computation, to be filled by data_cleaner.
    if 'DTE' not in df.columns:
        df['DTE'] = 0.0
        logger.warning("DTE column not found. Greeks require DTE to be set by data_cleaner first.")
        return df

    # Prepare arrays
    spot_arr = df['Spot'].values.astype(np.float64)
    strike_arr = df['Strike'].values.astype(np.float64)
    dte_arr = df['DTE'].values.astype(np.float64) / 365.0  # Convert days to years
    iv_arr = df['IV'].values.astype(np.float64) / 100.0  # Convert percentage to decimal
    is_call_arr = (df['Option_Type'] == 'CE').values

    delta, gamma, theta, vega = compute_greeks_vectorized(
        spot_arr, strike_arr, dte_arr, iv_arr, is_call_arr, r
    )

    df['Delta'] = delta
    df['Gamma'] = gamma
    df['Theta'] = theta
    df['Vega'] = vega

    return df
