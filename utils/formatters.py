"""
Formatting helpers for the Traffic Light Strategy app.
All functions are pure — they accept a value and return a formatted string.
"""
from __future__ import annotations

import sys
import os
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Lazy config import so the module works even when run in isolation
# ---------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from config import COLOR_GREEN, COLOR_RED, SIGNAL_GREEN, SIGNAL_YELLOW, SIGNAL_RED
except ImportError:  # fallback defaults when config is unavailable
    COLOR_GREEN  = "#4CAF50"
    COLOR_RED    = "#F44336"
    SIGNAL_GREEN  = "GREEN"
    SIGNAL_YELLOW = "YELLOW"
    SIGNAL_RED    = "RED"


# ---------------------------------------------------------------------------
# Currency
# ---------------------------------------------------------------------------

def format_currency(value: float, decimals: int = 2) -> str:
    """
    Format a numeric value as a USD currency string.

    Args:
        value: numeric value to format
        decimals: number of decimal places (default 2)

    Returns:
        Formatted string e.g. '$1,234.56' or '-$1,234.56' for negatives

    Examples:
        >>> format_currency(1234.5678)
        '$1,234.57'
        >>> format_currency(-500)
        '-$500.00'
    """
    if value is None:
        return "N/A"
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "N/A"

    negative = value < 0
    abs_val  = abs(value)
    formatted = f"{abs_val:,.{decimals}f}"
    return f"-${formatted}" if negative else f"${formatted}"


# ---------------------------------------------------------------------------
# Percentage
# ---------------------------------------------------------------------------

def format_pct(value: float, decimals: int = 2) -> str:
    """
    Format a numeric value as a percentage string with an explicit sign.

    Args:
        value: numeric value (e.g. 0.1234 represents 12.34 %, pass 12.34 directly)
        decimals: number of decimal places (default 2)

    Returns:
        Formatted string e.g. '+12.34%' or '-5.67%'

    Examples:
        >>> format_pct(12.34)
        '+12.34%'
        >>> format_pct(-5.678, decimals=1)
        '-5.7%'
    """
    if value is None:
        return "N/A"
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "N/A"

    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.{decimals}f}%"


# ---------------------------------------------------------------------------
# Delta
# ---------------------------------------------------------------------------

def format_delta(value: float) -> str:
    """
    Format an options delta value with an explicit sign and 4 decimal places.

    Args:
        value: delta value typically in range [-1, 1]

    Returns:
        Formatted string e.g. '+0.3456' or '-0.1234'

    Examples:
        >>> format_delta(0.3456)
        '+0.3456'
        >>> format_delta(-0.1234)
        '-0.1234'
    """
    if value is None:
        return "N/A"
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "N/A"

    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.4f}"


# ---------------------------------------------------------------------------
# Duration
# ---------------------------------------------------------------------------

def format_duration(seconds: float) -> str:
    """
    Format a duration given in seconds into a human-readable string.

    Args:
        seconds: number of seconds (may be fractional)

    Returns:
        Human-readable string e.g. '2h 34m', '45m 12s', '30s'

    Examples:
        >>> format_duration(9240)
        '2h 34m'
        >>> format_duration(2712)
        '45m 12s'
        >>> format_duration(30)
        '30s'
    """
    if seconds is None:
        return "N/A"
    try:
        seconds = float(seconds)
    except (TypeError, ValueError):
        return "N/A"

    seconds = max(0.0, seconds)
    total_secs = int(seconds)

    hours   = total_secs // 3600
    minutes = (total_secs % 3600) // 60
    secs    = total_secs % 60

    if hours > 0:
        return f"{hours}h {minutes:02d}m"
    if minutes > 0:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


# ---------------------------------------------------------------------------
# Timestamp
# ---------------------------------------------------------------------------

def format_timestamp(ts) -> str:
    """
    Format a timestamp as a UTC datetime string.

    Args:
        ts: datetime object (naive or aware) **or** a Unix integer/float timestamp

    Returns:
        Formatted string e.g. '2026-07-17 10:30:00 UTC'

    Examples:
        >>> import datetime
        >>> format_timestamp(datetime.datetime(2026, 7, 17, 10, 30, 0))
        '2026-07-17 10:30:00 UTC'
        >>> format_timestamp(1752744600)
        '2026-07-17 ...'
    """
    if ts is None:
        return "N/A"

    try:
        if isinstance(ts, datetime):
            dt = ts
            # If timezone-aware, convert to UTC; otherwise assume UTC
            if dt.tzinfo is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        elif isinstance(ts, (int, float)):
            dt = datetime.utcfromtimestamp(float(ts))
        else:
            # Try parsing as string
            dt = datetime.fromisoformat(str(ts))
            if dt.tzinfo is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt.strftime("%Y-%m-%d %H:%M:%S") + " UTC"
    except (OSError, OverflowError, ValueError, TypeError):
        return "N/A"


# ---------------------------------------------------------------------------
# PnL colour
# ---------------------------------------------------------------------------

def color_pnl(value: float) -> str:
    """
    Return the appropriate hex colour for a PnL value.

    Args:
        value: numeric PnL value

    Returns:
        COLOR_GREEN ('#4CAF50') for non-negative, COLOR_RED ('#F44336') for negative

    Examples:
        >>> color_pnl(100)
        '#4CAF50'
        >>> color_pnl(-50)
        '#F44336'
    """
    if value is None:
        return COLOR_RED
    try:
        value = float(value)
    except (TypeError, ValueError):
        return COLOR_RED

    return COLOR_GREEN if value >= 0 else COLOR_RED


# ---------------------------------------------------------------------------
# Signal emoji
# ---------------------------------------------------------------------------

def signal_emoji(signal: str) -> str:
    """
    Return the traffic-light emoji corresponding to a signal string.

    Args:
        signal: one of 'GREEN', 'YELLOW', 'RED' (case-insensitive)

    Returns:
        '🟢' for GREEN, '🟡' for YELLOW, '🔴' for RED, '⚪' for unknown

    Examples:
        >>> signal_emoji('GREEN')
        '🟢'
        >>> signal_emoji('red')
        '🔴'
    """
    if not signal:
        return "⚪"
    mapping = {
        SIGNAL_GREEN:  "🟢",
        SIGNAL_YELLOW: "🟡",
        SIGNAL_RED:    "🔴",
    }
    return mapping.get(signal.upper().strip(), "⚪")
