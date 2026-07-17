"""
OrderEngine — Live order placement on Delta Exchange.
Requires API key and secret configured in DataEngine.
Uses HMAC SHA256 authentication.

WARNING: This places REAL orders with REAL money.
Always test on Testnet first.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import Optional
from engines.data_engine import DataEngine


class OrderEngine:
    """
    Handles live order placement on Delta Exchange.
    Wraps DataEngine's authenticated request methods.
    """

    def __init__(self, data_engine: DataEngine):
        """
        Args:
            data_engine: Initialized DataEngine with API credentials.
        """
        self.data_engine = data_engine

    # ------------------------------------------------------------------
    # Order placement
    # ------------------------------------------------------------------

    def place_order(
        self,
        product_symbol: str,
        side: str,
        size: int,
        order_type: str = "market_order",
        limit_price: Optional[float] = None,
    ) -> dict:
        """
        Place a single order on Delta Exchange.

        Args:
            product_symbol: e.g. "C-BTC-95000-250726"
            side: "buy" or "sell"
            size: number of contracts
            order_type: "market_order" or "limit_order"
            limit_price: required if order_type == "limit_order"

        Returns:
            Order response dict from API.

        Raises:
            ValueError: If limit_price not provided for limit order.
            RuntimeError: If API returns an error.
        """
        if order_type == "limit_order" and limit_price is None:
            raise ValueError("limit_price is required for limit_order")

        body: dict = {
            "product_symbol": product_symbol,
            "size": size,
            "side": side,
            "order_type": order_type,
        }
        if order_type == "limit_order" and limit_price is not None:
            body["limit_price"] = str(limit_price)

        response = self.data_engine._request(
            method="POST",
            path="/v2/orders",
            data=body,
            auth=True,
        )
        result = response.get("result", {})
        if not result:
            error = response.get("error", {})
            raise RuntimeError(
                f"Order placement failed: {error.get('code', 'unknown')} — "
                f"{error.get('context', response)}"
            )
        return result

    def place_strangle(
        self,
        call_symbol: str,
        put_symbol: str,
        size: int,
    ) -> dict:
        """
        Place both legs of a short strangle simultaneously.
        Sells the call and put at market price.

        Args:
            call_symbol: OTM call option symbol
            put_symbol:  OTM put option symbol
            size: number of contracts per leg

        Returns:
            {
                "call_order": dict,
                "put_order": dict,
                "success": bool,
                "error": str or None
            }
        """
        result = {
            "call_order": None,
            "put_order": None,
            "success": False,
            "error": None,
        }
        try:
            call_order = self.place_order(
                product_symbol=call_symbol,
                side="sell",
                size=size,
                order_type="market_order",
            )
            result["call_order"] = call_order
        except Exception as e:
            result["error"] = f"Call leg failed: {str(e)}"
            return result

        try:
            put_order = self.place_order(
                product_symbol=put_symbol,
                side="sell",
                size=size,
                order_type="market_order",
            )
            result["put_order"] = put_order
            result["success"] = True
        except Exception as e:
            result["error"] = (
                f"Put leg failed (call already placed!): {str(e)}. "
                "Manual intervention may be needed."
            )
        return result

    def close_strangle(
        self,
        call_symbol: str,
        put_symbol: str,
        size: int,
    ) -> dict:
        """
        Buy back both legs of a strangle to close the position.

        Returns:
            {
                "call_order": dict,
                "put_order": dict,
                "success": bool,
                "error": str or None
            }
        """
        result = {
            "call_order": None,
            "put_order": None,
            "success": False,
            "error": None,
        }
        try:
            call_order = self.place_order(
                product_symbol=call_symbol,
                side="buy",
                size=size,
                order_type="market_order",
            )
            result["call_order"] = call_order
        except Exception as e:
            result["error"] = f"Call leg close failed: {str(e)}"
            return result

        try:
            put_order = self.place_order(
                product_symbol=put_symbol,
                side="buy",
                size=size,
                order_type="market_order",
            )
            result["put_order"] = put_order
            result["success"] = True
        except Exception as e:
            result["error"] = (
                f"Put leg close failed (call already closed!): {str(e)}. "
                "Manual intervention may be needed."
            )
        return result

    # ------------------------------------------------------------------
    # Order management
    # ------------------------------------------------------------------

    def cancel_order(self, order_id: str) -> dict:
        """
        Cancel an open order by ID.

        Args:
            order_id: The order ID to cancel.

        Returns:
            Cancellation response dict.
        """
        response = self.data_engine._request(
            method="DELETE",
            path=f"/v2/orders/{order_id}",
            auth=True,
        )
        return response.get("result", response)

    def get_open_orders(self, product_symbol: str = None) -> list:
        """
        Get all open orders, optionally filtered by product symbol.

        Args:
            product_symbol: Optional filter by symbol.

        Returns:
            List of open order dicts.
        """
        params = {}
        if product_symbol:
            params["product_symbol"] = product_symbol

        response = self.data_engine._request(
            method="GET",
            path="/v2/orders",
            params=params,
            auth=True,
        )
        return response.get("result", []) or []

    def get_order_by_id(self, order_id: str) -> dict:
        """
        Get details of a specific order.

        Args:
            order_id: The order ID to fetch.

        Returns:
            Order dict or empty dict.
        """
        response = self.data_engine._request(
            method="GET",
            path=f"/v2/orders/{order_id}",
            auth=True,
        )
        return response.get("result", {}) or {}

    def cancel_all_orders(self, product_symbol: str = None) -> dict:
        """
        Cancel all open orders, optionally for a specific product.

        Returns:
            API response dict.
        """
        body = {}
        if product_symbol:
            body["product_symbol"] = product_symbol

        response = self.data_engine._request(
            method="DELETE",
            path="/v2/orders/all",
            data=body if body else None,
            auth=True,
        )
        return response.get("result", response)
