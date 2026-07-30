"""Small presentation helpers so every page stays visually consistent."""

from __future__ import annotations

import html

import streamlit as st

CURRENCY_SYMBOL = ""  # Add a symbol here when the source currency is confirmed.


def format_number(value: float) -> str:
    return f"{value:,.0f}"


def format_amount(value: float) -> str:
    return f"{CURRENCY_SYMBOL}{value:,.2f}"


def format_percentage(value: float) -> str:
    return f"{value:.1%}"


def metric_card(
    label: str,
    value: object,
    detail: object | None = None,
    tooltip: str | None = None,
) -> None:
    """Render a responsive KPI whose complete content is available on hover."""
    label_text = str(label)
    value_text = str(value)
    detail_text = "" if detail is None else str(detail)
    hover_text = tooltip or " — ".join(
        text for text in (label_text, value_text, detail_text) if text
    )
    detail_html = (
        f'<div class="metric-detail" title="{html.escape(detail_text, quote=True)}">'
        f"{html.escape(detail_text)}</div>"
        if detail_text
        else ""
    )
    st.markdown(
        f"""
        <div class="metric-card" title="{html.escape(hover_text, quote=True)}"
             aria-label="{html.escape(hover_text, quote=True)}">
          <div class="metric-label" title="{html.escape(label_text, quote=True)}">
            {html.escape(label_text)}
          </div>
          <div class="metric-value" title="{html.escape(value_text, quote=True)}">
            {html.escape(value_text)}
          </div>
          {detail_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def page_intro(title: str, question: str) -> None:
    st.title(title)
    st.caption(question)


def insight_card(what: str, why: str, action: str) -> None:
    hover_text = f"What the chart shows: {what} Why it matters: {why} Recommended action: {action}"
    st.markdown(
        f"""
        <div class="insight" title="{html.escape(hover_text, quote=True)}">
        <strong>WHAT THE CHART SHOWS</strong><br>{html.escape(what)}<br><br>
        <strong>WHY IT MATTERS</strong><br>{html.escape(why)}<br><br>
        <strong>RECOMMENDED BUSINESS ACTION</strong><br>{html.escape(action)}
        </div>
        """,
        unsafe_allow_html=True,
    )


def chart_note(how: str, insight: str | None = None) -> None:
    st.caption(f"How to read this chart: {how}")
    if insight:
        st.info(insight)


def empty_state(message: str) -> None:
    st.info(message)


def apply_style() -> None:
    st.markdown(
        """
        <style>
        .stApp {background:#f6f8fb;color:#132238}
        .metric-card {background:white;border:1px solid #e4e9ef;
          padding:14px;border-radius:12px;box-shadow:0 2px 8px rgba(15,23,42,.04);
          min-height:96px;overflow:visible}
        [data-testid="stHorizontalBlock"]:has(.metric-card) {
          flex-wrap:wrap;
          gap:.75rem;
        }
        [data-testid="stHorizontalBlock"]:has(.metric-card) > div {
          flex:0 1 200px !important;
          min-width:165px !important;
          max-width:200px !important;
          width:auto !important;
        }
        .metric-label {font-size:.84rem;color:#526277;margin-bottom:6px;
          white-space:normal;overflow-wrap:anywhere}
        .metric-value {font-size:clamp(1.12rem, 1.75vw, 1.72rem);
          line-height:1.18;font-weight:600;color:#132238;
          white-space:normal;overflow-wrap:anywhere;word-break:normal}
        .metric-detail {font-size:.78rem;color:#0f8b8d;margin-top:5px;
          white-space:normal;overflow-wrap:anywhere}
        [data-testid="stMetric"] {
          overflow:visible;
        }
        [data-testid="stMetricValue"], [data-testid="stMetricValue"] > div {
          white-space:normal !important;
          overflow:visible !important;
          text-overflow:clip !important;
          overflow-wrap:anywhere;
        }
        .insight {background:white;border-left:4px solid #0f8b8d;border-radius:10px;
          padding:18px;margin:8px 0;border-top:1px solid #e4e9ef;
          border-right:1px solid #e4e9ef;border-bottom:1px solid #e4e9ef;
          white-space:normal;overflow-wrap:anywhere}
        [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] label,
        .stCaption, .stMarkdown {
          white-space:normal;overflow-wrap:anywhere;text-overflow:clip;
        }
        .sidebar-detail {font-size:.78rem;color:#526277;margin:.35rem 0;
          white-space:normal;overflow-wrap:anywhere}
        h1,h2,h3 {color:#132238}
        </style>
        """,
        unsafe_allow_html=True,
    )


PLOT_CONFIG = {"displayModeBar": False, "responsive": True}
