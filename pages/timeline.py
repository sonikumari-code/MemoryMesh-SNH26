"""Page 6: Timeline — Temporal evolution and point-in-time historical state reconstruction."""

from __future__ import annotations

from datetime import datetime, time

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import select

from config import STATUS_COLORS
from core.temporal_engine import TemporalEngine
from database.db import get_session
from database.models import Memory
from utils.ui_theme import badge_html, plotly_dark_layout, render_page_header


def render() -> None:
    render_page_header(
        "Temporal Reasoning & Timeline",
        "Track how facts evolve over time and reconstruct exact AI knowledge state at any historical timestamp.",
    )

    with get_session() as session:
        all_memories = list(session.scalars(select(Memory).order_by(Memory.event_timestamp.asc())).all())
        entities = sorted({m.entity_name for m in all_memories})
        contexts = sorted({m.context for m in all_memories})

    if not all_memories:
        st.info("No temporal records yet. Load the sample dataset or run Demo scenarios.")
        return

    f1, f2, f3 = st.columns([1.2, 1.2, 1.0])
    with f1:
        entity_filter = st.selectbox("Entity", ["All"] + entities)
    with f2:
        context_filter = st.selectbox("Context", ["All"] + contexts)
    with f3:
        include_rejected = st.checkbox("Include Rejected Claims", value=True)

    with get_session() as session:
        events = TemporalEngine.get_timeline_events(
            session=session,
            entity_name=entity_filter,
            context=context_filter,
            include_rejected=include_rejected,
        )

    if events:
        now = datetime.now()
        tl_rows = []
        for ev in events:
            start = ev["valid_from"] or ev["event_timestamp"]
            end = ev["valid_to"] or now
            if end <= start:
                end = start.replace(second=min(59, start.second + 1))
            tl_rows.append(
                {
                    "Label": f"#{ev['memory_id']} {ev['entity']} ({ev['context']})",
                    "Value": f"{ev['attribute']} = {ev['value']}",
                    "Start": start,
                    "Finish": end,
                    "Status": ev["status"],
                    "Confidence": ev["confidence"],
                    "Source": ev["source"],
                }
            )
        tl_df = pd.DataFrame(tl_rows)
        fig = px.timeline(
            tl_df,
            x_start="Start",
            x_end="Finish",
            y="Label",
            color="Status",
            hover_data=["Value", "Confidence", "Source"],
            color_discrete_map=STATUS_COLORS,
        )
        fig.update_yaxes(autorange="reversed")
        st.plotly_chart(
            plotly_dark_layout(fig, "Memory Validity Intervals Over Time", height=380),
            use_container_width=True,
        )

    st.divider()
    st.subheader("Point-in-Time Historical State Reconstruction")
    st.caption(
        "Pick any past date & time to verify what MemoryMesh knew at that exact moment (even if later superseded)."
    )

    min_dt = min(m.event_timestamp for m in all_memories)
    max_dt = max(m.event_timestamp for m in all_memories)

    pt1, pt2, pt3 = st.columns([1.2, 1.2, 1.6])
    with pt1:
        target_date = st.date_input("Query Date", value=max_dt.date(), min_value=min_dt.date())
    with pt2:
        target_time = st.time_input("Query Time", value=time(23, 59, 0))
    with pt3:
        st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
        run_pit = st.button("Reconstruct Knowledge at Timestamp", type="primary", use_container_width=True)

    target_dt = datetime.combine(target_date, target_time)
    if run_pit or True:
        with get_session() as session:
            snapshot = TemporalEngine.get_memories_at_timestamp(
                session=session,
                target_time=target_dt,
                entity_name=None if entity_filter == "All" else entity_filter,
                context=None if context_filter == "All" else context_filter,
            )
        st.markdown(f"**Snapshot valid at `{target_dt.strftime('%Y-%m-%d %H:%M:%S')}` — {len(snapshot)} valid memories**")
        if snapshot:
            snap_df = pd.DataFrame(
                [
                    {
                        "ID": m.id,
                        "Entity": m.entity_name,
                        "Attribute": m.attribute,
                        "Value": m.value,
                        "Context": m.context,
                        "Status Now": m.status,
                        "Confidence": round(m.confidence, 3),
                        "Valid From": m.valid_from.strftime("%Y-%m-%d %H:%M"),
                        "Valid To": m.valid_to.strftime("%Y-%m-%d %H:%M") if m.valid_to else "Present",
                    }
                    for m in snapshot
                ]
            )
            st.dataframe(snap_df, use_container_width=True, hide_index=True)
        else:
            st.warning("No memories were valid at the selected timestamp.")

    st.subheader("Chronological Memory Event Feed")
    for ev in reversed(events):
        v_to = ev["valid_to"].strftime("%Y-%m-%d %H:%M") if ev["valid_to"] else "Present"
        st.markdown(
            f"""
            <div class="mm-card">
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <div>{badge_html(ev['status'])} <strong style="margin-left:6px;">#{ev['memory_id']} (v{ev['version']}) — {ev['entity']}</strong> · <code>{ev['attribute']} = {ev['value']}</code></div>
                    <span style="color:#94A3B8; font-size:0.8rem;">{ev['valid_from'].strftime('%Y-%m-%d %H:%M')} → {v_to}</span>
                </div>
                <p style="margin:0.4rem 0 0 0; color:#CBD5E1; font-size:0.88rem;">{ev['raw_content']} (Source: {ev['source']}, Context: {ev['context']})</p>
            </div>
            """,
            unsafe_allow_html=True,
        )


if __name__ == "__main__":
    render()
