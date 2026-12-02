"""Conflict and duplicate detection using TF-IDF semantic similarity and structured rules."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from config import DUPLICATE_SIMILARITY_THRESHOLD, SEMANTIC_CONFLICT_THRESHOLD
from database.models import Memory
from utils.helpers import (
    ExtractedMemory,
    compute_string_similarity,
    normalize_entity_name,
    normalize_value,
)


@dataclass
class CandidateAnalysis:
    """Detailed comparison metrics between an incoming memory and an existing memory."""

    existing_memory: Memory
    entity_match_score: float
    attribute_match_score: float
    context_match_score: float
    value_match_score: float
    semantic_similarity: float
    conflict_type: str  # DUPLICATE | VALUE_CONTRADICTION | PARTIAL_REFINEMENT | CONTEXT_DIVERGENCE | ENTITY_DIVERGENCE | NONE
    severity: str  # LOW | MEDIUM | HIGH | CRITICAL


class ConflictDetector:
    """Analyzes incoming claims against active memories to detect duplicates & contradictions."""

    @staticmethod
    def compute_tfidf_similarities(
        incoming_text: str,
        existing_texts: List[str],
    ) -> List[float]:
        """Compute TF-IDF cosine similarity between incoming text and each existing memory text."""
        if not existing_texts:
            return []
        corpus = [incoming_text] + existing_texts
        try:
            vectorizer = TfidfVectorizer(
                lowercase=True,
                ngram_range=(1, 2),
                token_pattern=r"(?u)\b[a-zA-Z0-9_.]+\b",
            )
            matrix = vectorizer.fit_transform(corpus)
            sims = cosine_similarity(matrix[0:1], matrix[1:]).flatten()
            return [round(float(s), 4) for s in sims]
        except ValueError:
            # Fallback if corpus contains only empty/unparseable tokens
            return [
                compute_string_similarity(incoming_text, text)
                for text in existing_texts
            ]

    @staticmethod
    def _is_value_refinement(existing_val: str, incoming_val: str, value_sim: float) -> bool:
        """
        Determine whether incoming_val refines/clarifies existing_val rather than replacing it.
        Examples:
        - "3.10" -> "3.10.14" (patch refinement)
        - "Python 3.10" -> "Python 3.10 with FastAPI" (extension)
        - "PostgreSQL" -> "PostgreSQL 16" (specificity refinement)
        """
        e = normalize_value(existing_val).lower()
        i = normalize_value(incoming_val).lower()
        if not e or not i or e == i:
            return False

        # Strict containment / prefix refinement with delimiter boundary
        if (i.startswith(e + ".") or i.startswith(e + " ") or e.startswith(i + " ")):
            return True

        # Token subset expansion (e.g. "PostgreSQL" -> "PostgreSQL 16.2")
        e_tokens = set(e.split())
        i_tokens = set(i.split())
        if e_tokens and i_tokens and (e_tokens.issubset(i_tokens) or i_tokens.issubset(e_tokens)):
            return True

        # High lexical overlap without a clean major.minor version flip (e.g., 3.10 vs 3.12 is NOT refinement)
        if value_sim >= 0.72 and not ConflictDetector._is_distinct_version_change(e, i):
            return True

        return False

    @staticmethod
    def _is_distinct_version_change(val_a: str, val_b: str) -> bool:
        """Detect clear numeric/version divergence such as 3.10 vs 3.12 or 8080 vs 9090."""
        a = val_a.strip().lower()
        b = val_b.strip().lower()
        # If both look like version numbers or integers and differ at major/minor level
        if a != b and any(ch.isdigit() for ch in a) and any(ch.isdigit() for ch in b):
            a_parts = a.split(".")
            b_parts = b.split(".")
            if len(a_parts) >= 2 and len(b_parts) >= 2:
                if a_parts[:2] != b_parts[:2]:
                    return True
            if a.isdigit() and b.isdigit() and a != b:
                return True
        return False

    @classmethod
    def analyze_candidates(
        cls,
        incoming_raw: str,
        extracted: ExtractedMemory,
        active_memories: List[Memory],
    ) -> List[CandidateAnalysis]:
        """Compare incoming memory against all active memories and classify relationships."""
        if not active_memories:
            return []

        existing_texts = [
            f"{m.entity_name} {m.attribute} {m.value} {m.context} {m.raw_content}"
            for m in active_memories
        ]
        incoming_combined = (
            f"{extracted.entity} {extracted.attribute} {extracted.value} {extracted.context} {incoming_raw}"
        )
        semantic_sims = cls.compute_tfidf_similarities(incoming_combined, existing_texts)

        norm_in_entity = normalize_entity_name(extracted.entity)
        norm_in_attr = extracted.attribute.lower().strip()
        norm_in_ctx = extracted.context.lower().strip()
        norm_in_val = normalize_value(extracted.value).lower()

        analyses: List[CandidateAnalysis] = []

        for mem, sem_sim in zip(active_memories, semantic_sims):
            norm_ex_entity = normalize_entity_name(mem.entity_name)
            norm_ex_attr = mem.attribute.lower().strip()
            norm_ex_ctx = mem.context.lower().strip()
            norm_ex_val = normalize_value(mem.value).lower()

            entity_score = (
                1.0
                if norm_in_entity == norm_ex_entity
                else compute_string_similarity(norm_in_entity, norm_ex_entity)
            )
            attr_score = (
                1.0
                if norm_in_attr == norm_ex_attr
                else compute_string_similarity(norm_in_attr, norm_ex_attr)
            )
            context_score = 1.0 if norm_in_ctx == norm_ex_ctx else 0.0
            value_score = (
                1.0
                if norm_in_val == norm_ex_val
                else compute_string_similarity(norm_in_val, norm_ex_val)
            )

            same_entity = entity_score >= 0.88
            same_attr = attr_score >= 0.85
            same_context = context_score == 1.0
            same_value = value_score >= 0.96

            conflict_type = "NONE"
            severity = "LOW"

            if same_entity and same_attr and same_context and same_value:
                conflict_type = "DUPLICATE"
                severity = "LOW"
            elif (
                same_entity
                and same_context
                and sem_sim >= DUPLICATE_SIMILARITY_THRESHOLD
                and value_score >= 0.85
            ):
                conflict_type = "DUPLICATE"
                severity = "LOW"
            elif same_entity and same_attr and same_context and not same_value:
                if cls._is_value_refinement(mem.value, extracted.value, value_score):
                    conflict_type = "PARTIAL_REFINEMENT"
                    severity = "MEDIUM"
                else:
                    conflict_type = "VALUE_CONTRADICTION"
                    severity = "HIGH"
            elif same_entity and same_attr and not same_context:
                conflict_type = "CONTEXT_DIVERGENCE"
                severity = "LOW"
            elif not same_entity and (same_attr or sem_sim >= SEMANTIC_CONFLICT_THRESHOLD):
                conflict_type = "ENTITY_DIVERGENCE"
                severity = "LOW"
            elif same_entity and not same_attr and sem_sim >= SEMANTIC_CONFLICT_THRESHOLD:
                conflict_type = "ENTITY_DIVERGENCE"
                severity = "LOW"

            if conflict_type != "NONE":
                analyses.append(
                    CandidateAnalysis(
                        existing_memory=mem,
                        entity_match_score=entity_score,
                        attribute_match_score=attr_score,
                        context_match_score=context_score,
                        value_match_score=value_score,
                        semantic_similarity=sem_sim,
                        conflict_type=conflict_type,
                        severity=severity,
                    )
                )

        # Prioritize most critical / direct matches first
        priority_order = {
            "DUPLICATE": 0,
            "VALUE_CONTRADICTION": 1,
            "PARTIAL_REFINEMENT": 2,
            "CONTEXT_DIVERGENCE": 3,
            "ENTITY_DIVERGENCE": 4,
        }
        analyses.sort(
            key=lambda a: (priority_order.get(a.conflict_type, 9), -a.semantic_similarity)
        )
        return analyses
