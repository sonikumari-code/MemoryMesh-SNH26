"""Database persistence, provenance, and graph construction tests."""

from pathlib import Path

from core.memory_manager import MemoryManager
from core.provenance import ProvenanceTracker
from database.db import build_session_factory, get_session
from database.models import ConflictRecord, DecisionLog, Entity, Memory, ProvenanceRecord, Source
from graph.memory_graph import MemoryGraphBuilder


def test_sqlite_persistence_and_no_silent_deletion(tmp_path: Path):
    db_file = tmp_path / "test_persist.db"
    engine, factory = build_session_factory(db_file)

    with get_session(factory) as session:
        res1 = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.10",
            source_name="Ops Monitor",
            source_type="monitoring_agent",
            reliability=0.90,
            is_verified=True,
            event_timestamp="2026-11-01T10:00:00",
        )
        assert res1.decision == "ADD"
        mem1_id = res1.stored_memory["id"]

        res2 = MemoryManager.ingest_memory(
            session,
            raw_content="Server A runs Python 3.12",
            source_name="Release Pipeline",
            source_type="official_pipeline",
            reliability=0.95,
            is_verified=True,
            event_timestamp="2026-11-10T10:00:00",
        )
        assert res2.decision == "REPLACE"
        mem2_id = res2.stored_memory["id"]

    # Re-open fresh session against same SQLite file to verify persistence
    with get_session(factory) as session:
        all_memories = session.query(Memory).order_by(Memory.id.asc()).all()
        assert len(all_memories) == 2  # Historical memory is NEVER deleted
        old_mem = session.get(Memory, mem1_id)
        new_mem = session.get(Memory, mem2_id)
        assert old_mem.status == "SUPERSEDED"
        assert old_mem.is_current is False
        assert old_mem.valid_to is not None
        assert new_mem.status == "ACTIVE"
        assert new_mem.is_current is True

        # Check provenance & decision logs
        lineage = ProvenanceTracker.get_memory_lineage(session, mem1_id)
        actions = [p["action"] for p in lineage["provenance"]]
        assert "CREATED" in actions
        assert "SUPERSEDED" in actions
        assert session.query(Entity).count() == 1
        assert session.query(Source).count() == 2
        assert session.query(DecisionLog).count() == 2
        assert session.query(ConflictRecord).count() == 1

        # Verify graph builder works on persisted data
        nx_graph = MemoryGraphBuilder.build_networkx_graph(session)
        metrics = MemoryGraphBuilder.compute_graph_metrics(nx_graph)
        assert metrics["memory_count"] == 2
        assert metrics["entity_count"] == 1
        html = MemoryGraphBuilder.render_pyvis_html(nx_graph)
        assert "vis-network" in html or "mynetwork" in html

    engine.dispose()
