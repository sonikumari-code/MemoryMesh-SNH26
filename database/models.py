"""SQLAlchemy ORM models for MemoryMesh persistent storage."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    """Return a timezone-naive UTC datetime for consistent SQLite storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    """Declarative base class for all MemoryMesh ORM models."""


class Entity(Base):
    """Represents a canonical subject/entity (e.g., Server A, Auth Service)."""

    __tablename__ = "entities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(
        String(200), nullable=False, unique=True, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(64), default="general")
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now, onupdate=utc_now
    )

    memories: Mapped[list["Memory"]] = relationship(
        "Memory", back_populates="entity", cascade="all, delete-orphan"
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "normalized_name": self.normalized_name,
            "entity_type": self.entity_type,
            "description": self.description,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Source(Base):
    """Tracks information sources and their historical reliability."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(
        String(200), nullable=False, unique=True, index=True
    )
    source_type: Mapped[str] = mapped_column(String(64), default="user_input")
    base_reliability: Mapped[float] = mapped_column(Float, default=0.65)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    total_claims: Mapped[int] = mapped_column(Integer, default=0)
    accepted_claims: Mapped[int] = mapped_column(Integer, default=0)
    rejected_claims: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now, onupdate=utc_now
    )

    memories: Mapped[list["Memory"]] = relationship(
        "Memory", back_populates="source"
    )
    provenance_records: Mapped[list["ProvenanceRecord"]] = relationship(
        "ProvenanceRecord", back_populates="source"
    )

    @property
    def dynamic_reliability(self) -> float:
        """Blend base reliability with observed acceptance track record."""
        if self.total_claims < 2:
            return round(self.base_reliability, 4)
        acceptance_rate = self.accepted_claims / max(1, self.total_claims)
        blended = 0.70 * self.base_reliability + 0.30 * acceptance_rate
        return round(max(0.05, min(0.99, blended)), 4)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "source_type": self.source_type,
            "base_reliability": self.base_reliability,
            "dynamic_reliability": self.dynamic_reliability,
            "is_verified": self.is_verified,
            "total_claims": self.total_claims,
            "accepted_claims": self.accepted_claims,
            "rejected_claims": self.rejected_claims,
        }


class Memory(Base):
    """Stores an individual structured + textual memory with temporal validity."""

    __tablename__ = "memories"
    __table_args__ = (
        Index("idx_memory_lookup", "entity_id", "attribute", "context", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("entities.id"), nullable=False, index=True
    )
    source_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sources.id"), nullable=False, index=True
    )

    entity_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    attribute: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    value: Mapped[str] = mapped_column(String(500), nullable=False)
    raw_content: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[str] = mapped_column(
        String(120), nullable=False, default="global", index=True
    )

    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="ACTIVE", index=True
    )
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.70)
    reliability: Mapped[float] = mapped_column(Float, default=0.65)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    corroboration_count: Mapped[int] = mapped_column(Integer, default=1)
    version: Mapped[int] = mapped_column(Integer, default=1)

    event_timestamp: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    valid_from: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    valid_to: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    tags: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    extra_metadata: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now, onupdate=utc_now
    )

    entity: Mapped["Entity"] = relationship(
        "Entity", back_populates="memories", lazy="joined"
    )
    source: Mapped["Source"] = relationship(
        "Source", back_populates="memories", lazy="joined"
    )
    provenance_records: Mapped[list["ProvenanceRecord"]] = relationship(
        "ProvenanceRecord", back_populates="memory", cascade="all, delete-orphan"
    )

    def get_tags(self) -> list[str]:
        if not self.tags:
            return []
        try:
            data = json.loads(self.tags)
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return [t.strip() for t in self.tags.split(",") if t.strip()]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "entity_id": self.entity_id,
            "entity_name": self.entity_name,
            "source_id": self.source_id,
            "source_name": self.source.name if self.source else None,
            "attribute": self.attribute,
            "value": self.value,
            "raw_content": self.raw_content,
            "context": self.context,
            "status": self.status,
            "is_current": self.is_current,
            "confidence": round(self.confidence, 4),
            "reliability": round(self.reliability, 4),
            "is_verified": self.is_verified,
            "corroboration_count": self.corroboration_count,
            "version": self.version,
            "event_timestamp": (
                self.event_timestamp.isoformat() if self.event_timestamp else None
            ),
            "valid_from": self.valid_from.isoformat() if self.valid_from else None,
            "valid_to": self.valid_to.isoformat() if self.valid_to else None,
            "tags": self.get_tags(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ProvenanceRecord(Base):
    """Immutable audit trail of how a memory was created, corroborated, or changed."""

    __tablename__ = "provenance_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    memory_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("memories.id"), nullable=False, index=True
    )
    source_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sources.id"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(200), nullable=False)
    source_reliability_at_time: Mapped[float] = mapped_column(Float, default=0.65)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    memory: Mapped["Memory"] = relationship(
        "Memory", back_populates="provenance_records"
    )
    source: Mapped["Source"] = relationship(
        "Source", back_populates="provenance_records", lazy="joined"
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "memory_id": self.memory_id,
            "source_id": self.source_id,
            "source_name": self.source.name if self.source else self.actor,
            "action": self.action,
            "actor": self.actor,
            "source_reliability_at_time": round(self.source_reliability_at_time, 4),
            "notes": self.notes,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
        }


class Relationship(Base):
    """Directed relationship edges between memories for graph and lineage."""

    __tablename__ = "relationships"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_memory_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("memories.id"), nullable=False, index=True
    )
    target_memory_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("memories.id"), nullable=False, index=True
    )
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.80)
    explanation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "source_memory_id": self.source_memory_id,
            "target_memory_id": self.target_memory_id,
            "relationship_type": self.relationship_type,
            "confidence": round(self.confidence, 4),
            "explanation": self.explanation,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ConflictRecord(Base):
    """Records detected conflicts, duplicates, and context divergences."""

    __tablename__ = "conflict_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incoming_memory_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("memories.id"), nullable=True, index=True
    )
    existing_memory_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("memories.id"), nullable=False, index=True
    )
    conflict_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), default="MEDIUM")
    similarity_score: Mapped[float] = mapped_column(Float, default=0.0)
    resolution_status: Mapped[str] = mapped_column(
        String(32), default="AUTO_RESOLVED", index=True
    )
    resolution_decision: Mapped[str] = mapped_column(String(32), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "incoming_memory_id": self.incoming_memory_id,
            "existing_memory_id": self.existing_memory_id,
            "conflict_type": self.conflict_type,
            "severity": self.severity,
            "similarity_score": round(self.similarity_score, 4),
            "resolution_status": self.resolution_status,
            "resolution_decision": self.resolution_decision,
            "explanation": self.explanation,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class DecisionLog(Base):
    """Stores every engine decision and its multi-factor reasoning trace."""

    __tablename__ = "decision_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    memory_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("memories.id"), nullable=True, index=True
    )
    related_memory_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("memories.id"), nullable=True, index=True
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    sub_decision: Mapped[str] = mapped_column(String(64), nullable=False, default="GENERAL")
    confidence_before: Mapped[float] = mapped_column(Float, default=0.0)
    confidence_after: Mapped[float] = mapped_column(Float, default=0.0)
    entity_match_score: Mapped[float] = mapped_column(Float, default=0.0)
    attribute_match_score: Mapped[float] = mapped_column(Float, default=0.0)
    context_match_score: Mapped[float] = mapped_column(Float, default=0.0)
    semantic_similarity: Mapped[float] = mapped_column(Float, default=0.0)
    reliability_score: Mapped[float] = mapped_column(Float, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    rule_trace: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    def get_rule_trace(self) -> list[str]:
        if not self.rule_trace or not str(self.rule_trace).strip():
            return []
        try:
            data = json.loads(self.rule_trace)
            if isinstance(data, list):
                return [str(item).strip() for item in data if str(item).strip()]
            return []
        except json.JSONDecodeError:
            cleaned = str(self.rule_trace).strip()
            return [cleaned] if cleaned else []

    def has_rule_trace(self) -> bool:
        """Return True only when an actual rule trace was recorded for this log."""
        return len(self.get_rule_trace()) > 0

    def get_parsed_rule_trace(self) -> Dict[str, str]:
        """Parse structured 'Field: value' steps if present without fabricating missing keys."""
        parsed: Dict[str, str] = {}
        known_keys = (
            "Matched Conditions",
            "Confidence Factors",
            "Selected Rule",
            "Decision Reason",
            "Final Decision",
        )
        for step in self.get_rule_trace():
            for key in known_keys:
                prefix = f"{key}:"
                if step.startswith(prefix):
                    parsed[key] = step[len(prefix) :].strip()
                    break
        return parsed

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "memory_id": self.memory_id,
            "related_memory_id": self.related_memory_id,
            "decision": self.decision,
            "sub_decision": self.sub_decision,
            "confidence_before": round(self.confidence_before, 4),
            "confidence_after": round(self.confidence_after, 4),
            "entity_match_score": round(self.entity_match_score, 4),
            "attribute_match_score": round(self.attribute_match_score, 4),
            "context_match_score": round(self.context_match_score, 4),
            "semantic_similarity": round(self.semantic_similarity, 4),
            "reliability_score": round(self.reliability_score, 4),
            "explanation": self.explanation,
            "trace_available": self.has_rule_trace(),
            "rule_trace": self.get_rule_trace(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
