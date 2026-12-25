"""Streamlit Sales & Spends BI Dashboard powered by the Gemini API."""

from __future__ import annotations

import io
import os
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from charts import (
    plot_category_comparison,
    plot_profit_margin_by_category,
    plot_sales_spend_trend,
    plot_spend_distribution,
)
from data_processor import (
    build_category_summary,
    build_llm_context,
    build_monthly_summary,
    build_region_summary,
    compute_kpis,
    detect_columns,
    format_currency,
    get_excel_sheet_names,
    load_dataframe,
    prepare_analytics_df,
)
from gemini_analyzer import (
    DEFAULT_MODEL,
    FOCUS_PROMPTS,
    answer_data_question,
    generate_executive_insights,
)

load_dotenv()

SAMPLE_FILE = Path(__file__).parent / "sample_data" / "sales_spends_sample.xlsx"

st.set_page_config(
    page_title="Sales & Spends AI Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle dashboard styling
st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2rem;
        }
        div[data-testid="stMetric"] {
            background-color: rgba(37, 99, 235, 0.04);
            border: 1px solid rgba(128, 128, 128, 0.2);
            border-radius: 12px;
            padding: 14px 16px;
        }
        div[data-testid="stMetricLabel"] p {
            font-size: 0.85rem;
            font-weight: 600;
            opacity: 0.8;
        }
        div[data-testid="stMetricValue"] {
            font-size: 1.65rem;
            font-weight: 700;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def _df_to_excel_bytes(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Filtered_Data")
    return buf.getvalue()


def main() -> None:
    st.title("📊 Sales & Spends Insights Dashboard")
    st.caption("Upload your Excel or CSV dataset to explore KPIs, interactive trends, and Gemini AI insights.")

    # ---------------- Sidebar ----------------
    with st.sidebar:
        st.header("1. Data Source")
        data_mode = st.radio(
            "Choose input",
            ["Upload Excel / CSV", "Use Sample Excel"],
            index=1 if SAMPLE_FILE.exists() else 0,
            horizontal=True,
        )

        file_bytes: bytes | None = None
        filename: str = ""

        if data_mode == "Upload Excel / CSV":
            uploaded = st.file_uploader(
                "Upload spreadsheet",
                type=["xlsx", "xls", "csv"],
                help="Supports multi-sheet Excel workbooks and CSV files.",
            )
            if uploaded is not None:
                file_bytes = uploaded.getvalue()
                filename = uploaded.name
        else:
            if SAMPLE_FILE.exists():
                file_bytes = SAMPLE_FILE.read_bytes()
                filename = SAMPLE_FILE.name
                st.info(f"Loaded `{filename}`")
            else:
                st.warning("Sample file not found. Please upload an Excel or CSV file.")

        selected_sheet: str | int | None = 0
        if file_bytes and filename.lower().endswith((".xlsx", ".xls")):
            try:
                sheets = get_excel_sheet_names(file_bytes)
                if len(sheets) > 1:
                    selected_sheet = st.selectbox("Select Excel Sheet", sheets)
                else:
                    selected_sheet = sheets[0]
            except Exception as exc:
                st.error(f"Could not read Excel sheets: {exc}")
                return

        st.divider()
        st.header("2. Gemini API Settings")
        env_key = os.getenv("GEMINI_API_KEY", "")
        api_key = st.text_input(
            "Gemini API Key",
            value=env_key,
            type="password",
            help="Loaded from GEMINI_API_KEY in .env if set, or paste your key here.",
        )
        model_name = st.selectbox(
            "Gemini Model",
            options=["gemini-3.5-flash", "gemini-3.5-pro", "gemini-3.0-flash"],
            index=0 if DEFAULT_MODEL == "gemini-2.5-flash" else 0,
        )
        currency_symbol = st.selectbox("Currency", ["₹", "$", "€", "£"], index=0)

    if not file_bytes:
        st.info("Upload an Excel (`.xlsx`, `.xls`) or `.csv` file in the sidebar—or switch to **Use Sample Excel**—to launch the dashboard.")
        return

    try:
        raw_df = load_dataframe(file_bytes, filename, sheet_name=selected_sheet)
    except Exception as exc:
        st.error(f"Error loading data: {exc}")
        return

    if raw_df.empty:
        st.warning("The selected file/sheet is empty.")
        return

    detected = detect_columns(raw_df)
    all_cols = list(raw_df.columns)
    optional_cols = ["(None)"] + all_cols

    with st.sidebar:
        st.divider()
        st.header("3. Column Mapping")
        sales_col = st.selectbox(
            "Sales / Revenue Column *",
            options=all_cols,
            index=all_cols.index(detected["sales"]) if detected["sales"] in all_cols else 0,
        )
        spend_col = st.selectbox(
            "Spend / Cost Column *",
            options=all_cols,
            index=all_cols.index(detected["spend"]) if detected["spend"] in all_cols else min(1, len(all_cols) - 1),
        )
        date_col_sel = st.selectbox(
            "Date Column",
            options=optional_cols,
            index=optional_cols.index(detected["date"]) if detected["date"] in all_cols else 0,
        )
        cat_col_sel = st.selectbox(
            "Category / Channel Column",
            options=optional_cols,
            index=optional_cols.index(detected["category"]) if detected["category"] in all_cols else 0,
        )
        reg_col_sel = st.selectbox(
            "Region / Location Column",
            options=optional_cols,
            index=optional_cols.index(detected["region"]) if detected["region"] in all_cols else 0,
        )

    date_col = None if date_col_sel == "(None)" else date_col_sel
    cat_col = None if cat_col_sel == "(None)" else cat_col_sel
    reg_col = None if reg_col_sel == "(None)" else reg_col_sel

    analytics_df = prepare_analytics_df(
        raw_df,
        date_col=date_col,
        sales_col=sales_col,
        spend_col=spend_col,
        category_col=cat_col,
        region_col=reg_col,
    )

    if analytics_df.empty:
        st.warning("No valid rows remain after parsing dates and numeric values. Check your column mapping.")
        return

    # ---------------- Filters ----------------
    filtered_df = analytics_df.copy()
    with st.sidebar:
        st.divider()
        st.header("4. Filters")
        if filtered_df["_date"].notna().any():
            min_dt = filtered_df["_date"].min().date()
            max_dt = filtered_df["_date"].max().date()
            date_range = st.date_input("Date Range", value=(min_dt, max_dt), min_value=min_dt, max_value=max_dt)
            if isinstance(date_range, tuple) and len(date_range) == 2:
                start_dt, end_dt = date_range
                filtered_df = filtered_df[
                    (filtered_df["_date"].dt.date >= start_dt)
                    & (filtered_df["_date"].dt.date <= end_dt)
                ]

        categories = sorted(analytics_df["_category"].unique())
        if len(categories) > 1:
            sel_cats = st.multiselect("Categories", options=categories, default=categories)
            filtered_df = filtered_df[filtered_df["_category"].isin(sel_cats)]

        regions = sorted(analytics_df["_region"].unique())
        if len(regions) > 1:
            sel_regs = st.multiselect("Regions", options=regions, default=regions)
            filtered_df = filtered_df[filtered_df["_region"].isin(sel_regs)]

    if filtered_df.empty:
        st.warning("No records match the current filters. Adjust your filter selection in the sidebar.")
        return

    # Compute summaries
    kpis = compute_kpis(filtered_df)
    monthly_df = build_monthly_summary(filtered_df)
    category_df = build_category_summary(filtered_df)
    region_df = build_region_summary(filtered_df)
    llm_context = build_llm_context(filtered_df, currency_symbol=currency_symbol)

    # ---------------- KPI Row ----------------
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric(
        "Total Sales",
        format_currency(kpis["total_sales"], currency_symbol),
        delta=f"{kpis['sales_delta_pct']:+.1f}% vs prior half" if kpis["sales_delta_pct"] is not None else None,
    )
    c2.metric(
        "Total Spend",
        format_currency(kpis["total_spend"], currency_symbol),
        delta=f"{kpis['spend_delta_pct']:+.1f}% vs prior half" if kpis["spend_delta_pct"] is not None else None,
        delta_color="inverse",
    )
    c3.metric(
        "Net Profit",
        format_currency(kpis["net_profit"], currency_symbol),
        delta=f"{kpis['profit_delta_pct']:+.1f}% vs prior half" if kpis["profit_delta_pct"] is not None else None,
    )
    c4.metric("Profit Margin", f"{kpis['profit_margin_pct']:.1f}%")
    c5.metric("ROAS / ROI", f"{kpis['roas']:.2f}x", delta=f"ROI {kpis['roi_pct']:+.1f}%")

    # ---------------- Main Dashboard Tabs ----------------
    tab_overview, tab_ai, tab_data = st.tabs(
        ["📈 Dashboard Overview", "✨ Gemini AI Insights & Q&A", "🗂️ Data Explorer"]
    )

    with tab_overview:
        row1_col1, row1_col2 = st.columns(2)
        with row1_col1:
            with st.container(border=True):
                st.plotly_chart(
                    plot_sales_spend_trend(monthly_df, currency_symbol),
                    use_container_width=True,
                )
        with row1_col2:
            with st.container(border=True):
                st.plotly_chart(
                    plot_category_comparison(category_df, currency_symbol),
                    use_container_width=True,
                )

        row2_col1, row2_col2 = st.columns(2)
        with row2_col1:
            with st.container(border=True):
                st.plotly_chart(
                    plot_profit_margin_by_category(category_df),
                    use_container_width=True,
                )
        with row2_col2:
            with st.container(border=True):
                st.plotly_chart(
                    plot_spend_distribution(region_df, category_df, currency_symbol),
                    use_container_width=True,
                )

        with st.container(border=True):
            st.subheader("Category Performance Summary")
            display_cat = category_df.copy()
            for col in ("Sales", "Spend", "Profit"):
                display_cat[col] = display_cat[col].map(lambda v: f"{currency_symbol}{v:,.2f}")
            display_cat["Margin %"] = display_cat["Margin %"].map(lambda v: f"{v:.2f}%")
            display_cat["ROAS"] = display_cat["ROAS"].map(lambda v: f"{v:.2f}x")
            st.dataframe(display_cat, use_container_width=True, hide_index=True)

    with tab_ai:
        col_left, col_right = st.columns([1.15, 1.0], gap="large")

        with col_left:
            st.subheader("Automated Executive Insights")
            focus = st.selectbox("Analysis Focus", list(FOCUS_PROMPTS.keys()))
            if st.button("✨ Generate Gemini Insights", type="primary", use_container_width=True):
                with st.spinner("Analyzing your sales & spend data with Gemini..."):
                    try:
                        report = generate_executive_insights(
                            data_context=llm_context,
                            api_key=api_key,
                            model_name=model_name,
                            focus=focus,
                        )
                        st.session_state["gemini_report"] = report
                    except Exception as exc:
                        st.error(f"Gemini API error: {exc}")

            if "gemini_report" in st.session_state:
                with st.container(border=True):
                    st.markdown(st.session_state["gemini_report"])
                st.download_button(
                    "⬇️ Download Insights (.md)",
                    data=st.session_state["gemini_report"],
                    file_name="sales_spends_gemini_insights.md",
                    mime="text/markdown",
                )

        with col_right:
            st.subheader("Ask Gemini About Your Data")
            if "chat_history" not in st.session_state:
                st.session_state["chat_history"] = []

            if st.session_state["chat_history"]:
                if st.button("Clear Chat", use_container_width=False):
                    st.session_state["chat_history"] = []
                    st.rerun()

            chat_box = st.container(height=420, border=True)
            with chat_box:
                if not st.session_state["chat_history"]:
                    st.caption(
                        "Try asking: *\"Which category has the highest profit margin?\"* or "
                        "*\"Which month had the worst ROI and why?\"*"
                    )
                for msg in st.session_state["chat_history"]:
                    with st.chat_message(msg["role"]):
                        st.markdown(msg["content"])

            user_question = st.chat_input("Ask a question about sales, spend, or ROI...")
            if user_question:
                st.session_state["chat_history"].append({"role": "user", "content": user_question})
                with st.spinner("Thinking..."):
                    try:
                        reply = answer_data_question(
                            question=user_question,
                            data_context=llm_context,
                            chat_history=st.session_state["chat_history"][:-1],
                            api_key=api_key,
                            model_name=model_name,
                        )
                    except Exception as exc:
                        reply = f"⚠️ Gemini API error: {exc}"
                st.session_state["chat_history"].append({"role": "assistant", "content": reply})
                st.rerun()

    with tab_data:
        st.subheader("Filtered Dataset Preview")
        export_cols = [c for c in filtered_df.columns if not c.startswith("_")]
        preview_df = filtered_df[export_cols].copy()
        preview_df["Net_Profit"] = filtered_df["_profit"].round(2)
        preview_df["Margin_%"] = filtered_df["_margin_pct"].round(2)

        dl_col1, dl_col2 = st.columns([1, 1])
        with dl_col1:
            st.download_button(
                "⬇️ Download Filtered Excel (.xlsx)",
                data=_df_to_excel_bytes(preview_df),
                file_name="filtered_sales_spends.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
        with dl_col2:
            st.download_button(
                "⬇️ Download Filtered CSV (.csv)",
                data=preview_df.to_csv(index=False),
                file_name="filtered_sales_spends.csv",
                mime="text/csv",
                use_container_width=True,
            )

        st.dataframe(preview_df, use_container_width=True, hide_index=True)

        with st.expander("Summary Statistics"):
            st.dataframe(preview_df.describe(include="all").T, use_container_width=True)


if __name__ == "__main__":
    main()
