"""
Option symbol construction helpers for Delta Exchange.
Symbol format: {C|P}-{ASSET}-{STRIKE}-{DDMMYY}
Example: C-BTC-95000-250726
"""
from datetime import datetime, date


def build_option_symbol(option_type: str, asset: str, strike: float, expiry_date: str) -> str:
    """
    Build a Delta Exchange option symbol.

    Args:
        option_type: 'C' for Call, 'P' for Put
        asset: underlying asset symbol e.g. 'BTC'
        strike: strike price e.g. 95000
        expiry_date: date string in DD-MM-YYYY format e.g. '25-07-2026'

    Returns:
        Symbol string e.g. 'C-BTC-95000-250726'

    Raises:
        ValueError: if option_type is not 'C' or 'P', or expiry_date format is wrong
    """
    option_type = option_type.upper().strip()
    if option_type not in ("C", "P"):
        raise ValueError(f"option_type must be 'C' or 'P', got: {option_type!r}")

    # Convert DD-MM-YYYY → DDMMYY
    try:
        dt = datetime.strptime(expiry_date.strip(), "%d-%m-%Y")
    except ValueError as exc:
        raise ValueError(
            f"expiry_date must be in DD-MM-YYYY format, got: {expiry_date!r}"
        ) from exc

    ddmmyy = dt.strftime("%d%m%y")
    strike_int = int(strike)
    return f"{option_type}-{asset.upper().strip()}-{strike_int}-{ddmmyy}"


def parse_option_symbol(symbol: str) -> dict:
    """
    Parse a Delta Exchange option symbol into its components.

    Args:
        symbol: e.g. 'C-BTC-95000-250726'

    Returns:
        dict with keys: option_type, asset, strike (float), expiry_ddmmyy (str)

    Raises:
        ValueError: if the symbol does not have exactly 4 dash-separated parts
    """
    parts = symbol.strip().split("-")
    if len(parts) != 4:
        raise ValueError(
            f"Invalid option symbol '{symbol}': expected 4 dash-separated parts, got {len(parts)}"
        )
    option_type, asset, strike_str, expiry_ddmmyy = parts
    if option_type not in ("C", "P"):
        raise ValueError(f"Invalid option type '{option_type}' in symbol '{symbol}'")
    try:
        strike = float(strike_str)
    except ValueError as exc:
        raise ValueError(
            f"Invalid strike '{strike_str}' in symbol '{symbol}'"
        ) from exc
    return {
        "option_type": option_type,
        "asset": asset,
        "strike": strike,
        "expiry_ddmmyy": expiry_ddmmyy,
    }


def expiry_to_api_format(expiry_date: str) -> str:
    """
    Validate and normalise an expiry date string to DD-MM-YYYY (passthrough).

    The Delta Exchange API accepts DD-MM-YYYY; this function validates the
    format and returns the canonical representation.

    Args:
        expiry_date: date string in DD-MM-YYYY format

    Returns:
        Validated DD-MM-YYYY string

    Raises:
        ValueError: if the string cannot be parsed as DD-MM-YYYY
    """
    try:
        dt = datetime.strptime(expiry_date.strip(), "%d-%m-%Y")
    except ValueError as exc:
        raise ValueError(
            f"expiry_date must be in DD-MM-YYYY format, got: {expiry_date!r}"
        ) from exc
    return dt.strftime("%d-%m-%Y")


def expiry_ddmmyy_to_date(ddmmyy: str) -> date:
    """
    Convert a DDMMYY string (as embedded in option symbols) to a date object.

    Args:
        ddmmyy: six-character string e.g. '250726'

    Returns:
        datetime.date object

    Raises:
        ValueError: if the string cannot be parsed as DDMMYY
    """
    try:
        return datetime.strptime(ddmmyy.strip(), "%d%m%y").date()
    except ValueError as exc:
        raise ValueError(
            f"ddmmyy must be a 6-character DDMMYY string, got: {ddmmyy!r}"
        ) from exc


def strike_to_nearest(spot: float, otm_pct: float, step: float = 100.0) -> tuple[float, float]:
    """
    Compute OTM call and put strikes from a spot price.

    Args:
        spot: current spot / index price
        otm_pct: desired OTM distance as a fraction (e.g. 0.05 = 5 %)
        step: rounding step for strikes (default 100 USD for BTC-like assets)

    Returns:
        (call_strike, put_strike) rounded to the nearest `step`
    """
    call_raw = spot * (1.0 + otm_pct)
    put_raw  = spot * (1.0 - otm_pct)
    call_strike = round(call_raw / step) * step
    put_strike  = round(put_raw  / step) * step
    return call_strike, put_strike


def get_spot_symbol(asset: str) -> str:
    """
    Return the perpetual/spot proxy symbol for a given asset.

    Args:
        asset: e.g. 'BTC'

    Returns:
        Spot proxy symbol e.g. 'BTCUSD'
    """
    # Import here to avoid circular dependency at module level
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        from config import SPOT_PROXY
        return SPOT_PROXY.get(asset.upper(), f"{asset.upper()}USD")
    except ImportError:
        return f"{asset.upper()}USD"
