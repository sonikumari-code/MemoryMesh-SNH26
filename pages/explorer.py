"""Page 5: Memory Explorer — Context-aware semantic retrieval and lineage browser."""

from __future__ import annotations

from datetime import datetime, time

import pandas as pd
import streamlit as st
from sqlalchemy import select

from core.provenance import ProvenanceTracker
from core.retrieval_engine import RetrievalEngine
from database.db import get_session
from database.models import Memory
from utils.ui_theme import badge_html, render_page_header


def render() -> None:
    render_page_header(
        "Context-Aware Memory Explorer",
        "Query long-term memory using hybrid TF-IDF semantics, context boosting, confidence weighting, and historical time-travel.",
    )

    with get_session() as session:
        all_memories = list(session.scalars(select(Memory).order_by(Memory.id.desc())).all())
        entities = sorted({m.entity_name for m in all_memories})
        contexts = sorted({m.context for m in all_memories})

    if not all_memories:
        st.info("No memories available yet. Load the sample dataset or run Demo scenarios.")
        return

    st.subheader("Context-Aware Semantic Retrieval")
    q_col1, q_col2, q_col3 = st.columns([2.2, 1.0, 1.0])
    with q_col1:
        query = st.text_input(
            "Search Query",
            placeholder="e.g., What Python version does Server A run?",
        )
    with q_col2:
        ctx_choice = st.selectbox("Target Context", ["All"] + contexts)
    with q_col3:
        ent_choice = st.selectbox("Entity Filter", ["All"] + entities)

    opt1, opt2, opt3, opt4 = st.columns(4)
    with opt1:
        include_hist = st.checkbox("Include Superseded / Modified", value=False)
    with opt2:
        include_rej = st.checkbox("Include Rejected Claims", value=False)
    with opt3:
        use_as_of = st.checkbox("Enable Historical As-Of Query", value=False)
    with opt4:
        top_k = st.slider("Max Results", min_value=3, max_value=25, value=10)

    as_of_dt = None
    if use_as_of:
        st.caption(
            "Point-in-time mode reconstructs all memories valid at the selected date & time "
            "(including records later superseded or modified)."
        )
        dt1, dt2 = st.columns(2)
        with dt1:
            as_of_date = st.date_input("As-Of Date", value=datetime.now().date())
        with dt2:
            as_of_time = st.time_input("As-Of Time", value=time(23, 59, 0))
        as_of_dt = datetime.combine(as_of_date, as_of_time)

    with get_session() as session:
        results = RetrievalEngine.search(
            session=session,
            query=query,
            context=ctx_choice if ctx_choice != "All" else None,
            entity_filter=ent_choice if ent_choice != "All" else None,
            as_of_time=as_of_dt,
            include_historical=include_hist,
            include_rejected=include_rej,
            top_k=top_k,
        )
        rendered_results = [
            (res, res.memory.source.name if res.memory.source else "Unknown")
            for res in results
        ]

    st.markdown(f"**{len(rendered_results)} Ranked Retrieval Results**")
    for rank, (res, src_name) in enumerate(rendered_results, start=1):
        m = res.memory
        st.markdown(
            f"""
            <div class="mm-card">
                <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap;">
                    <div>
                        <strong style="color:#06B6D4;">#{rank}</strong>
                        &nbsp;{badge_html(m.status)}
                        &nbsp;<strong style="color:#F8FAFC; margin-left:6px;">{m.entity_name}</strong>
                        · <code>{m.attribute}</code> = <strong style="color:#10B981;">{m.value}</strong>
                        &nbsp;<span class="mm-badge" style="background:#1E293B; color:#93C5FD;">ctx: {m.context}</span>
                    </div>
                    <span style="color:#CBD5E1; font-size:0.84rem;">Score: <strong>{res.total_score:.3f}</strong> | Conf: <strong>{m.confidence:.2f}</strong></span>
                </div>
                <p style="margin:0.5rem 0 0.25rem 0; color:#E2E8F0;">{m.raw_content}</p>
                <div style="font-size:0.8rem; color:#94A3B8;">
                    Memory #{m.id} (v{m.version}) | Source: {src_name} | Ranking: {res.match_reason}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.divider()
    st.subheader("Complete Memory Table & Lineage Inspector")
    table_df = pd.DataFrame(
        [
            {
                "ID": m.id,
                "Entity": m.entity_name,
                "Attribute": m.attribute,
                "Value": m.value,
                "Context": m.context,
                "Status": m.status,
                "Current": m.is_current,
                "Confidence": round(m.confidence, 3),
                "Reliability": round(m.reliability, 3),
                "Corroborations": m.corroboration_count,
                "Valid From": m.valid_from.strftime("%Y-%m-%d %H:%M") if m.valid_from else "",
                "Valid To": m.valid_to.strftime("%Y-%m-%d %H:%M") if m.valid_to else "Present",
            }
            for m in all_memories
        ]
    )
    st.dataframe(table_df, use_container_width=True, hide_index=True)

    selected_id = st.selectbox(
        "Inspect Provenance & Lineage for Memory ID",
        options=[m.id for m in all_memories],
    )
    if selected_id:
        with get_session() as session:
            lineage = ProvenanceTracker.get_memory_lineage(session, int(selected_id))
        lc1, lc2 = st.columns(2)
        with lc1:
            st.markdown("**Provenance Events**")
            st.json(lineage["provenance"])
        with lc2:
            st.markdown("**Relationship Links**")
            st.json({"outgoing": lineage["outgoing"], "incoming": lineage["incoming"]})


if __name__ == "__main__":
    render()
