"""End-to-end scenario verification, manual conflict override, and Streamlit AppTest checks."""

import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from config import SAMPLE_DATA_PATH
from core.memory_manager import MemoryManager
from database.db import build_session_factory, get_session
from database.models import ConflictRecord, Memory


def test_sample_scenarios_json_all_five_pass():
    data = json.loads(Path(SAMPLE_DATA_PATH).read_text(encoding="utf-8"))
    scenarios = data["demo_scenarios"]
    assert len(scenarios) == 5

    for sc in scenarios:
        engine, factory = build_session_factory()
        with get_session(factory) as session:
            last_result = None
            for step in sc["steps"]:
                last_result = MemoryManager.ingest_memory(
                    session=session,
                    raw_content=step["raw_content"],
                    source_name=step["source_name"],
                    source_type=step["source_type"],
                    reliability=step.get("reliability"),
                    is_verified=step.get("is_verified"),
                    event_timestamp=step.get("event_timestamp"),
                )
            assert last_result is not None
            if sc["expected_outcome"] == "DUPLICATE":
                assert last_result.is_duplicate is True
            else:
                assert last_result.decision == sc["expected_outcome"]
        engine.dispose()


def test_manual_conflict_override():
    engine, factory = build_session_factory()
    with get_session(factory) as session:
        MemoryManager.ingest_memory(
            session,
            raw_content="Cache Node status is healthy",
            source_name="Monitor A",
            source_type="user_input",
            reliability=0.65,
            is_verified=False,
        )
        r2 = MemoryManager.ingest_memory(
            session,
            raw_content="Cache Node status is degraded",
            source_name="Monitor B",
            source_type="user_input",
            reliability=0.65,
            is_verified=False,
        )
        assert r2.conflict_record_id is not None
        resolved = MemoryManager.resolve_conflict_manually(
            session,
            conflict_id=r2.conflict_record_id,
            chosen_decision="REPLACE",
            actor="Lead SRE",
            notes="Confirmed degraded in dashboard.",
        )
        assert resolved.resolution_status == "MANUALLY_RESOLVED"
        assert resolved.resolution_decision == "REPLACE"
        active = session.query(Memory).filter(Memory.is_current.is_(True)).all()
        assert len(active) == 1
        assert active[0].value == "degraded"
    engine.dispose()


def test_streamlit_app_renders_all_eight_pages():
    app_path = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(app_path, default_timeout=20)
    at.run()
    assert not at.exception

    page_names = [
        "Dashboard",
        "Add New Memory",
        "Conflict Detection",
        "Memory Graph",
        "Memory Explorer",
        "Timeline",
        "Audit Log",
        "Demo / Simulation",
    ]
    for pname in page_names:
        at.sidebar.radio[0].set_value(pname).run()
        assert not at.exception, f"Page '{pname}' raised an exception: {at.exception}"
