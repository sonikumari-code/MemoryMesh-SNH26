"""High-level MemoryManager orchestrating extraction, detection, decisioning, and persistence."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.confidence_engine import ConfidenceEngine
from core.conflict_detector import CandidateAnalysis, ConflictDetector
from core.decision_engine import DecisionEngine, DecisionOutcome
from core.provenance import ProvenanceTracker
from core.temporal_engine import TemporalEngine
from database.models import (
    ConflictRecord,
    DecisionLog,
    Entity,
    Memory,
    Relationship,
    utc_now,
)
from utils.helpers import ExtractedMemory, extract_memory_components, normalize_entity_name
from utils.validators import validate_memory_payload


@dataclass
class IngestionResult:
    """Complete result returned after ingesting a memory into MemoryMesh."""

    decision: str
    sub_decision: str
    is_duplicate: bool
    conflict_type: str
    explanation: str
    rule_trace: List[str]
    stored_memory: Optional[Dict[str, Any]]
    affected_memory: Optional[Dict[str, Any]]
    extracted: ExtractedMemory
    incoming_confidence: float
    decision_log_id: int
    conflict_record_id: Optional[int]


class MemoryManager:
    """Coordinates all MemoryMesh engines for ingestion, conflict resolution, and inspection."""

    @staticmethod
    def _get_or_create_entity(
        session: Session,
        name: str,
        entity_type: str = "general",
    ) -> Entity:
        norm = normalize_entity_name(name)
        entity = session.scalar(select(Entity).where(Entity.normalized_name == norm))
        if entity is None:
            entity = Entity(
                name=name,
                normalized_name=norm,
                entity_type=entity_type,
            )
            session.add(entity)
            session.flush()
        return entity

    @staticmethod
    def preview_ingestion(
        session: Session,
        raw_content: str,
        source_name: str = "User Input",
        source_type: str = "user_input",
        reliability: Optional[float] = None,
        is_verified: Optional[bool] = None,
        entity_name: Optional[str] = None,
        attribute: Optional[str] = None,
        value: Optional[str] = None,
        context: Optional[str] = None,
        event_timestamp: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Simulate extraction, conflict detection, and decision without mutating the database."""
        payload = validate_memory_payload(
            raw_content=raw_content,
            source_name=source_name,
            source_type=source_type,
            reliability=reliability,
            entity_name=entity_name,
            attribute=attribute,
            value=value,
            context=context,
            event_timestamp=event_timestamp,
        )
        extracted = extract_memory_components(
            raw_content=payload["raw_content"],
            entity_hint=payload["entity_name"],
            attribute_hint=payload["attribute"],
            value_hint=payload["value"],
            context_hint=payload["context"],
        )
        verified_flag = (
            is_verified
            if is_verified is not None
            else (payload["source_type"] in {"official_pipeline", "monitoring_agent", "admin_user", "system_api"} or payload["reliability"] >= 0.80)
        )
        incoming_conf = ConfidenceEngine.score_memory(
            reliability=payload["reliability"],
            is_verified=verified_flag,
            corroboration_count=1,
            event_timestamp=payload["event_timestamp"],
        )
        active_memories = list(
            session.scalars(
                select(Memory).where(Memory.status == "ACTIVE", Memory.is_current.is_(True))
            ).all()
        )
        candidates = ConflictDetector.analyze_candidates(
            incoming_raw=payload["raw_content"],
            extracted=extracted,
            active_memories=active_memories,
        )
        outcome = DecisionEngine.evaluate(
            extracted=extracted,
            incoming_reliability=payload["reliability"],
            incoming_confidence=incoming_conf,
            incoming_verified=verified_flag,
            incoming_timestamp=payload["event_timestamp"],
            candidates=candidates,
        )
        return {
            "extracted": extracted,
            "incoming_confidence": incoming_conf,
            "incoming_reliability": payload["reliability"],
            "is_verified": verified_flag,
            "outcome": outcome,
            "candidates": candidates,
        }

    @classmethod
    def ingest_memory(
        cls,
        session: Session,
        raw_content: str,
        source_name: str = "User Input",
        source_type: str = "user_input",
        reliability: Optional[float] = None,
        is_verified: Optional[bool] = None,
        entity_name: Optional[str] = None,
        attribute: Optional[str] = None,
        value: Optional[str] = None,
        context: Optional[str] = None,
        event_timestamp: Optional[Any] = None,
        valid_from: Optional[Any] = None,
        valid_to: Optional[Any] = None,
        tags: Optional[List[str]] = None,
    ) -> IngestionResult:
        """Validate, extract, detect conflicts, decide, and persist a memory transactionally."""
        payload = validate_memory_payload(
            raw_content=raw_content,
            source_name=source_name,
            source_type=source_type,
            reliability=reliability,
            entity_name=entity_name,
            attribute=attribute,
            value=value,
            context=context,
            event_timestamp=event_timestamp,
            valid_from=valid_from,
            valid_to=valid_to,
        )

        extracted = extract_memory_components(
            raw_content=payload["raw_content"],
            entity_hint=payload["entity_name"],
            attribute_hint=payload["attribute"],
            value_hint=payload["value"],
            context_hint=payload["context"],
        )

        source = ProvenanceTracker.get_or_create_source(
            session=session,
            source_name=payload["source_name"],
            source_type=payload["source_type"],
            reliability=payload["reliability"],
            is_verified=is_verified,
        )
        effective_rel = payload["reliability"] if reliability is not None else source.dynamic_reliability
        effective_verified = source.is_verified

        incoming_conf = ConfidenceEngine.score_memory(
            reliability=effective_rel,
            is_verified=effective_verified,
            corroboration_count=1,
            event_timestamp=payload["event_timestamp"],
        )

        active_memories = list(
            session.scalars(
                select(Memory).where(
                    Memory.status.in_(["ACTIVE", "CONFLICTING"]),
                    Memory.is_current.is_(True),
                )
            ).all()
        )
        candidates = ConflictDetector.analyze_candidates(
            incoming_raw=payload["raw_content"],
            extracted=extracted,
            active_memories=active_memories,
        )
        outcome: DecisionOutcome = DecisionEngine.evaluate(
            extracted=extracted,
            incoming_reliability=effective_rel,
            incoming_confidence=incoming_conf,
            incoming_verified=effective_verified,
            incoming_timestamp=payload["event_timestamp"],
            candidates=candidates,
        )

        entity = cls._get_or_create_entity(
            session=session,
            name=extracted.entity,
            entity_type=extracted.entity_type,
        )

        primary_cand: Optional[CandidateAnalysis] = outcome.primary_candidate
        existing_mem: Optional[Memory] = primary_cand.existing_memory if primary_cand else None
        new_mem: Optional[Memory] = None
        conflict_rec: Optional[ConflictRecord] = None
        conf_before = existing_mem.confidence if existing_mem else 0.0
        conf_after = incoming_conf

        tags_json = json.dumps(tags or [])

        # ------------------------------------------------------------------
        # Execute decision outcome
        # ------------------------------------------------------------------
        if outcome.is_duplicate and existing_mem is not None:
            existing_mem.corroboration_count += 1
            existing_mem.confidence = ConfidenceEngine.boost_on_corroboration(
                existing_mem.confidence,
                effective_rel,
                existing_mem.corroboration_count,
            )
            conf_after = existing_mem.confidence

            ProvenanceTracker.record_event(
                session=session,
                memory_id=existing_mem.id,
                source=source,
                action="CORROBORATED",
                notes=f"Duplicate claim corroborated by '{source.name}': {payload['raw_content']}",
                timestamp=payload["event_timestamp"],
            )
            ProvenanceTracker.update_source_outcome(session, source, accepted=True)

            conflict_rec = ConflictRecord(
                incoming_memory_id=None,
                existing_memory_id=existing_mem.id,
                conflict_type="DUPLICATE",
                severity="LOW",
                similarity_score=primary_cand.semantic_similarity if primary_cand else 1.0,
                resolution_status="AUTO_RESOLVED",
                resolution_decision="REJECT",
                explanation=outcome.explanation,
                resolved_at=utc_now(),
            )
            session.add(conflict_rec)
            session.flush()

        elif outcome.decision == "REJECT" and existing_mem is not None:
            # Preserve rejected claim for full auditability & graph visibility
            new_mem = Memory(
                entity_id=entity.id,
                source_id=source.id,
                entity_name=entity.name,
                attribute=extracted.attribute,
                value=extracted.value,
                raw_content=payload["raw_content"],
                context=extracted.context,
                status="REJECTED",
                is_current=False,
                confidence=incoming_conf,
                reliability=effective_rel,
                is_verified=effective_verified,
                corroboration_count=1,
                version=1,
                event_timestamp=payload["event_timestamp"],
                valid_from=payload["valid_from"],
                valid_to=payload["valid_from"],
                tags=tags_json,
            )
            session.add(new_mem)
            session.flush()

            session.add(
                Relationship(
                    source_memory_id=new_mem.id,
                    target_memory_id=existing_mem.id,
                    relationship_type="CONTRADICTS",
                    confidence=primary_cand.semantic_similarity if primary_cand else 0.85,
                    explanation=outcome.explanation,
                )
            )
            ProvenanceTracker.record_event(
                session=session,
                memory_id=new_mem.id,
                source=source,
                action="REJECTED",
                notes=outcome.explanation,
                timestamp=payload["event_timestamp"],
            )
            ProvenanceTracker.update_source_outcome(session, source, accepted=False)

            conflict_rec = ConflictRecord(
                incoming_memory_id=new_mem.id,
                existing_memory_id=existing_mem.id,
                conflict_type=outcome.conflict_type,
                severity=outcome.severity,
                similarity_score=primary_cand.semantic_similarity if primary_cand else 0.0,
                resolution_status="AUTO_RESOLVED",
                resolution_decision="REJECT",
                explanation=outcome.explanation,
                resolved_at=utc_now(),
            )
            session.add(conflict_rec)
            session.flush()
            conf_after = existing_mem.confidence

        elif outcome.decision in {"REPLACE", "MODIFY"} and existing_mem is not None:
            old_status = "SUPERSEDED" if outcome.decision == "REPLACE" else "MODIFIED"
            rel_type = "SUPERSEDES" if outcome.decision == "REPLACE" else "MODIFIES"
            prov_action = "SUPERSEDED" if outcome.decision == "REPLACE" else "MODIFIED"

            TemporalEngine.mark_superseded(
                existing_memory=existing_mem,
                superseded_at=payload["valid_from"],
                new_status=old_status,
            )

            new_mem = Memory(
                entity_id=entity.id,
                source_id=source.id,
                entity_name=entity.name,
                attribute=extracted.attribute,
                value=extracted.value,
                raw_content=payload["raw_content"],
                context=extracted.context,
                status="ACTIVE",
                is_current=True,
                confidence=incoming_conf,
                reliability=effective_rel,
                is_verified=effective_verified,
                corroboration_count=1,
                version=existing_mem.version + 1,
                event_timestamp=payload["event_timestamp"],
                valid_from=payload["valid_from"],
                valid_to=payload["valid_to"],
                tags=tags_json,
            )
            session.add(new_mem)
            session.flush()

            session.add(
                Relationship(
                    source_memory_id=new_mem.id,
                    target_memory_id=existing_mem.id,
                    relationship_type=rel_type,
                    confidence=incoming_conf,
                    explanation=outcome.explanation,
                )
            )
            ProvenanceTracker.record_event(
                session=session,
                memory_id=existing_mem.id,
                source=source,
                action=prov_action,
                notes=f"{outcome.decision} by Memory #{new_mem.id}: {outcome.explanation}",
                timestamp=payload["event_timestamp"],
            )
            ProvenanceTracker.record_event(
                session=session,
                memory_id=new_mem.id,
                source=source,
                action="CREATED",
                notes=outcome.explanation,
                timestamp=payload["event_timestamp"],
            )
            ProvenanceTracker.update_source_outcome(session, source, accepted=True)

            conflict_rec = ConflictRecord(
                incoming_memory_id=new_mem.id,
                existing_memory_id=existing_mem.id,
                conflict_type=outcome.conflict_type,
                severity=outcome.severity,
                similarity_score=primary_cand.semantic_similarity if primary_cand else 0.0,
                resolution_status="AUTO_RESOLVED",
                resolution_decision=outcome.decision,
                explanation=outcome.explanation,
                resolved_at=utc_now(),
            )
            session.add(conflict_rec)
            session.flush()

        else:
            # ADD or COEXIST
            mem_status = "CONFLICTING" if outcome.requires_manual_review else "ACTIVE"
            new_mem = Memory(
                entity_id=entity.id,
                source_id=source.id,
                entity_name=entity.name,
                attribute=extracted.attribute,
                value=extracted.value,
                raw_content=payload["raw_content"],
                context=extracted.context,
                status=mem_status,
                is_current=True,
                confidence=incoming_conf,
                reliability=effective_rel,
                is_verified=effective_verified,
                corroboration_count=1,
                version=1,
                event_timestamp=payload["event_timestamp"],
                valid_from=payload["valid_from"],
                valid_to=payload["valid_to"],
                tags=tags_json,
            )
            session.add(new_mem)
            session.flush()

            ProvenanceTracker.record_event(
                session=session,
                memory_id=new_mem.id,
                source=source,
                action="CREATED",
                notes=outcome.explanation,
                timestamp=payload["event_timestamp"],
            )
            ProvenanceTracker.update_source_outcome(session, source, accepted=True)

            if outcome.decision == "COEXIST" and existing_mem is not None:
                if outcome.requires_manual_review:
                    rel_type = "CONTRADICTS"
                elif outcome.sub_decision == "CONTEXT_ISOLATION":
                    rel_type = "CONTEXT_VARIANT"
                else:
                    rel_type = "COEXISTS_WITH"

                session.add(
                    Relationship(
                        source_memory_id=new_mem.id,
                        target_memory_id=existing_mem.id,
                        relationship_type=rel_type,
                        confidence=primary_cand.semantic_similarity if primary_cand else 0.75,
                        explanation=outcome.explanation,
                    )
                )

                if outcome.requires_manual_review or outcome.conflict_type == "CONTEXT_DIVERGENCE":
                    conflict_rec = ConflictRecord(
                        incoming_memory_id=new_mem.id,
                        existing_memory_id=existing_mem.id,
                        conflict_type=outcome.conflict_type,
                        severity=outcome.severity,
                        similarity_score=primary_cand.semantic_similarity if primary_cand else 0.0,
                        resolution_status="PENDING_REVIEW" if outcome.requires_manual_review else "AUTO_RESOLVED",
                        resolution_decision="COEXIST",
                        explanation=outcome.explanation,
                        resolved_at=None if outcome.requires_manual_review else utc_now(),
                    )
                    session.add(conflict_rec)
                    session.flush()

        # Log DecisionLog for every single ingestion
        decision_log = DecisionLog(
            memory_id=new_mem.id if new_mem else None,
            related_memory_id=existing_mem.id if existing_mem else None,
            decision=outcome.decision,
            sub_decision=outcome.sub_decision,
            confidence_before=conf_before,
            confidence_after=conf_after,
            entity_match_score=primary_cand.entity_match_score if primary_cand else 0.0,
            attribute_match_score=primary_cand.attribute_match_score if primary_cand else 0.0,
            context_match_score=primary_cand.context_match_score if primary_cand else 0.0,
            semantic_similarity=primary_cand.semantic_similarity if primary_cand else 0.0,
            reliability_score=effective_rel,
            explanation=outcome.explanation,
            rule_trace=json.dumps(outcome.rule_trace),
        )
        session.add(decision_log)
        session.flush()

        return IngestionResult(
            decision=outcome.decision,
            sub_decision=outcome.sub_decision,
            is_duplicate=outcome.is_duplicate,
            conflict_type=outcome.conflict_type,
            explanation=outcome.explanation,
            rule_trace=outcome.rule_trace,
            stored_memory=new_mem.to_dict() if new_mem else None,
            affected_memory=existing_mem.to_dict() if existing_mem else None,
            extracted=extracted,
            incoming_confidence=incoming_conf,
            decision_log_id=decision_log.id,
            conflict_record_id=conflict_rec.id if conflict_rec else None,
        )

    @staticmethod
    def resolve_conflict_manually(
        session: Session,
        conflict_id: int,
        chosen_decision: str,
        actor: str = "Human Reviewer",
        notes: str = "",
    ) -> ConflictRecord:
        """Manually resolve or override a conflict record from the Conflict Detection UI."""
        conflict = session.get(ConflictRecord, conflict_id)
        if conflict is None:
            raise ValueError(f"Conflict #{conflict_id} not found.")

        existing = session.get(Memory, conflict.existing_memory_id)
        incoming = (
            session.get(Memory, conflict.incoming_memory_id)
            if conflict.incoming_memory_id
            else None
        )
        now = utc_now()

        if chosen_decision == "REPLACE" and incoming and existing:
            TemporalEngine.mark_superseded(existing, now, new_status="SUPERSEDED")
            incoming.status = "ACTIVE"
            incoming.is_current = True
            incoming.valid_to = None
        elif chosen_decision == "MODIFY" and incoming and existing:
            TemporalEngine.mark_superseded(existing, now, new_status="MODIFIED")
            incoming.status = "ACTIVE"
            incoming.is_current = True
            incoming.valid_to = None
        elif chosen_decision == "REJECT" and incoming:
            incoming.status = "REJECTED"
            incoming.is_current = False
            incoming.valid_to = incoming.valid_from
            if existing and existing.status == "CONFLICTING":
                existing.status = "ACTIVE"
        elif chosen_decision == "COEXIST":
            if existing and existing.status == "CONFLICTING":
                existing.status = "ACTIVE"
            if incoming and incoming.status == "CONFLICTING":
                incoming.status = "ACTIVE"
                incoming.is_current = True

        conflict.resolution_decision = chosen_decision
        conflict.resolution_status = "MANUALLY_RESOLVED"
        conflict.resolved_at = now
        if notes:
            conflict.explanation = f"{conflict.explanation} | Manual override ({actor}): {notes}"

        manual_trace = [
            (
                f"Matched Conditions: Conflict #{conflict.id} (type={conflict.conflict_type}, "
                f"existing_memory=#{existing.id if existing else 'None'}, "
                f"incoming_memory=#{incoming.id if incoming else 'None'})."
            ),
            (
                f"Confidence Factors: existing_confidence={existing.confidence if existing else 0.0:.2f}, "
                f"resulting_confidence={incoming.confidence if incoming else (existing.confidence if existing else 0.0):.2f}, "
                f"actor='{actor}'."
            ),
            "Selected Rule: RULE_MANUAL_OVERRIDE",
            f"Decision Reason: Human reviewer '{actor}' manually resolved conflict as {chosen_decision}. {notes}".strip(),
            f"Final Decision: {chosen_decision} (MANUAL_OVERRIDE)",
        ]
        session.add(
            DecisionLog(
                memory_id=incoming.id if incoming else None,
                related_memory_id=existing.id if existing else None,
                decision=chosen_decision,
                sub_decision="MANUAL_OVERRIDE",
                confidence_before=existing.confidence if existing else 0.0,
                confidence_after=incoming.confidence if incoming else (existing.confidence if existing else 0.0),
                reliability_score=incoming.reliability if incoming else (existing.reliability if existing else 0.0),
                explanation=f"Manual conflict #{conflict.id} resolution ({chosen_decision}) by {actor}. {notes}".strip(),
                rule_trace=json.dumps(manual_trace),
            )
        )
        session.flush()
        return conflict
