"""
Live Dashboard UI — Real-time signal monitoring for open positions.
Displays option chain, signal overlay, and Greeks dashboard.
API keys required only for live order placement.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
import pandas as pd
import time
from datetime import datetime, timezone

from engines.data_engine import DataEngine
from engines.signal_engine import SignalEngine
from data.store import DataStore
from config import (
    SUPPORTED_ASSETS, COLOR_GREEN, COLOR_RED, COLOR_YELLOW, COLOR_GREY,
    SIGNAL_GREEN, SIGNAL_YELLOW, SIGNAL_RED,
)
from utils.symbol_builder import build_option_symbol
from utils.formatters import format_currency, signal_emoji


def _signal_banner_dashboard(signal: str, score: float = None):
    """Full-width colored signal banner for live dashboard."""
    score_str = f" | Score: {score:.0f}/100" if score is not None else ""
    if signal == SIGNAL_GREEN:
        st.markdown(
            f'<div class="signal-green">🟢 POSITION SAFE — HOLDING{score_str}</div>',
            unsafe_allow_html=True,
        )
    elif signal == SIGNAL_YELLOW:
        st.markdown(
            f'<div class="signal-yellow">🟡 CAUTION — MONITORING CLOSELY{score_str}</div>',
            unsafe_allow_html=True,
        )
    elif signal == SIGNAL_RED:
        st.markdown(
            f'<div class="signal-red">🔴 EXIT SIGNAL — EXIT IMMEDIATELY{score_str}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="signal-none">⚪ NO POSITION CONFIGURED — MONITORING ONLY</div>',
            unsafe_allow_html=True,
        )


def render_dashboard_tab(
    data_engine: DataEngine,
    signal_engine: SignalEngine,
    store: DataStore,
):
    """Main render function for the Live Dashboard tab."""

    # ── Initialize session state ──────────────────────────────────────────
    if "live_signal" not in st.session_state:
        st.session_state["live_signal"] = None
    if "live_position" not in st.session_state:
        st.session_state["live_position"] = None
    if "live_option_chain" not in st.session_state:
        st.session_state["live_option_chain"] = []
    if "live_last_refresh" not in st.session_state:
        st.session_state["live_last_refresh"] = 0.0
    if "live_score" not in st.session_state:
        st.session_state["live_score"] = 50.0

    # ── Sidebar ───────────────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("### 📡 Live Dashboard Config")
        dash_asset = st.selectbox(
            "Underlying Asset",
            SUPPORTED_ASSETS,
            index=0,
            key="dash_asset",
        )
        dash_expiry = st.text_input(
            "Expiry Date (DD-MM-YYYY)",
            value="",
            key="dash_expiry",
            placeholder="e.g. 25-07-2026",
        )
        dash_refresh = st.slider(
            "Refresh Interval (sec)",
            min_value=15, max_value=120,
            value=30,
            key="dash_refresh",
        )
        if st.button("🔄 Refresh Now", key="dash_refresh_btn", use_container_width=True):
            st.session_state["live_last_refresh"] = 0.0
            st.rerun()

    # ── Fetch option chain data ────────────────────────────────────────────
    now_ts = time.time()
    last_refresh = st.session_state.get("live_last_refresh", 0.0)
    should_refresh = (now_ts - last_refresh) >= dash_refresh

    if should_refresh and dash_expiry:
        with st.spinner("Fetching live data..."):
            try:
                tickers = data_engine.get_option_chain(dash_asset, dash_expiry)
                st.session_state["live_option_chain"] = tickers
                st.session_state["live_last_refresh"] = now_ts
            except Exception as e:
                st.warning(f"Data fetch failed: {str(e)}")

    tickers = st.session_state.get("live_option_chain", [])

    # Get current spot
    spot_price = 0.0
    if tickers:
        for t in tickers:
            sp = float(t.get("spot_price", 0) or 0)
            if sp > 0:
                spot_price = sp
                break

    # ── ROW 1: Connection Status Bar ─────────────────────────────────────
    st.markdown("#### 📡 Connection Status")
    c1, c2, c3, c4 = st.columns(4)

    # Connection status
    is_connected = len(tickers) > 0 or spot_price > 0
    conn_color = COLOR_GREEN if is_connected else COLOR_RED
    conn_text = "Connected" if is_connected else "Disconnected"
    c1.markdown(
        f"<div style='padding:10px; border-radius:8px; background:rgba(255,255,255,0.05);'>"
        f"<span style='color:{conn_color}; font-size:1.2rem;'>●</span> "
        f"<strong>{conn_text}</strong></div>",
        unsafe_allow_html=True,
    )

    # Spot price
    c2.metric(
        f"📍 {dash_asset} Spot Price",
        f"${spot_price:,.2f}" if spot_price > 0 else "—",
    )

    # Last updated
    if last_refresh > 0:
        last_str = datetime.fromtimestamp(last_refresh, tz=timezone.utc).strftime("%H:%M:%S UTC")
    else:
        last_str = "Not yet"
    c3.metric("🕐 Last Updated", last_str)

    # Countdown
    secs_left = max(0, dash_refresh - int(now_ts - last_refresh))
    c4.metric("⏳ Next Refresh In", f"{secs_left}s")

    st.divider()

    # ── ROW 2: Signal Banner ─────────────────────────────────────────────
    live_pos = st.session_state.get("live_position")
    live_signal = st.session_state.get("live_signal")
    live_score = st.session_state.get("live_score", 50.0)

    # Compute signal if position configured and data available
    if live_pos and tickers:
        try:
            call_sym = live_pos.get("call_symbol", "")
            put_sym = live_pos.get("put_symbol", "")
            call_mark = 0.0
            put_mark = 0.0
            call_delta = 0.0
            put_delta = 0.0
            for t in tickers:
                sym = t.get("symbol", "")
                mp = float(t.get("mark_price", 0) or 0)
                greeks = t.get("greeks", {}) or {}
                d = float(greeks.get("delta", 0) or 0)
                if sym == call_sym:
                    call_mark = mp
                    call_delta = d
                elif sym == put_sym:
                    put_mark = mp
                    put_delta = d

            sig_result = signal_engine.calculate_signal(
                spot_price=spot_price,
                call_strike=live_pos["call_strike"],
                put_strike=live_pos["put_strike"],
                call_entry_premium=live_pos["call_entry_premium"],
                put_entry_premium=live_pos["put_entry_premium"],
                call_current_mark=call_mark,
                put_current_mark=put_mark,
                call_delta=call_delta,
                put_delta=put_delta,
            )
            live_signal = sig_result.get("signal") if isinstance(sig_result, dict) else str(sig_result)
            live_score = sig_result.get("signal_score", 50.0) if isinstance(sig_result, dict) else 50.0
            st.session_state["live_signal"] = live_signal
            st.session_state["live_score"] = live_score

            # Update live position PnL
            if isinstance(sig_result, dict):
                live_pos["call_mark"] = call_mark
                live_pos["put_mark"] = put_mark
                live_pos["call_pnl"] = sig_result.get("call_pnl", 0)
                live_pos["put_pnl"] = sig_result.get("put_pnl", 0)
                live_pos["total_pnl"] = sig_result.get("total_pnl", 0)
                live_pos["pnl_pct"] = sig_result.get("pnl_pct", 0)
                live_pos["signal"] = live_signal
                live_pos["signal_score"] = live_score
                live_pos["signal_reasons"] = sig_result.get("reasons", [])
                st.session_state["live_position"] = live_pos
        except Exception as e:
            pass  # Keep last known signal

    _signal_banner_dashboard(live_signal, live_score)

    # ── ROW 3: Position Monitor ──────────────────────────────────────────
    st.markdown("---")
    col_mon, col_gsig = st.columns([6, 4])

    with col_mon:
        st.markdown("#### 📋 Position Monitor")
        if live_pos is None:
            st.info(
                "No position configured. Enter your position details below to monitor signals."
            )
            with st.form("live_position_form"):
                st.markdown("**Configure Position to Monitor**")
                fc1, fc2 = st.columns(2)
                with fc1:
                    f_call_sym = st.text_input(
                        "Call Symbol",
                        placeholder="e.g. C-BTC-95000-250726",
                        key="f_call_sym",
                    )
                    f_call_entry = st.number_input(
                        "Call Entry Premium ($)",
                        min_value=0.0, value=500.0, step=10.0,
                        key="f_call_entry",
                    )
                with fc2:
                    f_put_sym = st.text_input(
                        "Put Symbol",
                        placeholder="e.g. P-BTC-90000-250726",
                        key="f_put_sym",
                    )
                    f_put_entry = st.number_input(
                        "Put Entry Premium ($)",
                        min_value=0.0, value=400.0, step=10.0,
                        key="f_put_entry",
                    )
                submitted = st.form_submit_button("📡 Monitor Position", type="primary")
                if submitted and f_call_sym and f_put_sym:
                    # Parse strikes from symbols
                    try:
                        from utils.symbol_builder import parse_option_symbol
                        call_info = parse_option_symbol(f_call_sym)
                        put_info = parse_option_symbol(f_put_sym)
                        st.session_state["live_position"] = {
                            "call_symbol": f_call_sym,
                            "put_symbol": f_put_sym,
                            "call_strike": call_info["strike"],
                            "put_strike": put_info["strike"],
                            "call_entry_premium": f_call_entry,
                            "put_entry_premium": f_put_entry,
                            "call_mark": f_call_entry,
                            "put_mark": f_put_entry,
                            "call_pnl": 0.0,
                            "put_pnl": 0.0,
                            "total_pnl": 0.0,
                            "pnl_pct": 0.0,
                            "signal": None,
                            "signal_score": 50.0,
                            "signal_reasons": [],
                            "configured_at": datetime.now(timezone.utc).isoformat(),
                        }
                        st.session_state["live_signal"] = None
                        st.success("Position configured! Monitoring active.")
                        st.rerun()
                    except Exception as ex:
                        st.error(f"Failed to parse symbols: {ex}")
        else:
            pos = live_pos
            entry_time = pos.get("configured_at", "")[:19]
            try:
                entry_dt = datetime.fromisoformat(
                    pos.get("configured_at", datetime.now(timezone.utc).isoformat())
                    .replace("Z", "+00:00")
                )
                elapsed_s = (datetime.now(timezone.utc) - entry_dt).total_seconds()
                h, m, s = int(elapsed_s // 3600), int((elapsed_s % 3600) // 60), int(elapsed_s % 60)
                elapsed_str = f"{h:02d}:{m:02d}:{s:02d}"
            except Exception:
                elapsed_str = "—"

            st.caption(f"Monitoring since: {entry_time} UTC | Elapsed: {elapsed_str}")

            pos_data = [
                {
                    "Leg": "📞 CALL",
                    "Symbol": pos.get("call_symbol", ""),
                    "Strike ($)": f"${pos.get('call_strike', 0):,.0f}",
                    "Entry Premium": f"${pos.get('call_entry_premium', 0):.4f}",
                    "Current Mark": f"${pos.get('call_mark', 0):.4f}",
                    "PnL ($)": f"${pos.get('call_pnl', 0):+.4f}",
                    "Signal": signal_emoji(pos.get("signal", "")),
                },
                {
                    "Leg": "📤 PUT",
                    "Symbol": pos.get("put_symbol", ""),
                    "Strike ($)": f"${pos.get('put_strike', 0):,.0f}",
                    "Entry Premium": f"${pos.get('put_entry_premium', 0):.4f}",
                    "Current Mark": f"${pos.get('put_mark', 0):.4f}",
                    "PnL ($)": f"${pos.get('put_pnl', 0):+.4f}",
                    "Signal": signal_emoji(pos.get("signal", "")),
                },
            ]
            st.dataframe(pd.DataFrame(pos_data), use_container_width=True, hide_index=True)

            total_pnl = pos.get("total_pnl", 0)
            pnl_pct_v = pos.get("pnl_pct", 0)
            color = COLOR_GREEN if total_pnl >= 0 else COLOR_RED
            st.markdown(
                f"**Total PnL:** "
                f"<span style='color:{color}; font-weight:700; font-size:1.1rem;'>"
                f"${total_pnl:+.4f} ({pnl_pct_v:+.2f}%)</span>",
                unsafe_allow_html=True,
            )

            reasons = pos.get("signal_reasons", [])
            if reasons:
                st.markdown("**Active conditions:** " + " | ".join(reasons))

            if st.button("🗑️ Clear Position", key="dash_clear_pos"):
                st.session_state["live_position"] = None
                st.session_state["live_signal"] = None
                st.rerun()

    with col_gsig:
        st.markdown("#### 🎯 Signal Gauge")
        try:
            from ui.charts import signal_gauge
            fig_g = signal_gauge(live_score, live_signal or "NONE")
            st.plotly_chart(fig_g, use_container_width=True, config={"displayModeBar": False})
        except Exception:
            st.metric("Signal Score", f"{live_score:.0f}/100")

    # ── ROW 4: Option Chain with Signal Overlay ──────────────────────────
    st.markdown("---")
    st.markdown("#### ⛓️ Option Chain with Signal Overlay")

    if not dash_expiry:
        st.info("Enter an expiry date in the sidebar to load the option chain.")
    elif not tickers:
        st.warning(
            "No option chain data. "
            "Click **Refresh Now** or check the expiry date format (DD-MM-YYYY)."
        )
    else:
        try:
            from modules.live_dashboard import format_option_chain_for_display
            sold_call_strike = live_pos.get("call_strike") if live_pos else None
            sold_put_strike = live_pos.get("put_strike") if live_pos else None

            signal_engine_obj = signal_engine
            all_strikes = sorted(set(
                float(t.get("strike_price", 0)) for t in tickers if t.get("strike_price")
            ))
            atm_strike = signal_engine_obj.get_atm_strike(spot_price, all_strikes) if spot_price > 0 else None

            chain_rows = format_option_chain_for_display(
                tickers=tickers,
                call_strike=sold_call_strike,
                put_strike=sold_put_strike,
                atm_strike=atm_strike,
            )

            if chain_rows:
                df_chain = pd.DataFrame(chain_rows)
                # Select display columns
                display_cols = [
                    c for c in [
                        "strike_price", "contract_type", "mark_price",
                        "delta", "gamma", "theta", "vega",
                        "bid_iv", "ask_iv", "oi", "volume",
                        "is_atm", "is_sold_call", "is_sold_put",
                    ] if c in df_chain.columns
                ]
                df_display = df_chain[display_cols].copy()

                # Rename for display
                rename_map = {
                    "strike_price": "Strike",
                    "contract_type": "Type",
                    "mark_price": "Mark Price",
                    "delta": "Delta",
                    "gamma": "Gamma",
                    "theta": "Theta",
                    "vega": "Vega",
                    "bid_iv": "Bid IV",
                    "ask_iv": "Ask IV",
                    "oi": "Open Interest",
                    "volume": "Volume",
                    "is_atm": "ATM",
                    "is_sold_call": "Sold Call",
                    "is_sold_put": "Sold Put",
                }
                df_display = df_display.rename(columns={k: v for k, v in rename_map.items() if k in df_display.columns})

                st.caption(
                    f"📍 ATM: ${atm_strike:,.0f} | "
                    f"🔶 Sold Call: {'$' + f'{sold_call_strike:,.0f}' if sold_call_strike else 'None'} | "
                    f"🔶 Sold Put: {'$' + f'{sold_put_strike:,.0f}' if sold_put_strike else 'None'}"
                )
                st.dataframe(
                    df_display,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "Mark Price": st.column_config.NumberColumn(format="$%.4f"),
                        "Delta": st.column_config.NumberColumn(format="%.4f"),
                        "Gamma": st.column_config.NumberColumn(format="%.6f"),
                        "Theta": st.column_config.NumberColumn(format="%.4f"),
                        "Vega": st.column_config.NumberColumn(format="%.4f"),
                        "Bid IV": st.column_config.NumberColumn(format="%.2f%%"),
                        "Ask IV": st.column_config.NumberColumn(format="%.2f%%"),
                        "Strike": st.column_config.NumberColumn(format="$%.0f"),
                    },
                )
        except Exception as e:
            st.error(f"Option chain display error: {e}")
            import traceback
            st.code(traceback.format_exc())

    # ── ROW 5: Greeks Dashboard ──────────────────────────────────────────
    st.markdown("---")
    st.markdown("#### 🔢 Greeks Dashboard")

    if not tickers:
        st.info("Load option chain data to view Greeks.")
    else:
        try:
            from ui.charts import greeks_chart
            g1, g2, g3, g4 = st.columns(4)
            sold_call = live_pos.get("call_strike") if live_pos else None
            sold_put = live_pos.get("put_strike") if live_pos else None

            with g1:
                st.markdown("**Δ Delta**")
                fig_delta = greeks_chart(tickers, "delta", sold_call, sold_put)
                fig_delta.update_layout(height=300)
                st.plotly_chart(fig_delta, use_container_width=True, config={"displayModeBar": False})

            with g2:
                st.markdown("**Γ Gamma**")
                fig_gamma = greeks_chart(tickers, "gamma", sold_call, sold_put)
                fig_gamma.update_layout(height=300)
                st.plotly_chart(fig_gamma, use_container_width=True, config={"displayModeBar": False})

            with g3:
                st.markdown("**Θ Theta**")
                fig_theta = greeks_chart(tickers, "theta", sold_call, sold_put)
                fig_theta.update_layout(height=300)
                st.plotly_chart(fig_theta, use_container_width=True, config={"displayModeBar": False})

            with g4:
                st.markdown("**ν Vega**")
                fig_vega = greeks_chart(tickers, "vega", sold_call, sold_put)
                fig_vega.update_layout(height=300)
                st.plotly_chart(fig_vega, use_container_width=True, config={"displayModeBar": False})
        except Exception as e:
            st.error(f"Greeks chart error: {e}")

    # ── Auto-rerun ────────────────────────────────────────────────────────
    secs_left_now = max(0, dash_refresh - int(time.time() - st.session_state.get("live_last_refresh", 0)))
    st.caption(f"🔄 Auto-refreshes every {dash_refresh}s | Next in {secs_left_now}s")

    try:
        import streamlit_autorefresh
        streamlit_autorefresh.st_autorefresh(interval=dash_refresh * 1000, key="dash_autorefresh")
    except ImportError:
        pass
