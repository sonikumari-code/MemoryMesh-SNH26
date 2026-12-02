"""Page 3: Conflict Detection — Inspect detected contradictions, duplicates, and override resolutions."""

from __future__ import annotations

import streamlit as st
from sqlalchemy import select

from core.memory_manager import MemoryManager
from database.db import get_session
from database.models import ConflictRecord, Memory
from utils.ui_theme import badge_html, render_page_header


def render() -> None:
    render_page_header(
        "Contradiction & Conflict Engine",
        "Inspect semantic contradictions, temporal supersessions, context divergences, duplicates, and manual overrides.",
    )

    with get_session() as session:
        conflicts = list(
            session.scalars(select(ConflictRecord).order_by(ConflictRecord.id.desc())).all()
        )
        mem_map = {m.id: m.to_dict() for m in session.scalars(select(Memory)).all()}

    if not conflicts:
        st.info("No conflicts or duplicate checks recorded yet. Add conflicting memories or run the Demo scenarios.")
        return

    # KPI bar
    pending = sum(1 for c in conflicts if c.resolution_status == "PENDING_REVIEW")
    auto_res = sum(1 for c in conflicts if c.resolution_status == "AUTO_RESOLVED")
    dups = sum(1 for c in conflicts if c.conflict_type == "DUPLICATE")
    rejected = sum(1 for c in conflicts if c.resolution_decision == "REJECT" and c.conflict_type != "DUPLICATE")

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Conflict Events", len(conflicts))
    k2.metric("Auto-Resolved", auto_res)
    k3.metric("Pending Human Review", pending)
    k4.metric("Duplicates / Rejected", f"{dups} / {rejected}")

    # Filters
    f1, f2, f3 = st.columns(3)
    with f1:
        type_filter = st.selectbox(
            "Conflict Type",
            ["All"] + sorted({c.conflict_type for c in conflicts}),
        )
    with f2:
        status_filter = st.selectbox(
            "Resolution Status",
            ["All"] + sorted({c.resolution_status for c in conflicts}),
        )
    with f3:
        dec_filter = st.selectbox(
            "Resolution Decision",
            ["All"] + sorted({c.resolution_decision for c in conflicts}),
        )

    filtered = [
        c
        for c in conflicts
        if (type_filter == "All" or c.conflict_type == type_filter)
        and (status_filter == "All" or c.resolution_status == status_filter)
        and (dec_filter == "All" or c.resolution_decision == dec_filter)
    ]

    st.caption(f"Showing {len(filtered)} of {len(conflicts)} conflict records.")

    for c in filtered:
        existing = mem_map.get(c.existing_memory_id)
        incoming = mem_map.get(c.incoming_memory_id) if c.incoming_memory_id else None

        with st.container():
            st.markdown(
                f"""
                <div class="mm-card">
                    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                        <div>
                            <strong style="color:#F8FAFC;">Conflict #{c.id}</strong>
                            &nbsp;{badge_html(c.resolution_decision)}
                            &nbsp;<span class="mm-badge" style="background:#33415555; color:#E2E8F0;">{c.conflict_type}</span>
                            &nbsp;<span class="mm-badge" style="background:#1E293B; color:#94A3B8;">{c.resolution_status}</span>
                        </div>
                        <span style="color:#94A3B8; font-size:0.82rem;">Severity: {c.severity} | Similarity: {c.similarity_score:.2f}</span>
                    </div>
                    <p style="margin:0.65rem 0 0 0; color:#CBD5E1;">{c.explanation}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            col_a, col_b = st.columns(2)
            with col_a:
                if existing:
                    st.markdown(
                        f"**Existing Memory #{existing['id']}** `{existing['status']}` — "
                        f"**{existing['entity_name']}** · `{existing['attribute']} = {existing['value']}` "
                        f"(ctx: `{existing['context']}`, rel: `{existing['reliability']}`, conf: `{existing['confidence']}`)"
                    )
            with col_b:
                if incoming:
                    st.markdown(
                        f"**Incoming Memory #{incoming['id']}** `{incoming['status']}` — "
                        f"**{incoming['entity_name']}** · `{incoming['attribute']} = {incoming['value']}` "
                        f"(ctx: `{incoming['context']}`, rel: `{incoming['reliability']}`, conf: `{incoming['confidence']}`)"
                    )
                else:
                    st.markdown("**Incoming Claim:** *Duplicate rejected before creating redundant row.*")

            with st.expander(f"Manual Override / Review for Conflict #{c.id}"):
                oc1, oc2, oc3 = st.columns([1.2, 2.0, 1.0])
                with oc1:
                    chosen = st.selectbox(
                        "Override Decision",
                        ["REPLACE", "MODIFY", "COEXIST", "REJECT"],
                        index=["REPLACE", "MODIFY", "COEXIST", "REJECT"].index(
                            c.resolution_decision if c.resolution_decision in {"REPLACE", "MODIFY", "COEXIST", "REJECT"} else "COEXIST"
                        ),
                        key=f"override_dec_{c.id}",
                    )
                with oc2:
                    notes = st.text_input(
                        "Reviewer Justification",
                        placeholder="Optional resolution note...",
                        key=f"override_note_{c.id}",
                    )
                with oc3:
                    st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
                    if st.button("Apply Resolution", key=f"apply_res_{c.id}", use_container_width=True):
                        with get_session() as session:
                            MemoryManager.resolve_conflict_manually(
                                session=session,
                                conflict_id=c.id,
                                chosen_decision=chosen,
                                notes=notes,
                            )
                        st.success(f"Conflict #{c.id} manually resolved as {chosen}.")
                        st.rerun()


if __name__ == "__main__":
    render()
