# Sales & Spends AI Dashboard (Streamlit + Gemini API)

A wide-layout Streamlit BI dashboard for uploading Excel (`.xlsx`, `.xls`) or CSV sales and spend data, exploring interactive KPIs and Plotly charts, and generating AI-powered insights and Q&A using the official Google Gemini API (`google-genai`).

## Project Structure

```text
sales_spends_gemini_dashboard/
├── app.py                          # Main Streamlit dashboard UI
├── data_processor.py               # Excel/CSV loading, column auto-mapping, KPIs, LLM context
├── charts.py                       # Interactive Plotly visualizations
├── gemini_analyzer.py              # Gemini API executive insights & Q&A chat
├── requirements.txt                # Python dependencies
├── .env.example                    # Environment variable template
├── .streamlit/
│   └── config.toml                 # Dashboard theme configuration
└── sample_data/
    └── sales_spends_sample.xlsx    # Multi-sheet sample Excel dataset
```

## Quick Start

1. **Create and activate a virtual environment** (recommended):
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS / Linux:
   source .venv/bin/activate
   ```

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure your Gemini API key**:
   - Copy `.env.example` to `.env` and set `GEMINI_API_KEY`, **or**
   - Paste your API key directly into the masked **Gemini API Key** field in the dashboard sidebar.

4. **Run the dashboard**:
   ```bash
   streamlit run app.py
   ```
