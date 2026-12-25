"""Data loading, cleaning, column auto-detection, and KPI computation."""

from __future__ import annotations

import io
from typing import Any

import numpy as np
import pandas as pd

DATE_KEYWORDS = ("date", "day", "month", "period", "time", "order_date", "txn_date")
SALES_KEYWORDS = ("sales", "revenue", "income", "gmv", "turnover", "amount", "earning")
SPEND_KEYWORDS = ("spend", "expense", "cost", "ad_spend", "budget", "marketing", "outflow")
CATEGORY_KEYWORDS = ("category", "product", "department", "segment", "channel", "campaign", "type")
REGION_KEYWORDS = ("region", "city", "state", "country", "location", "zone", "market", "area")


def get_excel_sheet_names(file_bytes: bytes) -> list[str]:
    """Return sheet names for an uploaded Excel workbook."""
    excel = pd.ExcelFile(io.BytesIO(file_bytes))
    return list(excel.sheet_names)


def load_dataframe(
    file_bytes: bytes,
    filename: str,
    sheet_name: str | int | None = 0,
) -> pd.DataFrame:
    """Load an uploaded CSV or Excel file into a DataFrame."""
    lower = filename.lower()
    buffer = io.BytesIO(file_bytes)
    if lower.endswith(".csv"):
        df = pd.read_csv(buffer)
    elif lower.endswith((".xlsx", ".xls")):
        df = pd.read_excel(buffer, sheet_name=sheet_name if sheet_name is not None else 0)
    else:
        raise ValueError("Unsupported file format. Please upload .xlsx, .xls, or .csv.")

    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all").reset_index(drop=True)
    return df


def _match_column(columns: list[str], keywords: tuple[str, ...], exclude: set[str]) -> str | None:
    """Find the best matching column name based on keyword priority."""
    available = [c for c in columns if c not in exclude]
    for kw in keywords:
        for col in available:
            if col.lower() == kw:
                return col
    for kw in keywords:
        for col in available:
            if kw in col.lower():
                return col
    return None


def detect_columns(df: pd.DataFrame) -> dict[str, str | None]:
    """Auto-detect standard Date, Sales, Spend, Category, and Region columns."""
    cols = list(df.columns)
    used: set[str] = set()

    date_col = _match_column(cols, DATE_KEYWORDS, used)
    if date_col:
        used.add(date_col)

    sales_col = _match_column(cols, SALES_KEYWORDS, used)
    if sales_col:
        used.add(sales_col)

    spend_col = _match_column(cols, SPEND_KEYWORDS, used)
    if spend_col:
        used.add(spend_col)

    category_col = _match_column(cols, CATEGORY_KEYWORDS, used)
    if category_col:
        used.add(category_col)

    region_col = _match_column(cols, REGION_KEYWORDS, used)
    if region_col:
        used.add(region_col)

    # Fallback to numeric columns if sales/spend were not matched by name
    numeric_cols = [
        c for c in cols
        if c not in used and pd.api.types.is_numeric_dtype(df[c])
    ]
    if not sales_col and numeric_cols:
        sales_col = numeric_cols.pop(0)
        used.add(sales_col)
    if not spend_col and numeric_cols:
        spend_col = numeric_cols.pop(0)
        used.add(spend_col)

    return {
        "date": date_col,
        "sales": sales_col,
        "spend": spend_col,
        "category": category_col,
        "region": region_col,
    }


def _clean_numeric(series: pd.Series) -> pd.Series:
    """Convert strings with currency symbols/commas into clean floats."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce").fillna(0.0)
    cleaned = (
        series.astype(str)
        .str.replace(r"[^\d.\-]", "", regex=True)
        .replace({"": np.nan, "-": np.nan, ".": np.nan})
    )
    return pd.to_numeric(cleaned, errors="coerce").fillna(0.0)


def prepare_analytics_df(
    df: pd.DataFrame,
    date_col: str | None,
    sales_col: str,
    spend_col: str,
    category_col: str | None = None,
    region_col: str | None = None,
) -> pd.DataFrame:
    """Standardize mapped columns and derive Profit, Margin, and ROAS."""
    out = df.copy()
    out["_sales"] = _clean_numeric(out[sales_col])
    out["_spend"] = _clean_numeric(out[spend_col])
    out["_profit"] = out["_sales"] - out["_spend"]
    out["_margin_pct"] = np.where(
        out["_sales"] != 0, (out["_profit"] / out["_sales"]) * 100.0, 0.0
    )
    out["_roas"] = np.where(
        out["_spend"] != 0, out["_sales"] / out["_spend"], np.nan
    )

    if date_col and date_col in out.columns:
        out["_date"] = pd.to_datetime(out[date_col], errors="coerce")
        out = out.dropna(subset=["_date"]).sort_values("_date").reset_index(drop=True)
        out["_month"] = out["_date"].dt.to_period("M").astype(str)
    else:
        out["_date"] = pd.NaT
        out["_month"] = "All Periods"

    if category_col and category_col in out.columns:
        out["_category"] = out[category_col].fillna("Uncategorized").astype(str).str.strip()
    else:
        out["_category"] = "Overall"

    if region_col and region_col in out.columns:
        out["_region"] = out[region_col].fillna("Unspecified").astype(str).str.strip()
    else:
        out["_region"] = "All Regions"

    return out


def compute_kpis(df: pd.DataFrame) -> dict[str, Any]:
    """Calculate top-level KPIs and half-period comparison deltas."""
    total_sales = float(df["_sales"].sum())
    total_spend = float(df["_spend"].sum())
    net_profit = total_sales - total_spend
    profit_margin = (net_profit / total_sales * 100.0) if total_sales else 0.0
    roi_pct = (net_profit / total_spend * 100.0) if total_spend else 0.0
    roas = (total_sales / total_spend) if total_spend else 0.0

    deltas: dict[str, float | None] = {
        "sales_delta_pct": None,
        "spend_delta_pct": None,
        "profit_delta_pct": None,
    }

    if "_date" in df.columns and df["_date"].notna().sum() >= 2:
        unique_months = sorted(df["_month"].unique())
        if len(unique_months) >= 2:
            mid = len(unique_months) // 2
            prev_df = df[df["_month"].isin(unique_months[:mid])]
            curr_df = df[df["_month"].isin(unique_months[mid:])]

            prev_sales = float(prev_df["_sales"].sum())
            curr_sales = float(curr_df["_sales"].sum())
            prev_spend = float(prev_df["_spend"].sum())
            curr_spend = float(curr_df["_spend"].sum())
            prev_profit = prev_sales - prev_spend
            curr_profit = curr_sales - curr_spend

            if prev_sales:
                deltas["sales_delta_pct"] = ((curr_sales - prev_sales) / abs(prev_sales)) * 100.0
            if prev_spend:
                deltas["spend_delta_pct"] = ((curr_spend - prev_spend) / abs(prev_spend)) * 100.0
            if prev_profit:
                deltas["profit_delta_pct"] = ((curr_profit - prev_profit) / abs(prev_profit)) * 100.0

    return {
        "rows": int(len(df)),
        "total_sales": total_sales,
        "total_spend": total_spend,
        "net_profit": net_profit,
        "profit_margin_pct": profit_margin,
        "roi_pct": roi_pct,
        "roas": roas,
        **deltas,
    }


def build_category_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate Sales, Spend, Profit, Margin %, and ROAS by category."""
    grouped = (
        df.groupby("_category", as_index=False)
        .agg(
            Sales=("_sales", "sum"),
            Spend=("_spend", "sum"),
            Profit=("_profit", "sum"),
            Records=("_sales", "count"),
        )
        .rename(columns={"_category": "Category"})
    )
    grouped["Margin %"] = np.where(
        grouped["Sales"] != 0, (grouped["Profit"] / grouped["Sales"]) * 100.0, 0.0
    )
    grouped["ROAS"] = np.where(
        grouped["Spend"] != 0, grouped["Sales"] / grouped["Spend"], 0.0
    )
    return grouped.sort_values("Sales", ascending=False).reset_index(drop=True)


def build_monthly_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate Sales, Spend, Profit, Margin %, and ROAS by month."""
    grouped = (
        df.groupby("_month", as_index=False)
        .agg(
            Sales=("_sales", "sum"),
            Spend=("_spend", "sum"),
            Profit=("_profit", "sum"),
            Records=("_sales", "count"),
        )
        .rename(columns={"_month": "Month"})
    )
    grouped["Margin %"] = np.where(
        grouped["Sales"] != 0, (grouped["Profit"] / grouped["Sales"]) * 100.0, 0.0
    )
    grouped["ROAS"] = np.where(
        grouped["Spend"] != 0, grouped["Sales"] / grouped["Spend"], 0.0
    )
    return grouped.sort_values("Month").reset_index(drop=True)


def build_region_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate Sales, Spend, Profit, Margin %, and ROAS by region."""
    grouped = (
        df.groupby("_region", as_index=False)
        .agg(
            Sales=("_sales", "sum"),
            Spend=("_spend", "sum"),
            Profit=("_profit", "sum"),
            Records=("_sales", "count"),
        )
        .rename(columns={"_region": "Region"})
    )
    grouped["Margin %"] = np.where(
        grouped["Sales"] != 0, (grouped["Profit"] / grouped["Sales"]) * 100.0, 0.0
    )
    grouped["ROAS"] = np.where(
        grouped["Spend"] != 0, grouped["Sales"] / grouped["Spend"], 0.0
    )
    return grouped.sort_values("Sales", ascending=False).reset_index(drop=True)


def format_currency(value: float, symbol: str = "₹") -> str:
    """Format large currency figures compactly for KPI cards."""
    abs_val = abs(value)
    sign = "-" if value < 0 else ""
    if abs_val >= 1_000_000_000:
        return f"{sign}{symbol}{abs_val / 1_000_000_000:,.2f}B"
    if abs_val >= 1_000_000:
        return f"{sign}{symbol}{abs_val / 1_000_000:,.2f}M"
    if abs_val >= 100_000:
        return f"{sign}{symbol}{abs_val / 1_000:,.1f}K"
    return f"{sign}{symbol}{abs_val:,.2f}"


def build_llm_context(df: pd.DataFrame, currency_symbol: str = "₹") -> str:
    """Build a compact, accurate statistical summary for Gemini prompts."""
    kpis = compute_kpis(df)
    cat_summary = build_category_summary(df)
    month_summary = build_monthly_summary(df)
    region_summary = build_region_summary(df)

    date_min = df["_date"].min()
    date_max = df["_date"].max()
    date_range = (
        f"{date_min.strftime('%Y-%m-%d')} to {date_max.strftime('%Y-%m-%d')}"
        if pd.notna(date_min) and pd.notna(date_max)
        else "Not available"
    )

    lines = [
        f"Currency: {currency_symbol}",
        f"Date Range: {date_range}",
        f"Total Records: {kpis['rows']}",
        f"Total Sales: {currency_symbol}{kpis['total_sales']:,.2f}",
        f"Total Spend: {currency_symbol}{kpis['total_spend']:,.2f}",
        f"Net Profit: {currency_symbol}{kpis['net_profit']:,.2f}",
        f"Profit Margin: {kpis['profit_margin_pct']:.2f}%",
        f"ROI: {kpis['roi_pct']:.2f}% | ROAS: {kpis['roas']:.2f}x",
        "",
        "Monthly Trend (Sales, Spend, Profit, Margin %, ROAS):",
        month_summary.to_string(index=False, float_format=lambda x: f"{x:,.2f}"),
        "",
        "Category Breakdown (Top 15 by Sales):",
        cat_summary.head(15).to_string(index=False, float_format=lambda x: f"{x:,.2f}"),
    ]

    if len(region_summary) > 1:
        lines.extend(
            [
                "",
                "Region Breakdown:",
                region_summary.head(15).to_string(index=False, float_format=lambda x: f"{x:,.2f}"),
            ]
        )

    # Highlight potential loss-making / anomalous rows
    loss_rows = df[df["_profit"] < 0].nsmallest(5, "_profit")
    if not loss_rows.empty:
        cols_to_show = [c for c in ("_date", "_category", "_region", "_sales", "_spend", "_profit") if c in loss_rows.columns]
        preview = loss_rows[cols_to_show].copy()
        preview.columns = [c.lstrip("_").title() for c in preview.columns]
        lines.extend(
            [
                "",
                "Largest Loss-Making Records (Top 5):",
                preview.to_string(index=False, float_format=lambda x: f"{x:,.2f}"),
            ]
        )

    return "\n".join(lines)
