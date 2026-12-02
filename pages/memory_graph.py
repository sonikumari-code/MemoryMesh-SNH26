"""Page 4: Memory Graph — Interactive NetworkX + PyVis knowledge graph exploration."""

from __future__ import annotations

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from sqlalchemy import select

from database.db import get_session
from database.models import Memory, Relationship
from graph.memory_graph import MemoryGraphBuilder
from utils.ui_theme import render_page_header


def render() -> None:
    render_page_header(
        "Interactive Memory Graph",
        "Explore entities, active & historical memories, sources, and conflict relationships in an interactive dark-mode graph.",
    )

    with get_session() as session:
        all_memories = list(session.scalars(select(Memory)).all())
        entities = sorted({m.entity_name for m in all_memories})
        contexts = sorted({m.context for m in all_memories})

    if not all_memories:
        st.info("No memories in the graph yet. Load the sample dataset on the Dashboard or run Demo scenarios.")
        return

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        entity_filter = st.selectbox("Filter by Entity", ["All"] + entities)
    with c2:
        context_filter = st.selectbox("Filter by Context", ["All"] + contexts)
    with c3:
        include_sources = st.checkbox("Show Source Nodes", value=True)
    with c4:
        include_rejected = st.checkbox("Show Rejected Claims", value=True)

    with get_session() as session:
        nx_graph = MemoryGraphBuilder.build_networkx_graph(
            session=session,
            include_sources=include_sources,
            include_rejected=include_rejected,
            entity_filter=entity_filter,
            context_filter=context_filter,
        )
        metrics = MemoryGraphBuilder.compute_graph_metrics(nx_graph)
        html_graph = MemoryGraphBuilder.render_pyvis_html(nx_graph, height="580px")
        relationships = list(session.scalars(select(Relationship).order_by(Relationship.id.desc())).all())

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Graph Nodes", metrics["total_nodes"])
    m2.metric("Graph Edges", metrics["total_edges"])
    m3.metric("Entity Hubs", metrics["entity_count"])
    m4.metric("Connected Clusters", metrics["connected_components"])
    m5.metric("Contradiction Links", metrics["contradiction_edges"])

    st.markdown(
        """
        <div style="display:flex; gap:14px; flex-wrap:wrap; font-size:0.83rem; color:#CBD5E1; margin: 4px 0 10px 0;">
            <span>◆ <strong style="color:#6366F1;">Indigo Diamond:</strong> Entity</span>
            <span>● <strong style="color:#10B981;">Green Dot:</strong> ACTIVE Memory</span>
            <span>● <strong style="color:#64748B;">Slate Dot:</strong> SUPERSEDED</span>
            <span>● <strong style="color:#A855F7;">Purple Dot:</strong> MODIFIED</span>
            <span>● <strong style="color:#EF4444;">Red Dot:</strong> REJECTED</span>
            <span>▲ <strong style="color:#0EA5E9;">Cyan Triangle:</strong> Verified Source</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    components.html(html_graph, height=600, scrolling=True)

    with st.expander("Relationship Edges & Hub Analytics", expanded=False):
        left, right = st.columns([1.6, 1.0])
        with left:
            if relationships:
                rel_df = pd.DataFrame(
                    [
                        {
                            "ID": r.id,
                            "From Memory": f"#{r.source_memory_id}",
                            "Relationship": r.relationship_type,
                            "To Memory": f"#{r.target_memory_id}",
                            "Confidence": round(r.confidence, 2),
                            "Explanation": r.explanation,
                        }
                        for r in relationships
                    ]
                )
                st.dataframe(rel_df, use_container_width=True, hide_index=True)
            else:
                st.write("No memory-to-memory relationships yet.")
        with right:
            st.markdown("**Most Connected Entities**")
            if metrics["top_entities"]:
                st.dataframe(pd.DataFrame(metrics["top_entities"]), use_container_width=True, hide_index=True)


if __name__ == "__main__":
    render()
