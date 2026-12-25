"""Gemini API integration for automated sales & spend insights and data Q&A."""

from __future__ import annotations

import os
from typing import Sequence

from google import genai
from google.genai import types

DEFAULT_MODEL = "gemini-4-hydrogen"

FOCUS_PROMPTS = {
    "Full Executive Audit": (
        "Deliver a concise executive summary covering: "
        "1) Overall Revenue & Profitability Health, "
        "2) Top Performing & Underperforming Categories/Regions, "
        "3) Spend Efficiency & ROAS Observations, "
        "4) Red Flags or Anomalies, and "
        "5) 3-5 Specific, Actionable Recommendations."
    ),
    "Cost & Spend Optimization": (
        "Focus strictly on spend efficiency: identify categories, regions, or months with high spend "
        "relative to sales, low ROAS, or negative margins, and recommend concrete budget reallocations."
    ),
    "Revenue Growth Opportunities": (
        "Identify the highest-margin and fastest-growing segments, seasonal peaks, and where additional "
        "spend is most likely to yield strong incremental sales."
    ),
    "Anomaly & Risk Detection": (
        "Highlight unusual spikes in spend, sudden drops in sales or margin, loss-making records, "
        "and operational risks that need immediate investigation."
    ),
}


def _get_client(api_key: str | None) -> genai.Client:
    key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    if not key:
        raise ValueError(
            "Gemini API key is missing. Add GEMINI_API_KEY to your .env file or enter it in the sidebar."
        )
    return genai.Client(api_key=key)


def generate_executive_insights(
    data_context: str,
    api_key: str | None = None,
    model_name: str = DEFAULT_MODEL,
    focus: str = "Full Executive Audit",
) -> str:
    """Generate structured sales and spend insights grounded in dataset metrics."""
    client = _get_client(api_key)
    focus_instruction = FOCUS_PROMPTS.get(focus, FOCUS_PROMPTS["Full Executive Audit"])

    system_instruction = (
        "You are a senior financial and business intelligence analyst. "
        "Analyze only the numbers provided in the dataset summary. "
        "Never fabricate figures, dates, or categories. "
        "Use crisp Markdown headings and bullet points with exact numbers from the data."
    )

    prompt = (
        f"{focus_instruction}\n\n"
        f"--- DATASET SUMMARY ---\n"
        f"{data_context}\n"
        f"--- END SUMMARY ---"
    )

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.3,
        ),
    )
    return response.text or "No insight was returned by the model."


def answer_data_question(
    question: str,
    data_context: str,
    chat_history: Sequence[dict[str, str]] | None = None,
    api_key: str | None = None,
    model_name: str = DEFAULT_MODEL,
) -> str:
    """Answer a user's question about the uploaded sales & spend dataset."""
    client = _get_client(api_key)

    system_instruction = (
        "You are an expert data analyst answering questions about the user's Sales & Spends Excel dataset. "
        "Base every number strictly on the provided dataset summary. "
        "If a question requires row-level granularity not present in the summary, state that clearly. "
        "Keep answers concise, direct, and actionable.\n\n"
        f"--- DATASET SUMMARY ---\n"
        f"{data_context}\n"
        f"--- END SUMMARY ---"
    )

    history_lines: list[str] = []
    if chat_history:
        for turn in chat_history[-6:]:
            role = "User" if turn.get("role") == "user" else "Analyst"
            history_lines.append(f"{role}: {turn.get('content', '')}")

    prompt = question
    if history_lines:
        prompt = (
            "Previous conversation:\n"
            + "\n".join(history_lines)
            + f"\n\nCurrent question: {question}"
        )

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.2,
        ),
    )
    return response.text or "No response was returned by the model."
