"""Provenance tracking and source reliability management."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import SOURCE_RELIABILITY_DEFAULTS
from database.models import Memory, ProvenanceRecord, Relationship, Source, utc_now


class ProvenanceTracker:
    """Manages information sources, claim statistics, and memory lineage."""

    @staticmethod
    def get_or_create_source(
        session: Session,
        source_name: str,
        source_type: str = "user_input",
        reliability: Optional[float] = None,
        is_verified: Optional[bool] = None,
    ) -> Source:
        """Fetch existing source by name or register a new source record."""
        stmt = select(Source).where(Source.name == source_name)
        source = session.scalar(stmt)
        default_rel = SOURCE_RELIABILITY_DEFAULTS.get(source_type, 0.65)
        resolved_rel = default_rel if reliability is None else float(reliability)
        resolved_verified = (
            is_verified
            if is_verified is not None
            else (source_type in {"official_pipeline", "monitoring_agent", "admin_user", "system_api"} or resolved_rel >= 0.80)
        )

        if source is None:
            source = Source(
                name=source_name,
                source_type=source_type,
                base_reliability=round(resolved_rel, 4),
                is_verified=resolved_verified,
            )
            session.add(source)
            session.flush()
        else:
            # Update explicit reliability/verified metadata if caller supplied stronger/updated settings
            if reliability is not None:
                source.base_reliability = round(resolved_rel, 4)
            if is_verified is not None:
                source.is_verified = is_verified
            session.flush()
        return source

    @staticmethod
    def record_event(
        session: Session,
        memory_id: int,
        source: Source,
        action: str,
        notes: str,
        timestamp: Optional[datetime] = None,
    ) -> ProvenanceRecord:
        """Append an immutable provenance entry for a memory lifecycle event."""
        entry = ProvenanceRecord(
            memory_id=memory_id,
            source_id=source.id,
            action=action,
            actor=source.name,
            source_reliability_at_time=source.dynamic_reliability,
            notes=notes,
            timestamp=timestamp or utc_now(),
        )
        session.add(entry)
        session.flush()
        return entry

    @staticmethod
    def update_source_outcome(session: Session, source: Source, accepted: bool) -> None:
        """Update claim acceptance counters used for dynamic source reliability."""
        source.total_claims += 1
        if accepted:
            source.accepted_claims += 1
        else:
            source.rejected_claims += 1
        session.flush()

    @staticmethod
    def get_memory_lineage(session: Session, memory_id: int) -> Dict[str, Any]:
        """Return full provenance trail and relationship lineage for a memory."""
        memory = session.get(Memory, memory_id)
        if not memory:
            return {"memory": None, "provenance": [], "outgoing": [], "incoming": []}

        prov_rows = session.scalars(
            select(ProvenanceRecord)
            .where(ProvenanceRecord.memory_id == memory_id)
            .order_by(ProvenanceRecord.timestamp.asc())
        ).all()

        outgoing = session.scalars(
            select(Relationship).where(Relationship.source_memory_id == memory_id)
        ).all()
        incoming = session.scalars(
            select(Relationship).where(Relationship.target_memory_id == memory_id)
        ).all()

        return {
            "memory": memory.to_dict(),
            "provenance": [p.to_dict() for p in prov_rows],
            "outgoing": [r.to_dict() for r in outgoing],
            "incoming": [r.to_dict() for r in incoming],
        }

    @staticmethod
    def list_sources(session: Session) -> List[Dict[str, Any]]:
        """List all tracked sources sorted by dynamic reliability descending."""
        sources = session.scalars(select(Source).order_by(Source.base_reliability.desc())).all()
        return [s.to_dict() for s in sources]
