"""Page 1: Dashboard — High-level KPIs, decision analytics, confidence trends, and quick controls."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import select

from config import DECISION_COLORS, STATUS_COLORS
from core.provenance import ProvenanceTracker
from database.db import get_session, reset_db
from database.models import ConflictRecord, DecisionLog, Entity, Memory
from utils.ui_theme import badge_html, plotly_dark_layout, render_page_header, seed_sample_dataset


def render() -> None:
    render_page_header(
        "MemoryMesh Command Center",
        "Conflict-aware long-term AI memory analytics, source trust telemetry, and decision distribution.",
    )

    with get_session() as session:
        memories = list(session.scalars(select(Memory)).all())
        decisions = list(session.scalars(select(DecisionLog).order_by(DecisionLog.id.desc())).all())
        conflicts = list(session.scalars(select(ConflictRecord)).all())
        entities = list(session.scalars(select(Entity)).all())
        sources = ProvenanceTracker.list_sources(session)

    total_mem = len(memories)
    active_mem = sum(1 for m in memories if m.is_current and m.status == "ACTIVE")
    historical_mem = sum(1 for m in memories if m.status in {"SUPERSEDED", "MODIFIED"})
    rejected_mem = sum(1 for m in memories if m.status == "REJECTED")
    avg_conf = round(sum(m.confidence for m in memories) / total_mem, 2) if total_mem else 0.0
    pending_conflicts = sum(1 for c in conflicts if c.resolution_status == "PENDING_REVIEW")

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Active Memories", active_mem, f"{total_mem} total stored")
    c2.metric("Historical Versions", historical_mem, "Never deleted")
    c3.metric("Conflicts / Checks", len(conflicts), f"{pending_conflicts} pending review")
    c4.metric("Rejected Claims", rejected_mem, "Blocked safely")
    c5.metric("Avg Confidence", f"{avg_conf:.2f}", f"{len(entities)} entities | {len(sources)} sources")

    st.markdown("<div style='height: 10px'></div>", unsafe_allow_html=True)

    # Quick Workspace Actions
    act_col1, act_col2, act_col3 = st.columns([1.4, 1.4, 3.2])
    with act_col1:
        if st.button("Load Sample Dataset", use_container_width=True, type="primary"):
            count = seed_sample_dataset(reset_existing=True)
            st.success(f"Loaded {count} curated sample memories.")
            st.rerun()
    with act_col2:
        if st.button("Clear / Reset Database", use_container_width=True):
            reset_db()
            st.warning("Database cleared. Ready for fresh ingestion or demo.")
            st.rerun()
    with act_col3:
        st.caption(
            "Tip: Head to **Demo / Simulation** to run all 5 hackathon scenarios through the live decision engine, "
            "or **Add New Memory** to test custom claims."
        )

    if total_mem == 0:
        st.info(
            "The memory store is currently empty. Click **Load Sample Dataset** above or visit **Demo / Simulation** "
            "to populate MemoryMesh with conflict-aware memories."
        )
        return

    # Charts row
    col_left, col_right = st.columns(2)

    with col_left:
        if decisions:
            dec_df = pd.DataFrame([{"Decision": d.decision} for d in decisions])
            dec_counts = dec_df["Decision"].value_counts().reset_index()
            dec_counts.columns = ["Decision", "Count"]
            fig_dec = px.pie(
                dec_counts,
                names="Decision",
                values="Count",
                hole=0.52,
                color="Decision",
                color_discrete_map=DECISION_COLORS,
            )
            fig_dec.update_traces(textposition="inside", textinfo="label+value")
            st.plotly_chart(
                plotly_dark_layout(fig_dec, "Engine Decision Distribution", height=330),
                use_container_width=True,
            )

    with col_right:
        status_df = pd.DataFrame([{"Status": m.status} for m in memories])
        status_counts = status_df["Status"].value_counts().reset_index()
        status_counts.columns = ["Status", "Count"]
        fig_stat = px.bar(
            status_counts,
            x="Status",
            y="Count",
            color="Status",
            color_discrete_map=STATUS_COLORS,
            text="Count",
        )
        fig_stat.update_traces(textposition="outside")
        st.plotly_chart(
            plotly_dark_layout(fig_stat, "Memory Lifecycle Status Breakdown", height=330),
            use_container_width=True,
        )

    # Confidence vs Reliability scatter
    mem_df = pd.DataFrame(
        [
            {
                "ID": f"#{m.id}",
                "Entity": m.entity_name,
                "Attribute": m.attribute,
                "Value": m.value,
                "Context": m.context,
                "Status": m.status,
                "Confidence": round(m.confidence, 3),
                "Reliability": round(m.reliability, 3),
                "Corroborations": m.corroboration_count,
            }
            for m in memories
        ]
    )
    fig_scatter = px.scatter(
        mem_df,
        x="Reliability",
        y="Confidence",
        color="Status",
        size="Corroborations",
        hover_data=["ID", "Entity", "Attribute", "Value", "Context"],
        color_discrete_map=STATUS_COLORS,
    )
    st.plotly_chart(
        plotly_dark_layout(fig_scatter, "Memory Confidence vs. Source Reliability", height=340),
        use_container_width=True,
    )

    # Recent Decisions & Source Leaderboard
    low_left, low_right = st.columns([1.4, 1.0])
    with low_left:
        st.subheader("Recent Engine Decisions")
        for d in decisions[:6]:
            st.markdown(
                f"""
                <div class="mm-card">
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                        <div>{badge_html(d.decision)} <strong style="margin-left:6px; color:#E2E8F0;">{d.sub_decision}</strong></div>
                        <span style="color:#94A3B8; font-size:0.8rem;">Log #{d.id} | SemSim {d.semantic_similarity:.2f}</span>
                    </div>
                    <p style="margin:0.5rem 0 0 0; color:#CBD5E1; font-size:0.9rem;">{d.explanation}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with low_right:
        st.subheader("Source Trust Scorecard")
        if sources:
            src_df = pd.DataFrame(
                [
                    {
                        "Source": s["name"],
                        "Reliability": s["dynamic_reliability"],
                        "Verified": "Yes" if s["is_verified"] else "No",
                        "Accepted": s["accepted_claims"],
                        "Rejected": s["rejected_claims"],
                    }
                    for s in sources
                ]
            )
            st.dataframe(src_df, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    render()
