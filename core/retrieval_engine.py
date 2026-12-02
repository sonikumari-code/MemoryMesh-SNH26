"""Context-aware hybrid retrieval engine combining TF-IDF, entity/context matching, temporal state, and confidence."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.temporal_engine import TemporalEngine
from database.models import Memory
from utils.helpers import normalize_context


@dataclass
class RetrievalResult:
    """Ranked memory retrieval result with transparent score breakdown."""

    memory: Memory
    total_score: float
    semantic_score: float
    context_score: float
    entity_score: float
    confidence_score: float
    match_reason: str


class RetrievalEngine:
    """Retrieves current or historical memories ranked by semantic + contextual relevance."""

    @staticmethod
    def search(
        session: Session,
        query: str,
        context: Optional[str] = None,
        entity_filter: Optional[str] = None,
        as_of_time: Optional[datetime] = None,
        include_historical: bool = False,
        include_rejected: bool = False,
        top_k: int = 10,
    ) -> List[RetrievalResult]:
        """Search and rank memories using hybrid TF-IDF + context + confidence scoring."""
        target_ctx = normalize_context(context) if context and context.lower() != "all" else None

        if as_of_time is not None:
            candidates = TemporalEngine.get_memories_at_timestamp(
                session=session,
                target_time=as_of_time,
                entity_name=entity_filter if entity_filter and entity_filter != "All" else None,
                context=None,  # Keep all contexts so context scorer can rank exact + global
                include_rejected=include_rejected,
            )
        else:
            stmt = select(Memory)
            if not include_historical:
                stmt = stmt.where(Memory.is_current.is_(True))
            if not include_rejected:
                stmt = stmt.where(Memory.status != "REJECTED")
            if entity_filter and entity_filter != "All":
                stmt = stmt.where(Memory.entity_name.ilike(f"%{entity_filter}%"))
            candidates = list(session.scalars(stmt).all())

        if not candidates:
            return []

        cleaned_query = (query or "").strip()
        if cleaned_query:
            corpus = [cleaned_query] + [
                f"{m.entity_name} {m.attribute} {m.attribute.replace('_', ' ')} {m.value} {m.context} {' '.join(m.get_tags())} {m.raw_content}"
                for m in candidates
            ]
            try:
                vec = TfidfVectorizer(
                    lowercase=True,
                    ngram_range=(1, 2),
                    token_pattern=r"(?u)\b[a-zA-Z0-9_.]+\b",
                )
                matrix = vec.fit_transform(corpus)
                sem_sims = [float(s) for s in cosine_similarity(matrix[0:1], matrix[1:]).flatten()]
            except ValueError:
                sem_sims = [0.0] * len(candidates)
        else:
            sem_sims = [0.5] * len(candidates)

        query_lower = cleaned_query.lower()
        results: List[RetrievalResult] = []

        for mem, sem_sim in zip(candidates, sem_sims):
            # Entity match boost
            entity_boost = 0.0
            if query_lower and mem.entity_name.lower() in query_lower:
                entity_boost = 1.0
            elif query_lower and any(tok in mem.entity_name.lower() for tok in query_lower.split() if len(tok) > 1):
                entity_boost = 0.45

            # Context match scoring
            if target_ctx:
                if mem.context == target_ctx:
                    ctx_score = 1.0
                elif mem.context == "global":
                    ctx_score = 0.40
                else:
                    ctx_score = -0.35
            else:
                ctx_score = 0.50

            status_factor = 1.0
            if mem.status in {"SUPERSEDED", "MODIFIED"}:
                status_factor = 0.78
            elif mem.status == "REJECTED":
                status_factor = 0.25

            raw_total = (
                0.45 * sem_sim
                + 0.22 * max(0.0, ctx_score)
                + 0.18 * entity_boost
                + 0.15 * mem.confidence
            ) * status_factor

            if target_ctx and ctx_score < 0:
                raw_total = max(0.0, raw_total - 0.15)

            # Filter out zero-relevance items when user gave an explicit query (unless narrowed by entity_filter in As-Of mode)
            has_entity_filter = bool(entity_filter and entity_filter != "All")
            if (
                cleaned_query
                and sem_sim == 0.0
                and entity_boost == 0.0
                and not (has_entity_filter and as_of_time is not None)
                and (not target_ctx or mem.context != target_ctx)
            ):
                continue

            reasons = []
            if sem_sim >= 0.25:
                reasons.append(f"semantic={sem_sim:.2f}")
            if entity_boost > 0:
                reasons.append(f"entity_match={entity_boost:.2f}")
            if target_ctx:
                reasons.append(f"context='{mem.context}' (score={ctx_score:.2f})")
            reasons.append(f"confidence={mem.confidence:.2f}")

            results.append(
                RetrievalResult(
                    memory=mem,
                    total_score=round(raw_total, 4),
                    semantic_score=round(sem_sim, 4),
                    context_score=round(max(0.0, ctx_score), 4),
                    entity_score=round(entity_boost, 4),
                    confidence_score=round(mem.confidence, 4),
                    match_reason=", ".join(reasons),
                )
            )

        results.sort(key=lambda r: (-r.total_score, -r.memory.confidence, -r.memory.id))
        return results[:top_k]
