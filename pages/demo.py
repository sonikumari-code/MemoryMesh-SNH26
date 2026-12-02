"""Page 8: Demo / Simulation — Live execution of the 5 mandatory hackathon scenarios."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

from config import SAMPLE_DATA_PATH
from core.memory_manager import MemoryManager
from database.db import build_session_factory, get_session, reset_db
from utils.ui_theme import badge_html, render_page_header, seed_sample_dataset


def _load_scenarios() -> List[Dict[str, Any]]:
    path = Path(SAMPLE_DATA_PATH)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("demo_scenarios", [])


def _run_scenario_isolated(scenario: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Run a scenario through the real MemoryManager in a fresh in-memory SQLite DB."""
    engine, factory = build_session_factory()
    step_outputs: List[Dict[str, Any]] = []
    try:
        with get_session(factory) as session:
            for idx, step in enumerate(scenario["steps"], start=1):
                res = MemoryManager.ingest_memory(
                    session=session,
                    raw_content=step["raw_content"],
                    source_name=step["source_name"],
                    source_type=step["source_type"],
                    reliability=step.get("reliability"),
                    is_verified=step.get("is_verified"),
                    event_timestamp=step.get("event_timestamp"),
                )
                step_outputs.append(
                    {
                        "step": idx,
                        "raw_content": step["raw_content"],
                        "source": step["source_name"],
                        "decision": res.decision,
                        "sub_decision": res.sub_decision,
                        "is_duplicate": res.is_duplicate,
                        "conflict_type": res.conflict_type,
                        "confidence": res.incoming_confidence,
                        "explanation": res.explanation,
                        "rule_trace": res.rule_trace,
                        "extracted": {
                            "entity": res.extracted.entity,
                            "attribute": res.extracted.attribute,
                            "value": res.extracted.value,
                            "context": res.extracted.context,
                        },
                    }
                )
    finally:
        engine.dispose()
    return step_outputs


def _run_into_live_db(scenario: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Run a scenario directly into the persistent workspace SQLite database."""
    step_outputs: List[Dict[str, Any]] = []
    with get_session() as session:
        for idx, step in enumerate(scenario["steps"], start=1):
            res = MemoryManager.ingest_memory(
                session=session,
                raw_content=step["raw_content"],
                source_name=step["source_name"],
                source_type=step["source_type"],
                reliability=step.get("reliability"),
                is_verified=step.get("is_verified"),
                event_timestamp=step.get("event_timestamp"),
            )
            step_outputs.append(
                {
                    "step": idx,
                    "raw_content": step["raw_content"],
                    "source": step["source_name"],
                    "decision": res.decision,
                    "sub_decision": res.sub_decision,
                    "is_duplicate": res.is_duplicate,
                    "conflict_type": res.conflict_type,
                    "confidence": res.incoming_confidence,
                    "explanation": res.explanation,
                    "rule_trace": res.rule_trace,
                    "extracted": {
                        "entity": res.extracted.entity,
                        "attribute": res.extracted.attribute,
                        "value": res.extracted.value,
                        "context": res.extracted.context,
                    },
                }
            )
    return step_outputs


def _verify_expected(scenario: Dict[str, Any], outputs: List[Dict[str, Any]]) -> bool:
    final = outputs[-1]
    expected = scenario["expected_outcome"]
    if expected == "DUPLICATE":
        return bool(final["is_duplicate"])
    return final["decision"] == expected


def render() -> None:
    render_page_header(
        "Hackathon Demo & Conflict Simulation",
        "Execute all five mandatory scenarios live through the real MemoryMesh engines—zero hardcoded outcomes.",
    )

    scenarios = _load_scenarios()
    if not scenarios:
        st.error("Could not find sample scenarios in data/sample_memories.json.")
        return

    mode_col1, mode_col2, mode_col3 = st.columns([1.6, 1.4, 1.4])
    with mode_col1:
        exec_mode = st.radio(
            "Execution Mode",
            ["Isolated Simulation (Clean Sandbox DB)", "Commit to Workspace SQLite DB"],
            horizontal=False,
        )
    with mode_col2:
        st.markdown("<div style='height:22px'></div>", unsafe_allow_html=True)
        run_all = st.button("Run All 5 Scenarios Now", type="primary", use_container_width=True)
    with mode_col3:
        st.markdown("<div style='height:22px'></div>", unsafe_allow_html=True)
        seed_and_run = st.button("Reset DB + Load Sample + Run Scenarios", use_container_width=True)

    if seed_and_run:
        reset_db()
        seed_sample_dataset(reset_existing=True)
        results_map = {}
        for sc in scenarios:
            # Reset Server A specific clean demo chain? No, sample_memories uses Auth Service, Payment API, Cache Node, ML Gateway, Gateway Proxy so Server A scenarios stay clean!
            results_map[sc["id"]] = _run_into_live_db(sc)
        st.session_state["demo_results"] = results_map
        st.success(
            "Baseline dataset loaded and all 5 scenarios committed to SQLite! Check Memory Graph, Conflicts, Timeline, and Audit Log."
        )

    if run_all:
        results_map = {}
        if exec_mode.startswith("Commit"):
            reset_db()
        for sc in scenarios:
            if exec_mode.startswith("Isolated"):
                results_map[sc["id"]] = _run_scenario_isolated(sc)
            else:
                results_map[sc["id"]] = _run_into_live_db(sc)
        st.session_state["demo_results"] = results_map
        st.success("Executed all 5 scenarios through the live Decision & Conflict Engines.")

    if "demo_results" not in st.session_state:
        st.session_state["demo_results"] = {}

    for sc in scenarios:
        with st.container():
            hc1, hc2 = st.columns([3.5, 1.0])
            with hc1:
                st.markdown(
                    f"""
                    <div class="mm-card">
                        <div style="display:flex; justify-content:space-between; align-items:center;">
                            <strong style="font-size:1.05rem; color:#F8FAFC;">{sc['title']}</strong>
                            <span class="mm-badge" style="background:#06B6D422; color:#06B6D4;">Expected: {sc['expected_outcome']}</span>
                        </div>
                        <p style="margin:0.4rem 0 0 0; color:#CBD5E1; font-size:0.9rem;">{sc['description']}</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with hc2:
                st.markdown("<div style='height:18px'></div>", unsafe_allow_html=True)
                if st.button(f"Run {sc['id'].replace('_', ' ').title()}", key=f"btn_{sc['id']}", use_container_width=True):
                    if exec_mode.startswith("Isolated"):
                        st.session_state["demo_results"][sc["id"]] = _run_scenario_isolated(sc)
                    else:
                        st.session_state["demo_results"][sc["id"]] = _run_into_live_db(sc)

            outputs = st.session_state["demo_results"].get(sc["id"])
            if outputs:
                passed = _verify_expected(sc, outputs)
                status_text = "ENGINE VERIFIED" if passed else "OUTCOME DIFFERS"
                status_color = "#10B981" if passed else "#F59E0B"
                st.markdown(
                    f'<div style="margin-bottom:8px; color:{status_color}; font-weight:700;">Result: {status_text}</div>',
                    unsafe_allow_html=True,
                )
                for step in outputs:
                    ext = step["extracted"]
                    st.markdown(
                        f"""
                        <div style="background:#0F172A; border-left:3px solid #06B6D4; padding:0.7rem 0.95rem; border-radius:8px; margin-bottom:0.5rem;">
                            <div style="display:flex; justify-content:space-between; flex-wrap:wrap;">
                                <div>
                                    <strong>Step {step['step']}:</strong> "{step['raw_content']}"
                                    <span style="color:#94A3B8; font-size:0.82rem;">(Source: {step['source']})</span>
                                </div>
                                <div>{badge_html(step['decision'])} <span style="color:#CBD5E1; font-size:0.82rem;">{step['sub_decision']} | Conf: {step['confidence']:.2f}</span></div>
                            </div>
                            <div style="font-size:0.82rem; color:#94A3B8; margin-top:4px;">
                                Extracted → Entity: <code>{ext['entity']}</code> | Attr: <code>{ext['attribute']}</code> | Val: <code>{ext['value']}</code> | Ctx: <code>{ext['context']}</code>
                            </div>
                            <div style="font-size:0.86rem; color:#E2E8F0; margin-top:4px;">{step['explanation']}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )


if __name__ == "__main__":
    render()
