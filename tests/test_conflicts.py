"""Tests for NLP extraction, entity/attribute/context matching, duplicates, and contradiction detection."""

from core.conflict_detector import ConflictDetector
from core.memory_manager import MemoryManager
from database.db import build_session_factory, get_session
from database.models import Memory
from utils.helpers import extract_memory_components


def test_entity_attribute_context_extraction():
    ext1 = extract_memory_components("Server A runs Python 3.10")
    assert ext1.entity == "Server A"
    assert ext1.attribute == "python_version"
    assert ext1.value == "3.10"
    assert ext1.context == "global"

    ext2 = extract_memory_components("In Production, Server A runs Python 3.10")
    assert ext2.entity == "Server A"
    assert ext2.attribute == "python_version"
    assert ext2.value == "3.10"
    assert ext2.context == "production"

    ext3 = extract_memory_components("In Development, Server A runs Python 3.12")
    assert ext3.entity == "Server A"
    assert ext3.attribute == "python_version"
    assert ext3.value == "3.12"
    assert ext3.context == "development"


def test_duplicate_detection_and_contradiction_classification():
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
        active = session.query(Memory).all()

        # Duplicate check
        dup_ext = extract_memory_components("Server A runs Python 3.12")
        dup_cands = ConflictDetector.analyze_candidates("Server A runs Python 3.12", dup_ext, active)
        assert len(dup_cands) == 1
        assert dup_cands[0].conflict_type == "DUPLICATE"
        assert dup_cands[0].entity_match_score == 1.0
        assert dup_cands[0].attribute_match_score == 1.0

        # Contradiction check
        con_ext = extract_memory_components("Server A runs Python 3.8")
        con_cands = ConflictDetector.analyze_candidates("Server A runs Python 3.8", con_ext, active)
        assert len(con_cands) == 1
        assert con_cands[0].conflict_type == "VALUE_CONTRADICTION"
        assert con_cands[0].severity == "HIGH"

        # Context divergence check
        ctx_ext = extract_memory_components("In Development, Server A runs Python 3.10")
        ctx_cands = ConflictDetector.analyze_candidates(
            "In Development, Server A runs Python 3.10", ctx_ext, active
        )
        assert len(ctx_cands) == 1
        assert ctx_cands[0].conflict_type == "CONTEXT_DIVERGENCE"

    engine.dispose()
