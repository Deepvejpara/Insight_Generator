"""Interactive Plotly visualizations for the Sales & Spends dashboard."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

PALETTE = {
    "sales": "#2563EB",
    "spend": "#F97316",
    "profit": "#10B981",
    "loss": "#EF4444",
    "accent": "#8B5CF6",
    "neutral": "#64748B",
}

COMMON_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    margin=dict(l=16, r=16, t=44, b=16),
    hovermode="x unified",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
)


def plot_sales_spend_trend(monthly_df: pd.DataFrame, currency_symbol: str = "₹") -> go.Figure:
    """Line and bar combo chart showing Sales, Spend, and Net Profit over time."""
    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            x=monthly_df["Month"],
            y=monthly_df["Sales"],
            name="Sales",
            marker_color=PALETTE["sales"],
            opacity=0.85,
            hovertemplate=f"Sales: {currency_symbol}%{{y:,.2f}}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=monthly_df["Month"],
            y=monthly_df["Spend"],
            name="Spend",
            marker_color=PALETTE["spend"],
            opacity=0.85,
            hovertemplate=f"Spend: {currency_symbol}%{{y:,.2f}}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=monthly_df["Month"],
            y=monthly_df["Profit"],
            name="Net Profit",
            mode="lines+markers",
            line=dict(color=PALETTE["profit"], width=3),
            marker=dict(size=7),
            hovertemplate=f"Net Profit: {currency_symbol}%{{y:,.2f}}<extra></extra>",
        )
    )

    fig.update_layout(
        **COMMON_LAYOUT,
        title="Sales vs. Spend & Net Profit Trend",
        barmode="group",
        xaxis_title="",
        yaxis_title=f"Amount ({currency_symbol})",
        height=370,
    )
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.18)")
    return fig


def plot_category_comparison(category_df: pd.DataFrame, currency_symbol: str = "₹") -> go.Figure:
    """Grouped bar chart comparing Sales and Spend across categories."""
    top_df = category_df.head(10)
    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            x=top_df["Category"],
            y=top_df["Sales"],
            name="Sales",
            marker_color=PALETTE["sales"],
            hovertemplate=f"Sales: {currency_symbol}%{{y:,.2f}}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=top_df["Category"],
            y=top_df["Spend"],
            name="Spend",
            marker_color=PALETTE["spend"],
            hovertemplate=f"Spend: {currency_symbol}%{{y:,.2f}}<extra></extra>",
        )
    )

    fig.update_layout(
        **COMMON_LAYOUT,
        title="Sales vs. Spend by Category",
        barmode="group",
        xaxis_title="",
        yaxis_title=f"Amount ({currency_symbol})",
        height=370,
    )
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.18)")
    return fig


def plot_profit_margin_by_category(category_df: pd.DataFrame) -> go.Figure:
    """Horizontal bar chart ranking categories by Profit Margin %."""
    ordered = category_df.sort_values("Margin %", ascending=True).tail(10)
    colors = [PALETTE["profit"] if v >= 0 else PALETTE["loss"] for v in ordered["Margin %"]]

    fig = go.Figure(
        go.Bar(
            x=ordered["Margin %"],
            y=ordered["Category"],
            orientation="h",
            marker_color=colors,
            text=[f"{v:.1f}%" for v in ordered["Margin %"]],
            textposition="outside",
            hovertemplate="Category: %{y}<br>Profit Margin: %{x:.2f}%<extra></extra>",
        )
    )

    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=16, r=36, t=44, b=16),
        title="Profit Margin (%) by Category",
        xaxis_title="Profit Margin (%)",
        yaxis_title="",
        height=350,
    )
    fig.update_xaxes(gridcolor="rgba(128,128,128,0.18)", zeroline=True, zerolinecolor="rgba(128,128,128,0.4)")
    return fig


def plot_spend_distribution(region_df: pd.DataFrame, category_df: pd.DataFrame, currency_symbol: str = "₹") -> go.Figure:
    """Donut chart showing Spend share by Region (or Category if only one region exists)."""
    if len(region_df) > 1:
        source = region_df
        label_col = "Region"
        title = "Spend Distribution by Region"
    else:
        source = category_df.head(8)
        label_col = "Category"
        title = "Spend Distribution by Category"

    fig = px.pie(
        source,
        names=label_col,
        values="Spend",
        hole=0.48,
        color_discrete_sequence=["#2563EB", "#F97316", "#10B981", "#8B5CF6", "#EC4899", "#14B8A6", "#EAB308"],
    )
    fig.update_traces(
        textposition="inside",
        textinfo="percent+label",
        hovertemplate=f"%{{label}}<br>Spend: {currency_symbol}%{{value:,.2f}} (%{{percent}})<extra></extra>",
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=16, r=16, t=44, b=16),
        title=title,
        showlegend=False,
        height=350,
    )
    return fig
