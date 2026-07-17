"""
ui/backtest_ui.py
Renders the Backtest tab for the Traffic Light Strategy app.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime, date, timezone, timedelta
import plotly.graph_objects as go

from engines.signal_engine import SignalEngine
from engines.data_engine import DataEngine
from modules.backtest import BacktestEngine, BacktestResult
from ui.charts import (
    equity_curve_chart,
    trade_pnl_distribution,
    signal_timeline_chart,
    drawdown_chart,
    monthly_pnl_heatmap,
    win_loss_by_exit_reason,
    backtest_comparison_chart,
)
from data.store import DataStore
from config import (
    SUPPORTED_ASSETS,
    RESO_OPTIONS,
    DEFAULT_OTM_DISTANCE,
    DEFAULT_SIZE,
    DEFAULT_TARGET_PROFIT,
    DEFAULT_STOP_LOSS,
    YELLOW_DISTANCE_PCT,
    YELLOW_DELTA_THRESHOLD,
    RED_DELTA_THRESHOLD,
    BACKTEST_DISCLAIMER,
    COLOR_GREEN,
    COLOR_RED,
    COLOR_YELLOW,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _welcome_screen() -> None:
    """Display an instruction/welcome screen with a sample payoff diagram preview."""
    st.markdown(
        """
        <div style="
            text-align:center;
            padding: 40px 20px;
            color: #9e9e9e;
        ">
            <div style="font-size:3rem;">📊</div>
            <h2 style="color:#e0e0e0;">Backtest Your Short Strangle Strategy</h2>
            <p style="font-size:1.05rem; max-width:600px; margin:auto;">
                Configure the parameters in the sidebar and click
                <strong style="color:#4CAF50;">🚀 Run Backtest</strong> to simulate your strategy
                over historical data and analyse performance.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("---")
    st.markdown("#### 💡 How the Backtest Works")
    cols = st.columns(3)
    steps = [
        ("1️⃣ Configure", "Choose asset, expiry, date range, OTM distances, and risk parameters in the sidebar."),
        ("2️⃣ Simulate", "The engine replays historical candles, enters short strangles, and tracks PnL each bar."),
        ("3️⃣ Analyse", "Review equity curve, drawdown, monthly returns, exit reason breakdown and trade log."),
    ]
    for col, (title, body) in zip(cols, steps):
        with col:
            st.markdown(
                f"""
                <div style="
                    background:#1a1a2e;
                    border-radius:10px;
                    padding:18px;
                    text-align:center;
                ">
                    <div style="font-size:1.6rem;">{title.split()[0]}</div>
                    <strong style="color:#e0e0e0;">{" ".join(title.split()[1:])}</strong>
                    <p style="color:#9e9e9e;font-size:0.9rem;margin-top:8px;">{body}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # Sample payoff diagram preview
    st.markdown("---")
    st.markdown("#### 📈 Sample Short Strangle Payoff at Expiry (Preview)")
    _render_sample_payoff()


def _render_sample_payoff() -> None:
    """Render a generic short strangle payoff diagram for illustration."""
    spot = 100
    call_strike = 110
    put_strike = 90
    call_premium = 2.5
    put_premium = 2.5
    total_credit = call_premium + put_premium

    prices = np.linspace(60, 140, 300)
    payoff = np.where(
        prices < put_strike,
        (put_strike - prices) - total_credit,
        np.where(
            prices > call_strike,
            (prices - call_strike) - total_credit,
            total_credit,
        ),
    ) * -1  # short position

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=prices,
            y=payoff,
            mode="lines",
            line=dict(color="#2196F3", width=2.5),
            name="Short Strangle PnL",
            fill="tozeroy",
            fillcolor="rgba(33,150,243,0.12)",
        )
    )
    fig.add_hline(y=0, line_color="#555", line_dash="dash")
    fig.add_vline(x=put_strike, line_color=COLOR_YELLOW, line_dash="dot", annotation_text="Put Strike")
    fig.add_vline(x=call_strike, line_color=COLOR_YELLOW, line_dash="dot", annotation_text="Call Strike")
    fig.add_vline(x=spot, line_color=COLOR_GREEN, line_dash="dash", annotation_text="Current Spot")

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#0e1117",
        plot_bgcolor="#0e1117",
        height=320,
        xaxis_title="Underlying Price at Expiry",
        yaxis_title="PnL (normalised)",
        showlegend=True,
        margin=dict(l=40, r=20, t=20, b=40),
    )
    st.plotly_chart(fig, use_container_width=True)


def _format_duration(hours: float) -> str:
    """Format hours into a human-readable string."""
    if hours < 1:
        return f"{int(hours * 60)}m"
    elif hours < 24:
        return f"{hours:.1f}h"
    else:
        d = int(hours // 24)
        h = int(hours % 24)
        return f"{d}d {h}h"


def _build_trade_df(trades: list) -> pd.DataFrame:
    """Convert trade objects / dicts to display DataFrame."""
    rows = []
    for i, t in enumerate(trades, 1):
        if isinstance(t, dict):
            entry_time = t.get("entry_time", "")
            exit_time = t.get("exit_time", "")
            call_strike = t.get("call_strike", 0)
            put_strike = t.get("put_strike", 0)
            entry_premium = t.get("entry_premium", 0)
            exit_premium = t.get("exit_premium", 0)
            pnl = t.get("pnl", 0)
            pnl_pct = t.get("pnl_pct", 0)
            hold_hours = t.get("hold_hours", 0)
            exit_reason = t.get("exit_reason", "")
        else:
            entry_time = getattr(t, "entry_time", "")
            exit_time = getattr(t, "exit_time", "")
            call_strike = getattr(t, "call_strike", 0)
            put_strike = getattr(t, "put_strike", 0)
            entry_premium = getattr(t, "entry_premium", 0)
            exit_premium = getattr(t, "exit_premium", 0)
            pnl = getattr(t, "pnl", 0)
            pnl_pct = getattr(t, "pnl_pct", 0)
            hold_hours = getattr(t, "hold_hours", 0)
            exit_reason = getattr(t, "exit_reason", "")

        rows.append(
            {
                "#": i,
                "Entry Time": entry_time,
                "Exit Time": exit_time,
                "Call Strike": call_strike,
                "Put Strike": put_strike,
                "Entry Premium": entry_premium,
                "Exit Premium": exit_premium,
                "PnL ($)": round(pnl, 2),
                "PnL (%)": round(pnl_pct, 2),
                "Hold Time": _format_duration(hold_hours),
                "Exit Reason": exit_reason,
            }
        )
    return pd.DataFrame(rows)


def _metric_card_html(label: str, value: str, delta: str = "", color: str = "#e0e0e0") -> str:
    """Return HTML for a styled metric card."""
    delta_html = f'<div style="font-size:0.8rem;color:#9e9e9e;">{delta}</div>' if delta else ""
    return f"""
    <div style="
        background:#1a1a2e;
        border-radius:10px;
        padding:16px 12px;
        text-align:center;
        border:1px solid #333;
    ">
        <div style="font-size:0.82rem;color:#9e9e9e;text-transform:uppercase;letter-spacing:0.05em;">{label}</div>
        <div style="font-size:1.5rem;font-weight:700;color:{color};margin:4px 0;">{value}</div>
        {delta_html}
    </div>
    """


# ---------------------------------------------------------------------------
# Main render function
# ---------------------------------------------------------------------------

def render_backtest_tab(data_engine: DataEngine, store: DataStore) -> None:
    """
    Renders the Backtest tab with full sidebar configuration,
    progress-tracked backtest execution, and multi-section results display.
    """

    # ------------------------------------------------------------------ CSS
    st.markdown(
        """
        <style>
        .bt-section-header {
            font-size: 1.15rem;
            font-weight: 700;
            color: #e0e0e0;
            border-left: 4px solid #2196F3;
            padding-left: 10px;
            margin: 1.2rem 0 0.6rem 0;
        }
        .disclaimer-box {
            background: #1a1f3c;
            border: 1px solid #3f51b5;
            border-radius: 8px;
            padding: 12px 16px;
            color: #9fa8da;
            font-size: 0.88rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    # --------------------------------------------------------------- Sidebar
    st.sidebar.markdown("---")
    st.sidebar.markdown("### ⚙️ Backtest Configuration")

    asset = st.sidebar.selectbox(
        "Underlying Asset",
        options=SUPPORTED_ASSETS,
        index=0,
        key="bt_asset",
    )

    default_expiry = (date.today() + timedelta(days=30)).strftime("%d-%m-%Y")
    expiry_str = st.sidebar.text_input(
        "Expiry Date (DD-MM-YYYY)",
        value=default_expiry,
        key="bt_expiry",
    )

    start_date = st.sidebar.date_input(
        "Backtest Start Date",
        value=date.today() - timedelta(days=30),
        key="bt_start_date",
    )

    end_date = st.sidebar.date_input(
        "Backtest End Date",
        value=date.today(),
        key="bt_end_date",
    )

    resolution = st.sidebar.selectbox(
        "Candle Resolution",
        options=RESO_OPTIONS,
        index=0,
        key="bt_resolution",
    )

    otm_call = st.sidebar.number_input(
        "OTM Distance — Call (strikes)",
        min_value=1,
        max_value=10,
        value=int(DEFAULT_OTM_DISTANCE),
        step=1,
        key="bt_otm_call",
    )

    otm_put = st.sidebar.number_input(
        "OTM Distance — Put (strikes)",
        min_value=1,
        max_value=10,
        value=int(DEFAULT_OTM_DISTANCE),
        step=1,
        key="bt_otm_put",
    )

    order_size = st.sidebar.number_input(
        "Order Size (contracts)",
        min_value=1,
        max_value=100,
        value=int(DEFAULT_SIZE),
        step=1,
        key="bt_order_size",
    )

    target_profit_pct = st.sidebar.slider(
        "Target Profit %",
        min_value=10,
        max_value=90,
        value=int(DEFAULT_TARGET_PROFIT),
        step=5,
        key="bt_target_profit",
    )

    stop_loss_pct = st.sidebar.slider(
        "Stop Loss %",
        min_value=50,
        max_value=300,
        value=int(DEFAULT_STOP_LOSS),
        step=10,
        key="bt_stop_loss",
    )

    with st.sidebar.expander("🔧 Advanced Signal Parameters", expanded=False):
        yellow_dist = st.slider(
            "Yellow Distance %",
            min_value=1.0,
            max_value=5.0,
            value=float(YELLOW_DISTANCE_PCT),
            step=0.5,
            key="bt_yellow_dist",
        )
        yellow_delta = st.slider(
            "Yellow Delta Threshold",
            min_value=0.20,
            max_value=0.40,
            value=float(YELLOW_DELTA_THRESHOLD),
            step=0.01,
            key="bt_yellow_delta",
        )
        red_delta = st.slider(
            "Red Delta Threshold",
            min_value=0.30,
            max_value=0.60,
            value=float(RED_DELTA_THRESHOLD),
            step=0.01,
            key="bt_red_delta",
        )

    run_clicked = st.sidebar.button(
        "🚀 Run Backtest",
        type="primary",
        use_container_width=True,
        key="bt_run_btn",
    )

    # --------------------------------------------------------------- Run logic
    if run_clicked:
        # Validate inputs
        try:
            expiry_dt = datetime.strptime(expiry_str, "%d-%m-%Y")
        except ValueError:
            st.error("❌ Invalid expiry date format. Use DD-MM-YYYY.")
            return

        if start_date >= end_date:
            st.error("❌ Start date must be before end date.")
            return

        st.markdown(
            f'<div class="disclaimer-box">ℹ️ {BACKTEST_DISCLAIMER}</div>',
            unsafe_allow_html=True,
        )
        st.markdown("<br>", unsafe_allow_html=True)

        progress_bar = st.progress(0, text="Initialising backtest …")
        status_text = st.empty()

        def progress_callback(pct: float, message: str = "") -> None:
            progress_bar.progress(min(int(pct), 100), text=message or f"Running … {pct:.0f}%")
            if message:
                status_text.caption(message)

        try:
            signal_params = {
                "yellow_distance_pct": yellow_dist,
                "yellow_delta_threshold": yellow_delta,
                "red_delta_threshold": red_delta,
            }
            trade_params = {
                "otm_call": otm_call,
                "otm_put": otm_put,
                "order_size": order_size,
                "target_profit_pct": target_profit_pct,
                "stop_loss_pct": stop_loss_pct,
            }

            engine = BacktestEngine(data_engine=data_engine)

            # Convert string resolution to integer minutes
            if isinstance(resolution, str) and resolution in RESO_OPTIONS:
                res_val = RESO_OPTIONS[resolution]
                res_min = res_val // 60 if res_val >= 60 else res_val
            else:
                res_min = resolution

            start_dt = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
            end_dt = datetime.combine(end_date, datetime.max.time(), tzinfo=timezone.utc)

            result: BacktestResult = engine.run(
                underlying=asset,
                expiry_date=expiry_dt.strftime("%d-%m-%Y"),
                start_date=start_dt,
                end_date=end_dt,
                resolution=res_min,
                otm_call_n=otm_call,
                otm_put_n=otm_put,
                size=order_size,
                target_profit_pct=target_profit_pct / 100.0,
                stop_loss_pct=stop_loss_pct / 100.0,
                signal_params=signal_params,
                progress_callback=progress_callback
            )

            progress_bar.progress(100, text="✅ Backtest complete!")
            status_text.empty()

            st.session_state["backtest_result"] = result
            st.session_state["backtest_params"] = {
                "asset": asset,
                "expiry": expiry_str,
                "start": str(start_date),
                "end": str(end_date),
                "resolution": resolution,
            }

            # Persist result
            try:
                store.save_backtest_result(result)
            except Exception:
                pass  # non-fatal

            st.success(f"✅ Backtest complete! {result.total_trades} trades simulated.")

        except Exception as exc:
            progress_bar.progress(0, text="Failed")
            st.error(f"❌ Backtest failed: {exc}")
            return

    # --------------------------------------------------------------- Results
    result: BacktestResult | None = st.session_state.get("backtest_result")

    if result is None:
        _welcome_screen()
        return

    params = st.session_state.get("backtest_params", {})

    # Header
    st.markdown(
        f"""
        <div style="font-size:1.4rem;font-weight:700;color:#e0e0e0;margin-bottom:4px;">
            📊 Backtest Results — {params.get("asset","")}&nbsp;
            <span style="font-size:1rem;color:#9e9e9e;">
                {params.get("start","")} → {params.get("end","")} | {params.get("resolution","")}
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("---")

    # -------------------------------------------------------- ROW 1: Metrics
    st.markdown('<div class="bt-section-header">📈 Performance Summary</div>', unsafe_allow_html=True)

    total_pnl = getattr(result, "total_pnl", 0) or 0
    win_rate = getattr(result, "win_rate", 0) or 0
    total_trades = getattr(result, "total_trades", 0) or 0
    profit_factor = getattr(result, "profit_factor", 0) or 0
    best_trade = getattr(result, "best_trade", 0) or 0
    worst_trade = getattr(result, "worst_trade", 0) or 0
    max_drawdown = getattr(result, "max_drawdown", 0) or 0
    sharpe = getattr(result, "sharpe_ratio", 0) or 0

    r1c1, r1c2, r1c3, r1c4 = st.columns(4)
    with r1c1:
        st.metric("Total Trades", total_trades)
    with r1c2:
        st.metric("Win Rate", f"{win_rate:.1f}%", delta=f"{win_rate - 50:.1f}% vs 50%")
    with r1c3:
        pnl_color = COLOR_GREEN if total_pnl >= 0 else COLOR_RED
        st.markdown(
            _metric_card_html("Total PnL", f"${total_pnl:,.2f}", color=pnl_color),
            unsafe_allow_html=True,
        )
    with r1c4:
        pf_color = COLOR_GREEN if profit_factor >= 1 else COLOR_RED
        st.markdown(
            _metric_card_html("Profit Factor", f"{profit_factor:.2f}", color=pf_color),
            unsafe_allow_html=True,
        )

    st.markdown("<div style='margin-top:8px'></div>", unsafe_allow_html=True)
    r2c1, r2c2, r2c3, r2c4 = st.columns(4)
    with r2c1:
        st.markdown(
            _metric_card_html("Best Trade", f"${best_trade:,.2f}", color=COLOR_GREEN),
            unsafe_allow_html=True,
        )
    with r2c2:
        st.markdown(
            _metric_card_html("Worst Trade", f"${worst_trade:,.2f}", color=COLOR_RED),
            unsafe_allow_html=True,
        )
    with r2c3:
        st.markdown(
            _metric_card_html("Max Drawdown", f"{max_drawdown:.2f}%", color=COLOR_RED),
            unsafe_allow_html=True,
        )
    with r2c4:
        sharpe_color = COLOR_GREEN if sharpe >= 1.0 else (COLOR_YELLOW if sharpe >= 0 else COLOR_RED)
        st.markdown(
            _metric_card_html("Sharpe Ratio", f"{sharpe:.2f}", color=sharpe_color),
            unsafe_allow_html=True,
        )

    st.markdown("<br>", unsafe_allow_html=True)

    # ------------------------------------------------- ROW 2: Equity + PnL Distribution
    st.markdown('<div class="bt-section-header">📉 Equity Curve &amp; PnL Distribution</div>', unsafe_allow_html=True)
    col_eq, col_dist = st.columns([3, 2])

    with col_eq:
        try:
            eq_fig = equity_curve_chart(result)
            st.plotly_chart(eq_fig, use_container_width=True)
        except Exception as exc:
            st.warning(f"Equity curve unavailable: {exc}")

    with col_dist:
        try:
            dist_fig = trade_pnl_distribution(result)
            st.plotly_chart(dist_fig, use_container_width=True)
        except Exception as exc:
            st.warning(f"PnL distribution unavailable: {exc}")

    # ----------------------------------------- ROW 3: Monthly Heatmap + Exit Reasons
    st.markdown('<div class="bt-section-header">📅 Monthly Returns &amp; Exit Analysis</div>', unsafe_allow_html=True)
    col_heat, col_exit = st.columns(2)

    with col_heat:
        try:
            heat_fig = monthly_pnl_heatmap(result)
            st.plotly_chart(heat_fig, use_container_width=True)
        except Exception as exc:
            st.warning(f"Monthly heatmap unavailable: {exc}")

    with col_exit:
        try:
            exit_fig = win_loss_by_exit_reason(result)
            st.plotly_chart(exit_fig, use_container_width=True)
        except Exception as exc:
            st.warning(f"Exit reason chart unavailable: {exc}")

    # ----------------------------------------------- ROW 4: Drawdown
    st.markdown('<div class="bt-section-header">📉 Drawdown Analysis</div>', unsafe_allow_html=True)
    try:
        dd_fig = drawdown_chart(result)
        st.plotly_chart(dd_fig, use_container_width=True)
    except Exception as exc:
        st.warning(f"Drawdown chart unavailable: {exc}")

    # ----------------------------------------------- ROW 5: Signal Timeline
    st.markdown('<div class="bt-section-header">🚦 Signal Timeline</div>', unsafe_allow_html=True)
    try:
        sig_fig = signal_timeline_chart(result)
        st.plotly_chart(sig_fig, use_container_width=True)
    except Exception as exc:
        st.warning(f"Signal timeline unavailable: {exc}")

    # ----------------------------------------------- ROW 6: Trade Log
    st.markdown('<div class="bt-section-header">📋 Trade Log</div>', unsafe_allow_html=True)

    trades = getattr(result, "trades", []) or []
    if trades:
        trade_df = _build_trade_df(trades)

        # Background gradient on PnL column
        styled_trades = trade_df.style.background_gradient(
            subset=["PnL ($)"],
            cmap="RdYlGn",
            vmin=-abs(worst_trade) if worst_trade else -1,
            vmax=abs(best_trade) if best_trade else 1,
        ).format(
            {
                "Call Strike": "{:,.0f}",
                "Put Strike": "{:,.0f}",
                "Entry Premium": "{:.4f}",
                "Exit Premium": "{:.4f}",
                "PnL ($)": "{:+.2f}",
                "PnL (%)": "{:+.2f}%",
            }
        )

        st.dataframe(
            styled_trades,
            use_container_width=True,
            height=350,
            column_config={
                "#": st.column_config.NumberColumn("#", width="small"),
                "PnL ($)": st.column_config.NumberColumn("PnL ($)", format="$%.2f"),
                "PnL (%)": st.column_config.NumberColumn("PnL (%)", format="%.2f%%"),
            },
        )

        # Download CSV
        csv_bytes = trade_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="📥 Download Trade Log CSV",
            data=csv_bytes,
            file_name=f"backtest_{params.get('asset','ASSET')}_{params.get('start','')}_to_{params.get('end','')}.csv",
            mime="text/csv",
            key="bt_download_csv",
        )
    else:
        st.info("No trades were generated in the specified date range.")

    # ----------------------------------------------- ROW 7: Comparison
    st.markdown("---")
    st.markdown('<div class="bt-section-header">🔄 Backtest Comparison</div>', unsafe_allow_html=True)

    try:
        all_results = store.load_all_backtest_results()
    except Exception:
        all_results = []

    if len(all_results) >= 2:
        # Build comparison summary table
        comp_rows = []
        for idx, r in enumerate(all_results):
            comp_rows.append(
                {
                    "Run #": idx + 1,
                    "Asset": getattr(r, "asset", "—"),
                    "Trades": getattr(r, "total_trades", 0),
                    "Win Rate": f"{getattr(r, 'win_rate', 0):.1f}%",
                    "Total PnL": f"${getattr(r, 'total_pnl', 0):,.2f}",
                    "Profit Factor": f"{getattr(r, 'profit_factor', 0):.2f}",
                    "Max DD": f"{getattr(r, 'max_drawdown', 0):.2f}%",
                    "Sharpe": f"{getattr(r, 'sharpe_ratio', 0):.2f}",
                }
            )
        comp_df = pd.DataFrame(comp_rows)
        st.dataframe(comp_df, use_container_width=True)

        # Overlay equity curves
        try:
            comp_fig = backtest_comparison_chart(all_results)
            st.plotly_chart(comp_fig, use_container_width=True)
        except Exception as exc:
            st.warning(f"Comparison chart unavailable: {exc}")

        if st.button("🗑️ Clear All Saved Results", key="bt_clear_results"):
            try:
                store.clear_all_backtest_results()
                st.success("All saved backtest results cleared.")
                st.rerun()
            except Exception as exc:
                st.error(f"Failed to clear results: {exc}")
    elif len(all_results) == 1:
        st.info("ℹ️ Run at least 2 backtests to enable side-by-side comparison.")
    else:
        st.info("ℹ️ No saved results yet. Run backtests to compare them here.")
