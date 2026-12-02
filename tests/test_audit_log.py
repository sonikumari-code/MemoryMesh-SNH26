"""Automated tests for structured Rule Trace persistence, exports, unavailable historical traces, and Audit Log UI."""

from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.memory_manager import MemoryManager
from database.db import build_session_factory, get_session
from database.models import DecisionLog


REQUIRED_TRACE_PREFIXES = (
    "Matched Conditions:",
    "Confidence Factors:",
    "Selected Rule:",
    "Decision Reason:",
    "Final Decision:",
)


def _assert_structured_trace(trace: list[str], expected_rule: str, expected_final: str) -> None:
    assert len(trace) == 5
    for prefix in REQUIRED_TRACE_PREFIXES:
        assert any(step.startswith(prefix) for step in trace), f"Missing {prefix} in {trace}"
    assert f"Selected Rule: {expected_rule}" in trace
    assert f"Final Decision: {expected_final}" in trace


def test_add_and_modify_rule_trace_persistence(tmp_path: Path):
    db_file = tmp_path / "rule_trace_add_modify.db"
    engine, factory = build_session_factory(db_file)

    with get_session(factory) as session:
        res_add = MemoryManager.ingest_memory(
            session,
            raw_content="Gateway Proxy runs Python 3.11",
            source_name="Team Slack Note",
            source_type="user_input",
            reliability=0.52,
            is_verified=False,
            event_timestamp="2026-10-08T10:00:00",
        )
        assert res_add.decision == "ADD"

        res_mod = MemoryManager.ingest_memory(
            session,
            raw_content="Gateway Proxy runs Python 3.11.9",
            source_name="Release Audit Bot",
            source_type="monitoring_agent",
            reliability=0.90,
            is_verified=True,
            event_timestamp="2026-10-15T10:00:00",
        )
        assert res_mod.decision == "MODIFY"

    with get_session(factory) as session:
        logs = session.query(DecisionLog).order_by(DecisionLog.id.asc()).all()
        assert len(logs) == 2

        add_log, mod_log = logs[0], logs[1]
        assert add_log.has_rule_trace() is True
        assert mod_log.has_rule_trace() is True

        _assert_structured_trace(
            add_log.get_rule_trace(),
            expected_rule="RULE_NEW_KNOWLEDGE_ADD",
            expected_final="ADD (NEW_KNOWLEDGE)",
        )
        _assert_structured_trace(
            mod_log.get_rule_trace(),
            expected_rule="RULE_REFINEMENT_CORRECTION_MODIFY",
            expected_final="MODIFY (REFINEMENT_CORRECTION)",
        )

        add_dict = add_log.to_dict()
        mod_dict = mod_log.to_dict()
        assert add_dict["trace_available"] is True
        assert mod_dict["trace_available"] is True
        assert mod_log.get_parsed_rule_trace()["Selected Rule"] == "RULE_REFINEMENT_CORRECTION_MODIFY"

    engine.dispose()


def test_all_decision_branches_emit_structured_rule_traces():
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        # 1. ADD
        r_add = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.10",
            source_name="Ops Monitor",
            source_type="monitoring_agent",
            reliability=0.90,
            is_verified=True,
            event_timestamp="2026-11-01T10:00:00",
        )
        _assert_structured_trace(r_add.rule_trace, "RULE_NEW_KNOWLEDGE_ADD", "ADD (NEW_KNOWLEDGE)")

        # 2. REPLACE
        r_rep = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.12",
            source_name="CI Pipeline",
            source_type="official_pipeline",
            reliability=0.95,
            is_verified=True,
            event_timestamp="2026-11-10T10:00:00",
        )
        _assert_structured_trace(r_rep.rule_trace, "RULE_TEMPORAL_SUPERSESSION_REPLACE", "REPLACE (TEMPORAL_SUPERSESSION)")

        # 3. DUPLICATE (REJECT)
        r_dup = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.12",
            source_name="Health Cron",
            source_type="monitoring_agent",
            reliability=0.90,
            is_verified=True,
            event_timestamp="2026-11-10T10:05:00",
        )
        _assert_structured_trace(r_dup.rule_trace, "RULE_DUPLICATE_REJECT", "REJECT (DUPLICATE)")

        # 4. UNRELIABLE_SOURCE (REJECT)
        r_unrel = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.8",
            source_name="Unverified Chat",
            source_type="unverified_claim",
            reliability=0.25,
            is_verified=False,
            event_timestamp="2026-11-11T10:00:00",
        )
        _assert_structured_trace(r_unrel.rule_trace, "RULE_UNRELIABLE_SOURCE_REJECT", "REJECT (UNRELIABLE_SOURCE)")

        # 5. STALE_CLAIM (REJECT)
        r_stale = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.9",
            source_name="Old Export",
            source_type="documentation",
            reliability=0.80,
            is_verified=False,
            event_timestamp="2026-11-05T10:00:00",
        )
        _assert_structured_trace(r_stale.rule_trace, "RULE_STALE_CLAIM_REJECT", "REJECT (STALE_CLAIM)")

        # 6. COEXIST (CONTEXT_ISOLATION)
        r_ctx = MemoryManager.ingest_memory(
            session,
            raw_content="In Development, Server A runs Python 3.13",
            source_name="Dev API",
            source_type="system_api",
            reliability=0.88,
            is_verified=True,
            event_timestamp="2026-11-12T10:00:00",
        )
        _assert_structured_trace(r_ctx.rule_trace, "RULE_CONTEXT_ISOLATION_COEXIST", "COEXIST (CONTEXT_ISOLATION)")

        # 7. COEXIST (ENTITY_ISOLATION)
        r_ent = MemoryManager.ingest_memory(
            session,
            raw_content="Server B runs Python 3.12",
            source_name="Ops Monitor",
            source_type="monitoring_agent",
            reliability=0.90,
            is_verified=True,
            event_timestamp="2026-11-12T11:00:00",
        )
        _assert_structured_trace(r_ent.rule_trace, "RULE_ENTITY_ISOLATION_COEXIST", "COEXIST (ENTITY_ISOLATION)")

        # 8. MANUAL_OVERRIDE
        MemoryManager.ingest_memory(
            session,
            raw_content="Cache Node status is healthy",
            source_name="Monitor 1",
            source_type="user_input",
            reliability=0.65,
            is_verified=False,
        )
        r_ambig = MemoryManager.ingest_memory(
            session,
            raw_content="Cache Node status is degraded",
            source_name="Monitor 2",
            source_type="user_input",
            reliability=0.65,
            is_verified=False,
        )
        assert r_ambig.conflict_record_id is not None
        MemoryManager.resolve_conflict_manually(
            session,
            conflict_id=r_ambig.conflict_record_id,
            chosen_decision="REPLACE",
            actor="Lead SRE",
            notes="Verified in metrics.",
        )
        manual_log = (
            session.query(DecisionLog)
            .filter(DecisionLog.sub_decision == "MANUAL_OVERRIDE")
            .first()
        )
        assert manual_log is not None
        _assert_structured_trace(manual_log.get_rule_trace(), "RULE_MANUAL_OVERRIDE", "REPLACE (MANUAL_OVERRIDE)")

    engine.dispose()


def test_unavailable_historical_trace_is_never_fabricated():
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        legacy_null = DecisionLog(
            memory_id=None,
            related_memory_id=None,
            decision="ADD",
            sub_decision="NEW_KNOWLEDGE",
            confidence_before=0.0,
            confidence_after=0.72,
            reliability_score=0.80,
            explanation="Legacy historical log without rule trace.",
            rule_trace=None,
        )
        legacy_empty = DecisionLog(
            memory_id=None,
            related_memory_id=None,
            decision="MODIFY",
            sub_decision="REFINEMENT_CORRECTION",
            confidence_before=0.50,
            confidence_after=0.81,
            reliability_score=0.90,
            explanation="Legacy historical log with empty trace array.",
            rule_trace=json.dumps([]),
        )
        session.add_all([legacy_null, legacy_empty])
        session.flush()

        assert legacy_null.has_rule_trace() is False
        assert legacy_null.get_rule_trace() == []
        assert legacy_null.get_parsed_rule_trace() == {}
        assert legacy_null.to_dict()["trace_available"] is False

        assert legacy_empty.has_rule_trace() is False
        assert legacy_empty.get_rule_trace() == []
        assert legacy_empty.to_dict()["trace_available"] is False

    engine.dispose()


def test_audit_log_ui_renders_traces_and_unavailable_records(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "ui_audit_test.db"
    engine, factory = build_session_factory(db_file)

    with get_session(factory) as session:
        # Unavailable historical log
        session.add(
            DecisionLog(
                memory_id=None,
                related_memory_id=None,
                decision="ADD",
                sub_decision="LEGACY_ENTRY",
                confidence_before=0.0,
                confidence_after=0.70,
                reliability_score=0.75,
                explanation="Legacy record created prior to trace logging.",
                rule_trace=None,
            )
        )
        # Real ADD + MODIFY logs
        MemoryManager.ingest_memory(
            session,
            raw_content="Gateway Proxy runs Python 3.11",
            source_name="Team Slack Note",
            source_type="user_input",
            reliability=0.52,
            is_verified=False,
            event_timestamp="2026-10-08T10:00:00",
        )
        MemoryManager.ingest_memory(
            session,
            raw_content="Gateway Proxy runs Python 3.11.9",
            source_name="Release Audit Bot",
            source_type="monitoring_agent",
            reliability=0.90,
            is_verified=True,
            event_timestamp="2026-10-15T10:00:00",
        )

    @contextmanager
    def _isolated_get_session(_factory=None):
        with get_session(factory) as s:
            yield s

    import database.db as db_mod
    import pages.audit_log as audit_mod

    monkeypatch.setattr(db_mod, "get_session", _isolated_get_session)
    monkeypatch.setattr(audit_mod, "get_session", _isolated_get_session)

    app_path = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(app_path, default_timeout=20).run()
    at.sidebar.radio[0].set_value("Audit Log").run()
    assert not at.exception

    all_md = "\n".join(m.value for m in at.markdown)
    all_captions = "\n".join(c.value for c in at.caption)
    expander_labels = [e.label for e in at.expander]

    # Verify structured ADD & MODIFY traces are displayed in the UI
    assert "RULE_REFINEMENT_CORRECTION_MODIFY" in all_md
    assert "RULE_NEW_KNOWLEDGE_ADD" in all_md
    assert "Selected Rule:" in all_md
    assert "Matched Conditions:" in all_md
    assert "Confidence Factors:" in all_md
    assert "Decision Reason:" in all_md
    assert "Final Decision:" in all_md
    assert "Confidence:" in all_md
    assert "Reliability:" in all_md

    # Verify unavailable historical trace is clearly distinguished and never fabricated
    assert "Historical Trace Unavailable" in all_md
    assert any("(Unavailable)" in lbl for lbl in expander_labels)
    assert "Historical rule trace unavailable" in all_captions

    engine.dispose()
