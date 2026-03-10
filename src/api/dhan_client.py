import requests
import time
import logging
import json

from config.settings import DHAN, API_DELAY_SECONDS, RETRY_DELAY_SECONDS, MAX_RETRIES

logger = logging.getLogger(__name__)


class DhanClient:
    """Dhan API client with rate limiting and retry logic."""

    def __init__(self, client_id=None, access_token=None):
        self.client_id = client_id or DHAN['client_id']
        self.access_token = access_token or DHAN['access_token']
        self.base_url = 'https://api.dhan.co/v2'
        self.header = {
            'access-token': self.access_token,
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }
        self.session = requests.Session()
        self.session.headers.update(self.header)
        self._last_call_time = 0

    def _rate_limit(self):
        """Enforce minimum delay between API calls."""
        elapsed = time.time() - self._last_call_time
        if elapsed < API_DELAY_SECONDS:
            time.sleep(API_DELAY_SECONDS - elapsed)
        self._last_call_time = time.time()

    def _request(self, endpoint, payload, retries=None):
        """Make POST request with retry and rate limiting."""
        retries = retries or MAX_RETRIES
        url = f"{self.base_url}{endpoint}"

        for attempt in range(retries):
            try:
                self._rate_limit()
                response = self.session.post(url, data=json.dumps(payload), timeout=60)

                if response.status_code == 200:
                    data = response.json()
                    return {'status': 'success', 'data': data}

                elif response.status_code == 429:
                    wait = RETRY_DELAY_SECONDS * (attempt + 1)
                    logger.warning(f"Rate limited. Waiting {wait}s... (attempt {attempt + 1}/{retries})")
                    print(f"  Rate limited. Waiting {wait}s...")
                    time.sleep(wait)
                    continue

                else:
                    error_data = response.json() if response.content else {}
                    error_msg = error_data.get('errorMessage', f'HTTP {response.status_code}')
                    logger.error(f"API error: {error_msg} (attempt {attempt + 1}/{retries})")

                    if attempt < retries - 1:
                        time.sleep(RETRY_DELAY_SECONDS)
                        continue

                    return {
                        'status': 'failure',
                        'error': error_msg,
                        'http_code': response.status_code,
                        'data': error_data,
                    }

            except requests.exceptions.Timeout:
                logger.error(f"Timeout on {endpoint} (attempt {attempt + 1}/{retries})")
                if attempt < retries - 1:
                    time.sleep(RETRY_DELAY_SECONDS)
                    continue
                return {'status': 'failure', 'error': 'Timeout', 'data': ''}

            except Exception as e:
                logger.error(f"Exception: {e} (attempt {attempt + 1}/{retries})")
                if attempt < retries - 1:
                    time.sleep(RETRY_DELAY_SECONDS)
                    continue
                return {'status': 'failure', 'error': str(e), 'data': ''}

        return {'status': 'failure', 'error': 'Max retries exceeded', 'data': ''}

    def verify_connection(self):
        """Test API connection by fetching fund limits."""
        try:
            self._rate_limit()
            response = self.session.get(f"{self.base_url}/fundlimit", timeout=10)
            if response.status_code == 200:
                print("Dhan API connection verified.")
                return True
            else:
                print(f"Dhan API connection failed: HTTP {response.status_code}")
                return False
        except Exception as e:
            print(f"Dhan API connection failed: {e}")
            return False

    def get_historical_daily(self, security_id, exchange_segment, instrument_type,
                             from_date, to_date, expiry_code=0, oi=True):
        """Fetch daily OHLCV candles."""
        payload = {
            'securityId': security_id,
            'exchangeSegment': exchange_segment,
            'instrument': instrument_type,
            'expiryCode': expiry_code,
            'oi': oi,
            'fromDate': from_date,
            'toDate': to_date,
        }
        return self._request('/charts/historical', payload)

    def get_intraday_data(self, security_id, exchange_segment, instrument_type,
                          from_date, to_date, interval=1, oi=True):
        """Fetch intraday OHLCV candles (max 90 days per call)."""
        payload = {
            'securityId': security_id,
            'exchangeSegment': exchange_segment,
            'instrument': instrument_type,
            'interval': interval,
            'oi': oi,
            'fromDate': from_date,
            'toDate': to_date,
        }
        return self._request('/charts/intraday', payload)

    def get_expired_option_data(self, security_id, exchange_segment, instrument_type,
                                interval, expiry_code, expiry_flag, strike,
                                option_type, required_data, from_date, to_date):
        """
        Fetch expired options data (rolling option).
        Max 30 days per call, up to 5 years history.
        """
        payload = {
            'exchangeSegment': exchange_segment,
            'interval': interval,
            'securityId': security_id,
            'instrument': instrument_type,
            'expiryCode': expiry_code,
            'expiryFlag': expiry_flag,
            'strike': strike,
            'drvOptionType': option_type,
            'requiredData': required_data,
            'fromDate': from_date,
            'toDate': to_date,
        }
        return self._request('/charts/rollingoption', payload)


def get_dhan_client(client_id=None, access_token=None):
    """Create and verify a Dhan client instance."""
    client = DhanClient(client_id, access_token)
    client.verify_connection()
    return client
