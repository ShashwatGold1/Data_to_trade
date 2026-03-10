import numpy as np

# Spot data columns (Nifty 50 index 1-min candles)
SPOT_COLUMNS = ['Datetime', 'Open', 'High', 'Low', 'Close', 'Volume', 'OI']

SPOT_DTYPES = {
    'Datetime': 'datetime64[ns]',
    'Open': np.float64,
    'High': np.float64,
    'Low': np.float64,
    'Close': np.float64,
    'Volume': np.int64,
    'OI': np.int64,
}

# Option data columns (expired options 1-min candles)
OPTION_COLUMNS = [
    'Datetime', 'Open', 'High', 'Low', 'Close',
    'Volume', 'OI', 'IV', 'Spot', 'Strike',
    'Option_Type', 'Expiry_Type', 'Strike_Offset',
]

OPTION_DTYPES = {
    'Datetime': 'datetime64[ns]',
    'Open': np.float64,
    'High': np.float64,
    'Low': np.float64,
    'Close': np.float64,
    'Volume': np.int64,
    'OI': np.int64,
    'IV': np.float64,
    'Spot': np.float64,
    'Strike': np.float64,
    'Option_Type': str,
    'Expiry_Type': str,
    'Strike_Offset': str,
}

# Columns after Greeks computation
GREEKS_COLUMNS = OPTION_COLUMNS + ['DTE', 'Delta', 'Gamma', 'Theta', 'Vega']

GREEKS_DTYPES = {
    **OPTION_DTYPES,
    'DTE': np.float64,
    'Delta': np.float64,
    'Gamma': np.float64,
    'Theta': np.float64,
    'Vega': np.float64,
}
