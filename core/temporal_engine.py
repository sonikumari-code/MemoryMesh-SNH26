"""Temporal reasoning engine for validity intervals and historical state reconstruction."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from database.models import Memory


class TemporalEngine:
    """Handles validity intervals (valid_from / valid_to) and point-in-time queries."""

    @staticmethod
    def mark_superseded(
        existing_memory: Memory,
        superseded_at: datetime,
        new_status: str = "SUPERSEDED",
    ) -> None:
        """Close the validity window of an older memory without deleting it."""
        existing_memory.status = new_status
        existing_memory.is_current = False
        # Ensure valid_to is never earlier than valid_from
        if existing_memory.valid_from and superseded_at < existing_memory.valid_from:
            existing_memory.valid_to = existing_memory.valid_from
        else:
            existing_memory.valid_to = superseded_at

    @staticmethod
    def get_memories_at_timestamp(
        session: Session,
        target_time: datetime,
        entity_name: Optional[str] = None,
        context: Optional[str] = None,
        include_rejected: bool = False,
    ) -> List[Memory]:
        """
        Reconstruct the exact knowledge state valid at `target_time`.

        A memory was valid at `target_time` iff:
        - (status != 'REJECTED' unless include_rejected=True)
        - valid_from <= target_time
        - valid_to is None OR valid_to > target_time
        """
        conditions = [
            Memory.valid_from <= target_time,
            or_(Memory.valid_to.is_(None), Memory.valid_to > target_time),
        ]
        if not include_rejected:
            conditions.append(Memory.status != "REJECTED")
        if entity_name:
            conditions.append(Memory.entity_name.ilike(f"%{entity_name}%"))
        if context and context.lower() != "all":
            conditions.append(Memory.context == context.lower())

        stmt = select(Memory).where(and_(*conditions)).order_by(Memory.valid_from.desc())
        return list(session.scalars(stmt).all())

    @staticmethod
    def get_timeline_events(
        session: Session,
        entity_name: Optional[str] = None,
        context: Optional[str] = None,
        include_rejected: bool = True,
    ) -> List[Dict[str, Any]]:
        """Build chronological timeline entries for all memory versions and transitions."""
        stmt = select(Memory)
        if entity_name and entity_name != "All":
            stmt = stmt.where(Memory.entity_name == entity_name)
        if context and context != "All":
            stmt = stmt.where(Memory.context == context)
        if not include_rejected:
            stmt = stmt.where(Memory.status != "REJECTED")

        stmt = stmt.order_by(Memory.event_timestamp.asc(), Memory.id.asc())
        memories = session.scalars(stmt).all()

        events: List[Dict[str, Any]] = []
        for mem in memories:
            events.append(
                {
                    "memory_id": mem.id,
                    "entity": mem.entity_name,
                    "attribute": mem.attribute,
                    "value": mem.value,
                    "context": mem.context,
                    "status": mem.status,
                    "is_current": mem.is_current,
                    "confidence": round(mem.confidence, 4),
                    "source": mem.source.name if mem.source else "Unknown",
                    "raw_content": mem.raw_content,
                    "event_timestamp": mem.event_timestamp,
                    "valid_from": mem.valid_from,
                    "valid_to": mem.valid_to,
                    "version": mem.version,
                }
            )
        return events
