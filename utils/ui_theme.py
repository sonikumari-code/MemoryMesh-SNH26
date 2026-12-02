"""Shared dark-theme CSS, badges, and Plotly chart styling for MemoryMesh."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import streamlit as st

from config import DECISION_COLORS, SAMPLE_DATA_PATH, STATUS_COLORS, THEME_COLORS
from core.memory_manager import MemoryManager
from database.db import get_session, init_db, reset_db
from database.models import Memory


def inject_custom_css() -> None:
    """Apply premium dark-mode styling, glass cards, badges, and typography."""
    st.markdown(
        f"""
        <style>
        .stApp {{
            background: radial-gradient(circle at 12% 10%, #131d33 0%, {THEME_COLORS['bg_primary']} 52%);
            color: {THEME_COLORS['text_primary']};
        }}
        section[data-testid="stSidebar"] {{
            background-color: {THEME_COLORS['bg_secondary']};
            border-right: 1px solid {THEME_COLORS['border']};
        }}
        .mm-hero {{
            background: linear-gradient(135deg, rgba(6,182,212,0.14), rgba(99,102,241,0.14));
            border: 1px solid {THEME_COLORS['border']};
            border-radius: 14px;
            padding: 1.25rem 1.5rem;
            margin-bottom: 1.25rem;
        }}
        .mm-hero h1 {{
            margin: 0;
            font-size: 1.75rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: #F8FAFC;
        }}
        .mm-hero p {{
            margin: 0.35rem 0 0 0;
            color: {THEME_COLORS['text_muted']};
            font-size: 0.95rem;
        }}
        .mm-card {{
            background: {THEME_COLORS['bg_card']};
            border: 1px solid {THEME_COLORS['border']};
            border-radius: 12px;
            padding: 1rem 1.15rem;
            margin-bottom: 0.85rem;
        }}
        .mm-kpi {{
            background: linear-gradient(180deg, #172135 0%, #121A2B 100%);
            border: 1px solid {THEME_COLORS['border']};
            border-radius: 12px;
            padding: 0.95rem 1.1rem;
        }}
        .mm-kpi-label {{
            font-size: 0.78rem;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: {THEME_COLORS['text_muted']};
        }}
        .mm-kpi-val {{
            font-size: 1.7rem;
            font-weight: 700;
            color: #F8FAFC;
            margin-top: 0.2rem;
        }}
        .mm-kpi-sub {{
            font-size: 0.78rem;
            color: {THEME_COLORS['accent_cyan']};
            margin-top: 0.15rem;
        }}
        .mm-badge {{
            display: inline-block;
            padding: 0.18rem 0.58rem;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 600;
            letter-spacing: 0.03em;
            border: 1px solid rgba(255,255,255,0.12);
        }}
        div[data-testid="stMetric"] {{
            background-color: {THEME_COLORS['bg_card']};
            border: 1px solid {THEME_COLORS['border']};
            border-radius: 12px;
            padding: 0.8rem 1rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(title: str, subtitle: str) -> None:
    """Render a consistent hero header banner at the top of each page."""
    st.markdown(
        f"""
        <div class="mm-hero">
            <h1>{title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def badge_html(label: str, color_map: Dict[str, str] | None = None) -> str:
    """Return an HTML pill badge for decisions, statuses, or contexts."""
    palette = color_map or {**DECISION_COLORS, **STATUS_COLORS}
    color = palette.get(label.upper(), "#06B6D4")
    return (
        f'<span class="mm-badge" style="background:{color}22; color:{color}; '
        f'border-color:{color}55;">{label}</span>'
    )


def plotly_dark_layout(fig: Any, title: str = "", height: int = 340) -> Any:
    """Apply consistent dark-mode layout styling to Plotly figures."""
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color="#F3F4F6")) if title else None,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(17,24,39,0.55)",
        font=dict(color="#E5E7EB", family="Inter, Segoe UI, sans-serif"),
        height=height,
        margin=dict(l=30, r=20, t=48 if title else 24, b=30),
        legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color="#CBD5E1")),
    )
    fig.update_xaxes(gridcolor="#1F2937", zerolinecolor="#334155")
    fig.update_yaxes(gridcolor="#1F2937", zerolinecolor="#334155")
    return fig


def seed_sample_dataset(reset_existing: bool = False) -> int:
    """Load baseline sample memories from sample_memories.json into SQLite."""
    init_db()
    if reset_existing:
        reset_db()

    path = Path(SAMPLE_DATA_PATH)
    if not path.exists():
        return 0

    data = json.loads(path.read_text(encoding="utf-8"))
    baseline = data.get("baseline_memories", [])
    inserted = 0

    with get_session() as session:
        if not reset_existing and session.query(Memory).count() > 0:
            return 0
        for item in baseline:
            MemoryManager.ingest_memory(
                session=session,
                raw_content=item["raw_content"],
                source_name=item.get("source_name", "Sample Feed"),
                source_type=item.get("source_type", "documentation"),
                reliability=item.get("reliability"),
                is_verified=item.get("is_verified"),
                context=item.get("context"),
                event_timestamp=item.get("event_timestamp"),
                tags=item.get("tags"),
            )
            inserted += 1
    return inserted
