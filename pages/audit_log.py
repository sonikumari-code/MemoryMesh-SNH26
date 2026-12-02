"""Page 7: Audit Log — Immutable decision logs, provenance events, and exportable compliance reports."""

from __future__ import annotations

import html
import json

import pandas as pd
import streamlit as st
from sqlalchemy import select

from core.provenance import ProvenanceTracker
from database.db import get_session
from database.models import DecisionLog, ProvenanceRecord
from utils.ui_theme import badge_html, render_page_header


def render() -> None:
    render_page_header(
        "Decision Audit Log & Provenance Ledger",
        "Complete immutable history of every engine decision, rule trace, confidence transition, and source attribution.",
    )

    with get_session() as session:
        logs = list(session.scalars(select(DecisionLog).order_by(DecisionLog.id.desc())).all())
        prov_rows = list(
            session.scalars(select(ProvenanceRecord).order_by(ProvenanceRecord.id.desc())).all()
        )
        sources = ProvenanceTracker.list_sources(session)

    if not logs and not prov_rows:
        st.info("Audit log is empty. Ingest memories or run the Demo scenarios to generate audit records.")
        return

    tab1, tab2, tab3 = st.tabs(["Decision Log", "Provenance Events", "Source Registry"])

    with tab1:
        decisions_available = ["All"] + sorted({l.decision for l in logs})
        dec_filter = st.selectbox("Filter by Decision Type", decisions_available)
        filtered_logs = [l for l in logs if dec_filter == "All" or l.decision == dec_filter]

        dl_dicts = [l.to_dict() for l in filtered_logs]
        c_dl1, c_dl2 = st.columns(2)
        with c_dl1:
            st.download_button(
                "Export Decision Log (JSON)",
                data=json.dumps(dl_dicts, indent=2),
                file_name="memorymesh_decision_log.json",
                mime="application/json",
                use_container_width=True,
            )
        with c_dl2:
            if dl_dicts:
                csv_bytes = pd.DataFrame(dl_dicts).to_csv(index=False).encode("utf-8")
                st.download_button(
                    "Export Decision Log (CSV)",
                    data=csv_bytes,
                    file_name="memorymesh_decision_log.csv",
                    mime="text/csv",
                    use_container_width=True,
                )

        for idx, l in enumerate(filtered_logs):
            trace = l.get_rule_trace()
            trace_available = l.has_rule_trace()
            parsed = l.get_parsed_rule_trace()
            selected_rule = parsed.get("Selected Rule")

            if trace_available:
                trace_pill = (
                    '<span class="mm-badge" style="background:#10B98122; color:#10B981; '
                    'border-color:#10B98155;">Rule Trace Recorded</span>'
                )
            else:
                trace_pill = (
                    '<span class="mm-badge" style="background:#64748B22; color:#94A3B8; '
                    'border-color:#64748B55;">Historical Trace Unavailable</span>'
                )

            rule_summary_html = (
                f' | Selected Rule: <code>{html.escape(selected_rule)}</code>'
                if selected_rule
                else ""
            )

            st.markdown(
                f"""
                <div class="mm-card">
                    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                        <div>
                            <strong>Log #{l.id}</strong> &nbsp;{badge_html(l.decision)}
                            &nbsp;<span style="color:#CBD5E1; font-weight:600;">{html.escape(l.sub_decision)}</span>
                            &nbsp;{trace_pill}
                        </div>
                        <span style="color:#94A3B8; font-size:0.8rem;">
                            EntityMatch: {l.entity_match_score:.2f} | AttrMatch: {l.attribute_match_score:.2f} |
                            CtxMatch: {l.context_match_score:.2f} | SemSim: {l.semantic_similarity:.2f}
                        </span>
                    </div>
                    <div style="margin-top:0.45rem; font-size:0.83rem; color:#93C5FD;">
                        Confidence: <strong>{l.confidence_before:.2f} &rarr; {l.confidence_after:.2f}</strong>
                        &nbsp;|&nbsp; Reliability: <strong>{l.reliability_score:.2f}</strong>{rule_summary_html}
                    </div>
                    <p style="margin:0.5rem 0 0 0; color:#E2E8F0; font-size:0.9rem;">{html.escape(l.explanation)}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if trace_available:
                with st.expander(
                    f"Rule Trace for Log #{l.id} ({len(trace)} step{'s' if len(trace) != 1 else ''})",
                    expanded=(idx == 0),
                ):
                    if parsed:
                        for label in (
                            "Selected Rule",
                            "Matched Conditions",
                            "Confidence Factors",
                            "Decision Reason",
                            "Final Decision",
                        ):
                            if label in parsed:
                                st.markdown(f"**{label}:** {parsed[label]}")
                        extra_steps = [
                            s
                            for s in trace
                            if not any(s.startswith(f"{k}:") for k in parsed)
                        ]
                        for step_num, step in enumerate(extra_steps, start=1):
                            st.markdown(f"**Step {step_num}:** {step}")
                    else:
                        for step_num, step in enumerate(trace, start=1):
                            st.markdown(f"**Step {step_num}:** {step}")
            else:
                with st.expander(f"Rule Trace for Log #{l.id} (Unavailable)", expanded=False):
                    st.caption(
                        "Historical rule trace unavailable: original rule evaluation details were not recorded when this log was created."
                    )

    with tab2:
        if prov_rows:
            prov_df = pd.DataFrame([p.to_dict() for p in prov_rows])
            st.dataframe(prov_df, use_container_width=True, hide_index=True)

    with tab3:
        if sources:
            src_df = pd.DataFrame(sources)
            st.dataframe(src_df, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    render()
