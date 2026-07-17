"""
modules/paper_trading.py
------------------------
Virtual paper-trading engine for the Traffic Light Strategy.

Maintains a simulated account balance, active position, and trade log.
All monetary values are in the underlying asset's quote currency (USD for BTC).
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import time
from datetime import datetime, timezone
from typing import Optional, Dict, List, Any

from engines.signal_engine import SignalEngine
from config import (MARGIN_ESTIMATE_PCT, SIGNAL_GREEN, SIGNAL_YELLOW, SIGNAL_RED)


class PaperTradingEngine:
    """
    Simulates paper trading for a short-strangle strategy.

    One active position at a time.  The engine deducts estimated margin
    on entry, credits it back (plus PnL) on exit, and keeps a complete
    audit trail in ``trade_log`` and ``equity_history``.
    """

    def __init__(self, starting_balance: float) -> None:
        """
        Parameters
        ----------
        starting_balance : initial virtual cash (e.g. 100_000 USD)
        """
        self.virtual_balance: float = starting_balance
        self.starting_balance: float = starting_balance
        self.active_position: Optional[Dict[str, Any]] = None
        self.trade_log: List[Dict[str, Any]] = []
        self.equity_history: List[tuple] = []           # (timestamp_str, balance)
        self.signal_history: List[tuple] = []           # (timestamp_str, signal, score)
        self.signal_engine: SignalEngine = SignalEngine()

        # Seed the equity history with the starting point
        self.equity_history.append((
            datetime.now(timezone.utc).isoformat(),
            starting_balance,
        ))

    # ------------------------------------------------------------------
    # Entry
    # ------------------------------------------------------------------

    def enter_trade(
        self,
        call_symbol: str,
        put_symbol: str,
        call_strike: float,
        put_strike: float,
        call_entry_premium: float,
        put_entry_premium: float,
        size: int,
        spot_price: float,
    ) -> Dict[str, Any]:
        """
        Open a short-strangle paper position.

        Margin is estimated as a fraction of total notional and deducted
        from ``virtual_balance``.  The position dict is stored in
        ``self.active_position`` and also returned.

        Raises
        ------
        RuntimeError  if a position is already open.
        ValueError    if there is insufficient balance for the margin.
        """
        if self.active_position is not None:
            raise RuntimeError("A position is already open. Exit it before entering a new one.")

        margin_used = (call_strike + put_strike) * size * MARGIN_ESTIMATE_PCT

        if margin_used > self.virtual_balance:
            raise ValueError(
                f"Insufficient virtual balance ({self.virtual_balance:.2f}) "
                f"for required margin ({margin_used:.2f})."
            )

        self.virtual_balance -= margin_used

        position: Dict[str, Any] = {
            # Symbols & strikes
            "call_symbol": call_symbol,
            "put_symbol": put_symbol,
            "call_strike": call_strike,
            "put_strike": put_strike,
            # Entry premiums
            "call_entry_premium": call_entry_premium,
            "put_entry_premium": put_entry_premium,
            "total_entry_premium": call_entry_premium + put_entry_premium,
            # Size & spot
            "size": size,
            "spot_at_entry": spot_price,
            # Timing
            "entry_time": datetime.now(timezone.utc).isoformat(),
            # Margin
            "margin_used": margin_used,
            # Live marks (initialised to entry)
            "call_current_mark": call_entry_premium,
            "put_current_mark": put_entry_premium,
            # Greeks
            "call_delta": 0.0,
            "put_delta": 0.0,
            # PnL
            "call_pnl": 0.0,
            "put_pnl": 0.0,
            "total_pnl": 0.0,
            "pnl_pct": 0.0,
            # Signal
            "signal": SIGNAL_GREEN,
            "signal_score": 100.0,
            "signal_reasons": [],
            # Extremes
            "peak_pnl": 0.0,
            "max_loss": 0.0,
        }

        self.active_position = position
        return position

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    def update_position(
        self,
        call_current_mark: float,
        put_current_mark: float,
        call_delta: float,
        put_delta: float,
        spot_price: float,
    ) -> Dict[str, Any]:
        """
        Refresh mark prices, recalculate PnL, and run the signal engine.

        Appends a snapshot to ``equity_history`` and ``signal_history``.

        Returns
        -------
        Updated position dict (same reference as ``self.active_position``).

        Raises
        ------
        RuntimeError  if no position is open.
        """
        if self.active_position is None:
            raise RuntimeError("No active position to update.")

        pos = self.active_position
        size = pos["size"]
        call_entry = pos["call_entry_premium"]
        put_entry = pos["put_entry_premium"]

        # PnL (seller perspective: received premium minus current mark)
        call_pnl = (call_entry - call_current_mark) * size
        put_pnl = (put_entry - put_current_mark) * size
        total_pnl = call_pnl + put_pnl
        total_entry_value = (call_entry + put_entry) * size
        pnl_pct = (total_pnl / total_entry_value * 100) if total_entry_value > 0 else 0.0

        # Track extremes
        peak_pnl = max(pos.get("peak_pnl", 0.0), total_pnl)
        max_loss = min(pos.get("max_loss", 0.0), total_pnl)

        # Signal
        try:
            signal_result = self.signal_engine.calculate_signal(
                spot_price=spot_price,
                call_strike=pos["call_strike"],
                put_strike=pos["put_strike"],
                call_mark=call_current_mark,
                put_mark=put_current_mark,
                call_entry_premium=call_entry,
                put_entry_premium=put_entry,
                call_delta=call_delta,
                put_delta=put_delta,
            )
            if isinstance(signal_result, dict):
                signal = signal_result.get("signal", SIGNAL_GREEN)
                score = float(signal_result.get("score", 100.0))
                reasons = signal_result.get("reasons", [])
            else:
                signal = getattr(signal_result, "signal", SIGNAL_GREEN)
                score = float(getattr(signal_result, "score", 100.0))
                reasons = getattr(signal_result, "reasons", [])
        except Exception:
            signal = SIGNAL_GREEN
            score = 100.0
            reasons = []

        now_iso = datetime.now(timezone.utc).isoformat()

        # Update position in-place
        pos.update({
            "call_current_mark": call_current_mark,
            "put_current_mark": put_current_mark,
            "call_delta": call_delta,
            "put_delta": put_delta,
            "call_pnl": call_pnl,
            "put_pnl": put_pnl,
            "total_pnl": total_pnl,
            "pnl_pct": pnl_pct,
            "signal": signal,
            "signal_score": score,
            "signal_reasons": reasons,
            "peak_pnl": peak_pnl,
            "max_loss": max_loss,
            "last_update_time": now_iso,
        })

        # History snapshots
        equity_now = self.virtual_balance + max(total_pnl, 0.0)
        self.equity_history.append((now_iso, equity_now))
        self.signal_history.append((now_iso, signal, score))

        return pos

    # ------------------------------------------------------------------
    # Exit
    # ------------------------------------------------------------------

    def exit_trade(
        self,
        call_exit_price: float,
        put_exit_price: float,
        exit_reason: str,
    ) -> Dict[str, Any]:
        """
        Close the active position at the supplied mark prices.

        Margin is released back to ``virtual_balance`` together with any
        realised PnL.  A complete trade summary is appended to
        ``self.trade_log``.

        Parameters
        ----------
        call_exit_price : current mark price of the short call
        put_exit_price  : current mark price of the short put
        exit_reason     : "Target" | "Stop Loss" | "RED Signal" | "Manual" | …

        Returns
        -------
        trade_summary dict.

        Raises
        ------
        RuntimeError  if no position is open.
        """
        if self.active_position is None:
            raise RuntimeError("No active position to exit.")

        pos = self.active_position
        size = pos["size"]
        call_entry = pos["call_entry_premium"]
        put_entry = pos["put_entry_premium"]
        margin_used = pos["margin_used"]

        # Final PnL
        call_pnl = (call_entry - call_exit_price) * size
        put_pnl = (put_entry - put_exit_price) * size
        total_pnl = call_pnl + put_pnl
        total_entry_value = (call_entry + put_entry) * size
        pnl_pct = (total_pnl / total_entry_value * 100) if total_entry_value > 0 else 0.0

        # Release margin + PnL back to virtual balance
        self.virtual_balance += margin_used + total_pnl

        exit_time = datetime.now(timezone.utc).isoformat()

        trade_summary: Dict[str, Any] = {
            "trade_id": len(self.trade_log) + 1,
            "call_symbol": pos["call_symbol"],
            "put_symbol": pos["put_symbol"],
            "call_strike": pos["call_strike"],
            "put_strike": pos["put_strike"],
            "call_entry_premium": call_entry,
            "put_entry_premium": put_entry,
            "total_entry_premium": call_entry + put_entry,
            "call_exit_price": call_exit_price,
            "put_exit_price": put_exit_price,
            "total_exit_premium": call_exit_price + put_exit_price,
            "size": size,
            "spot_at_entry": pos["spot_at_entry"],
            "entry_time": pos["entry_time"],
            "exit_time": exit_time,
            "margin_used": margin_used,
            "call_pnl": call_pnl,
            "put_pnl": put_pnl,
            "total_pnl": total_pnl,
            "pnl_pct": pnl_pct,
            "exit_reason": exit_reason,
            "peak_pnl": pos.get("peak_pnl", 0.0),
            "max_loss": pos.get("max_loss", 0.0),
            "balance_after": self.virtual_balance,
        }

        self.trade_log.append(trade_summary)
        self.equity_history.append((exit_time, self.virtual_balance))
        self.active_position = None

        return trade_summary

    # ------------------------------------------------------------------
    # Portfolio statistics
    # ------------------------------------------------------------------

    def get_portfolio_stats(self) -> Dict[str, Any]:
        """
        Compute and return a snapshot of overall paper-trading performance.

        Returns
        -------
        dict with keys:
            current_balance, starting_balance, total_pnl, total_pnl_pct,
            total_trades, winning_trades, losing_trades, win_rate,
            max_drawdown, current_drawdown, best_trade, worst_trade,
            active_position_pnl
        """
        total_trades = len(self.trade_log)
        pnls = [t["total_pnl"] for t in self.trade_log]

        winning_trades = len([p for p in pnls if p > 0])
        losing_trades = len([p for p in pnls if p <= 0])
        win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0.0

        total_pnl = sum(pnls)
        total_pnl_pct = (total_pnl / self.starting_balance * 100) if self.starting_balance > 0 else 0.0

        best_trade = max(pnls) if pnls else 0.0
        worst_trade = min(pnls) if pnls else 0.0

        # Drawdown from equity_history
        max_drawdown = 0.0
        current_drawdown = 0.0
        if self.equity_history:
            balances = [b for _, b in self.equity_history]
            peak = balances[0]
            for bal in balances:
                if bal > peak:
                    peak = bal
                if peak > 0:
                    dd = (peak - bal) / peak * 100
                    max_drawdown = max(max_drawdown, dd)
            # Current drawdown vs all-time peak
            if peak > 0:
                current_drawdown = (peak - self.virtual_balance) / peak * 100

        # Active position PnL
        active_position_pnl: Optional[float] = None
        if self.active_position is not None:
            active_position_pnl = self.active_position.get("total_pnl", 0.0)

        return {
            "current_balance": round(self.virtual_balance, 4),
            "starting_balance": round(self.starting_balance, 4),
            "total_pnl": round(total_pnl, 4),
            "total_pnl_pct": round(total_pnl_pct, 4),
            "total_trades": total_trades,
            "winning_trades": winning_trades,
            "losing_trades": losing_trades,
            "win_rate": round(win_rate, 2),
            "max_drawdown": round(max_drawdown, 4),
            "current_drawdown": round(max(current_drawdown, 0.0), 4),
            "best_trade": round(best_trade, 4),
            "worst_trade": round(worst_trade, 4),
            "active_position_pnl": (
                round(active_position_pnl, 4) if active_position_pnl is not None else None
            ),
        }
