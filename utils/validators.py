"""
Input validation helpers for the Traffic Light Strategy app.

All validator functions follow the same contract:
    Returns (is_valid: bool, error_message: str)
    On success: (True, "")
    On failure: (False, "<human-readable explanation>")
"""
from __future__ import annotations

import re
from datetime import datetime, date


# ---------------------------------------------------------------------------
# Expiry date
# ---------------------------------------------------------------------------

def validate_expiry_date(date_str: str) -> tuple[bool, str]:
    """
    Validate an expiry date string.

    Rules:
    - Must be non-empty
    - Must match the DD-MM-YYYY format exactly
    - Must be a real calendar date
    - Must be strictly in the future (today is not valid)

    Args:
        date_str: date string to validate e.g. '25-07-2026'

    Returns:
        (True, '') if valid, or (False, error_message) if invalid

    Examples:
        >>> validate_expiry_date('25-07-2026')
        (True, '')
        >>> validate_expiry_date('01-01-2000')
        (False, 'Expiry date must be in the future.')
    """
    if not date_str or not date_str.strip():
        return False, "Expiry date must not be empty."

    # Strict format check: exactly DD-MM-YYYY
    pattern = re.compile(r"^\d{2}-\d{2}-\d{4}$")
    if not pattern.match(date_str.strip()):
        return False, "Expiry date must be in DD-MM-YYYY format (e.g. 25-07-2026)."

    try:
        dt = datetime.strptime(date_str.strip(), "%d-%m-%Y")
    except ValueError:
        return False, "Expiry date is not a valid calendar date."

    today = datetime.utcnow().date()
    if dt.date() <= today:
        return False, "Expiry date must be in the future."

    return True, ""


# ---------------------------------------------------------------------------
# Strike price
# ---------------------------------------------------------------------------

def validate_strike(
    strike: float,
    spot: float,
    min_pct: float = 0.5,
    max_pct: float = 2.0,
) -> tuple[bool, str]:
    """
    Validate an option strike price relative to the current spot price.

    Rules:
    - Both strike and spot must be positive numbers
    - Strike must be within [spot * min_pct, spot * max_pct]

    Args:
        strike: proposed strike price
        spot: current spot / index price
        min_pct: minimum allowed ratio of strike/spot (default 0.5 = 50 %)
        max_pct: maximum allowed ratio of strike/spot (default 2.0 = 200 %)

    Returns:
        (True, '') if valid, or (False, error_message) if invalid

    Examples:
        >>> validate_strike(95000, 100000)
        (True, '')
        >>> validate_strike(10000, 100000)
        (False, 'Strike 10000.0 is below the minimum allowed (50000.0 = 50.0% of spot).')
    """
    try:
        strike = float(strike)
        spot   = float(spot)
    except (TypeError, ValueError):
        return False, "Strike and spot must be numeric values."

    if spot <= 0:
        return False, "Spot price must be a positive number."
    if strike <= 0:
        return False, "Strike price must be a positive number."

    lower = spot * min_pct
    upper = spot * max_pct

    if strike < lower:
        return (
            False,
            f"Strike {strike} is below the minimum allowed "
            f"({lower} = {min_pct * 100:.1f}% of spot).",
        )
    if strike > upper:
        return (
            False,
            f"Strike {strike} exceeds the maximum allowed "
            f"({upper} = {max_pct * 100:.1f}% of spot).",
        )

    return True, ""


# ---------------------------------------------------------------------------
# Premium
# ---------------------------------------------------------------------------

def validate_premium(premium: float) -> tuple[bool, str]:
    """
    Validate an option premium value.

    Rules:
    - Must be numeric
    - Must be strictly positive (> 0)

    Args:
        premium: option premium / price

    Returns:
        (True, '') if valid, or (False, error_message) if invalid

    Examples:
        >>> validate_premium(150.0)
        (True, '')
        >>> validate_premium(0)
        (False, 'Premium must be a positive number greater than zero.')
    """
    try:
        premium = float(premium)
    except (TypeError, ValueError):
        return False, "Premium must be a numeric value."

    if premium <= 0:
        return False, "Premium must be a positive number greater than zero."

    return True, ""


# ---------------------------------------------------------------------------
# API key
# ---------------------------------------------------------------------------

def validate_api_key(api_key: str) -> tuple[bool, str]:
    """
    Perform a basic sanity check on a Delta Exchange API key.

    Rules:
    - Must be a non-empty string after stripping whitespace
    - Must be at least 10 characters long
    - Must be at most 200 characters long
    - Must contain only printable ASCII characters (no whitespace in the key)

    Args:
        api_key: API key string to validate

    Returns:
        (True, '') if valid, or (False, error_message) if invalid

    Examples:
        >>> validate_api_key('abc123def456ghi789jk')
        (True, '')
        >>> validate_api_key('')
        (False, 'API key must not be empty.')
    """
    if not isinstance(api_key, str):
        return False, "API key must be a string."

    key = api_key.strip()

    if not key:
        return False, "API key must not be empty."

    if len(key) < 10:
        return False, "API key appears too short (minimum 10 characters)."

    if len(key) > 200:
        return False, "API key appears too long (maximum 200 characters)."

    # Must consist entirely of printable non-whitespace ASCII characters
    if not re.match(r"^[\x21-\x7E]+$", key):
        return False, "API key must contain only printable non-whitespace ASCII characters."

    return True, ""


# ---------------------------------------------------------------------------
# Date range
# ---------------------------------------------------------------------------

def validate_date_range(
    start: "date | datetime | str",
    end:   "date | datetime | str",
) -> tuple[bool, str]:
    """
    Validate that a date range is chronologically valid.

    Rules:
    - Both start and end must be parseable dates
    - start must be strictly before end

    Args:
        start: start date — datetime.date, datetime.datetime, or 'YYYY-MM-DD' string
        end:   end date   — datetime.date, datetime.datetime, or 'YYYY-MM-DD' string

    Returns:
        (True, '') if valid, or (False, error_message) if invalid

    Examples:
        >>> from datetime import date
        >>> validate_date_range(date(2025, 1, 1), date(2026, 1, 1))
        (True, '')
        >>> validate_date_range(date(2026, 1, 1), date(2025, 1, 1))
        (False, 'Start date must be before end date.')
    """
    def _to_date(d) -> date:
        if isinstance(d, datetime):
            return d.date()
        if isinstance(d, date):
            return d
        if isinstance(d, str):
            # Try common formats
            for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
                try:
                    return datetime.strptime(d.strip(), fmt).date()
                except ValueError:
                    continue
            raise ValueError(f"Cannot parse date string: {d!r}")
        raise TypeError(f"Unsupported date type: {type(d)}")

    try:
        start_date = _to_date(start)
    except (TypeError, ValueError) as exc:
        return False, f"Invalid start date: {exc}"

    try:
        end_date = _to_date(end)
    except (TypeError, ValueError) as exc:
        return False, f"Invalid end date: {exc}"

    if start_date >= end_date:
        return False, "Start date must be before end date."

    return True, ""
