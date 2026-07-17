"""
Data Engine for Traffic Light Strategy.
Handles all Delta Exchange API calls — public market data and private account endpoints.
"""

import requests
import time
import hmac
import hashlib
import json
from datetime import datetime
from typing import Optional
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import TESTNET_URL, PRODUCTION_URL


class DataEngine:
    """
    Wraps the Delta Exchange REST API.

    Supports both public (unauthenticated) and private (HMAC-signed) endpoints.
    Retries failed requests up to 3 times with exponential back-off.
    """

    def __init__(
        self,
        base_url: str = None,
        api_key: str = "",
        api_secret: str = "",
    ) -> None:
        """
        Initialise the DataEngine.

        Parameters
        ----------
        base_url   : Root URL for Delta Exchange.  Defaults to TESTNET_URL.
        api_key    : API key for authenticated requests.
        api_secret : API secret used to sign requests.
        """
        self.base_url = base_url or TESTNET_URL
        self.api_key = api_key
        self.api_secret = api_secret
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})

    # ------------------------------------------------------------------ #
    #  Internal helpers                                                    #
    # ------------------------------------------------------------------ #

    def _sign_request(
        self,
        method: str,
        path: str,
        query_string: str = "",
        payload: str = "",
    ) -> dict:
        """
        Generate HMAC-SHA256 authentication headers for a request.

        Parameters
        ----------
        method       : HTTP method in UPPERCASE (e.g. "GET", "POST").
        path         : URL path (e.g. "/v2/orders").
        query_string : Raw query string (without leading "?").
        payload      : JSON body as a string (empty string for GET).

        Returns
        -------
        dict of headers to merge into the request.
        """
        timestamp = str(int(time.time()))
        signature_data = method + timestamp + path + query_string + payload
        signature = hmac.new(
            bytes(self.api_secret, "utf-8"),
            bytes(signature_data, "utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return {
            "api-key": self.api_key,
            "timestamp": timestamp,
            "signature": signature,
        }

    def _request(
        self,
        method: str,
        path: str,
        params: dict = None,
        data: dict = None,
        auth: bool = False,
    ) -> dict:
        """
        Execute an HTTP request with up to 3 retries and exponential back-off.

        Parameters
        ----------
        method : HTTP method ("GET", "POST", "DELETE", etc.).
        path   : API path starting with "/".
        params : URL query parameters (dict).
        data   : Request body (dict, will be JSON-encoded).
        auth   : If True, attach HMAC-signed auth headers.

        Returns
        -------
        Parsed JSON response dict.

        Raises
        ------
        requests.HTTPError  : After all retries are exhausted.
        """
        url = self.base_url.rstrip("/") + path
        payload_str = json.dumps(data) if data else ""

        # Build the raw query string for signing
        query_string = ""
        if params:
            query_string = "&".join(
                "{}={}".format(k, v) for k, v in sorted(params.items()) if v is not None
            )

        headers = {}
        if auth:
            headers.update(
                self._sign_request(
                    method=method.upper(),
                    path=path,
                    query_string=query_string,
                    payload=payload_str,
                )
            )

        delays = [1, 2, 4]
        last_exc = None

        for attempt, delay in enumerate(delays, start=1):
            try:
                response = self.session.request(
                    method=method,
                    url=url,
                    params={k: v for k, v in (params or {}).items() if v is not None},
                    data=payload_str if payload_str else None,
                    headers=headers,
                    timeout=15,
                )
                response.raise_for_status()
                return response.json()
            except requests.exceptions.HTTPError as exc:
                last_exc = exc
                # 4xx errors are not retriable (except 429 rate-limit)
                if response.status_code < 500 and response.status_code != 429:
                    raise
            except requests.exceptions.RequestException as exc:
                last_exc = exc

            if attempt < len(delays):
                time.sleep(delay)

        raise last_exc or RuntimeError("Request failed after retries")

    # ------------------------------------------------------------------ #
    #  Public market data                                                  #
    # ------------------------------------------------------------------ #

    def get_option_chain(
        self,
        underlying: str,
        expiry_date: str,
        contract_types: str = "call_options,put_options",
    ) -> list:
        """
        Fetch the full option chain for an underlying asset on a given expiry.

        Parameters
        ----------
        underlying     : Asset symbol, e.g. "BTC".
        expiry_date    : Expiry in YYYY-MM-DD format, e.g. "2026-07-25".
        contract_types : Comma-separated contract types to include.

        Returns
        -------
        List of ticker dicts, each containing symbol, strike_price,
        contract_type, mark_price, spot_price, greeks, quotes, etc.
        An empty list is returned on error.
        """
        try:
            params = {
                "contract_types": contract_types,
                "underlying_asset_symbols": underlying,
                "expiry_date": expiry_date,
            }
            response = self._request("GET", "/v2/tickers", params=params)
            raw_tickers = response.get("result", [])
            tickers = []
            for ticker in raw_tickers:
                # Normalise greeks — default missing fields to 0.0
                greeks = ticker.get("greeks") or {}
                ticker["greeks"] = {
                    "delta": self._safe_float(greeks.get("delta")),
                    "gamma": self._safe_float(greeks.get("gamma")),
                    "theta": self._safe_float(greeks.get("theta")),
                    "vega": self._safe_float(greeks.get("vega")),
                    "rho": self._safe_float(greeks.get("rho")),
                }
                # Normalise quotes — default missing fields to 0.0
                quotes = ticker.get("quotes") or {}
                ticker["quotes"] = {
                    "best_bid": self._safe_float(quotes.get("best_bid")),
                    "best_ask": self._safe_float(quotes.get("best_ask")),
                    "bid_iv": self._safe_float(quotes.get("bid_iv")),
                    "ask_iv": self._safe_float(quotes.get("ask_iv")),
                }
                ticker["mark_price"] = self._safe_float(ticker.get("mark_price"))
                ticker["spot_price"] = self._safe_float(ticker.get("spot_price"))
                ticker["strike_price"] = self._safe_float(ticker.get("strike_price"))
                tickers.append(ticker)
            return tickers
        except Exception:
            return []

    def get_historical_candles(
        self,
        symbol: str,
        resolution: int,
        start: int,
        end: int,
    ) -> list:
        """
        Fetch OHLCV candles for a given symbol.

        Parameters
        ----------
        symbol     : Product symbol, e.g. "BTCUSD".
        resolution : Candle resolution in minutes (e.g. 1, 5, 60, 1440).
        start      : Start timestamp (Unix epoch seconds).
        end        : End timestamp (Unix epoch seconds).

        Returns
        -------
        List of candle dicts: {time, open, high, low, close, volume}.
        Returns [] on error.
        """
        try:
            params = {
                "symbol": symbol,
                "resolution": resolution,
                "start": start,
                "end": end,
            }
            response = self._request("GET", "/v2/history/candles", params=params)
            raw = response.get("result", {})
            # Delta returns arrays keyed by field name
            if isinstance(raw, dict):
                times = raw.get("t", []) or raw.get("time", [])
                opens = raw.get("o", []) or raw.get("open", [])
                highs = raw.get("h", []) or raw.get("high", [])
                lows = raw.get("l", []) or raw.get("low", [])
                closes = raw.get("c", []) or raw.get("close", [])
                volumes = raw.get("v", []) or raw.get("volume", [])
                candles = []
                for i in range(len(times)):
                    candles.append(
                        {
                            "time": times[i] if i < len(times) else 0,
                            "open": self._safe_float(opens[i] if i < len(opens) else 0),
                            "high": self._safe_float(highs[i] if i < len(highs) else 0),
                            "low": self._safe_float(lows[i] if i < len(lows) else 0),
                            "close": self._safe_float(closes[i] if i < len(closes) else 0),
                            "volume": self._safe_float(volumes[i] if i < len(volumes) else 0),
                        }
                    )
                return candles
            elif isinstance(raw, list):
                # Already a list of candle dicts
                return raw
            return []
        except Exception:
            return []

    def get_spot_price(self, asset: str) -> float:
        """
        Return the current spot price for the given asset.

        Fetches the nearest available option ticker and reads its spot_price
        field.  Falls back to 0.0 on any error.

        Parameters
        ----------
        asset : Underlying asset symbol, e.g. "BTC".
        """
        try:
            # Use a broad date range to find any valid ticker quickly
            params = {
                "contract_types": "call_options",
                "underlying_asset_symbols": asset,
            }
            response = self._request("GET", "/v2/tickers", params=params)
            tickers = response.get("result", [])
            for ticker in tickers:
                price = self._safe_float(ticker.get("spot_price"))
                if price > 0:
                    return price
            return 0.0
        except Exception:
            return 0.0

    def get_product(self, symbol: str) -> dict:
        """
        Fetch product details for a given symbol.

        Parameters
        ----------
        symbol : Product symbol, e.g. "C-BTC-95000-250726".

        Returns
        -------
        Product dict from the API or {} on error.
        """
        try:
            response = self._request("GET", "/v2/products/{}".format(symbol))
            return response.get("result", {})
        except Exception:
            return {}

    def get_perpetual_candles(
        self,
        asset: str,
        resolution: int,
        start: int,
        end: int,
    ) -> list:
        """
        Fetch OHLCV candles for the perpetual contract of the given asset.

        Uses the perpetual as a high-quality spot price proxy.

        Parameters
        ----------
        asset      : Asset symbol, e.g. "BTC".
        resolution : Candle resolution in minutes.
        start      : Start timestamp (Unix epoch seconds).
        end        : End timestamp (Unix epoch seconds).

        Returns
        -------
        List of candle dicts: {time, open, high, low, close, volume}.
        """
        perp_symbol_map = {
            "BTC": "BTCUSD",
            "ETH": "ETHUSD",
            "SOL": "SOLUSD",
            "XRP": "XRPUSD",
            "BNB": "BNBUSD",
        }
        symbol = perp_symbol_map.get(asset.upper(), "{}USD".format(asset.upper()))
        return self.get_historical_candles(symbol, resolution, start, end)

    # ------------------------------------------------------------------ #
    #  Private / authenticated endpoints                                   #
    # ------------------------------------------------------------------ #

    def get_positions(self) -> list:
        """
        Fetch all open positions for the authenticated account.

        Returns
        -------
        List of position dicts, or [] on error / missing credentials.
        """
        try:
            response = self._request("GET", "/v2/positions", auth=True)
            return response.get("result", []) or []
        except Exception:
            return []

    def get_wallet_balances(self) -> list:
        """
        Fetch wallet balances for the authenticated account.

        Returns
        -------
        List of balance dicts, or [] on error / missing credentials.
        """
        try:
            response = self._request("GET", "/v2/wallet/balances", auth=True)
            return response.get("result", []) or []
        except Exception:
            return []

    def get_order_history(
        self,
        product_symbol: str = None,
        limit: int = 100,
    ) -> list:
        """
        Fetch historical orders for the authenticated account.

        Parameters
        ----------
        product_symbol : Optional filter by product symbol.
        limit          : Maximum number of orders to return (default 100).

        Returns
        -------
        List of order dicts, or [] on error.
        """
        try:
            params = {"page_size": limit}
            if product_symbol:
                params["product_symbol"] = product_symbol
            response = self._request(
                "GET", "/v2/orders/history", params=params, auth=True
            )
            result = response.get("result", {})
            if isinstance(result, list):
                return result
            # Some API versions wrap orders inside {"orders": [...]}
            if isinstance(result, dict):
                return result.get("orders", []) or []
            return []
        except Exception:
            return []

    # ------------------------------------------------------------------ #
    #  Internal utility                                                    #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _safe_float(value, default: float = 0.0) -> float:
        """Convert *value* to float safely, returning *default* on failure."""
        try:
            if value is None:
                return default
            return float(value)
        except (TypeError, ValueError):
            return default
