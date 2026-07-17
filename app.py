# ================================================================
# TRAFFIC LIGHT STRATEGY — Delta Exchange Options Trading
# ================================================================
# HOW TO RUN:
#
# 1. Install dependencies:
#    pip install -r requirements.txt
#
# 2. Run the app:
#    streamlit run app.py
#
# 3. Open browser at:
#    http://localhost:8501
#
# MODULES:
#    Tab 1: Backtesting    — Test on historical data (no API key)
#    Tab 2: Paper Trading  — Simulate with live data (no API key)
#    Tab 3: Live Dashboard — Monitor real positions (API key needed)
#    Tab 4: Option Chain   — View full option chain (no API key)
#    Tab 5: Settings       — Configure API and preferences
#
# IMPORTANT:
#    - Start with Backtesting to validate strategy parameters
#    - Then use Paper Trading to practice execution
#    - Only move to Live after consistent paper trading results
#    - Always test on Testnet before using real funds
#    - Testnet: https://cdn-ind.testnet.deltaex.org
#
# DATA SOURCE:
#    Delta Exchange Public API — https://docs.delta.exchange/
# ================================================================

import streamlit as st
import sys
import os

# ---------------------------------------------------------------------------
# PATH SETUP — ensure all sub-packages are importable
# ---------------------------------------------------------------------------
APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

# ---------------------------------------------------------------------------
# PAGE CONFIG — must be the very first Streamlit call
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Traffic Light Strategy — Delta Exchange",
    page_icon="🚦",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "Get Help": "https://docs.delta.exchange",
        "Report a bug": None,
        "About": "Traffic Light Strategy v1.0 — Short Strangle Options Trading",
    },
)

# ---------------------------------------------------------------------------
# GLOBAL CSS — dark premium theme
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }

    /* Main background */
    .stApp {
        background: linear-gradient(135deg, #0d0d1a 0%, #1a1a2e 50%, #0d0d1a 100%);
    }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #12122a 0%, #1a1a3e 100%);
        border-right: 1px solid rgba(255,255,255,0.08);
    }

    /* Metric cards */
    [data-testid="metric-container"] {
        background: rgba(255,255,255,0.04);
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 12px;
        padding: 16px;
        backdrop-filter: blur(10px);
    }

    /* Buttons */
    .stButton > button {
        border-radius: 8px;
        font-weight: 600;
        transition: all 0.2s ease;
    }
    .stButton > button:hover {
        transform: translateY(-1px);
        box-shadow: 0 4px 15px rgba(0,0,0,0.3);
    }

    /* Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        background: rgba(255,255,255,0.03);
        border-radius: 12px;
        padding: 4px;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px;
        padding: 8px 20px;
        font-weight: 500;
    }
    .stTabs [aria-selected="true"] {
        background: rgba(33, 150, 243, 0.2);
        color: #2196F3;
    }

    /* DataFrame */
    .stDataFrame {
        border-radius: 12px;
        overflow: hidden;
    }

    /* Signal banners */
    .signal-green {
        background: linear-gradient(135deg, rgba(76,175,80,0.2), rgba(76,175,80,0.1));
        border: 2px solid #4CAF50;
        border-radius: 16px;
        padding: 20px 30px;
        text-align: center;
        font-size: 1.4rem;
        font-weight: 700;
        color: #4CAF50;
        margin: 10px 0;
        animation: pulse-green 2s infinite;
    }
    .signal-yellow {
        background: linear-gradient(135deg, rgba(255,152,0,0.2), rgba(255,152,0,0.1));
        border: 2px solid #FF9800;
        border-radius: 16px;
        padding: 20px 30px;
        text-align: center;
        font-size: 1.4rem;
        font-weight: 700;
        color: #FF9800;
        margin: 10px 0;
        animation: pulse-yellow 1.5s infinite;
    }
    .signal-red {
        background: linear-gradient(135deg, rgba(244,67,54,0.2), rgba(244,67,54,0.1));
        border: 2px solid #F44336;
        border-radius: 16px;
        padding: 20px 30px;
        text-align: center;
        font-size: 1.4rem;
        font-weight: 700;
        color: #F44336;
        margin: 10px 0;
        animation: pulse-red 1s infinite;
    }
    .signal-none {
        background: rgba(158,158,158,0.1);
        border: 2px solid #9E9E9E;
        border-radius: 16px;
        padding: 20px 30px;
        text-align: center;
        font-size: 1.4rem;
        font-weight: 700;
        color: #9E9E9E;
        margin: 10px 0;
    }
    .paper-mode-banner {
        background: linear-gradient(135deg, rgba(255,152,0,0.15), rgba(255,193,7,0.1));
        border: 1px solid #FF9800;
        border-radius: 8px;
        padding: 8px 20px;
        text-align: center;
        font-size: 0.85rem;
        font-weight: 600;
        color: #FF9800;
        margin-bottom: 10px;
    }

    @keyframes pulse-green {
        0%, 100% { box-shadow: 0 0 0 0 rgba(76,175,80,0.4); }
        50% { box-shadow: 0 0 0 10px rgba(76,175,80,0); }
    }
    @keyframes pulse-yellow {
        0%, 100% { box-shadow: 0 0 0 0 rgba(255,152,0,0.4); }
        50% { box-shadow: 0 0 0 10px rgba(255,152,0,0); }
    }
    @keyframes pulse-red {
        0%, 100% { box-shadow: 0 0 0 0 rgba(244,67,54,0.5); }
        50% { box-shadow: 0 0 0 12px rgba(244,67,54,0); }
    }

    /* Disclaimer box */
    .disclaimer-box {
        background: rgba(33,150,243,0.08);
        border: 1px solid rgba(33,150,243,0.3);
        border-radius: 12px;
        padding: 30px;
        margin: 20px 0;
    }

    /* Metric value color helpers */
    .metric-positive { color: #4CAF50 !important; }
    .metric-negative { color: #F44336 !important; }

    /* Position card */
    .position-card {
        background: rgba(255,255,255,0.04);
        border: 1px solid rgba(255,255,255,0.1);
        border-radius: 12px;
        padding: 20px;
    }

    /* Hide streamlit default header */
    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; }
    header { visibility: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# IMPORTS — lazy to avoid import errors if packages not yet installed
# ---------------------------------------------------------------------------
try:
    from engines.data_engine import DataEngine
    from engines.signal_engine import SignalEngine
    from data.store import DataStore
    from config import (
        TESTNET_URL, PRODUCTION_URL, RISK_DISCLAIMER,
        COLOR_GREEN, COLOR_RED, COLOR_YELLOW, COLOR_GREY,
    )
    IMPORTS_OK = True
except ImportError as e:
    IMPORTS_OK = False
    IMPORT_ERROR = str(e)


# ---------------------------------------------------------------------------
# SESSION STATE INITIALIZATION
# ---------------------------------------------------------------------------
def init_session_state():
    """Initialize all session state keys with defaults."""
    defaults = {
        # App-level
        "disclaimer_accepted": False,
        "active_tab": 0,

        # Settings
        "use_testnet": True,
        "api_key": "",
        "api_secret": "",
        "base_url": TESTNET_URL if IMPORTS_OK else "",

        # Engines (initialized after disclaimer)
        "data_engine": None,
        "signal_engine": None,
        "store": None,

        # Backtest
        "backtest_result": None,
        "backtest_running": False,

        # Paper trading
        "paper_engine": None,
        "paper_position_history": [],
        "paper_last_signal": None,
        "paper_last_refresh": 0.0,

        # Live dashboard
        "live_signal": None,
        "live_position": None,
        "live_last_refresh": 0.0,
        "live_option_chain": [],

        # Option chain
        "option_chain_data": [],
        "option_chain_last_fetch": 0.0,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


# ---------------------------------------------------------------------------
# DISCLAIMER GATE
# ---------------------------------------------------------------------------
def show_disclaimer() -> bool:
    """
    Shows the risk disclaimer. Returns True if accepted.
    Blocks app from loading until user checks the box.
    """
    st.markdown(
        """
        <div style="text-align:center; padding: 40px 0 20px 0;">
            <span style="font-size:4rem;">🚦</span>
            <h1 style="font-size:2.5rem; font-weight:800; 
                       background: linear-gradient(135deg, #4CAF50, #2196F3, #F44336);
                       -webkit-background-clip: text; -webkit-text-fill-color: transparent;">
                Traffic Light Strategy
            </h1>
            <p style="color:#9E9E9E; font-size:1.1rem;">
                Short Strangle Options Trading — Delta Exchange
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="disclaimer-box">', unsafe_allow_html=True)
    st.markdown("### ⚠️ Risk Disclaimer & Terms of Use")
    st.markdown(
        """
        **Please read carefully before proceeding:**

        1. **Options Selling Risk**: Selling options (short strangle strategy) carries 
           theoretically **unlimited loss potential**. Losses can significantly exceed the 
           premium collected.

        2. **Educational Purpose Only**: This tool is provided for **educational and 
           research purposes only**. It is NOT financial advice. Always consult a qualified 
           financial advisor before trading.

        3. **Past Performance**: Backtest results are based on historical data and do 
           **NOT guarantee future results**. Real trading conditions may differ significantly.

        4. **Paper Trading First**: Always validate your strategy with paper trading before 
           using real funds. Start on **Testnet** before switching to production.

        5. **Capital at Risk**: Never risk more than you can afford to lose. Options trading 
           is suitable only for experienced investors who understand the risks involved.

        6. **No Warranty**: This software is provided "as is" without warranty of any kind. 
           The developers are not responsible for any trading losses.
        """
    )

    accepted = st.checkbox(
        "✅ " + RISK_DISCLAIMER if IMPORTS_OK else "✅ I understand the risks described above.",
        key="disclaimer_checkbox",
    )
    st.markdown("</div>", unsafe_allow_html=True)

    if accepted:
        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            if st.button(
                "🚀 Enter App — Start Trading",
                type="primary",
                use_container_width=True,
                key="enter_app_btn",
            ):
                st.session_state["disclaimer_accepted"] = True
                st.rerun()

    return st.session_state.get("disclaimer_accepted", False)


# ---------------------------------------------------------------------------
# ENGINE INITIALIZATION
# ---------------------------------------------------------------------------
def initialize_engines():
    """Create DataEngine, SignalEngine, DataStore if not already initialized."""
    if not IMPORTS_OK:
        return

    if st.session_state["data_engine"] is None:
        base_url = st.session_state.get("base_url", TESTNET_URL)
        api_key = st.session_state.get("api_key", "")
        api_secret = st.session_state.get("api_secret", "")
        st.session_state["data_engine"] = DataEngine(
            base_url=base_url, api_key=api_key, api_secret=api_secret
        )

    if st.session_state["signal_engine"] is None:
        st.session_state["signal_engine"] = SignalEngine()

    if st.session_state["store"] is None:
        st.session_state["store"] = DataStore()


# ---------------------------------------------------------------------------
# SETTINGS TAB
# ---------------------------------------------------------------------------
def render_settings_tab():
    """Settings tab: API config, environment toggle, preferences."""
    st.header("⚙️ Settings")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("🌐 API Configuration")

        use_testnet = st.toggle(
            "Use Testnet (Recommended for testing)",
            value=st.session_state.get("use_testnet", True),
            key="settings_testnet_toggle",
            help="Switch between Testnet and Production environment",
        )
        st.session_state["use_testnet"] = use_testnet

        if use_testnet:
            st.info(
                "🧪 **Testnet Mode**: Using `https://cdn-ind.testnet.deltaex.org`\n\n"
                "Public endpoints (backtest, paper trading, option chain) are fully functional. "
                "Live order placement requires testnet API keys."
            )
            base_url = TESTNET_URL if IMPORTS_OK else "https://cdn-ind.testnet.deltaex.org"
        else:
            st.warning(
                "⚠️ **Production Mode**: Using `https://api.india.delta.exchange`\n\n"
                "Real money is at risk in production mode. Ensure you understand the risks."
            )
            base_url = PRODUCTION_URL if IMPORTS_OK else "https://api.india.delta.exchange"

        st.session_state["base_url"] = base_url

        st.markdown("---")
        st.markdown("**🔑 API Keys** *(Required for Live Order Placement only)*")
        st.caption(
            "API keys are NOT required for Backtesting or Paper Trading. "
            "They are only needed for the Live Dashboard to place real orders."
        )

        api_key = st.text_input(
            "API Key",
            value=st.session_state.get("api_key", ""),
            type="password",
            key="settings_api_key",
            placeholder="Your Delta Exchange API Key",
        )
        api_secret = st.text_input(
            "API Secret",
            value=st.session_state.get("api_secret", ""),
            type="password",
            key="settings_api_secret",
            placeholder="Your Delta Exchange API Secret",
        )

        if st.button("💾 Save API Settings", type="primary", key="save_api_btn"):
            st.session_state["api_key"] = api_key
            st.session_state["api_secret"] = api_secret
            # Re-initialize data engine with new credentials
            if IMPORTS_OK:
                st.session_state["data_engine"] = DataEngine(
                    base_url=base_url, api_key=api_key, api_secret=api_secret
                )
                # Save to persistent settings
                if st.session_state["store"]:
                    st.session_state["store"].save_settings(
                        {
                            "base_url": base_url,
                            "use_testnet": use_testnet,
                            # NEVER store raw API keys in settings file for security
                        }
                    )
            st.success("✅ Settings saved! API credentials updated.")
            st.toast("API settings updated", icon="✅")

    with col2:
        st.subheader("📊 Display Preferences")

        st.markdown("**Data Persistence**")
        if IMPORTS_OK and st.session_state.get("store"):
            store = st.session_state["store"]
            paper_trades = store.load_paper_trades()
            backtest_results = store.load_backtest_results()

            col_a, col_b = st.columns(2)
            with col_a:
                st.metric("Paper Trades Saved", len(paper_trades))
            with col_b:
                st.metric("Backtest Results Saved", len(backtest_results))

            st.markdown("---")

            col_c, col_d = st.columns(2)
            with col_c:
                if st.button(
                    "🗑️ Clear Paper Trades",
                    type="secondary",
                    key="clear_paper_btn",
                    use_container_width=True,
                ):
                    store.clear_paper_trades()
                    if st.session_state.get("paper_engine"):
                        st.session_state["paper_engine"].trade_log = []
                        st.session_state["paper_engine"].equity_history = []
                        st.session_state["paper_engine"].signal_history = []
                    st.success("Paper trades cleared.")
                    st.rerun()

            with col_d:
                if st.button(
                    "🗑️ Clear Backtest Results",
                    type="secondary",
                    key="clear_bt_btn",
                    use_container_width=True,
                ):
                    # Clear all saved results
                    for r in backtest_results:
                        store.delete_backtest_result(r.get("run_id", ""))
                    st.session_state["backtest_result"] = None
                    st.success("Backtest results cleared.")
                    st.rerun()

        st.markdown("---")
        st.subheader("ℹ️ About")
        st.markdown(
            """
            **Traffic Light Strategy v1.0**
            
            - **Strategy**: Short Strangle (Sell OTM Call + Sell OTM Put)
            - **Exchange**: Delta Exchange (India)
            - **Signals**: GREEN 🟢 / YELLOW 🟡 / RED 🔴
            - **Data Source**: Delta Exchange Public API
            
            **Links:**
            - [Delta Exchange API Docs](https://docs.delta.exchange)
            - [Delta Exchange India](https://india.delta.exchange)
            - [Testnet](https://testnet.delta.exchange)
            
            > ⚠️ This tool is for educational purposes only.
            > Options selling carries unlimited risk potential.
            """
        )

        st.markdown("---")
        st.subheader("🧪 Connection Test")
        if st.button("🔌 Test API Connection", key="test_conn_btn", use_container_width=True):
            if IMPORTS_OK and st.session_state.get("data_engine"):
                with st.spinner("Testing connection..."):
                    try:
                        spot = st.session_state["data_engine"].get_spot_price("BTC")
                        if spot > 0:
                            st.success(
                                f"✅ Connected! BTC Spot: ${spot:,.2f} | "
                                f"URL: {st.session_state['base_url']}"
                            )
                        else:
                            st.warning("⚠️ Connected but received unexpected data.")
                    except Exception as e:
                        st.error(f"❌ Connection failed: {str(e)}")
            else:
                st.error("❌ Engine not initialized. Check imports.")


# ---------------------------------------------------------------------------
# MAIN APP
# ---------------------------------------------------------------------------
def main():
    """Main application entry point."""
    init_session_state()

    # Check imports
    if not IMPORTS_OK:
        st.error(
            f"❌ Import Error: {IMPORT_ERROR}\n\n"
            "Please install dependencies: `pip install -r requirements.txt`\n"
            "Then restart the app."
        )
        st.code("pip install -r requirements.txt", language="bash")
        return

    # Show disclaimer gate
    if not st.session_state.get("disclaimer_accepted", False):
        show_disclaimer()
        return

    # Initialize engines
    initialize_engines()

    # Get engine references
    data_engine = st.session_state["data_engine"]
    signal_engine = st.session_state["signal_engine"]
    store = st.session_state["store"]

    # Sidebar branding
    with st.sidebar:
        st.markdown(
            """
            <div style="text-align:center; padding: 10px 0 20px 0;">
                <span style="font-size:2.5rem;">🚦</span>
                <h2 style="font-size:1.3rem; font-weight:800; margin:5px 0;
                           background: linear-gradient(135deg, #4CAF50, #2196F3);
                           -webkit-background-clip: text; -webkit-text-fill-color: transparent;">
                    Traffic Light Strategy
                </h2>
                <p style="color:#666; font-size:0.75rem; margin:0;">
                    Delta Exchange Options Trading
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        env_label = "🧪 Testnet" if st.session_state.get("use_testnet", True) else "🔴 Production"
        st.caption(f"Environment: **{env_label}**")
        st.divider()

    # Main tabs
    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        [
            "📈 Backtesting",
            "📝 Paper Trading",
            "📡 Live Dashboard",
            "⛓️ Option Chain",
            "⚙️ Settings",
        ]
    )

    with tab1:
        try:
            from ui.backtest_ui import render_backtest_tab
            render_backtest_tab(data_engine, store)
        except ImportError as e:
            st.error(f"❌ Backtest UI not available: {e}")
        except Exception as e:
            st.error(f"❌ Backtest error: {e}")
            import traceback
            st.code(traceback.format_exc())

    with tab2:
        # Paper trading banner
        st.markdown(
            '<div class="paper-mode-banner">📝 PAPER TRADING MODE — NO REAL MONEY AT RISK</div>',
            unsafe_allow_html=True,
        )
        try:
            from ui.paper_trading_ui import render_paper_trading_tab
            render_paper_trading_tab(data_engine, store)
        except ImportError as e:
            st.error(f"❌ Paper Trading UI not available: {e}")
        except Exception as e:
            st.error(f"❌ Paper trading error: {e}")
            import traceback
            st.code(traceback.format_exc())

    with tab3:
        try:
            from ui.dashboard_ui import render_dashboard_tab
            render_dashboard_tab(data_engine, signal_engine, store)
        except ImportError as e:
            st.error(f"❌ Live Dashboard UI not available: {e}")
        except Exception as e:
            st.error(f"❌ Live dashboard error: {e}")
            import traceback
            st.code(traceback.format_exc())

    with tab4:
        try:
            from ui.option_chain_ui import render_option_chain_tab
            render_option_chain_tab(data_engine, signal_engine)
        except ImportError as e:
            st.error(f"❌ Option Chain UI not available: {e}")
        except Exception as e:
            st.error(f"❌ Option chain error: {e}")
            import traceback
            st.code(traceback.format_exc())

    with tab5:
        render_settings_tab()


if __name__ == "__main__":
    main()
