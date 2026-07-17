"""
ui/paper_trading_ui.py
Renders the Paper Trading tab for the Traffic Light Strategy app.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
import pandas as pd
import time
from datetime import datetime, timezone, date, timedelta
import plotly.graph_objects as go

from engines.signal_engine import SignalEngine
from engines.data_engine import DataEngine
from modules.paper_trading import PaperTradingEngine
from ui.charts import (
    live_pnl_chart,
    premium_decay_chart,
    payoff_diagram,
    signal_gauge,
    signal_score_history,
    equity_curve_chart,
)
from data.store import DataStore
from config import (
    SUPPORTED_ASSETS,
    DEFAULT_OTM_DISTANCE,
    DEFAULT_SIZE,
    DEFAULT_TARGET_PROFIT,
    DEFAULT_STOP_LOSS,
    DEFAULT_VIRTUAL_BALANCE,
    MIN_REFRESH_INTERVAL,
    DEFAULT_REFRESH_INTERVAL,
    COLOR_GREEN,
    COLOR_RED,
    COLOR_YELLOW,
    COLOR_GREY,
    SIGNAL_GREEN,
    SIGNAL_YELLOW,
    SIGNAL_RED,
)
from utils.symbol_builder import build_option_symbol


# ---------------------------------------------------------------------------
# Session state initialisation
# ---------------------------------------------------------------------------

def _init_session_state() -> None:
    """Initialise all required paper trading session state keys."""
    if st.session_state.get("paper_engine") is None:
        st.session_state["paper_engine"] = PaperTradingEngine(
            starting_balance=DEFAULT_VIRTUAL_BALANCE
        )
    if "paper_position_history" not in st.session_state:
        st.session_state["paper_position_history"] = []
    if "paper_last_signal" not in st.session_state:
        st.session_state["paper_last_signal"] = None
    if "paper_score_history" not in st.session_state:
        st.session_state["paper_score_history"] = []
    if "paper_last_refresh" not in st.session_state:
        st.session_state["paper_last_refresh"] = 0.0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _signal_banner_html(signal: str, score: float, auto_exit: bool) -> str:
    """Return full-width HTML banner based on signal."""
    cfg = {
        SIGNAL_GREEN: {
            "color": COLOR_GREEN,
            "emoji": "🟢",
            "label": "POSITION SAFE — HOLDING",
            "bg": "rgba(76,175,80,0.18)",
            "border": COLOR_GREEN,
        },
        SIGNAL_YELLOW: {
            "color": COLOR_YELLOW,
            "emoji": "🟡",
            "label": "CAUTION — MONITORING CLOSELY",
            "bg": "rgba(255,152,0,0.18)",
            "border": COLOR_YELLOW,
        },
        SIGNAL_RED: {
            "color": COLOR_RED,
            "emoji": "🔴",
            "label": "EXIT SIGNAL — AUTO-EXITING" if auto_exit else "EXIT SIGNAL — REVIEW NOW",
            "bg": "rgba(244,67,54,0.18)",
            "border": COLOR_RED,
        },
    }
    c = cfg.get(
        signal,
        {
            "color": COLOR_GREY,
            "emoji": "⚪",
            "label": "NO ACTIVE POSITION — READY TO TRADE",
            "bg": "rgba(158,158,158,0.12)",
            "border": COLOR_GREY,
        },
    )
    score_str = f"&nbsp;|&nbsp; Score: <strong>{score:.1f}</strong>/100" if signal else ""
    return f"""
    <div style="
        background:{c['bg']};
        border:2px solid {c['border']};
        border-radius:12px;
        padding:18px 28px;
        text-align:center;
        font-size:1.35rem;
        font-weight:700;
        color:{c['color']};
        margin-bottom:16px;
        letter-spacing:0.03em;
    ">
        {c['emoji']} {c['label']}{score_str}
    </div>
    """


def _build_paper_trade_df(trade_log: list) -> pd.DataFrame:
    """Convert paper engine trade log to a display DataFrame."""
    rows = []
    for i, t in enumerate(trade_log, 1):
        if isinstance(t, dict):
            rows.append(
                {
                    "#": i,
                    "Entry Time": t.get("entry_time", ""),
                    "Exit Time": t.get("exit_time", ""),
                    "Call Strike": t.get("call_strike", 0),
                    "Put Strike": t.get("put_strike", 0),
                    "Entry Premium": t.get("entry_premium", 0),
                    "Exit Premium": t.get("exit_premium", 0),
                    "PnL ($)": round(t.get("pnl", 0), 2),
                    "PnL (%)": round(t.get("pnl_pct", 0), 2),
                    "Hold Time (h)": round(t.get("hold_hours", 0), 2),
                    "Exit Reason": t.get("exit_reason", ""),
                }
            )
        else:
            rows.append(
                {
                    "#": i,
                    "Entry Time": getattr(t, "entry_time", ""),
                    "Exit Time": getattr(t, "exit_time", ""),
                    "Call Strike": getattr(t, "call_strike", 0),
                    "Put Strike": getattr(t, "put_strike", 0),
                    "Entry Premium": getattr(t, "entry_premium", 0),
                    "Exit Premium": getattr(t, "exit_premium", 0),
                    "PnL ($)": round(getattr(t, "pnl", 0), 2),
                    "PnL (%)": round(getattr(t, "pnl_pct", 0), 2),
                    "Hold Time (h)": round(getattr(t, "hold_hours", 0), 2),
                    "Exit Reason": getattr(t, "exit_reason", ""),
                }
            )
    return pd.DataFrame(rows)


def _safe_get_mark_prices(
    chain_data: list[dict], call_symbol: str, put_symbol: str
) -> tuple[float, float]:
    """
    Extract call and put mark prices from raw option chain data by matching symbols.
    Returns (call_mark, put_mark); defaults to 0.0 if not found.
    """
    call_mark = 0.0
    put_mark = 0.0
    for item in chain_data:
        call = item.get("call", {}) or {}
        put = item.get("put", {}) or {}
        if call.get("symbol", "") == call_symbol:
            call_mark = float(call.get("mark_price", 0) or 0)
        if put.get("symbol", "") == put_symbol:
            put_mark = float(put.get("mark_price", 0) or 0)
    return call_mark, put_mark


def _format_duration_hours(hours: float) -> str:
    if hours < 1:
        return f"{int(hours * 60)}m"
    elif hours < 24:
        return f"{hours:.1f}h"
    d = int(hours // 24)
    h = int(hours % 24)
    return f"{d}d {h}h"


# ---------------------------------------------------------------------------
# Main render function
# ---------------------------------------------------------------------------

def render_paper_trading_tab(data_engine: DataEngine, store: DataStore) -> None:
    """
    Renders the Paper Trading tab with full portfolio tracking,
    auto-refresh, signal display, position management, and trade log.
    """

    _init_session_state()

    engine: PaperTradingEngine = st.session_state["paper_engine"]

    # ------------------------------------------------------------ Top Banner
    st.markdown(
        """
        <div style="
            background: linear-gradient(90deg, #e65100, #f57c00);
            border-radius:8px;
            padding:10px 20px;
            text-align:center;
            font-size:0.95rem;
            font-weight:700;
            color:#fff;
            letter-spacing:0.04em;
            margin-bottom:16px;
        ">
            📝 PAPER TRADING MODE — NO REAL MONEY AT RISK
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ------------------------------------------------------------------ CSS
    st.markdown(
        """
        <style>
        .pt-card {
            background:#1a1a2e;
            border-radius:10px;
            padding:16px;
            border:1px solid #333;
        }
        .pt-section {
            font-size:1.1rem;
            font-weight:700;
            color:#e0e0e0;
            border-left:4px solid #FF9800;
            padding-left:10px;
            margin:1rem 0 0.5rem 0;
        }
        .position-placeholder {
            border:2px dashed #555;
            border-radius:10px;
            padding:30px;
            text-align:center;
            color:#9e9e9e;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    # --------------------------------------------------------------- Sidebar
    st.sidebar.markdown("---")
    st.sidebar.markdown("### 💰 Paper Trading Config")

    has_position = engine.has_active_position()

    if has_position:
        st.sidebar.number_input(
            "Starting Balance ($)",
            min_value=100.0,
            max_value=10_000_000.0,
            value=float(engine.starting_balance),
            step=1000.0,
            disabled=True,
            key="pt_balance",
        )
    else:
        new_balance = st.sidebar.number_input(
            "Starting Balance ($)",
            min_value=100.0,
            max_value=10_000_000.0,
            value=float(DEFAULT_VIRTUAL_BALANCE),
            step=1000.0,
            key="pt_balance",
        )
        if new_balance != engine.starting_balance:
            engine.starting_balance = new_balance
            engine.current_balance = new_balance

    asset = st.sidebar.selectbox(
        "Underlying Asset",
        options=SUPPORTED_ASSETS,
        index=0,
        key="pt_asset",
    )

    default_expiry = (date.today() + timedelta(days=30)).strftime("%d-%m-%Y")
    expiry_str = st.sidebar.text_input(
        "Expiry Date (DD-MM-YYYY)",
        value=default_expiry,
        key="pt_expiry",
    )

    otm_call = st.sidebar.number_input(
        "OTM Distance — Call",
        min_value=1,
        max_value=10,
        value=int(DEFAULT_OTM_DISTANCE),
        step=1,
        key="pt_otm_call",
    )

    otm_put = st.sidebar.number_input(
        "OTM Distance — Put",
        min_value=1,
        max_value=10,
        value=int(DEFAULT_OTM_DISTANCE),
        step=1,
        key="pt_otm_put",
    )

    order_size = st.sidebar.number_input(
        "Order Size (contracts)",
        min_value=1,
        max_value=100,
        value=int(DEFAULT_SIZE),
        step=1,
        key="pt_order_size",
    )

    target_profit_pct = st.sidebar.slider(
        "Target Profit %",
        min_value=10,
        max_value=90,
        value=int(DEFAULT_TARGET_PROFIT),
        step=5,
        key="pt_target_profit",
    )

    stop_loss_pct = st.sidebar.slider(
        "Stop Loss %",
        min_value=50,
        max_value=300,
        value=int(DEFAULT_STOP_LOSS),
        step=10,
        key="pt_stop_loss",
    )

    auto_exit_red = st.sidebar.checkbox(
        "Auto Exit on RED Signal",
        value=True,
        key="pt_auto_exit_red",
    )

    auto_exit_target = st.sidebar.checkbox(
        "Auto Exit on Target Profit",
        value=True,
        key="pt_auto_exit_target",
    )

    refresh_interval = st.sidebar.slider(
        "Refresh Interval (seconds)",
        min_value=int(MIN_REFRESH_INTERVAL),
        max_value=120,
        value=int(DEFAULT_REFRESH_INTERVAL),
        step=5,
        key="pt_refresh_interval",
    )

    # ---------------------------------------------------------- Auto-refresh
    now_ts = time.time()
    last_refresh = st.session_state["paper_last_refresh"]
    should_refresh = (now_ts - last_refresh) >= refresh_interval

    current_signal = SIGNAL_GREEN
    current_score = 0.0
    current_chain_data: list[dict] = []
    current_spot = 0.0

    if has_position and should_refresh:
        pos = engine.get_active_position()
        pos_asset = pos.get("asset", asset) if isinstance(pos, dict) else getattr(pos, "asset", asset)
        pos_expiry = pos.get("expiry", "") if isinstance(pos, dict) else getattr(pos, "expiry", "")
        call_sym = pos.get("call_symbol", "") if isinstance(pos, dict) else getattr(pos, "call_symbol", "")
        put_sym = pos.get("put_symbol", "") if isinstance(pos, dict) else getattr(pos, "put_symbol", "")

        try:
            current_chain_data = data_engine.get_option_chain(pos_asset, pos_expiry)
            current_spot = data_engine.get_spot_price(pos_asset)
            call_mark, put_mark = _safe_get_mark_prices(current_chain_data, call_sym, put_sym)

            # Get greeks from chain for signal
            call_delta, put_delta, call_iv, put_iv = 0.0, 0.0, 0.0, 0.0
            for item in current_chain_data:
                c = item.get("call", {}) or {}
                p = item.get("put", {}) or {}
                if c.get("symbol", "") == call_sym:
                    call_delta = float(c.get("delta", 0) or 0)
                    call_iv = float(c.get("iv", 0) or 0)
                if p.get("symbol", "") == put_sym:
                    put_delta = float(p.get("delta", 0) or 0)
                    put_iv = float(p.get("iv", 0) or 0)

            # Build signal engine and evaluate
            signal_engine = SignalEngine()
            call_strike = pos.get("call_strike", 0) if isinstance(pos, dict) else getattr(pos, "call_strike", 0)
            put_strike = pos.get("put_strike", 0) if isinstance(pos, dict) else getattr(pos, "put_strike", 0)

            score, signal, components = signal_engine.evaluate(
                spot=current_spot,
                call_strike=float(call_strike),
                put_strike=float(put_strike),
                call_delta=call_delta,
                put_delta=put_delta,
                call_premium_entry=pos.get("call_entry_premium", 0) if isinstance(pos, dict) else getattr(pos, "call_entry_premium", 0),
                put_premium_entry=pos.get("put_entry_premium", 0) if isinstance(pos, dict) else getattr(pos, "put_entry_premium", 0),
                call_premium_current=call_mark,
                put_premium_current=put_mark,
            )

            current_signal = signal
            current_score = score

            # Update position with latest marks
            engine.update_position(
                call_mark=call_mark,
                put_mark=put_mark,
                spot=current_spot,
                signal=signal,
                score=score,
            )

            # Snapshot
            snapshot = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "pnl": engine.get_current_pnl(),
                "signal": signal,
                "score": score,
                "spot": current_spot,
            }
            st.session_state["paper_position_history"].append(snapshot)
            st.session_state["paper_score_history"].append({"ts": snapshot["ts"], "score": score, "signal": signal})

            # Signal change toast
            prev_signal = st.session_state["paper_last_signal"]
            if prev_signal and prev_signal != signal:
                if signal == SIGNAL_RED:
                    st.toast(f"🔴 Signal changed to RED! Score: {score:.1f}", icon="🔴")
                elif signal == SIGNAL_YELLOW:
                    st.toast(f"🟡 Signal changed to YELLOW. Score: {score:.1f}", icon="🟡")
                else:
                    st.toast(f"🟢 Signal returned to GREEN. Score: {score:.1f}", icon="🟢")
            st.session_state["paper_last_signal"] = signal

            # Auto exit
            pnl = engine.get_current_pnl()
            entry_premium_total = (
                pos.get("call_entry_premium", 0) + pos.get("put_entry_premium", 0)
                if isinstance(pos, dict)
                else getattr(pos, "call_entry_premium", 0) + getattr(pos, "put_entry_premium", 0)
            )
            target_threshold = entry_premium_total * (target_profit_pct / 100.0) * order_size

            if auto_exit_target and pnl >= target_threshold and target_threshold > 0:
                engine.exit_position(exit_reason="Target Profit")
                st.toast(f"✅ Auto-exited: Target Profit reached! PnL = ${pnl:.2f}", icon="✅")
                st.rerun()

            if auto_exit_red and signal == SIGNAL_RED:
                engine.exit_position(exit_reason="RED Signal")
                st.toast(f"🛑 Auto-exited: RED Signal! PnL = ${pnl:.2f}", icon="🛑")
                st.rerun()

        except Exception as exc:
            st.warning(f"⚠️ Auto-refresh error: {exc}")

        st.session_state["paper_last_refresh"] = now_ts

    # -------------------------------------------------------- ROW 1: Portfolio Summary
    st.markdown('<div class="pt-section">💼 Portfolio Summary</div>', unsafe_allow_html=True)

    starting_balance = engine.starting_balance
    current_balance = engine.current_balance
    total_pnl = engine.get_total_pnl()
    total_pnl_pct = (total_pnl / starting_balance * 100) if starting_balance else 0
    win_rate, trade_count = engine.get_win_rate()
    drawdown = engine.get_current_drawdown()

    pc1, pc2, pc3, pc4, pc5 = st.columns(5)
    with pc1:
        st.metric(
            "Virtual Balance",
            f"${current_balance:,.2f}",
            delta=f"${current_balance - starting_balance:+,.2f}",
        )
    with pc2:
        pnl_color = "normal" if total_pnl == 0 else ("inverse" if total_pnl < 0 else "normal")
        st.metric("Total PnL", f"${total_pnl:+,.2f}", delta=f"{total_pnl_pct:+.2f}%")
    with pc3:
        st.metric("Total PnL %", f"{total_pnl_pct:+.2f}%")
    with pc4:
        st.metric("Win Rate", f"{win_rate:.1f}%", delta=f"{trade_count} trades")
    with pc5:
        st.metric("Current Drawdown", f"{drawdown:.2f}%", delta_color="inverse")

    # -------------------------------------------------------- ROW 2: Signal Banner
    pos = engine.get_active_position()
    if pos:
        cached_signal = st.session_state.get("paper_last_signal") or current_signal
        cached_score = current_score
        banner_html = _signal_banner_html(cached_signal or SIGNAL_GREEN, cached_score, auto_exit_red)
    else:
        banner_html = _signal_banner_html("", 0.0, auto_exit_red)

    st.markdown(banner_html, unsafe_allow_html=True)

    # -------------------------------------------------------- ROW 3: Position + Gauge
    st.markdown('<div class="pt-section">📊 Position Monitor</div>', unsafe_allow_html=True)
    col_pos, col_gauge = st.columns([6, 4])

    with col_pos:
        if not engine.has_active_position():
            st.markdown(
                """
                <div class="position-placeholder">
                    <div style="font-size:2rem;">📭</div>
                    <div style="font-size:1rem;margin-top:8px;">No active position</div>
                    <div style="font-size:0.85rem;margin-top:4px;">Enter a paper trade using the button below</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown("<br>", unsafe_allow_html=True)

            enter_btn = st.button("📈 Enter Paper Trade", type="primary", use_container_width=True, key="pt_enter_btn")

            if enter_btn:
                try:
                    # Validate expiry
                    expiry_dt = datetime.strptime(expiry_str, "%d-%m-%Y")
                    expiry_iso = expiry_dt.strftime("%Y-%m-%d")

                    with st.spinner("Fetching option chain to select strikes …"):
                        chain_data = data_engine.get_option_chain(asset, expiry_iso)
                        spot = data_engine.get_spot_price(asset)

                    if not chain_data:
                        st.error("❌ Option chain returned no data. Check asset / expiry.")
                    else:
                        # Build sorted strikes list
                        strikes = sorted([item.get("strike_price", 0) for item in chain_data])
                        if not strikes:
                            st.error("❌ No strikes found in option chain.")
                        else:
                            # Find ATM index
                            atm_idx = min(range(len(strikes)), key=lambda i: abs(strikes[i] - spot))

                            call_idx = min(atm_idx + int(otm_call), len(strikes) - 1)
                            put_idx = max(atm_idx - int(otm_put), 0)

                            call_strike = strikes[call_idx]
                            put_strike = strikes[put_idx]

                            # Get mark prices from chain
                            call_sym = build_option_symbol(asset, call_strike, expiry_str, "call")
                            put_sym = build_option_symbol(asset, put_strike, expiry_str, "put")

                            call_mark, put_mark = _safe_get_mark_prices(chain_data, call_sym, put_sym)

                            if call_mark == 0.0 or put_mark == 0.0:
                                # Fallback: search by strike
                                for item in chain_data:
                                    c = item.get("call", {}) or {}
                                    p = item.get("put", {}) or {}
                                    if item.get("strike_price") == call_strike:
                                        call_mark = float(c.get("mark_price", 0) or 0)
                                        call_sym = c.get("symbol", call_sym)
                                    if item.get("strike_price") == put_strike:
                                        put_mark = float(p.get("mark_price", 0) or 0)
                                        put_sym = p.get("symbol", put_sym)

                            engine.enter_trade(
                                asset=asset,
                                expiry=expiry_iso,
                                call_symbol=call_sym,
                                put_symbol=put_sym,
                                call_strike=call_strike,
                                put_strike=put_strike,
                                call_entry_premium=call_mark,
                                put_entry_premium=put_mark,
                                size=int(order_size),
                                spot_at_entry=spot,
                            )
                            st.success(
                                f"✅ Paper trade entered! "
                                f"Call: {call_strike} @ {call_mark:.4f} | "
                                f"Put: {put_strike} @ {put_mark:.4f}"
                            )
                            st.session_state["paper_last_refresh"] = 0.0
                            st.rerun()
                except ValueError:
                    st.error("❌ Invalid expiry date format. Use DD-MM-YYYY.")
                except Exception as exc:
                    st.error(f"❌ Failed to enter trade: {exc}")

        else:
            pos = engine.get_active_position()
            # Display position details
            if isinstance(pos, dict):
                call_strike = pos.get("call_strike", 0)
                put_strike = pos.get("put_strike", 0)
                call_sym = pos.get("call_symbol", "")
                put_sym = pos.get("put_symbol", "")
                call_ep = pos.get("call_entry_premium", 0)
                put_ep = pos.get("put_entry_premium", 0)
                call_cp = pos.get("call_current_premium", call_ep)
                put_cp = pos.get("put_current_premium", put_ep)
                size = pos.get("size", order_size)
                entry_time = pos.get("entry_time", "")
                spot_entry = pos.get("spot_at_entry", 0)
            else:
                call_strike = getattr(pos, "call_strike", 0)
                put_strike = getattr(pos, "put_strike", 0)
                call_sym = getattr(pos, "call_symbol", "")
                put_sym = getattr(pos, "put_symbol", "")
                call_ep = getattr(pos, "call_entry_premium", 0)
                put_ep = getattr(pos, "put_entry_premium", 0)
                call_cp = getattr(pos, "call_current_premium", call_ep)
                put_cp = getattr(pos, "put_current_premium", put_ep)
                size = getattr(pos, "size", order_size)
                entry_time = getattr(pos, "entry_time", "")
                spot_entry = getattr(pos, "spot_at_entry", 0)

            call_pnl = (call_ep - call_cp) * size
            put_pnl = (put_ep - put_cp) * size
            total_pos_pnl = call_pnl + put_pnl
            entry_credit = (call_ep + put_ep) * size
            pnl_pct = (total_pos_pnl / entry_credit * 100) if entry_credit else 0

            pos_data = {
                "": ["Call Leg", "Put Leg"],
                "Symbol": [call_sym or f"CALL-{call_strike}", put_sym or f"PUT-{put_strike}"],
                "Strike": [f"{call_strike:,.0f}", f"{put_strike:,.0f}"],
                "Entry Premium": [f"{call_ep:.4f}", f"{put_ep:.4f}"],
                "Current Premium": [f"{call_cp:.4f}", f"{put_cp:.4f}"],
                "PnL ($)": [f"${call_pnl:+.2f}", f"${put_pnl:+.2f}"],
            }
            pos_df = pd.DataFrame(pos_data)
            st.dataframe(pos_df, use_container_width=True, hide_index=True)

            total_col, pct_col = st.columns(2)
            with total_col:
                pnl_color = COLOR_GREEN if total_pos_pnl >= 0 else COLOR_RED
                st.markdown(
                    f'<div style="font-size:1.2rem;font-weight:700;color:{pnl_color};">'
                    f"Total PnL: ${total_pos_pnl:+,.2f} ({pnl_pct:+.1f}%)</div>",
                    unsafe_allow_html=True,
                )
            with pct_col:
                st.caption(f"Entry: {entry_time} | Spot at entry: {spot_entry:,.2f}")

            st.markdown("<br>", unsafe_allow_html=True)
            if st.button("🚪 Exit Position", type="secondary", use_container_width=True, key="pt_exit_btn"):
                engine.exit_position(exit_reason="Manual Exit")
                st.success("Position closed manually.")
                st.rerun()

    with col_gauge:
        score_for_gauge = current_score if engine.has_active_position() else 0.0
        signal_for_gauge = (st.session_state.get("paper_last_signal") or SIGNAL_GREEN) if engine.has_active_position() else ""

        try:
            gauge_fig = signal_gauge(
                score=score_for_gauge,
                signal=signal_for_gauge or "GREEN",
            )
            st.plotly_chart(gauge_fig, use_container_width=True)
        except Exception as exc:
            st.warning(f"Gauge unavailable: {exc}")

        st.markdown(
            f"""
            <div style="text-align:center;font-size:1.8rem;font-weight:700;color:#e0e0e0;">
                {score_for_gauge:.1f}<span style="font-size:1rem;color:#9e9e9e;">/100</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # -------------------------------------------------------- ROW 4: Three charts
    st.markdown('<div class="pt-section">📉 Live Charts</div>', unsafe_allow_html=True)
    col_pnl, col_decay, col_payoff = st.columns(3)

    pos_history = st.session_state["paper_position_history"]
    pos = engine.get_active_position()

    with col_pnl:
        try:
            if pos_history:
                pnl_fig = live_pnl_chart(pos_history)
                st.plotly_chart(pnl_fig, use_container_width=True)
            else:
                st.info("📊 PnL chart will appear once a position is active.")
        except Exception as exc:
            st.warning(f"PnL chart unavailable: {exc}")

    with col_decay:
        try:
            if pos:
                call_ep = pos.get("call_entry_premium", 0) if isinstance(pos, dict) else getattr(pos, "call_entry_premium", 0)
                put_ep = pos.get("put_entry_premium", 0) if isinstance(pos, dict) else getattr(pos, "put_entry_premium", 0)
                call_cp = pos.get("call_current_premium", call_ep) if isinstance(pos, dict) else getattr(pos, "call_current_premium", call_ep)
                put_cp = pos.get("put_current_premium", put_ep) if isinstance(pos, dict) else getattr(pos, "put_current_premium", put_ep)

                decay_fig = premium_decay_chart(
                    call_entry=call_ep,
                    call_current=call_cp,
                    put_entry=put_ep,
                    put_current=put_cp,
                    history=pos_history,
                )
                st.plotly_chart(decay_fig, use_container_width=True)
            else:
                st.info("📊 Premium decay chart will appear when a position is active.")
        except Exception as exc:
            st.warning(f"Decay chart unavailable: {exc}")

    with col_payoff:
        try:
            if pos:
                call_strike = pos.get("call_strike", 0) if isinstance(pos, dict) else getattr(pos, "call_strike", 0)
                put_strike = pos.get("put_strike", 0) if isinstance(pos, dict) else getattr(pos, "put_strike", 0)
                call_ep = pos.get("call_entry_premium", 0) if isinstance(pos, dict) else getattr(pos, "call_entry_premium", 0)
                put_ep = pos.get("put_entry_premium", 0) if isinstance(pos, dict) else getattr(pos, "put_entry_premium", 0)

                payoff_fig = payoff_diagram(
                    call_strike=float(call_strike),
                    put_strike=float(put_strike),
                    call_premium=call_ep,
                    put_premium=put_ep,
                    spot_price=current_spot or float(pos.get("spot_at_entry", 0) if isinstance(pos, dict) else getattr(pos, "spot_at_entry", 0)),
                )
                st.plotly_chart(payoff_fig, use_container_width=True)
            else:
                st.info("📊 Payoff diagram will appear when a position is active.")
        except Exception as exc:
            st.warning(f"Payoff diagram unavailable: {exc}")

    # -------------------------------------------------------- Signal Score History
    score_hist = st.session_state["paper_score_history"]
    if score_hist:
        st.markdown('<div class="pt-section">📈 Signal Score History</div>', unsafe_allow_html=True)
        try:
            sh_fig = signal_score_history(score_hist)
            st.plotly_chart(sh_fig, use_container_width=True)
        except Exception as exc:
            st.warning(f"Score history chart unavailable: {exc}")

    # -------------------------------------------------------- ROW 5: Trade Log
    trade_log = engine.get_trade_log()
    if trade_log:
        st.markdown('<div class="pt-section">📋 Paper Trade Log</div>', unsafe_allow_html=True)
        log_df = _build_paper_trade_df(trade_log)

        best_pnl = log_df["PnL ($)"].max() if not log_df.empty else 1
        worst_pnl = log_df["PnL ($)"].min() if not log_df.empty else -1

        styled_log = log_df.style.background_gradient(
            subset=["PnL ($)"],
            cmap="RdYlGn",
            vmin=worst_pnl,
            vmax=best_pnl,
        ).format(
            {
                "Call Strike": "{:,.0f}",
                "Put Strike": "{:,.0f}",
                "Entry Premium": "{:.4f}",
                "Exit Premium": "{:.4f}",
                "PnL ($)": "{:+.2f}",
                "PnL (%)": "{:+.2f}%",
                "Hold Time (h)": "{:.2f}",
            }
        )

        st.dataframe(styled_log, use_container_width=True, height=300)

        csv_bytes = log_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="📥 Download Paper Trade Log CSV",
            data=csv_bytes,
            file_name=f"paper_trades_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime="text/csv",
            key="pt_download_csv",
        )

    # -------------------------------------------------------- ROW 6: Equity Curve
    equity_history = engine.get_equity_history()
    if equity_history and len(equity_history) > 1:
        st.markdown('<div class="pt-section">📈 Virtual Equity Curve</div>', unsafe_allow_html=True)
        try:
            # Build a minimal mock result object for the equity_curve_chart
            class _MockResult:
                def __init__(self, eq_hist):
                    self.equity_curve = eq_hist
                    self.total_trades = len(trade_log)
                    self.total_pnl = eq_hist[-1]["balance"] - eq_hist[0]["balance"] if eq_hist else 0

            eq_fig = equity_curve_chart(_MockResult(equity_history))
            st.plotly_chart(eq_fig, use_container_width=True)
        except Exception as exc:
            # Fallback simple chart
            try:
                times = [e.get("ts", "") for e in equity_history]
                balances = [e.get("balance", 0) for e in equity_history]
                fig = go.Figure()
                fig.add_trace(go.Scatter(
                    x=times, y=balances, mode="lines",
                    line=dict(color="#2196F3", width=2),
                    name="Virtual Balance",
                    fill="tozeroy", fillcolor="rgba(33,150,243,0.1)",
                ))
                fig.update_layout(
                    template="plotly_dark",
                    paper_bgcolor="#0e1117",
                    plot_bgcolor="#0e1117",
                    height=280,
                    xaxis_title="Time",
                    yaxis_title="Balance ($)",
                    margin=dict(l=40, r=20, t=20, b=40),
                )
                st.plotly_chart(fig, use_container_width=True)
            except Exception:
                st.warning(f"Equity curve unavailable: {exc}")

    # -------------------------------------------------------- Auto-refresh info
    elapsed = time.time() - st.session_state["paper_last_refresh"]
    remaining = max(0, refresh_interval - int(elapsed))
    st.caption(
        f"🔄 Next refresh in {remaining}s | Last refresh: "
        f"{datetime.fromtimestamp(st.session_state['paper_last_refresh']).strftime('%H:%M:%S') if st.session_state['paper_last_refresh'] > 0 else 'never'}"
    )

    # Trigger rerun when refresh is due (only if position active)
    if engine.has_active_position() and remaining == 0:
        time.sleep(0.1)
        st.rerun()
