"""Tests for temporal reasoning, point-in-time historical retrieval, and context-aware search."""

import json
from datetime import datetime
from pathlib import Path

from config import SAMPLE_DATA_PATH
from core.memory_manager import MemoryManager
from core.retrieval_engine import RetrievalEngine
from core.temporal_engine import TemporalEngine
from database.db import build_session_factory, get_session


def test_temporal_point_in_time_and_context_retrieval():
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        # T1: Server A runs Python 3.10
        MemoryManager.ingest_memory(
            session,
            raw_content="In Production, Server A runs Python 3.10",
            source_name="Ops Monitor",
            source_type="monitoring_agent",
            reliability=0.90,
            is_verified=True,
            event_timestamp="2026-11-01T10:00:00",
        )
        # T1b: Development Server A runs Python 3.12
        MemoryManager.ingest_memory(
            session,
            raw_content="In Development, Server A runs Python 3.12",
            source_name="Dev API",
            source_type="system_api",
            reliability=0.88,
            is_verified=True,
            event_timestamp="2026-11-02T10:00:00",
        )
        # T2: Production Server A upgraded to Python 3.12
        MemoryManager.ingest_memory(
            session,
            raw_content="In Production, Server A runs Python 3.12",
            source_name="CI Pipeline",
            source_type="official_pipeline",
            reliability=0.95,
            is_verified=True,
            event_timestamp="2026-11-15T10:00:00",
        )

        # Historical state at Nov 5 should still show Production = 3.10
        nov5 = datetime(2026, 11, 5, 12, 0, 0)
        prod_nov5 = TemporalEngine.get_memories_at_timestamp(
            session, nov5, entity_name="Server A", context="production"
        )
        assert len(prod_nov5) == 1
        assert prod_nov5[0].value == "3.10"

        # Current state at Nov 20 should show Production = 3.12
        nov20 = datetime(2026, 11, 20, 12, 0, 0)
        prod_nov20 = TemporalEngine.get_memories_at_timestamp(
            session, nov20, entity_name="Server A", context="production"
        )
        assert len(prod_nov20) == 1
        assert prod_nov20[0].value == "3.12"

        # Context-aware retrieval for "production" ranks production 3.12 first
        results_prod = RetrievalEngine.search(
            session, query="Server A Python", context="production"
        )
        assert len(results_prod) >= 1
        assert results_prod[0].memory.context == "production"
        assert results_prod[0].memory.value == "3.12"

        # Historical context-aware retrieval as of Nov 5 returns 3.10
        results_hist = RetrievalEngine.search(
            session,
            query="Server A Python",
            context="production",
            as_of_time=nov5,
        )
        assert len(results_hist) >= 1
        assert results_hist[0].memory.value == "3.10"

    engine.dispose()


def test_gateway_proxy_historical_as_of_2026_10_10_and_2026_10_15():
    """Verify Gateway Proxy returns 3.11 on 2026-10-10 23:59 and 3.11.9 on/after 2026-10-15."""
    data = json.loads(Path(SAMPLE_DATA_PATH).read_text(encoding="utf-8"))
    baseline = data["baseline_memories"]

    engine, factory = build_session_factory()
    with get_session(factory) as session:
        for item in baseline:
            MemoryManager.ingest_memory(
                session=session,
                raw_content=item["raw_content"],
                source_name=item["source_name"],
                source_type=item["source_type"],
                reliability=item.get("reliability"),
                is_verified=item.get("is_verified"),
                context=item.get("context"),
                event_timestamp=item.get("event_timestamp"),
                tags=item.get("tags"),
            )

        # 1. As-Of 2026-10-10 23:59 -> Memory #5 (Python 3.11, MODIFIED) must be returned
        oct10_end = datetime(2026, 10, 10, 23, 59, 0)
        for query_text in ["", "Gateway Proxy", "Python", "version"]:
            res_oct10 = RetrievalEngine.search(
                session=session,
                query=query_text,
                entity_filter="Gateway Proxy",
                as_of_time=oct10_end,
                include_historical=False,
            )
            assert len(res_oct10) == 1, f"Expected 1 result for query={query_text!r} at {oct10_end}"
            assert res_oct10[0].memory.id == 5
            assert res_oct10[0].memory.attribute == "python_version"
            assert res_oct10[0].memory.value == "3.11"
            assert res_oct10[0].memory.status == "MODIFIED"

        # 2. As-Of 2026-10-15 10:00 and 2026-10-15 23:59 -> Memory #6 (Python 3.11.9, ACTIVE)
        for dt in [datetime(2026, 10, 15, 10, 0, 0), datetime(2026, 10, 15, 23, 59, 0)]:
            res_oct15 = RetrievalEngine.search(
                session=session,
                query="Python",
                entity_filter="Gateway Proxy",
                as_of_time=dt,
                include_historical=False,
            )
            assert len(res_oct15) == 1
            assert res_oct15[0].memory.id == 6
            assert res_oct15[0].memory.value == "3.11.9"
            assert res_oct15[0].memory.status == "ACTIVE"

        # 3. Current vs include_historical=True without As-Of filter
        current_only = RetrievalEngine.search(
            session=session,
            query="Python",
            entity_filter="Gateway Proxy",
            include_historical=False,
        )
        assert [r.memory.id for r in current_only] == [6]

        with_historical = RetrievalEngine.search(
            session=session,
            query="Python",
            entity_filter="Gateway Proxy",
            include_historical=True,
        )
        assert {r.memory.id for r in with_historical} == {5, 6}

    engine.dispose()
