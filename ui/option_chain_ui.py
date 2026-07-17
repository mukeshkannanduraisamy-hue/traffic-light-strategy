"""
ui/option_chain_ui.py
Renders the Option Chain tab for the Traffic Light Strategy app.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime, date, timedelta

from engines.data_engine import DataEngine
from engines.signal_engine import SignalEngine
from ui.charts import iv_smile_chart
from config import (
    SUPPORTED_ASSETS,
    COLOR_GREEN,
    COLOR_YELLOW,
    COLOR_RED,
    COLOR_GREY,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _delta_color(delta_val: float) -> str:
    """Return a hex color string based on absolute delta magnitude."""
    abs_d = abs(delta_val) if not np.isnan(delta_val) else 0.0
    if abs_d < 0.25:
        return COLOR_GREEN
    elif abs_d < 0.45:
        return COLOR_YELLOW
    else:
        return COLOR_RED


def _apply_row_styles(df: pd.DataFrame, atm_strike: float) -> pd.io.formats.style.Styler:
    """
    Apply pandas Styler rules:
      - ATM row: yellow background
      - Delta cells: colour-coded
    """
    def highlight_atm(row):
        styles = [""] * len(row)
        if row.get("Strike", None) == atm_strike:
            styles = ["background-color: rgba(255,235,59,0.35)"] * len(row)
        return styles

    def color_call_delta(val):
        try:
            v = float(val)
        except (TypeError, ValueError):
            return ""
        abs_v = abs(v)
        if abs_v < 0.25:
            return f"color: {COLOR_GREEN}; font-weight:600"
        elif abs_v < 0.45:
            return f"color: {COLOR_YELLOW}; font-weight:600"
        else:
            return f"color: {COLOR_RED}; font-weight:600"

    def color_put_delta(val):
        return color_call_delta(val)

    styler = (
        df.style
        .apply(highlight_atm, axis=1)
        .applymap(color_call_delta, subset=["Call Delta"])
        .applymap(color_put_delta, subset=["Put Delta"])
        .format(
            {
                "Strike": "{:,.0f}",
                "Call Mark": "{:.4f}",
                "Call Delta": "{:.4f}",
                "Call IV": "{:.2f}%",
                "Put Mark": "{:.4f}",
                "Put Delta": "{:.4f}",
                "Put IV": "{:.2f}%",
                "OI": "{:,.0f}",
                "Volume": "{:,.0f}",
            },
            na_rep="—",
        )
    )
    return styler


def _build_option_chain_df(chain_data: list[dict]) -> pd.DataFrame:
    """Convert raw option chain list-of-dicts to a display DataFrame."""
    rows = []
    for item in chain_data:
        call = item.get("call", {}) or {}
        put = item.get("put", {}) or {}
        rows.append(
            {
                "Strike": item.get("strike_price", 0),
                "Call Mark": call.get("mark_price", np.nan),
                "Call Delta": call.get("delta", np.nan),
                "Call IV": (call.get("iv", np.nan) or np.nan),
                "Put Mark": put.get("mark_price", np.nan),
                "Put Delta": put.get("delta", np.nan),
                "Put IV": (put.get("iv", np.nan) or np.nan),
                "OI": (call.get("open_interest", 0) or 0) + (put.get("open_interest", 0) or 0),
                "Volume": (call.get("volume", 0) or 0) + (put.get("volume", 0) or 0),
            }
        )
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values("Strike").reset_index(drop=True)
    return df


# ---------------------------------------------------------------------------
# Main render function
# ---------------------------------------------------------------------------

def render_option_chain_tab(data_engine: DataEngine, signal_engine: SignalEngine) -> None:
    """
    Renders the Option Chain tab.

    Sidebar controls: asset selector, expiry date input, refresh button.
    Main area: full option chain table with delta-colored cells, ATM highlighted,
    spot price header, OI/volume footer and IV smile chart.
    """

    # ------------------------------------------------------------------ CSS
    st.markdown(
        """
        <style>
        .oc-header {
            font-size: 1.5rem;
            font-weight: 700;
            color: #e0e0e0;
            margin-bottom: 0.25rem;
        }
        .spot-badge {
            display: inline-block;
            background: #1e3a5f;
            border: 1px solid #2196F3;
            border-radius: 8px;
            padding: 6px 18px;
            font-size: 1.1rem;
            color: #90caf9;
            font-weight: 600;
            margin-bottom: 1rem;
        }
        .oc-footer-card {
            background: #1a1a2e;
            border-radius: 8px;
            padding: 10px 18px;
            display: inline-block;
            margin-right: 12px;
            font-size: 0.92rem;
            color: #bdbdbd;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    # --------------------------------------------------------------- Sidebar
    st.sidebar.markdown("---")
    st.sidebar.markdown("### 📊 Option Chain Config")

    asset = st.sidebar.selectbox(
        "Underlying Asset",
        options=SUPPORTED_ASSETS,
        index=0,
        key="oc_asset",
    )

    default_expiry = (date.today() + timedelta(days=30)).strftime("%d-%m-%Y")
    expiry_str = st.sidebar.text_input(
        "Expiry Date (DD-MM-YYYY)",
        value=default_expiry,
        key="oc_expiry",
    )

    refresh_clicked = st.sidebar.button("🔄 Refresh Chain", key="oc_refresh", use_container_width=True)

    # ------------------------------------------------------------ Parse expiry
    try:
        expiry_dt = datetime.strptime(expiry_str, "%d-%m-%Y")
        expiry_iso = expiry_dt.strftime("%Y-%m-%d")
    except ValueError:
        st.error(f"❌ Invalid expiry date format: '{expiry_str}'. Please use DD-MM-YYYY.")
        return

    # ------------------------------------------------------ Fetch option chain
    if refresh_clicked or "oc_chain_data" not in st.session_state or st.session_state.get("oc_last_asset") != asset:
        with st.spinner("Fetching option chain data …"):
            try:
                chain_data = data_engine.get_option_chain(asset, expiry_iso)
                spot_price = data_engine.get_spot_price(asset)
                st.session_state["oc_chain_data"] = chain_data
                st.session_state["oc_spot_price"] = spot_price
                st.session_state["oc_last_asset"] = asset
                st.session_state["oc_expiry_iso"] = expiry_iso
            except Exception as exc:
                st.error(f"❌ Failed to fetch option chain: {exc}")
                return

    chain_data: list[dict] = st.session_state.get("oc_chain_data", [])
    spot_price: float = st.session_state.get("oc_spot_price", 0.0)

    if not chain_data:
        st.warning("⚠️ No option chain data available. Check asset / expiry and click Refresh.")
        return

    # ------------------------------------------------------------------ Header
    st.markdown(f'<div class="oc-header">📊 Option Chain — {asset} | Expiry: {expiry_str}</div>', unsafe_allow_html=True)

    if spot_price and spot_price > 0:
        st.markdown(f'<div class="spot-badge">Spot Price: <strong>{spot_price:,.2f}</strong></div>', unsafe_allow_html=True)

    # ------------------------------------------------- Build DataFrame + ATM
    df = _build_option_chain_df(chain_data)
    if df.empty:
        st.warning("⚠️ Option chain returned empty data.")
        return

    # Find ATM strike (closest to spot)
    if spot_price and spot_price > 0:
        atm_strike = df["Strike"].iloc[(df["Strike"] - spot_price).abs().argsort()[:1]].values[0]
    else:
        atm_strike = df["Strike"].median()

    # ------------------------------------------------------------------ Table
    styled = _apply_row_styles(df, atm_strike)
    st.dataframe(styled, use_container_width=True, height=500)

    # ----------------------------------------------------------------- Footer
    total_oi = df["OI"].sum()
    total_vol = df["Volume"].sum()
    atm_call_iv = df.loc[df["Strike"] == atm_strike, "Call IV"].values
    atm_put_iv = df.loc[df["Strike"] == atm_strike, "Put IV"].values

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total OI (Chain)", f"{int(total_oi):,}")
    with col2:
        st.metric("Total Volume (Chain)", f"{int(total_vol):,}")
    with col3:
        val = atm_call_iv[0] if len(atm_call_iv) > 0 and not np.isnan(atm_call_iv[0]) else None
        st.metric("ATM Call IV", f"{val:.2f}%" if val else "—")
    with col4:
        val = atm_put_iv[0] if len(atm_put_iv) > 0 and not np.isnan(atm_put_iv[0]) else None
        st.metric("ATM Put IV", f"{val:.2f}%" if val else "—")

    # ------------------------------------------------------------ IV Smile
    st.markdown("---")
    st.markdown("#### 📈 IV Smile / Skew")

    # Build IV smile data from chain
    smile_strikes = df["Strike"].tolist()
    call_ivs = df["Call IV"].tolist()
    put_ivs = df["Put IV"].tolist()

    try:
        smile_fig = iv_smile_chart(
            strikes=smile_strikes,
            call_ivs=call_ivs,
            put_ivs=put_ivs,
            spot_price=spot_price,
            atm_strike=float(atm_strike),
            asset=asset,
            expiry=expiry_str,
        )
        st.plotly_chart(smile_fig, use_container_width=True)
    except Exception as exc:
        st.warning(f"⚠️ Could not render IV smile chart: {exc}")

    # --------------------------------------------------- Signal engine overlay
    st.markdown("---")
    st.markdown("#### 🚦 Signal Assessment (Current Chain)")

    try:
        # Feed chain data into signal engine for quick assessment
        score, signal, components = signal_engine.evaluate_from_chain(chain_data, spot_price)
        sig_color_map = {"GREEN": COLOR_GREEN, "YELLOW": COLOR_YELLOW, "RED": COLOR_RED}
        sig_color = sig_color_map.get(signal, COLOR_GREY)
        sig_emoji_map = {"GREEN": "🟢", "YELLOW": "🟡", "RED": "🔴"}
        sig_emoji = sig_emoji_map.get(signal, "⚪")

        st.markdown(
            f"""
            <div style="
                background:{sig_color}22;
                border:2px solid {sig_color};
                border-radius:10px;
                padding:16px 24px;
                font-size:1.1rem;
                color:#f0f0f0;
                margin-top:8px;
            ">
                {sig_emoji} <strong>Signal: {signal}</strong> &nbsp;|&nbsp;
                Score: <strong>{score:.1f}/100</strong> &nbsp;|&nbsp;
                Distance: {components.get('distance', 0):.1f} &nbsp;|&nbsp;
                Decay: {components.get('decay', 0):.1f} &nbsp;|&nbsp;
                Delta: {components.get('delta', 0):.1f}
            </div>
            """,
            unsafe_allow_html=True,
        )
    except Exception as exc:
        st.info(f"ℹ️ Signal assessment unavailable: {exc}")

    # ----------------------------------------------------------- Last updated
    st.caption(f"Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
