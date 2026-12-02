"""Tests for all 4 core decisions (REPLACE, MODIFY, COEXIST, REJECT) and all 5 hackathon scenarios."""

from core.memory_manager import MemoryManager
from database.db import build_session_factory, get_session
from database.models import ConflictRecord, Memory


def test_scenario_1_replace_version_upgrade():
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        r1 = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.10",
            source_name="Ops Monitor",
            source_type="monitoring_agent",
            reliability=0.90,
            is_verified=True,
            event_timestamp="2026-11-01T10:00:00",
        )
        assert r1.decision == "ADD"

        r2 = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.12",
            source_name="CI Pipeline",
            source_type="official_pipeline",
            reliability=0.95,
            is_verified=True,
            event_timestamp="2026-11-15T12:00:00",
        )
        assert r2.decision == "REPLACE"
        assert "3.10" in r2.explanation and "3.12" in r2.explanation
        active = session.query(Memory).filter(Memory.is_current.is_(True)).all()
        assert len(active) == 1
        assert active[0].value == "3.12"
    engine.dispose()


def test_scenario_2_coexist_different_entities():
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.10",
            source_name="Ops Monitor",
            source_type="monitoring_agent",
            reliability=0.90,
            is_verified=True,
        )
        r2 = MemoryManager.ingest_memory(
            session,
            raw_content="Server B runs Python 3.12",
            source_name="Ops Monitor",
            source_type="monitoring_agent",
            reliability=0.90,
            is_verified=True,
        )
        assert r2.decision == "COEXIST"
        active = session.query(Memory).filter(Memory.is_current.is_(True)).all()
        assert len(active) == 2
    engine.dispose()


def test_scenario_3_duplicate_detection():
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        r1 = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.12",
            source_name="CI Pipeline",
            source_type="official_pipeline",
            reliability=0.95,
            is_verified=True,
        )
        initial_conf = r1.incoming_confidence

        r2 = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.12",
            source_name="Health Cron",
            source_type="monitoring_agent",
            reliability=0.90,
            is_verified=True,
        )
        assert r2.is_duplicate is True
        assert r2.decision == "REJECT"
        assert r2.sub_decision == "DUPLICATE"
        assert session.query(Memory).count() == 1
        mem = session.query(Memory).first()
        assert mem.corroboration_count == 2
        assert mem.confidence >= initial_conf
    engine.dispose()


def test_scenario_4_coexist_different_contexts():
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        MemoryManager.ingest_memory(
            session,
            raw_content="In Production, Server A runs Python 3.10",
            source_name="Prod Pipeline",
            source_type="official_pipeline",
            reliability=0.95,
            is_verified=True,
        )
        r2 = MemoryManager.ingest_memory(
            session,
            raw_content="In Development, Server A runs Python 3.12",
            source_name="Dev Pipeline",
            source_type="system_api",
            reliability=0.88,
            is_verified=True,
        )
        assert r2.decision == "COEXIST"
        assert r2.sub_decision == "CONTEXT_ISOLATION"
        active = session.query(Memory).filter(Memory.is_current.is_(True)).all()
        assert len(active) == 2
        contexts = {m.context: m.value for m in active}
        assert contexts == {"production": "3.10", "development": "3.12"}
    engine.dispose()


def test_scenario_5_reject_unreliable_contradiction():
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.12",
            source_name="CI Pipeline",
            source_type="official_pipeline",
            reliability=0.95,
            is_verified=True,
        )
        r2 = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.8",
            source_name="Unverified Chat Rumor",
            source_type="unverified_claim",
            reliability=0.25,
            is_verified=False,
        )
        assert r2.decision == "REJECT"
        assert r2.sub_decision == "UNRELIABLE_SOURCE"
        assert r2.is_duplicate is False
        current = session.query(Memory).filter(Memory.is_current.is_(True)).all()
        assert len(current) == 1
        assert current[0].value == "3.12"
        rejected = session.query(Memory).filter(Memory.status == "REJECTED").all()
        assert len(rejected) == 1
    engine.dispose()


def test_modify_refinement_decision():
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        MemoryManager.ingest_memory(
            session,
            raw_content="Gateway Proxy runs Python 3.11",
            source_name="Slack Note",
            source_type="user_input",
            reliability=0.52,
            is_verified=False,
            event_timestamp="2026-10-14T10:00:00",
        )
        r2 = MemoryManager.ingest_memory(
            session,
            raw_content="Gateway Proxy runs Python 3.11.9",
            source_name="Release Audit Bot",
            source_type="monitoring_agent",
            reliability=0.90,
            is_verified=True,
            event_timestamp="2026-10-15T10:00:00",
        )
        assert r2.decision == "MODIFY"
        old_mem = session.query(Memory).filter(Memory.status == "MODIFIED").first()
        active_mem = session.query(Memory).filter(Memory.status == "ACTIVE").first()
        assert old_mem is not None and old_mem.value == "3.11"
        assert active_mem is not None and active_mem.value == "3.11.9"
    engine.dispose()


def test_exact_python_313_vs_38_unverified_contradiction_rejected():
    """Corroborated Python 3.13 (rel=0.65, unverified) must reject weaker newer Python 3.8 (rel=0.65, unverified)."""
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        MemoryManager.ingest_memory(
            session,
            raw_content="Rule Trace Verification Server runs Python 3.13 in testing",
            source_name="User A",
            source_type="user_input",
            reliability=0.65,
            is_verified=False,
            event_timestamp="2026-12-02T10:10:00",
        )
        # Corroborate 3 times to match live test confidence (~0.64)
        for idx in range(3):
            dup = MemoryManager.ingest_memory(
                session,
                raw_content="Rule Trace Verification Server runs Python 3.13 in testing",
                source_name=f"User Dup {idx}",
                source_type="user_input",
                reliability=0.65,
                is_verified=False,
                event_timestamp="2026-12-02T10:11:00",
            )
            assert dup.is_duplicate is True

        r_contradict = MemoryManager.ingest_memory(
            session,
            raw_content="Rule Trace Verification Server runs Python 3.8 in testing",
            source_name="User B",
            source_type="user_input",
            reliability=0.65,
            is_verified=False,
            event_timestamp="2026-12-02T10:19:00",
        )
        assert r_contradict.decision == "REJECT"
        assert r_contradict.sub_decision == "UNRELIABLE_SOURCE"
        assert "Selected Rule: RULE_UNRELIABLE_SOURCE_REJECT" in r_contradict.rule_trace
        assert "Final Decision: REJECT (UNRELIABLE_SOURCE)" in r_contradict.rule_trace

        active = session.query(Memory).filter(Memory.is_current.is_(True)).all()
        assert len(active) == 1
        assert active[0].value == "3.13"
    engine.dispose()


def test_verified_existing_rejects_unverified_medium_reliability_claim():
    """An unverified 0.65 claim must never supersede a verified active memory."""
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.12 in testing",
            source_name="CI Pipeline",
            source_type="official_pipeline",
            reliability=0.95,
            is_verified=True,
            event_timestamp="2026-12-02T09:00:00",
        )
        res = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.8 in testing",
            source_name="Developer Note",
            source_type="user_input",
            reliability=0.65,
            is_verified=False,
            event_timestamp="2026-12-02T10:00:00",
        )
        assert res.decision == "REJECT"
        assert res.sub_decision == "UNRELIABLE_SOURCE"
        assert "Selected Rule: RULE_UNRELIABLE_SOURCE_REJECT" in res.rule_trace
        active = session.query(Memory).filter(Memory.is_current.is_(True)).all()
        assert len(active) == 1
        assert active[0].value == "3.12"
    engine.dispose()


def test_high_reliability_unverified_authoritative_update_replaces():
    """Sources meeting HIGH_RELIABILITY_THRESHOLD (0.75+) qualify for authoritative temporal supersession."""
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.10 in testing",
            source_name="User Note",
            source_type="user_input",
            reliability=0.65,
            is_verified=False,
            event_timestamp="2026-12-01T10:00:00",
        )
        res = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.12 in testing",
            source_name="Architecture Docs",
            source_type="documentation",
            reliability=0.80,
            is_verified=False,
            event_timestamp="2026-12-02T10:00:00",
        )
        assert res.decision == "REPLACE"
        assert res.sub_decision == "TEMPORAL_SUPERSESSION"
        assert "Selected Rule: RULE_TEMPORAL_SUPERSESSION_REPLACE" in res.rule_trace
        active = session.query(Memory).filter(Memory.is_current.is_(True)).all()
        assert len(active) == 1
        assert active[0].value == "3.12"
    engine.dispose()


def test_equal_strength_unverified_contradictory_claims_coexist_pending_review():
    """Equal-strength unverified contradictory claims must flag COEXIST (CONFLICT_PENDING_REVIEW), not REPLACE."""
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        MemoryManager.ingest_memory(
            session,
            raw_content="Rule Trace Verification Server runs Python 3.13 in testing",
            source_name="User A",
            source_type="user_input",
            reliability=0.65,
            is_verified=False,
            event_timestamp="2026-12-02T10:10:00",
        )
        res = MemoryManager.ingest_memory(
            session,
            raw_content="Rule Trace Verification Server runs Python 3.8 in testing",
            source_name="User B",
            source_type="user_input",
            reliability=0.65,
            is_verified=False,
            event_timestamp="2026-12-02T10:19:00",
        )
        assert res.decision == "COEXIST"
        assert res.sub_decision == "CONFLICT_PENDING_REVIEW"
        assert "Selected Rule: RULE_CONFLICT_PENDING_REVIEW_COEXIST" in res.rule_trace
        assert "Final Decision: COEXIST (CONFLICT_PENDING_REVIEW)" in res.rule_trace

        conflict = session.query(ConflictRecord).first()
        assert conflict is not None
        assert conflict.resolution_status == "PENDING_REVIEW"
    engine.dispose()


def test_stale_older_incoming_claim_rejected():
    """Older incoming claims without higher reliability must be rejected as STALE_CLAIM."""
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.12",
            source_name="System API",
            source_type="system_api",
            reliability=0.85,
            is_verified=True,
            event_timestamp="2026-11-15T12:00:00",
        )
        res = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.9",
            source_name="Legacy Docs",
            source_type="documentation",
            reliability=0.80,
            is_verified=False,
            event_timestamp="2026-11-05T12:00:00",
        )
        assert res.decision == "REJECT"
        assert res.sub_decision == "STALE_CLAIM"
        assert "Selected Rule: RULE_STALE_CLAIM_REJECT" in res.rule_trace
        active = session.query(Memory).filter(Memory.is_current.is_(True)).all()
        assert len(active) == 1
        assert active[0].value == "3.12"
    engine.dispose()
