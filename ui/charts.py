"""
ui/charts.py
============
Pure Plotly chart functions for the Traffic Light Strategy app.
NO Streamlit calls here -- all functions return go.Figure instances.

Dark-theme constants
--------------------
paper_bgcolor : #1a1a2e
plot_bgcolor  : #16213e
font_color    : white
gridcolor     : rgba(255,255,255,0.1)
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
from typing import List, Optional, Dict, Any

# ---------------------------------------------------------------------------
# Config constants
# ---------------------------------------------------------------------------
try:
    from config import (
        COLOR_GREEN,
        COLOR_YELLOW,
        COLOR_RED,
        COLOR_BLUE,
        COLOR_GREY,
        SIGNAL_GREEN,
        SIGNAL_YELLOW,
        SIGNAL_RED,
    )
except ImportError:
    COLOR_GREEN = "#4CAF50"
    COLOR_YELLOW = "#FF9800"
    COLOR_RED = "#F44336"
    COLOR_BLUE = "#2196F3"
    COLOR_GREY = "#9E9E9E"
    SIGNAL_GREEN = "GREEN"
    SIGNAL_YELLOW = "YELLOW"
    SIGNAL_RED = "RED"

# ---------------------------------------------------------------------------
# Shared dark-theme layout defaults
# ---------------------------------------------------------------------------
_DARK_LAYOUT = dict(
    paper_bgcolor="#1a1a2e",
    plot_bgcolor="#16213e",
    font=dict(color="white", family="Inter, Arial, sans-serif"),
    autosize=True,
    margin=dict(l=60, r=40, t=60, b=50),
    legend=dict(
        bgcolor="rgba(0,0,0,0.4)",
        bordercolor="rgba(255,255,255,0.2)",
        borderwidth=1,
    ),
)

_AXIS_STYLE = dict(
    gridcolor="rgba(255,255,255,0.1)",
    zerolinecolor="rgba(255,255,255,0.3)",
    showgrid=True,
)


def _base_fig(title: str, **layout_overrides) -> go.Figure:
    """Return a new Figure pre-configured with the dark theme."""
    fig = go.Figure()
    kw = {**_DARK_LAYOUT, "title": dict(text=title, font=dict(size=16)), **layout_overrides}
    fig.update_layout(**kw)
    fig.update_xaxes(**_AXIS_STYLE)
    fig.update_yaxes(**_AXIS_STYLE)
    return fig


def _empty_fig(title: str, message: str = "No data available") -> go.Figure:
    """Return an empty dark-themed figure with a centred annotation."""
    fig = _base_fig(title)
    fig.add_annotation(
        text=message,
        xref="paper",
        yref="paper",
        x=0.5,
        y=0.5,
        showarrow=False,
        font=dict(size=14, color=COLOR_GREY),
    )
    return fig


# ---------------------------------------------------------------------------
# 1. equity_curve_chart
# ---------------------------------------------------------------------------
def equity_curve_chart(equity_curve: list, trades: list = None) -> go.Figure:
    """
    Line chart of cumulative PnL over time with green/red area fills.

    Parameters
    ----------
    equity_curve : list of dict  {time: datetime, cumulative_pnl: float}
    trades       : optional list of TradeRecord objects for entry/exit markers
    """
    if not equity_curve:
        return _empty_fig("Equity Curve - Cumulative PnL", "No equity curve data")

    times = [pt.get("time") for pt in equity_curve]
    pnl = [pt.get("cumulative_pnl", 0.0) for pt in equity_curve]

    fig = _base_fig("Equity Curve - Cumulative PnL")

    # Main equity line
    fig.add_trace(
        go.Scatter(
            x=times,
            y=pnl,
            mode="lines",
            name="Cumulative PnL",
            line=dict(color=COLOR_BLUE, width=2),
            hovertemplate="<b>%{x|%Y-%m-%d %H:%M}</b><br>PnL: %{y:,.2f}<extra></extra>",
        )
    )

    # Fill above zero (green)
    pnl_above = [max(v, 0) for v in pnl]
    fig.add_trace(
        go.Scatter(
            x=times,
            y=pnl_above,
            fill="tozeroy",
            fillcolor="rgba(76,175,80,0.3)",
            mode="none",
            name="Profit zone",
            hoverinfo="skip",
        )
    )

    # Fill below zero (red)
    pnl_below = [min(v, 0) for v in pnl]
    fig.add_trace(
        go.Scatter(
            x=times,
            y=pnl_below,
            fill="tozeroy",
            fillcolor="rgba(244,67,54,0.3)",
            mode="none",
            name="Loss zone",
            hoverinfo="skip",
        )
    )

    # Zero reference line
    fig.add_hline(
        y=0,
        line=dict(color="rgba(255,255,255,0.6)", width=1, dash="dash"),
        annotation_text="Break-even",
        annotation_font_color="rgba(255,255,255,0.6)",
    )

    # Trade markers
    if trades:
        entry_times, entry_pnls = [], []
        exit_times, exit_pnls, exit_colors = [], [], []

        for trade in trades:
            entry_time = getattr(trade, "entry_time", None)
            exit_time = getattr(trade, "exit_time", None)
            trade_pnl = getattr(trade, "pnl", 0.0) or 0.0

            def _snap_pnl(t):
                if t is None or not times:
                    return 0.0
                try:
                    diffs = [abs((pd.Timestamp(ts) - pd.Timestamp(t)).total_seconds()) for ts in times]
                    return pnl[int(np.argmin(diffs))]
                except Exception:
                    return 0.0

            if entry_time is not None:
                entry_times.append(entry_time)
                entry_pnls.append(_snap_pnl(entry_time))

            if exit_time is not None:
                exit_times.append(exit_time)
                exit_pnls.append(_snap_pnl(exit_time))
                exit_colors.append(COLOR_GREEN if trade_pnl >= 0 else COLOR_RED)

        if entry_times:
            fig.add_trace(
                go.Scatter(
                    x=entry_times,
                    y=entry_pnls,
                    mode="markers",
                    name="Entry",
                    marker=dict(
                        symbol="triangle-up",
                        size=10,
                        color=COLOR_GREEN,
                        line=dict(color="white", width=1),
                    ),
                    hovertemplate="Entry<br>%{x|%Y-%m-%d %H:%M}<extra></extra>",
                )
            )

        if exit_times:
            fig.add_trace(
                go.Scatter(
                    x=exit_times,
                    y=exit_pnls,
                    mode="markers",
                    name="Exit",
                    marker=dict(
                        symbol="triangle-down",
                        size=10,
                        color=exit_colors,
                        line=dict(color="white", width=1),
                    ),
                    hovertemplate="Exit<br>%{x|%Y-%m-%d %H:%M}<extra></extra>",
                )
            )

    fig.update_xaxes(title_text="Date / Time")
    fig.update_yaxes(title_text="Cumulative PnL (Rs.)")
    return fig


# ---------------------------------------------------------------------------
# 2. trade_pnl_distribution
# ---------------------------------------------------------------------------
def trade_pnl_distribution(trades: list) -> go.Figure:
    """
    Histogram of per-trade PnL values, green for winners, red for losers.

    Parameters
    ----------
    trades : list of TradeRecord objects with a ``pnl`` attribute
    """
    if not trades:
        return _empty_fig("Trade PnL Distribution", "No trade data available")

    pnl_values = [getattr(t, "pnl", 0.0) or 0.0 for t in trades]
    if not pnl_values:
        return _empty_fig("Trade PnL Distribution", "No PnL data in trades")

    pnl_arr = np.array(pnl_values)
    bins = 20
    counts, edges = np.histogram(pnl_arr, bins=bins)
    bin_centers = (edges[:-1] + edges[1:]) / 2
    bar_colors = [COLOR_GREEN if c >= 0 else COLOR_RED for c in bin_centers]

    fig = _base_fig("Trade PnL Distribution")

    fig.add_trace(
        go.Bar(
            x=bin_centers,
            y=counts,
            marker_color=bar_colors,
            name="Trade count",
            width=(edges[1] - edges[0]) * 0.9,
            hovertemplate="PnL: %{x:,.0f}<br>Count: %{y}<extra></extra>",
        )
    )

    mean_pnl = float(np.mean(pnl_arr))

    # Mean line (blue)
    fig.add_vline(
        x=mean_pnl,
        line=dict(color=COLOR_BLUE, width=2, dash="dash"),
        annotation_text=f"Mean: {mean_pnl:,.0f}",
        annotation_font_color=COLOR_BLUE,
        annotation_position="top right",
    )

    # Zero line (white)
    fig.add_vline(
        x=0,
        line=dict(color="white", width=1, dash="dash"),
        annotation_text="0",
        annotation_font_color="white",
        annotation_position="top left",
    )

    fig.update_xaxes(title_text="Trade PnL (Rs.)")
    fig.update_yaxes(title_text="Number of Trades")
    return fig


# ---------------------------------------------------------------------------
# 3. signal_timeline_chart
# ---------------------------------------------------------------------------
def signal_timeline_chart(trades: list) -> go.Figure:
    """
    Gantt-style chart showing how the traffic-light signal evolved per trade.

    Parameters
    ----------
    trades : list of TradeRecord objects with a ``signal_history`` attribute
             Each signal_history entry: {time, signal, score}
    """
    if not trades:
        return _empty_fig("Signal Timeline per Trade", "No trade data available")

    _SIGNAL_COLOR = {
        SIGNAL_GREEN: COLOR_GREEN,
        SIGNAL_YELLOW: COLOR_YELLOW,
        SIGNAL_RED: COLOR_RED,
        "GREEN": COLOR_GREEN,
        "YELLOW": COLOR_YELLOW,
        "RED": COLOR_RED,
    }

    fig = _base_fig("Signal Timeline per Trade")
    has_data = False

    for idx, trade in enumerate(trades):
        history = getattr(trade, "signal_history", None) or []
        if not history:
            continue
        has_data = True

        label = f"Trade {idx + 1}"
        sorted_hist = sorted(history, key=lambda h: h.get("time", 0))

        for seg_idx, seg in enumerate(sorted_hist):
            t_start = seg.get("time")
            signal = seg.get("signal", SIGNAL_GREEN)
            color = _SIGNAL_COLOR.get(signal, COLOR_GREY)

            if seg_idx + 1 < len(sorted_hist):
                t_end = sorted_hist[seg_idx + 1].get("time")
            else:
                t_end = getattr(trade, "exit_time", None) or t_start

            if t_start is None:
                continue

            try:
                t_start_ts = pd.Timestamp(t_start)
                t_end_ts = pd.Timestamp(t_end) if t_end else t_start_ts + pd.Timedelta(hours=1)
                duration_ms = (t_end_ts - t_start_ts).total_seconds() * 1000
            except Exception:
                continue

            fig.add_trace(
                go.Bar(
                    x=[duration_ms],
                    y=[label],
                    base=[t_start_ts.value // 1_000_000],
                    orientation="h",
                    marker_color=color,
                    marker_line_width=0,
                    name=signal,
                    showlegend=(idx == 0 and seg_idx == 0),
                    hovertemplate=(
                        f"<b>{label}</b><br>"
                        f"Signal: {signal}<br>"
                        f"From: {t_start_ts.strftime('%Y-%m-%d %H:%M')}<extra></extra>"
                    ),
                )
            )

    if not has_data:
        return _empty_fig("Signal Timeline per Trade", "No signal history in trades")

    for sig, col in [(SIGNAL_GREEN, COLOR_GREEN), (SIGNAL_YELLOW, COLOR_YELLOW), (SIGNAL_RED, COLOR_RED)]:
        fig.add_trace(
            go.Bar(
                x=[None],
                y=[None],
                orientation="h",
                marker_color=col,
                name=sig,
                showlegend=True,
            )
        )

    fig.update_layout(barmode="overlay", bargap=0.3)
    fig.update_xaxes(title_text="Time", type="date")
    fig.update_yaxes(title_text="Trade")
    return fig


# ---------------------------------------------------------------------------
# 4. drawdown_chart
# ---------------------------------------------------------------------------
def drawdown_chart(equity_curve: list) -> go.Figure:
    """
    Absolute drawdown (peak minus current) from the equity curve.

    Parameters
    ----------
    equity_curve : list of {time, cumulative_pnl}
    """
    if not equity_curve:
        return _empty_fig("Drawdown Over Time", "No equity curve data")

    times = [pt.get("time") for pt in equity_curve]
    pnl = np.array([pt.get("cumulative_pnl", 0.0) for pt in equity_curve], dtype=float)

    if len(pnl) == 0:
        return _empty_fig("Drawdown Over Time", "No PnL data")

    running_peak = np.maximum.accumulate(pnl)
    drawdown = running_peak - pnl

    max_dd_idx = int(np.argmax(drawdown))
    max_dd_val = float(drawdown[max_dd_idx])
    max_dd_time = times[max_dd_idx]

    fig = _base_fig("Drawdown Over Time")

    fig.add_trace(
        go.Scatter(
            x=times,
            y=-drawdown,
            fill="tozeroy",
            fillcolor="rgba(244,67,54,0.35)",
            line=dict(color=COLOR_RED, width=1.5),
            mode="lines",
            name="Drawdown",
            hovertemplate="<b>%{x|%Y-%m-%d %H:%M}</b><br>Drawdown: %{customdata:,.2f}<extra></extra>",
            customdata=drawdown,
        )
    )

    fig.add_hline(y=0, line=dict(color="rgba(255,255,255,0.4)", width=1))

    if max_dd_val > 0:
        fig.add_trace(
            go.Scatter(
                x=[max_dd_time],
                y=[-max_dd_val],
                mode="markers+text",
                marker=dict(color=COLOR_RED, size=12, symbol="circle"),
                text=[f"Max DD: {max_dd_val:,.0f}"],
                textposition="top right",
                textfont=dict(color=COLOR_RED, size=11),
                name="Max Drawdown",
                hovertemplate=f"Max Drawdown: {max_dd_val:,.2f}<extra></extra>",
            )
        )

    fig.update_xaxes(title_text="Date / Time")
    fig.update_yaxes(title_text="Drawdown (Rs.)", tickformat=",.0f")
    return fig


# ---------------------------------------------------------------------------
# 5. monthly_pnl_heatmap
# ---------------------------------------------------------------------------
def monthly_pnl_heatmap(trades: list) -> go.Figure:
    """
    Heatmap of daily PnL with Day-of-month on X and Month-Year on Y.

    Parameters
    ----------
    trades : list of TradeRecord objects with ``exit_time`` and ``pnl``
    """
    if not trades:
        return _empty_fig("Monthly PnL Heatmap", "No trade data available")

    records = []
    for t in trades:
        exit_time = getattr(t, "exit_time", None)
        pnl = getattr(t, "pnl", 0.0) or 0.0
        if exit_time is None:
            continue
        try:
            ts = pd.Timestamp(exit_time)
            records.append(
                {
                    "month_year": ts.strftime("%b %Y"),
                    "day": ts.day,
                    "month_sort": ts.strftime("%Y-%m"),
                    "pnl": pnl,
                }
            )
        except Exception:
            continue

    if not records:
        return _empty_fig("Monthly PnL Heatmap", "No valid exit times in trade data")

    df = pd.DataFrame(records)
    pivot = df.groupby(["month_year", "day"])["pnl"].sum().reset_index()

    month_order = (
        df[["month_year", "month_sort"]]
        .drop_duplicates()
        .sort_values("month_sort")["month_year"]
        .tolist()
    )

    pivot_table = pivot.pivot(index="month_year", columns="day", values="pnl").reindex(
        index=month_order
    )

    z = pivot_table.values.tolist()
    x = [int(c) for c in pivot_table.columns]
    y = pivot_table.index.tolist()

    text_matrix = []
    for row in pivot_table.values:
        text_row = []
        for val in row:
            if val is None or (isinstance(val, float) and np.isnan(val)):
                text_row.append("")
            else:
                text_row.append(f"{val:,.0f}")
        text_matrix.append(text_row)

    fig = _base_fig("Monthly PnL Heatmap")

    fig.add_trace(
        go.Heatmap(
            x=x,
            y=y,
            z=z,
            text=text_matrix,
            texttemplate="%{text}",
            textfont=dict(size=9, color="white"),
            colorscale="RdYlGn",
            zmid=0,
            colorbar=dict(
                title="PnL (Rs.)",
                tickfont=dict(color="white"),
                titlefont=dict(color="white"),
            ),
            hovertemplate="Day %{x} - %{y}<br>PnL: %{z:,.0f}<extra></extra>",
        )
    )

    fig.update_xaxes(title_text="Day of Month", dtick=1)
    fig.update_yaxes(title_text="Month")
    return fig


# ---------------------------------------------------------------------------
# 6. win_loss_by_exit_reason
# ---------------------------------------------------------------------------
def win_loss_by_exit_reason(trades: list) -> go.Figure:
    """
    Bar + line dual-axis chart: trade count and avg PnL per exit reason.

    Parameters
    ----------
    trades : list of TradeRecord objects with ``exit_reason`` and ``pnl``
    """
    if not trades:
        return _empty_fig("Performance by Exit Reason", "No trade data available")

    records = []
    for t in trades:
        reason = getattr(t, "exit_reason", "Unknown") or "Unknown"
        pnl = getattr(t, "pnl", 0.0) or 0.0
        records.append({"exit_reason": reason, "pnl": pnl})

    if not records:
        return _empty_fig("Performance by Exit Reason", "No exit reasons found")

    df = pd.DataFrame(records)
    summary = df.groupby("exit_reason").agg(
        count=("pnl", "count"), avg_pnl=("pnl", "mean")
    ).reset_index()
    summary = summary.sort_values("count", ascending=False)

    bar_colors = [COLOR_GREEN if v >= 0 else COLOR_RED for v in summary["avg_pnl"]]

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    fig.update_layout(
        **_DARK_LAYOUT,
        title=dict(text="Performance by Exit Reason", font=dict(size=16)),
    )
    fig.update_xaxes(**_AXIS_STYLE)
    fig.update_yaxes(**_AXIS_STYLE)

    fig.add_trace(
        go.Bar(
            x=summary["exit_reason"],
            y=summary["count"],
            name="Trade Count",
            marker_color=COLOR_BLUE,
            opacity=0.8,
            hovertemplate="%{x}<br>Count: %{y}<extra></extra>",
        ),
        secondary_y=False,
    )

    fig.add_trace(
        go.Scatter(
            x=summary["exit_reason"],
            y=summary["avg_pnl"],
            mode="markers+lines",
            name="Avg PnL",
            marker=dict(color=bar_colors, size=10, symbol="diamond"),
            line=dict(color=COLOR_YELLOW, width=2),
            hovertemplate="%{x}<br>Avg PnL: %{y:,.0f}<extra></extra>",
        ),
        secondary_y=True,
    )

    fig.update_yaxes(title_text="Trade Count", secondary_y=False, **_AXIS_STYLE)
    fig.update_yaxes(title_text="Average PnL (Rs.)", secondary_y=True, **_AXIS_STYLE)
    fig.update_xaxes(title_text="Exit Reason")
    return fig


# ---------------------------------------------------------------------------
# 7. live_pnl_chart
# ---------------------------------------------------------------------------
def live_pnl_chart(position_history: list) -> go.Figure:
    """
    Real-time position PnL: Call PnL, Put PnL, Total PnL over time.

    Parameters
    ----------
    position_history : list of {time, call_pnl, put_pnl, total_pnl, [target_profit]}
    """
    if not position_history:
        return _empty_fig("Live Position PnL", "No position data yet")

    times = [pt.get("time") for pt in position_history]
    call_pnl = [pt.get("call_pnl", 0.0) or 0.0 for pt in position_history]
    put_pnl = [pt.get("put_pnl", 0.0) or 0.0 for pt in position_history]
    total_pnl = [pt.get("total_pnl", 0.0) or 0.0 for pt in position_history]

    total_colors = [COLOR_GREEN if v >= 0 else COLOR_RED for v in total_pnl]

    fig = _base_fig("Live Position PnL")

    fig.add_trace(
        go.Scatter(
            x=times,
            y=call_pnl,
            mode="lines",
            name="Call PnL",
            line=dict(color=COLOR_BLUE, width=2),
            hovertemplate="Call: %{y:,.2f}<extra></extra>",
        )
    )

    fig.add_trace(
        go.Scatter(
            x=times,
            y=put_pnl,
            mode="lines",
            name="Put PnL",
            line=dict(color="#FF9800", width=2),
            hovertemplate="Put: %{y:,.2f}<extra></extra>",
        )
    )

    fig.add_trace(
        go.Scatter(
            x=times,
            y=total_pnl,
            mode="lines+markers",
            name="Total PnL",
            line=dict(color=COLOR_GREEN, width=2.5),
            marker=dict(color=total_colors, size=4),
            hovertemplate="Total: %{y:,.2f}<extra></extra>",
        )
    )

    fig.add_hline(y=0, line=dict(color="rgba(255,255,255,0.5)", width=1, dash="dash"))

    target = next(
        (pt.get("target_profit") for pt in position_history if pt.get("target_profit") is not None),
        None,
    )
    if target is not None:
        fig.add_hline(
            y=float(target),
            line=dict(color=COLOR_GREEN, width=1.5, dash="dash"),
            annotation_text=f"Target: {float(target):,.0f}",
            annotation_font_color=COLOR_GREEN,
            annotation_position="right",
        )

    fig.update_xaxes(title_text="Time")
    fig.update_yaxes(title_text="PnL (Rs.)")
    return fig


# ---------------------------------------------------------------------------
# 8. premium_decay_chart
# ---------------------------------------------------------------------------
def premium_decay_chart(
    call_entry: float,
    put_entry: float,
    call_current: float,
    put_current: float,
) -> go.Figure:
    """
    Horizontal bar chart showing how much premium has decayed for call and put.

    Decayed portion = green; remaining = grey; premium increase = red.

    Parameters
    ----------
    call_entry, put_entry     : premium at entry
    call_current, put_current : current mark price
    """
    fig = _base_fig("Premium Decay Progress")

    def _build_bars(label: str, entry: float, current: float):
        """Add horizontal bars for a single option leg."""
        entry = entry or 0.0
        current = current or 0.0

        if entry <= 0:
            return

        if current > entry:
            # Premium has increased (bad for short)
            increased = current - entry
            pct_text = f"+{((current - entry) / entry * 100):.1f}% increased"
            decay_color = COLOR_RED
            # Base bar = original entry (grey), overflow = increase (red)
            fig.add_trace(
                go.Bar(
                    y=[label],
                    x=[entry],
                    base=[0],
                    orientation="h",
                    marker_color=COLOR_GREY,
                    name="Original",
                    showlegend=False,
                    width=0.4,
                    hovertemplate=f"{label} original: {entry:,.2f}<extra></extra>",
                )
            )
            fig.add_trace(
                go.Bar(
                    y=[label],
                    x=[increased],
                    base=[entry],
                    orientation="h",
                    marker_color=decay_color,
                    name="Increased",
                    showlegend=False,
                    width=0.4,
                    hovertemplate=f"{label}: {pct_text}<extra></extra>",
                )
            )
        else:
            decayed = entry - current
            remaining = current
            pct_text = f"{(decayed / entry * 100):.1f}% decayed"
            # Decayed portion (green)
            fig.add_trace(
                go.Bar(
                    y=[label],
                    x=[decayed],
                    base=[0],
                    orientation="h",
                    marker_color=COLOR_GREEN,
                    name="Decayed",
                    showlegend=False,
                    width=0.4,
                    hovertemplate=f"{label}: {pct_text}<extra></extra>",
                )
            )
            # Remaining portion (grey)
            if remaining > 0:
                fig.add_trace(
                    go.Bar(
                        y=[label],
                        x=[remaining],
                        base=[decayed],
                        orientation="h",
                        marker_color=COLOR_GREY,
                        name="Remaining",
                        showlegend=False,
                        width=0.4,
                        hovertemplate=f"{label} remaining: {remaining:,.2f}<extra></extra>",
                    )
                )

        # Annotation at end of bar
        bar_end = max(entry, current) * 1.05
        decay_color2 = COLOR_RED if current > entry else COLOR_GREEN
        fig.add_annotation(
            x=bar_end,
            y=label,
            text=pct_text,
            showarrow=False,
            font=dict(color=decay_color2, size=11),
            xanchor="left",
        )

    _build_bars("Call", call_entry, call_current)
    _build_bars("Put", put_entry, put_current)

    fig.update_layout(barmode="stack")
    fig.update_xaxes(title_text="Premium (Rs.)")
    fig.update_yaxes(title_text="")
    return fig


# ---------------------------------------------------------------------------
# 9. payoff_diagram
# ---------------------------------------------------------------------------
def payoff_diagram(
    call_strike: float,
    put_strike: float,
    call_premium: float,
    put_premium: float,
    current_spot: float = None,
) -> go.Figure:
    """
    Short-strangle expiry payoff diagram.

    Short strangle PnL at expiry:
        total_premium = call_premium + put_premium
        pnl = total_premium
              - max(0, spot - call_strike)
              - max(0, put_strike - spot)

    Parameters
    ----------
    call_strike, put_strike   : strike prices
    call_premium, put_premium : premiums received (per unit)
    current_spot              : optional vertical marker for spot
    """
    call_strike = float(call_strike or 0)
    put_strike = float(put_strike or 0)
    call_premium = float(call_premium or 0)
    put_premium = float(put_premium or 0)

    spot_min = put_strike * 0.8
    spot_max = call_strike * 1.2
    if spot_min >= spot_max:
        mid = (put_strike + call_strike) / 2 or 100.0
        spot_min = mid * 0.8
        spot_max = mid * 1.2

    spots = np.linspace(spot_min, spot_max, 500)
    total_premium = call_premium + put_premium
    loss_call = np.maximum(0, spots - call_strike)
    loss_put = np.maximum(0, put_strike - spots)
    pnl = total_premium - loss_call - loss_put

    pnl_pos = np.where(pnl >= 0, pnl, np.nan)
    pnl_neg = np.where(pnl < 0, pnl, np.nan)

    fig = _base_fig("Payoff Diagram at Expiry")

    fig.add_trace(
        go.Scatter(
            x=spots,
            y=pnl_pos,
            mode="lines",
            name="Profit",
            line=dict(color=COLOR_GREEN, width=2.5),
            connectgaps=False,
            hovertemplate="Spot: %{x:,.0f}<br>PnL: %{y:,.2f}<extra></extra>",
        )
    )

    fig.add_trace(
        go.Scatter(
            x=spots,
            y=pnl_neg,
            mode="lines",
            name="Loss",
            line=dict(color=COLOR_RED, width=2.5),
            connectgaps=False,
            hovertemplate="Spot: %{x:,.0f}<br>PnL: %{y:,.2f}<extra></extra>",
        )
    )

    fig.add_hline(y=0, line=dict(color="rgba(255,255,255,0.5)", width=1, dash="dash"))

    fig.add_vline(
        x=put_strike,
        line=dict(color=COLOR_YELLOW, width=1.5, dash="dash"),
        annotation_text=f"Put {put_strike:,.0f}",
        annotation_font_color=COLOR_YELLOW,
        annotation_position="top left",
    )
    fig.add_vline(
        x=call_strike,
        line=dict(color=COLOR_YELLOW, width=1.5, dash="dash"),
        annotation_text=f"Call {call_strike:,.0f}",
        annotation_font_color=COLOR_YELLOW,
        annotation_position="top right",
    )

    if current_spot is not None:
        fig.add_vline(
            x=float(current_spot),
            line=dict(color=COLOR_BLUE, width=2, dash="dot"),
            annotation_text=f"Spot {float(current_spot):,.0f}",
            annotation_font_color=COLOR_BLUE,
            annotation_position="bottom right",
        )

    # Breakeven crossings via linear interpolation
    sign_changes = np.where(np.diff(np.sign(pnl)))[0]
    for idx in sign_changes:
        x0, x1 = spots[idx], spots[idx + 1]
        y0, y1 = pnl[idx], pnl[idx + 1]
        if y1 != y0:
            be = x0 - y0 * (x1 - x0) / (y1 - y0)
            fig.add_annotation(
                x=be,
                y=0,
                text=f"BE: {be:,.0f}",
                showarrow=True,
                arrowhead=2,
                arrowcolor="white",
                font=dict(color="white", size=10),
                ax=0,
                ay=-30,
            )

    fig.update_xaxes(title_text="Spot Price at Expiry (Rs.)")
    fig.update_yaxes(title_text="PnL (Rs.)")
    return fig


# ---------------------------------------------------------------------------
# 10. signal_gauge
# ---------------------------------------------------------------------------
def signal_gauge(score: float, signal: str) -> go.Figure:
    """
    Compact Plotly gauge showing the current signal score (0-100).

    Steps: 0-33 red, 34-66 yellow, 67-100 green.

    Parameters
    ----------
    score  : numeric score 0-100
    signal : "GREEN" | "YELLOW" | "RED"
    """
    score = float(score or 0)
    score = max(0.0, min(100.0, score))

    _SIG_COLOR = {
        SIGNAL_GREEN: COLOR_GREEN,
        SIGNAL_YELLOW: COLOR_YELLOW,
        SIGNAL_RED: COLOR_RED,
        "GREEN": COLOR_GREEN,
        "YELLOW": COLOR_YELLOW,
        "RED": COLOR_RED,
    }
    sig_upper = signal.upper() if signal else ""
    needle_color = _SIG_COLOR.get(sig_upper, COLOR_GREY)

    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=score,
            number=dict(font=dict(color="white", size=28), suffix=""),
            title=dict(text=f"Signal: <b>{signal}</b>", font=dict(color=needle_color, size=14)),
            gauge=dict(
                axis=dict(
                    range=[0, 100],
                    tickwidth=1,
                    tickcolor="rgba(255,255,255,0.5)",
                    tickfont=dict(color="white", size=10),
                ),
                bar=dict(color=needle_color, thickness=0.25),
                bgcolor="rgba(0,0,0,0)",
                borderwidth=1,
                bordercolor="rgba(255,255,255,0.3)",
                steps=[
                    dict(range=[0, 33], color="rgba(244,67,54,0.35)"),
                    dict(range=[33, 66], color="rgba(255,152,0,0.35)"),
                    dict(range=[66, 100], color="rgba(76,175,80,0.35)"),
                ],
                threshold=dict(
                    line=dict(color=needle_color, width=3),
                    thickness=0.8,
                    value=score,
                ),
            ),
        )
    )

    fig.update_layout(
        paper_bgcolor="#1a1a2e",
        font=dict(color="white"),
        height=250,
        margin=dict(l=20, r=20, t=40, b=10),
        autosize=True,
    )
    return fig


# ---------------------------------------------------------------------------
# 11. signal_score_history
# ---------------------------------------------------------------------------
def signal_score_history(signal_history: list) -> go.Figure:
    """
    Line chart of signal score over time with coloured background zones.

    Background: 0-33 light red, 34-66 light yellow, 67-100 light green.

    Parameters
    ----------
    signal_history : list of {time, signal, score}
    """
    if not signal_history:
        return _empty_fig("Signal Score History", "No signal history available")

    sorted_hist = sorted(signal_history, key=lambda h: h.get("time", 0))
    times = [h.get("time") for h in sorted_hist]
    scores = [float(h.get("score", 0) or 0) for h in sorted_hist]
    signals = [h.get("signal", "") for h in sorted_hist]

    _MARKER_COLOR = {
        SIGNAL_GREEN: COLOR_GREEN,
        SIGNAL_YELLOW: COLOR_YELLOW,
        SIGNAL_RED: COLOR_RED,
        "GREEN": COLOR_GREEN,
        "YELLOW": COLOR_YELLOW,
        "RED": COLOR_RED,
    }
    marker_colors = [_MARKER_COLOR.get(str(s).upper(), COLOR_GREY) for s in signals]

    fig = _base_fig("Signal Score History")

    # Zone background rectangles
    fig.add_hrect(y0=0, y1=33, fillcolor="rgba(244,67,54,0.12)", line_width=0)
    fig.add_hrect(y0=33, y1=66, fillcolor="rgba(255,152,0,0.12)", line_width=0)
    fig.add_hrect(y0=66, y1=100, fillcolor="rgba(76,175,80,0.12)", line_width=0)

    fig.add_trace(
        go.Scatter(
            x=times,
            y=scores,
            mode="lines+markers",
            name="Score",
            line=dict(color=COLOR_BLUE, width=2),
            marker=dict(color=marker_colors, size=7, symbol="circle"),
            hovertemplate="<b>%{x|%Y-%m-%d %H:%M}</b><br>Score: %{y:.1f}<extra></extra>",
        )
    )

    # Zone boundary lines
    for level, color in [(33, COLOR_RED), (66, COLOR_GREEN)]:
        fig.add_hline(
            y=level,
            line=dict(color=color, width=1, dash="dot"),
            opacity=0.5,
        )

    fig.update_layout(yaxis_range=[0, 105])
    fig.update_xaxes(title_text="Time")
    fig.update_yaxes(title_text="Signal Score (0-100)")
    return fig


# ---------------------------------------------------------------------------
# 12. greeks_chart
# ---------------------------------------------------------------------------
def greeks_chart(
    tickers: list,
    greek: str,
    call_strike: float = None,
    put_strike: float = None,
) -> go.Figure:
    """
    Plot a specific Greek across all available strikes for calls and puts.

    Parameters
    ----------
    tickers     : list of option ticker dicts (from API / data engine)
    greek       : "delta" | "gamma" | "theta" | "vega"
    call_strike : optional sold call strike (vertical dashed line)
    put_strike  : optional sold put strike (vertical dashed line)
    """
    title = f"{greek.capitalize()} across Strikes"

    if not tickers:
        return _empty_fig(title, "No ticker data available")

    greek = greek.lower()

    call_strikes, call_values = [], []
    put_strikes, put_values = [], []

    for t in tickers:
        if not isinstance(t, dict):
            continue
        contract_type = str(t.get("contract_type", "")).upper()
        strike = t.get("strike_price") or t.get("strike")
        greeks_dict = t.get("greeks", {}) or {}
        value = greeks_dict.get(greek, 0.0) or 0.0

        if strike is None:
            continue
        try:
            strike = float(strike)
            value = float(value)
        except (TypeError, ValueError):
            continue

        if "CALL" in contract_type or contract_type == "C":
            call_strikes.append(strike)
            call_values.append(value)
        elif "PUT" in contract_type or contract_type == "P":
            put_strikes.append(strike)
            put_values.append(value)

    fig = _base_fig(title)

    if call_strikes:
        call_sorted = sorted(zip(call_strikes, call_values))
        cs, cv = zip(*call_sorted)
        fig.add_trace(
            go.Scatter(
                x=list(cs),
                y=list(cv),
                mode="lines+markers",
                name=f"Call {greek.capitalize()}",
                line=dict(color=COLOR_BLUE, width=2),
                marker=dict(color=COLOR_BLUE, size=6),
                hovertemplate=f"Strike: %{{x:,.0f}}<br>{greek}: %{{y:.4f}}<extra></extra>",
            )
        )

    if put_strikes:
        put_sorted = sorted(zip(put_strikes, put_values))
        ps, pv = zip(*put_sorted)
        fig.add_trace(
            go.Scatter(
                x=list(ps),
                y=list(pv),
                mode="lines+markers",
                name=f"Put {greek.capitalize()}",
                line=dict(color=COLOR_RED, width=2),
                marker=dict(color=COLOR_RED, size=6),
                hovertemplate=f"Strike: %{{x:,.0f}}<br>{greek}: %{{y:.4f}}<extra></extra>",
            )
        )

    if not call_strikes and not put_strikes:
        return _empty_fig(title, f"No {greek} data found in tickers")

    if call_strike is not None:
        fig.add_vline(
            x=float(call_strike),
            line=dict(color=COLOR_BLUE, width=1.5, dash="dash"),
            annotation_text=f"Sold Call {float(call_strike):,.0f}",
            annotation_font_color=COLOR_BLUE,
        )
    if put_strike is not None:
        fig.add_vline(
            x=float(put_strike),
            line=dict(color=COLOR_RED, width=1.5, dash="dash"),
            annotation_text=f"Sold Put {float(put_strike):,.0f}",
            annotation_font_color=COLOR_RED,
        )

    fig.update_xaxes(title_text="Strike Price (Rs.)")
    fig.update_yaxes(title_text=greek.capitalize())
    return fig


# ---------------------------------------------------------------------------
# 13. option_chain_heatmap
# ---------------------------------------------------------------------------
def option_chain_heatmap(tickers: list) -> go.Figure:
    """
    Implied Volatility smile heatmap across strikes for calls and puts.

    Parameters
    ----------
    tickers : list of option ticker dicts with ``strike_price`` and ``iv``
    """
    title = "Implied Volatility Smile"

    if not tickers:
        return _empty_fig(title, "No option chain data available")

    call_data: Dict[float, float] = {}
    put_data: Dict[float, float] = {}

    for t in tickers:
        if not isinstance(t, dict):
            continue
        contract_type = str(t.get("contract_type", "")).upper()
        strike = t.get("strike_price") or t.get("strike")
        greeks_dict = t.get("greeks", {}) or {}
        iv = (
            t.get("iv")
            or t.get("implied_volatility")
            or greeks_dict.get("iv")
            or greeks_dict.get("implied_volatility")
        )

        if strike is None or iv is None:
            continue
        try:
            strike = float(strike)
            iv = float(iv)
        except (TypeError, ValueError):
            continue

        if "CALL" in contract_type or contract_type == "C":
            call_data[strike] = iv
        elif "PUT" in contract_type or contract_type == "P":
            put_data[strike] = iv

    all_strikes = sorted(set(list(call_data.keys()) + list(put_data.keys())))
    if not all_strikes:
        return _empty_fig(title, "No IV data found in tickers")

    call_ivs = [call_data.get(s, np.nan) for s in all_strikes]
    put_ivs = [put_data.get(s, np.nan) for s in all_strikes]

    z = [[c, p] for c, p in zip(call_ivs, put_ivs)]
    strike_labels = [f"{s:,.0f}" for s in all_strikes]

    fig = _base_fig(title)

    fig.add_trace(
        go.Heatmap(
            x=["Call IV", "Put IV"],
            y=strike_labels,
            z=z,
            colorscale="Viridis",
            colorbar=dict(
                title="IV",
                tickfont=dict(color="white"),
                titlefont=dict(color="white"),
            ),
            texttemplate="%{z:.2%}",
            textfont=dict(size=9, color="white"),
            hovertemplate="Strike: %{y}<br>%{x}: %{z:.2%}<extra></extra>",
        )
    )

    fig.update_xaxes(title_text="Option Type")
    fig.update_yaxes(title_text="Strike Price (Rs.)", autorange="reversed")
    return fig


# ---------------------------------------------------------------------------
# 14. backtest_comparison_chart
# ---------------------------------------------------------------------------
def backtest_comparison_chart(results: list) -> go.Figure:
    """
    Overlay equity curves from multiple backtest runs on a single chart.

    Parameters
    ----------
    results : list of backtest result dicts or objects, each containing:
              - ``run_id``      : str identifier
              - ``equity_curve``: list of {time, cumulative_pnl}
              - ``params``      : dict of strategy parameters (optional)
    """
    if not results:
        return _empty_fig("Backtest Comparison - Equity Curves", "No backtest results to compare")

    palette = [
        COLOR_BLUE, COLOR_GREEN, COLOR_YELLOW, COLOR_RED,
        "#AB47BC", "#26C6DA", "#FF7043", "#8D6E63",
        "#66BB6A", "#42A5F5", "#FFA726", "#EF5350",
    ]

    fig = _base_fig("Backtest Comparison - Equity Curves")

    plotted = 0
    for run in results:
        if isinstance(run, dict):
            run_id = run.get("run_id", f"Run {plotted + 1}")
            curve = run.get("equity_curve", [])
            params = run.get("params", {}) or {}
        else:
            run_id = getattr(run, "run_id", f"Run {plotted + 1}")
            curve = getattr(run, "equity_curve", []) or []
            params = getattr(run, "params", {}) or {}

        if not curve:
            continue

        times = [
            pt.get("time") if isinstance(pt, dict) else getattr(pt, "time", None)
            for pt in curve
        ]
        pnl = [
            float(
                pt.get("cumulative_pnl", 0) if isinstance(pt, dict)
                else getattr(pt, "cumulative_pnl", 0) or 0
            )
            for pt in curve
        ]

        param_str = ""
        if params:
            kv_pairs = [f"{k}={v}" for k, v in list(params.items())[:3]]
            param_str = " | " + ", ".join(kv_pairs)

        color = palette[plotted % len(palette)]
        final_pnl = pnl[-1] if pnl else 0

        fig.add_trace(
            go.Scatter(
                x=times,
                y=pnl,
                mode="lines",
                name=f"{run_id}{param_str} ({final_pnl:+,.0f})",
                line=dict(color=color, width=2),
                hovertemplate=(
                    f"<b>{run_id}</b><br>"
                    "%{x|%Y-%m-%d %H:%M}<br>"
                    "PnL: %{y:,.2f}<extra></extra>"
                ),
            )
        )
        plotted += 1

    if plotted == 0:
        return _empty_fig("Backtest Comparison - Equity Curves", "All results had empty equity curves")

    fig.add_hline(
        y=0,
        line=dict(color="rgba(255,255,255,0.4)", width=1, dash="dash"),
    )

    fig.update_xaxes(title_text="Date / Time")
    fig.update_yaxes(title_text="Cumulative PnL (Rs.)")
    return fig
