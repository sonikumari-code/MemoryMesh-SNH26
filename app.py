"""MemoryMesh — Conflict-Aware Long-Term AI Memory (SNH-AI-03).

Main Streamlit entry point managing initialization, dark-mode theme, sidebar stats, and 8-page routing.
"""

from __future__ import annotations

import streamlit as st
from sqlalchemy import select

from database.db import get_session, init_db
from database.models import ConflictRecord, Memory
from pages import (
    add_memory,
    audit_log,
    conflicts,
    dashboard,
    demo,
    explorer,
    memory_graph,
    timeline,
)
from utils.ui_theme import inject_custom_css, seed_sample_dataset


st.set_page_config(
    page_title="MemoryMesh | Conflict-Aware AI Memory",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Initialize SQLite tables and inject custom dark theme
init_db()
inject_custom_css()

# Seed initial sample dataset once if DB is completely empty on first launch
if "mm_initialized" not in st.session_state:
    with get_session() as session:
        existing_count = session.query(Memory).count()
    if existing_count == 0:
        seed_sample_dataset(reset_existing=False)
    st.session_state["mm_initialized"] = True


PAGES = {
    "Dashboard": dashboard,
    "Add New Memory": add_memory,
    "Conflict Detection": conflicts,
    "Memory Graph": memory_graph,
    "Memory Explorer": explorer,
    "Timeline": timeline,
    "Audit Log": audit_log,
    "Demo / Simulation": demo,
}

with st.sidebar:
    st.markdown(
        """
        <div style="padding:0.4rem 0 0.8rem 0; border-bottom:1px solid #263248; margin-bottom:0.8rem;">
            <div style="font-size:1.35rem; font-weight:800; color:#F8FAFC; letter-spacing:-0.02em;">
                🧠 MemoryMesh
            </div>
            <div style="font-size:0.78rem; color:#06B6D4; font-weight:600;">
                SNH-AI-03 · Conflict-Aware AI Memory
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    selected_page = st.radio(
        "Navigation",
        options=list(PAGES.keys()),
        index=0,
        label_visibility="collapsed",
    )

    with get_session() as session:
        all_mems = list(session.scalars(select(Memory)).all())
        active_cnt = sum(1 for m in all_mems if m.is_current and m.status == "ACTIVE")
        conflict_cnt = session.query(ConflictRecord).count()

    st.markdown("---")
    st.markdown(
        f"""
        <div style="background:#161F30; border:1px solid #263248; border-radius:10px; padding:0.75rem; font-size:0.83rem;">
            <div style="color:#94A3B8; margin-bottom:4px;">LIVE MEMORY TELEMETRY</div>
            <div style="color:#F8FAFC;">Active Facts: <strong style="color:#10B981;">{active_cnt}</strong></div>
            <div style="color:#F8FAFC;">Total Stored: <strong>{len(all_mems)}</strong></div>
            <div style="color:#F8FAFC;">Conflict Checks: <strong style="color:#F59E0B;">{conflict_cnt}</strong></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption("Zero paid APIs · Local SQLite + Scikit-Learn + NetworkX")

PAGES[selected_page].render()
