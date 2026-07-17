"""
modules/live_dashboard.py
--------------------------
Stateless utility functions for the live monitoring dashboard.

These helpers do NOT store any state — they receive data, perform
computations or formatting, and return clean dicts / lists ready for
Streamlit rendering.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import time
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any


# ---------------------------------------------------------------------------
# Connection
# ---------------------------------------------------------------------------

def get_connection_status(data_engine: Any) -> Dict[str, Any]:
    """
    Ping the exchange API and report latency.

    Parameters
    ----------
    data_engine : DataEngine instance (must expose ``get_option_chain``)

    Returns
    -------
    dict
        ``{"connected": bool, "latency_ms": float, "url": str}``
    """
    url = ""
    try:
        # Retrieve the base URL from the engine if available
        url = getattr(data_engine, "base_url", getattr(data_engine, "_base_url", ""))

        t0 = time.monotonic()
        # A lightweight probe: fetch option chain with a short timeout;
        # if it raises any exception we treat it as disconnected.
        result = data_engine.get_option_chain("BTC", None)
        latency_ms = (time.monotonic() - t0) * 1000

        connected = result is not None  # even an empty list means the endpoint responded
        return {
            "connected": connected,
            "latency_ms": round(latency_ms, 2),
            "url": url,
        }

    except Exception as exc:
        return {
            "connected": False,
            "latency_ms": 0.0,
            "url": url,
            "error": str(exc),
        }


# ---------------------------------------------------------------------------
# Option chain display
# ---------------------------------------------------------------------------

def format_option_chain_for_display(
    tickers: list,
    call_strike: Optional[float] = None,
    put_strike: Optional[float] = None,
    atm_strike: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """
    Convert raw ticker objects/dicts from the exchange into flat display rows.

    Parameters
    ----------
    tickers     : list of ticker objects or dicts returned by DataEngine
    call_strike : strike of the active short call (highlighted)
    put_strike  : strike of the active short put (highlighted)
    atm_strike  : current ATM strike (highlighted)

    Returns
    -------
    List of dicts, one per option, with flattened fields suitable for
    ``st.dataframe`` or ``st.table``.
    """
    rows: List[Dict[str, Any]] = []

    for raw in tickers:
        # Support both dict-like and attribute-style objects
        def _get(key: str, default: Any = None) -> Any:
            if isinstance(raw, dict):
                return raw.get(key, default)
            return getattr(raw, key, default)

        strike = _safe_float(_get("strike_price"))
        contract_type = str(_get("contract_type", "") or "").upper()  # "CALL" | "PUT" | "C" | "P"

        # Normalise type label
        if contract_type in ("CALL", "C"):
            type_label = "Call"
        elif contract_type in ("PUT", "P"):
            type_label = "Put"
        else:
            type_label = contract_type or "Unknown"

        # Flags
        is_atm = (atm_strike is not None and strike is not None and abs(strike - atm_strike) < 1e-6)
        is_sold_call = (
            call_strike is not None
            and strike is not None
            and type_label == "Call"
            and abs(strike - call_strike) < 1e-6
        )
        is_sold_put = (
            put_strike is not None
            and strike is not None
            and type_label == "Put"
            and abs(strike - put_strike) < 1e-6
        )

        # Greeks — may be nested dict or top-level
        greeks_raw = _get("greeks") or {}
        def _greek(key: str) -> Optional[float]:
            if isinstance(greeks_raw, dict):
                return _safe_float(greeks_raw.get(key))
            return _safe_float(getattr(greeks_raw, key, None))

        delta = _greek("delta") if greeks_raw else _safe_float(_get("delta"))
        gamma = _greek("gamma") if greeks_raw else _safe_float(_get("gamma"))
        theta = _greek("theta") if greeks_raw else _safe_float(_get("theta"))
        vega  = _greek("vega")  if greeks_raw else _safe_float(_get("vega"))
        iv    = _safe_float(_get("implied_volatility") or _get("iv"))

        # Quote / mark price
        mark_price   = _safe_float(_get("mark_price"))
        best_bid     = _safe_float(_get("best_bid") or _get("bid_price"))
        best_ask     = _safe_float(_get("best_ask") or _get("ask_price"))
        last_price   = _safe_float(_get("close") or _get("last_price") or _get("last"))
        open_interest = _safe_float(_get("open_interest") or _get("oi"))
        volume        = _safe_float(_get("volume"))
        spot_price    = _safe_float(_get("spot_price"))

        row: Dict[str, Any] = {
            "symbol":        str(_get("symbol", "") or ""),
            "type_label":    type_label,
            "strike":        strike,
            "mark_price":    mark_price,
            "best_bid":      best_bid,
            "best_ask":      best_ask,
            "last_price":    last_price,
            "iv":            iv,
            "delta":         delta,
            "gamma":         gamma,
            "theta":         theta,
            "vega":          vega,
            "open_interest": open_interest,
            "volume":        volume,
            "spot_price":    spot_price,
            "expiry":        str(_get("expiry_date", "") or _get("settlement_time", "") or ""),
            # Display flags
            "is_sold_call":  is_sold_call,
            "is_sold_put":   is_sold_put,
            "is_atm":        is_atm,
        }
        rows.append(row)

    # Sort: puts descending then calls ascending by strike for a standard chain layout
    calls = sorted([r for r in rows if r["type_label"] == "Call"], key=lambda x: (x["strike"] or 0))
    puts  = sorted([r for r in rows if r["type_label"] == "Put"],  key=lambda x: (x["strike"] or 0), reverse=True)
    other = [r for r in rows if r["type_label"] not in ("Call", "Put")]

    return puts + calls + other


# ---------------------------------------------------------------------------
# Live PnL
# ---------------------------------------------------------------------------

def compute_live_pnl(position: Dict[str, Any]) -> Dict[str, Any]:
    """
    Recompute PnL metrics from the current position snapshot.

    Parameters
    ----------
    position : position dict as returned by PaperTradingEngine or the live
               order engine (must contain call/put entry & current marks
               and ``size``).

    Returns
    -------
    dict
        ``{call_pnl, put_pnl, total_pnl, pnl_pct, time_elapsed_str}``
    """
    if not position:
        return {
            "call_pnl": 0.0,
            "put_pnl": 0.0,
            "total_pnl": 0.0,
            "pnl_pct": 0.0,
            "time_elapsed_str": "N/A",
        }

    size = float(position.get("size", 1) or 1)
    call_entry = float(position.get("call_entry_premium", 0.0) or 0.0)
    put_entry  = float(position.get("put_entry_premium",  0.0) or 0.0)
    call_mark  = float(position.get("call_current_mark",  call_entry) or call_entry)
    put_mark   = float(position.get("put_current_mark",   put_entry)  or put_entry)

    call_pnl  = (call_entry - call_mark) * size
    put_pnl   = (put_entry  - put_mark)  * size
    total_pnl = call_pnl + put_pnl

    total_entry_value = (call_entry + put_entry) * size
    pnl_pct = (total_pnl / total_entry_value * 100) if total_entry_value > 0 else 0.0

    # Time elapsed
    time_elapsed_str = "N/A"
    entry_time_raw = position.get("entry_time")
    if entry_time_raw:
        try:
            if isinstance(entry_time_raw, str):
                entry_dt = datetime.fromisoformat(entry_time_raw)
            elif isinstance(entry_time_raw, (int, float)):
                entry_dt = datetime.fromtimestamp(entry_time_raw, tz=timezone.utc)
            else:
                entry_dt = entry_time_raw

            if entry_dt.tzinfo is None:
                entry_dt = entry_dt.replace(tzinfo=timezone.utc)

            elapsed = datetime.now(timezone.utc) - entry_dt
            total_seconds = int(elapsed.total_seconds())
            hours, remainder = divmod(total_seconds, 3600)
            minutes, seconds = divmod(remainder, 60)
            time_elapsed_str = f"{hours:02d}h {minutes:02d}m {seconds:02d}s"
        except Exception:
            time_elapsed_str = "N/A"

    return {
        "call_pnl": round(call_pnl, 4),
        "put_pnl": round(put_pnl, 4),
        "total_pnl": round(total_pnl, 4),
        "pnl_pct": round(pnl_pct, 4),
        "time_elapsed_str": time_elapsed_str,
    }


# ---------------------------------------------------------------------------
# Refresh countdown
# ---------------------------------------------------------------------------

def get_countdown_to_refresh(last_refresh_ts: float, interval_sec: int) -> int:
    """
    Calculate how many seconds remain until the next scheduled refresh.

    Parameters
    ----------
    last_refresh_ts : Unix timestamp (float) of the last refresh
    interval_sec    : refresh interval in seconds

    Returns
    -------
    int
        Seconds until next refresh.  Returns 0 if the interval has already
        elapsed (i.e. a refresh is overdue).
    """
    if last_refresh_ts <= 0:
        return 0
    elapsed = time.time() - last_refresh_ts
    remaining = interval_sec - elapsed
    return max(0, int(remaining))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _safe_float(value: Any) -> Optional[float]:
    """Convert *value* to float, returning None on failure."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
