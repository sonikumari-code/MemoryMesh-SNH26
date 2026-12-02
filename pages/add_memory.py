"""Page 2: Add New Memory — Natural language or structured memory ingestion with live preview."""

from __future__ import annotations

from datetime import datetime, time

import streamlit as st

from config import SOURCE_RELIABILITY_DEFAULTS
from core.memory_manager import MemoryManager
from database.db import get_session
from utils.ui_theme import badge_html, render_page_header
from utils.validators import ValidationError


def render() -> None:
    render_page_header(
        "Add New Memory",
        "Ingest natural-language or structured facts with real-time extraction, conflict detection, and decision preview.",
    )

    with st.form("add_memory_form", clear_on_submit=False):
        raw_content = st.text_area(
            "Memory Statement (Natural Language)",
            placeholder="e.g., In Production, Server A runs Python 3.12",
            height=90,
            help="Write any factual statement. MemoryMesh automatically extracts entity, attribute, value, and context.",
        )

        col1, col2, col3 = st.columns(3)
        with col1:
            source_name = st.text_input("Source Name", value="CI/CD Release Pipeline")
            source_type = st.selectbox(
                "Source Type",
                options=list(SOURCE_RELIABILITY_DEFAULTS.keys()),
                index=0,
            )
        with col2:
            default_rel = SOURCE_RELIABILITY_DEFAULTS.get(source_type, 0.70)
            reliability = st.slider(
                "Source Reliability",
                min_value=0.0,
                max_value=1.0,
                value=float(default_rel),
                step=0.05,
            )
            is_verified = st.checkbox("Verified Authoritative Source", value=(default_rel >= 0.80))
        with col3:
            event_date = st.date_input("Event Date", value=datetime.now().date())
            event_time = st.time_input("Event Time", value=datetime.now().time().replace(microsecond=0))

        with st.expander("Optional Structured Overrides & Tags (auto-extracted if left blank)"):
            oc1, oc2, oc3, oc4 = st.columns(4)
            with oc1:
                entity_hint = st.text_input("Entity Override", placeholder="e.g., Server A")
            with oc2:
                attr_hint = st.text_input("Attribute Override", placeholder="e.g., python_version")
            with oc3:
                val_hint = st.text_input("Value Override", placeholder="e.g., 3.12")
            with oc4:
                ctx_hint = st.text_input("Context Override", placeholder="e.g., production")
            tags_raw = st.text_input("Tags (comma-separated)", placeholder="infrastructure, runtime")

        btn_col1, btn_col2 = st.columns(2)
        with btn_col1:
            preview_clicked = st.form_submit_button("Preview Engine Decision", use_container_width=True)
        with btn_col2:
            commit_clicked = st.form_submit_button("Ingest & Commit Memory", type="primary", use_container_width=True)

    event_ts = datetime.combine(event_date, event_time if isinstance(event_time, time) else datetime.now().time())
    tags_list = [t.strip() for t in tags_raw.split(",") if t.strip()] if tags_raw else []

    if preview_clicked:
        try:
            with get_session() as session:
                preview = MemoryManager.preview_ingestion(
                    session=session,
                    raw_content=raw_content,
                    source_name=source_name,
                    source_type=source_type,
                    reliability=reliability,
                    is_verified=is_verified,
                    entity_name=entity_hint or None,
                    attribute=attr_hint or None,
                    value=val_hint or None,
                    context=ctx_hint or None,
                    event_timestamp=event_ts,
                )
            ext = preview["extracted"]
            outcome = preview["outcome"]
            st.markdown("### Live Decision Preview (Dry Run)")
            st.markdown(
                f"""
                <div class="mm-card">
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                        <div>Predicted Decision: {badge_html(outcome.decision)} <strong>({outcome.sub_decision})</strong></div>
                        <span>Confidence: <strong>{preview['incoming_confidence']:.2f}</strong> | Conflict: <strong>{outcome.conflict_type}</strong></span>
                    </div>
                    <p style="margin-top:0.65rem; color:#E2E8F0;">{outcome.explanation}</p>
                    <hr style="border-color:#263248;">
                    <div style="font-size:0.88rem; color:#CBD5E1;">
                        <strong>Extracted Triple:</strong> Entity=<code>{ext.entity}</code> | Attribute=<code>{ext.attribute}</code> | Value=<code>{ext.value}</code> | Context=<code>{ext.context}</code>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            with st.expander("View Decision Rule Trace"):
                for step in outcome.rule_trace:
                    st.write(f"- {step}")
        except ValidationError as err:
            st.error(f"Validation Error: {err}")

    if commit_clicked:
        try:
            with get_session() as session:
                result = MemoryManager.ingest_memory(
                    session=session,
                    raw_content=raw_content,
                    source_name=source_name,
                    source_type=source_type,
                    reliability=reliability,
                    is_verified=is_verified,
                    entity_name=entity_hint or None,
                    attribute=attr_hint or None,
                    value=val_hint or None,
                    context=ctx_hint or None,
                    event_timestamp=event_ts,
                    tags=tags_list,
                )
            st.success(f"Memory processed with decision: {result.decision} ({result.sub_decision})")
            st.markdown(
                f"""
                <div class="mm-card">
                    <div>{badge_html(result.decision)} <strong style="margin-left:8px;">{result.sub_decision}</strong></div>
                    <p style="margin-top:0.6rem; color:#F1F5F9;">{result.explanation}</p>
                    <div style="font-size:0.86rem; color:#94A3B8;">
                        Entity: <code>{result.extracted.entity}</code> |
                        Attribute: <code>{result.extracted.attribute}</code> |
                        Value: <code>{result.extracted.value}</code> |
                        Context: <code>{result.extracted.context}</code> |
                        Confidence: <strong>{result.incoming_confidence:.2f}</strong>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if result.affected_memory and result.stored_memory:
                c1, c2 = st.columns(2)
                with c1:
                    st.markdown("**Affected Existing Memory**")
                    st.json(result.affected_memory)
                with c2:
                    st.markdown("**Incoming / Stored Memory**")
                    st.json(result.stored_memory)
            with st.expander("Decision Rule Trace", expanded=True):
                for step in result.rule_trace:
                    st.write(f"- {step}")
        except ValidationError as err:
            st.error(f"Validation Error: {err}")


if __name__ == "__main__":
    render()
