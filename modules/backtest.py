"""
modules/backtest.py
-------------------
Backtesting engine for the Traffic Light Strategy (Short Strangle).

Simulates multiple trades from start_date to end_date:
  - Enters at OTM call + put
  - Exits on RED signal, target profit, stop loss, or expiry
  - Re-enters 1 candle later until end_date
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
from datetime import datetime, timezone
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any, Callable
import time
import math

from engines.signal_engine import SignalEngine
from engines.data_engine import DataEngine
from utils.symbol_builder import build_option_symbol
from config import (SIGNAL_GREEN, SIGNAL_YELLOW, SIGNAL_RED, SPOT_PROXY)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class TradeRecord:
    """Represents a single completed backtest trade (short strangle)."""

    trade_id: int
    entry_time: datetime
    exit_time: Optional[datetime]
    call_symbol: str
    put_symbol: str
    call_strike: float
    put_strike: float
    call_entry_premium: float
    put_entry_premium: float
    total_entry_premium: float
    call_exit_premium: float
    put_exit_premium: float
    total_exit_premium: float
    call_pnl: float
    put_pnl: float
    total_pnl: float
    pnl_pct: float
    hold_time_hours: float
    exit_reason: str            # "Target" | "Stop Loss" | "RED Signal" | "Expiry"
    max_pnl_reached: float
    max_loss_reached: float
    signal_history: List[str]   # signal at each candle
    score_history: List[float]
    candle_times: List[datetime]
    spot_history: List[float]
    call_mark_history: List[float]
    put_mark_history: List[float]


@dataclass
class BacktestResult:
    """Aggregated results of a full backtest run."""

    trades: List[TradeRecord] = field(default_factory=list)
    equity_curve: List[Dict] = field(default_factory=list)   # [{time, cumulative_pnl}]
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    win_rate: float = 0.0
    total_pnl: float = 0.0
    avg_pnl_per_trade: float = 0.0
    best_trade_pnl: float = 0.0
    worst_trade_pnl: float = 0.0
    max_drawdown_pct: float = 0.0
    sharpe_ratio: float = 0.0
    profit_factor: float = 0.0
    avg_hold_time_hours: float = 0.0
    avg_entry_premium: float = 0.0
    avg_exit_premium: float = 0.0
    pct_target_exit: float = 0.0
    pct_stoploss_exit: float = 0.0
    pct_red_exit: float = 0.0
    pct_expiry_exit: float = 0.0
    error: Optional[str] = None
    run_id: Optional[str] = None
    parameters: Dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# BacktestEngine
# ---------------------------------------------------------------------------

class BacktestEngine:
    """
    Simulates the Traffic Light short-strangle strategy over a historical window.

    Multiple trades are executed sequentially: after each exit the engine
    waits one candle and re-enters using fresh ATM / OTM strikes derived
    from the current spot price.
    """

    def __init__(self, data_engine: DataEngine) -> None:
        self.data_engine = data_engine
        self.signal_engine = SignalEngine()

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def run(
        self,
        underlying: str,
        expiry_date: str,
        start_date: datetime,
        end_date: datetime,
        resolution: int,
        otm_call_n: int,
        otm_put_n: int,
        size: int,
        target_profit_pct: float,
        stop_loss_pct: float,
        signal_params: dict,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> BacktestResult:
        """
        Run the full backtest.

        Parameters
        ----------
        underlying       : e.g. "BTC"
        expiry_date      : DD-MM-YYYY
        start_date       : backtest start (timezone-aware preferred)
        end_date         : backtest end
        resolution       : candle resolution in minutes (1, 5, 15, 60, …)
        otm_call_n       : how many strikes OTM for the short call
        otm_put_n        : how many strikes OTM for the short put
        size             : lot / contract size
        target_profit_pct: exit when PnL >= this fraction of entry premium
        stop_loss_pct    : exit when loss >= this fraction of entry premium
        signal_params    : dict forwarded to SignalEngine.calculate_signal()
        progress_callback: optional fn(pct: float, msg: str)
        """

        result = BacktestResult(
            run_id=f"{underlying}_{expiry_date}_{int(time.time())}",
            parameters={
                "underlying": underlying,
                "expiry_date": expiry_date,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "resolution": resolution,
                "otm_call_n": otm_call_n,
                "otm_put_n": otm_put_n,
                "size": size,
                "target_profit_pct": target_profit_pct,
                "stop_loss_pct": stop_loss_pct,
                **signal_params,
            },
        )

        def _cb(pct: float, msg: str) -> None:
            if progress_callback:
                progress_callback(pct, msg)

        # ---------------------------------------------------------------
        # STEP 1 – Fetch option chain to discover available strikes
        # ---------------------------------------------------------------
        _cb(0.0, "Fetching option chain …")
        try:
            tickers = self.data_engine.get_option_chain(underlying, expiry_date)
        except Exception as exc:
            result.error = f"Failed to fetch option chain: {exc}"
            return result

        if not tickers:
            result.error = "No tickers returned from option chain."
            return result

        strikes = sorted(
            {float(t.strike_price) for t in tickers if hasattr(t, "strike_price") and t.strike_price}
        )
        if not strikes:
            result.error = "No strikes found in option chain."
            return result

        try:
            spot_price = float(tickers[0].spot_price)
        except (AttributeError, TypeError, ValueError):
            # fallback: use first mid-point if spot unavailable
            spot_price = strikes[len(strikes) // 2]

        atm = self.signal_engine.get_atm_strike(spot_price, strikes)
        call_strike = self.signal_engine.get_otm_call_strike(atm, strikes, otm_call_n)
        put_strike = self.signal_engine.get_otm_put_strike(atm, strikes, otm_put_n)

        call_symbol = build_option_symbol("C", underlying, call_strike, expiry_date)
        put_symbol = build_option_symbol("P", underlying, put_strike, expiry_date)

        _cb(10.0, f"Strikes selected — Call: {call_strike}, Put: {put_strike}")

        # ---------------------------------------------------------------
        # STEP 2 – Fetch historical candles
        # ---------------------------------------------------------------
        _cb(10.0, "Fetching historical candles …")

        start_ts = int(start_date.timestamp()) if start_date.tzinfo else int(
            start_date.replace(tzinfo=timezone.utc).timestamp()
        )
        end_ts = int(end_date.timestamp()) if end_date.tzinfo else int(
            end_date.replace(tzinfo=timezone.utc).timestamp()
        )

        try:
            call_candles = self.data_engine.get_historical_candles(
                call_symbol, resolution, start_ts, end_ts
            )
            put_candles = self.data_engine.get_historical_candles(
                put_symbol, resolution, start_ts, end_ts
            )
            spot_candles = self.data_engine.get_perpetual_candles(
                underlying, resolution, start_ts, end_ts
            )
        except Exception as exc:
            result.error = f"Failed to fetch historical candles: {exc}"
            return result

        merged = self._merge_candles(call_candles, put_candles, spot_candles)
        if merged.empty:
            result.error = "Merged candle DataFrame is empty — no data available for range."
            return result

        _cb(30.0, f"Candles loaded: {len(merged)} rows")

        # ---------------------------------------------------------------
        # Multi-trade loop
        # ---------------------------------------------------------------
        trades: List[TradeRecord] = []
        trade_id = 1
        candle_idx = 0
        total_candles = len(merged)

        while candle_idx < total_candles:
            # -----------------------------------------------------------
            # STEP 3 – Simulate entry at candle_idx
            # -----------------------------------------------------------
            entry_row = merged.iloc[candle_idx]
            call_entry = float(entry_row.get("call_close", 0.0) or 0.0)
            put_entry = float(entry_row.get("put_close", 0.0) or 0.0)
            total_entry = call_entry + put_entry

            if total_entry <= 0:
                # Skip candle — no premium data
                candle_idx += 1
                continue

            # Determine current spot + strikes for this entry
            current_spot = float(entry_row.get("spot_close", spot_price) or spot_price)
            current_atm = self.signal_engine.get_atm_strike(current_spot, strikes)
            curr_call_strike = self.signal_engine.get_otm_call_strike(current_atm, strikes, otm_call_n)
            curr_put_strike = self.signal_engine.get_otm_put_strike(current_atm, strikes, otm_put_n)
            curr_call_symbol = build_option_symbol("C", underlying, curr_call_strike, expiry_date)
            curr_put_symbol = build_option_symbol("P", underlying, curr_put_strike, expiry_date)

            entry_time_val = self._row_time(entry_row)

            # Per-candle tracking
            sig_history: List[str] = []
            score_history: List[float] = []
            candle_times: List[datetime] = []
            spot_hist: List[float] = []
            call_mark_hist: List[float] = []
            put_mark_hist: List[float] = []

            call_exit = call_entry
            put_exit = put_entry
            exit_reason = "Expiry"
            exit_time_val: Optional[datetime] = None
            max_pnl = 0.0
            max_loss = 0.0

            # -----------------------------------------------------------
            # STEP 4 – Iterate subsequent candles
            # -----------------------------------------------------------
            exit_idx = candle_idx  # will advance
            for i in range(candle_idx + 1, total_candles):
                row = merged.iloc[i]
                call_mark = float(row.get("call_close", call_entry) or call_entry)
                put_mark = float(row.get("put_close", put_entry) or put_entry)
                spot_now = float(row.get("spot_close", current_spot) or current_spot)

                call_pnl_now = (call_entry - call_mark) * size
                put_pnl_now = (put_entry - put_mark) * size
                total_pnl_now = call_pnl_now + put_pnl_now

                call_delta = float(row.get("call_delta", 0.0) or 0.0)
                put_delta = float(row.get("put_delta", 0.0) or 0.0)

                # Signal
                distance_to_call = abs(spot_now - curr_call_strike) / curr_call_strike if curr_call_strike else 0.0
                distance_to_put = abs(spot_now - curr_put_strike) / curr_put_strike if curr_put_strike else 0.0
                distance_to_nearest = min(distance_to_call, distance_to_put)

                signal_result = self.signal_engine.calculate_signal(
                    spot_price=spot_now,
                    call_strike=curr_call_strike,
                    put_strike=curr_put_strike,
                    call_mark=call_mark,
                    put_mark=put_mark,
                    call_entry_premium=call_entry,
                    put_entry_premium=put_entry,
                    call_delta=call_delta,
                    put_delta=put_delta,
                    **signal_params,
                )

                signal = signal_result.get("signal", SIGNAL_GREEN) if isinstance(signal_result, dict) else getattr(signal_result, "signal", SIGNAL_GREEN)
                score = signal_result.get("score", 100.0) if isinstance(signal_result, dict) else getattr(signal_result, "score", 100.0)

                row_time = self._row_time(row)
                sig_history.append(signal)
                score_history.append(float(score))
                candle_times.append(row_time)
                spot_hist.append(spot_now)
                call_mark_hist.append(call_mark)
                put_mark_hist.append(put_mark)

                # Track extremes
                max_pnl = max(max_pnl, total_pnl_now)
                max_loss = min(max_loss, total_pnl_now)

                pnl_pct_now = (total_pnl_now / (total_entry * size)) * 100 if total_entry > 0 else 0.0

                # Exit conditions
                should_exit = False
                if signal == SIGNAL_RED:
                    exit_reason = "RED Signal"
                    should_exit = True
                elif pnl_pct_now >= target_profit_pct * 100:
                    exit_reason = "Target"
                    should_exit = True
                elif total_pnl_now <= -(stop_loss_pct * total_entry * size):
                    exit_reason = "Stop Loss"
                    should_exit = True

                if should_exit:
                    call_exit = call_mark
                    put_exit = put_mark
                    exit_time_val = row_time
                    exit_idx = i
                    break

                # Update progress within inner loop
                progress_pct = ((i - candle_idx) / max(total_candles - candle_idx, 1)) * 50 + 40
                _cb(min(progress_pct, 90.0), f"Processing candle {i}/{total_candles}")
                exit_idx = i

            else:
                # Loop exhausted — expiry exit at last candle
                last = merged.iloc[exit_idx]
                call_exit = float(last.get("call_close", call_entry) or call_entry)
                put_exit = float(last.get("put_close", put_entry) or put_entry)
                exit_time_val = self._row_time(last)

            # -----------------------------------------------------------
            # STEP 5 – Record TradeRecord
            # -----------------------------------------------------------
            call_pnl_final = (call_entry - call_exit) * size
            put_pnl_final = (put_entry - put_exit) * size
            total_pnl_final = call_pnl_final + put_pnl_final
            total_exit_prem = call_exit + put_exit
            pnl_pct_final = (total_pnl_final / (total_entry * size)) * 100 if total_entry > 0 else 0.0

            hold_hours = 0.0
            if exit_time_val and entry_time_val:
                delta_secs = (exit_time_val - entry_time_val).total_seconds()
                hold_hours = delta_secs / 3600.0

            record = TradeRecord(
                trade_id=trade_id,
                entry_time=entry_time_val,
                exit_time=exit_time_val,
                call_symbol=curr_call_symbol,
                put_symbol=curr_put_symbol,
                call_strike=curr_call_strike,
                put_strike=curr_put_strike,
                call_entry_premium=call_entry,
                put_entry_premium=put_entry,
                total_entry_premium=total_entry,
                call_exit_premium=call_exit,
                put_exit_premium=put_exit,
                total_exit_premium=total_exit_prem,
                call_pnl=call_pnl_final,
                put_pnl=put_pnl_final,
                total_pnl=total_pnl_final,
                pnl_pct=pnl_pct_final,
                hold_time_hours=hold_hours,
                exit_reason=exit_reason,
                max_pnl_reached=max_pnl,
                max_loss_reached=max_loss,
                signal_history=sig_history,
                score_history=score_history,
                candle_times=candle_times,
                spot_history=spot_hist,
                call_mark_history=call_mark_hist,
                put_mark_history=put_mark_hist,
            )
            trades.append(record)
            trade_id += 1

            # Advance: skip to 1 candle after exit, then re-enter
            candle_idx = exit_idx + 2  # +1 to skip exit candle, +1 for re-entry gap

        _cb(95.0, "Computing summary metrics …")

        # ---------------------------------------------------------------
        # STEP 6 – Compute BacktestResult metrics
        # ---------------------------------------------------------------
        result.trades = trades
        result = self._compute_metrics(result)

        _cb(100.0, "Backtest complete.")
        return result

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _merge_candles(
        self,
        call_candles: list,
        put_candles: list,
        spot_candles: list,
    ) -> pd.DataFrame:
        """
        Merge call, put, and spot candle lists into a single DataFrame
        indexed by timestamp. Forward-fill missing values.
        """

        def to_df(candles: list, prefix: str) -> pd.DataFrame:
            if not candles:
                return pd.DataFrame()
            rows = []
            for c in candles:
                if isinstance(c, dict):
                    row = c
                else:
                    # dataclass / object
                    row = {
                        "time": getattr(c, "time", None),
                        "open": getattr(c, "open", None),
                        "high": getattr(c, "high", None),
                        "low": getattr(c, "low", None),
                        "close": getattr(c, "close", None),
                        "volume": getattr(c, "volume", None),
                    }
                rows.append(row)
            df = pd.DataFrame(rows)
            if "time" not in df.columns or df.empty:
                return pd.DataFrame()
            df["time"] = pd.to_numeric(df["time"], errors="coerce")
            df = df.dropna(subset=["time"])
            df = df.set_index("time")
            rename_map = {}
            for col in ["open", "high", "low", "close", "volume"]:
                if col in df.columns:
                    rename_map[col] = f"{prefix}_{col}"
            df = df.rename(columns=rename_map)
            return df

        call_df = to_df(call_candles, "call")
        put_df = to_df(put_candles, "put")
        spot_df = to_df(spot_candles, "spot")

        frames = [df for df in [call_df, put_df, spot_df] if not df.empty]
        if not frames:
            return pd.DataFrame()

        merged = frames[0]
        for df in frames[1:]:
            merged = merged.join(df, how="outer")

        merged = merged.sort_index()
        merged = merged.ffill().bfill()
        merged = merged.reset_index().rename(columns={"index": "time"})
        return merged

    def _row_time(self, row: pd.Series) -> datetime:
        """Convert a candle row's 'time' field to a UTC datetime."""
        ts = row.get("time", None)
        if ts is None:
            return datetime.now(timezone.utc)
        try:
            return datetime.fromtimestamp(float(ts), tz=timezone.utc)
        except (TypeError, ValueError, OSError):
            return datetime.now(timezone.utc)

    def _compute_metrics(self, result: BacktestResult) -> BacktestResult:
        """Populate all aggregate fields of BacktestResult from result.trades."""
        trades = result.trades
        if not trades:
            result.total_trades = 0
            return result

        pnls = [t.total_pnl for t in trades]
        entry_prems = [t.total_entry_premium for t in trades]
        exit_prems = [t.total_exit_premium for t in trades]
        hold_times = [t.hold_time_hours for t in trades]
        exit_reasons = [t.exit_reason for t in trades]

        total = len(trades)
        winners = [p for p in pnls if p > 0]
        losers = [p for p in pnls if p <= 0]

        result.total_trades = total
        result.winning_trades = len(winners)
        result.losing_trades = len(losers)
        result.win_rate = (len(winners) / total) * 100 if total > 0 else 0.0
        result.total_pnl = sum(pnls)
        result.avg_pnl_per_trade = sum(pnls) / total if total > 0 else 0.0
        result.best_trade_pnl = max(pnls) if pnls else 0.0
        result.worst_trade_pnl = min(pnls) if pnls else 0.0
        result.avg_hold_time_hours = sum(hold_times) / total if total > 0 else 0.0
        result.avg_entry_premium = sum(entry_prems) / total if total > 0 else 0.0
        result.avg_exit_premium = sum(exit_prems) / total if total > 0 else 0.0

        # Equity curve (cumulative PnL over exit times)
        equity_curve = []
        cumulative = 0.0
        for t in sorted(trades, key=lambda x: (x.exit_time or datetime.min.replace(tzinfo=timezone.utc))):
            cumulative += t.total_pnl
            equity_curve.append({
                "time": t.exit_time.isoformat() if t.exit_time else "",
                "cumulative_pnl": round(cumulative, 4),
            })
        result.equity_curve = equity_curve

        # Max drawdown from equity curve
        if equity_curve:
            eq_vals = [e["cumulative_pnl"] for e in equity_curve]
            peak = eq_vals[0]
            max_dd = 0.0
            for val in eq_vals:
                if val > peak:
                    peak = val
                if peak != 0:
                    dd = (peak - val) / abs(peak) * 100
                    max_dd = max(max_dd, dd)
            result.max_drawdown_pct = round(max_dd, 4)
        else:
            result.max_drawdown_pct = 0.0

        # Sharpe ratio (annualised, using per-trade returns as fraction of entry premium)
        returns = []
        for t in trades:
            ep = t.total_entry_premium
            if ep and ep > 0:
                returns.append(t.total_pnl / ep)
        if len(returns) > 1:
            arr = np.array(returns, dtype=float)
            mean_r = np.mean(arr)
            std_r = np.std(arr, ddof=1)
            result.sharpe_ratio = float((mean_r / std_r) * math.sqrt(252)) if std_r > 0 else 0.0
        else:
            result.sharpe_ratio = 0.0

        # Profit factor
        sum_winners = sum(winners) if winners else 0.0
        sum_losers = abs(sum(losers)) if losers else 0.0
        result.profit_factor = (sum_winners / sum_losers) if sum_losers > 0 else float("inf") if sum_winners > 0 else 0.0

        # Exit reason percentages
        result.pct_target_exit = (exit_reasons.count("Target") / total) * 100
        result.pct_stoploss_exit = (exit_reasons.count("Stop Loss") / total) * 100
        result.pct_red_exit = (exit_reasons.count("RED Signal") / total) * 100
        result.pct_expiry_exit = (exit_reasons.count("Expiry") / total) * 100

        return result
