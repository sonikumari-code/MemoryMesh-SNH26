"""Intelligent Decision Engine producing REPLACE, MODIFY, COEXIST, REJECT, or ADD."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

from config import (
    HIGH_RELIABILITY_THRESHOLD,
    LOW_CONFIDENCE_THRESHOLD,
    MIN_RELIABILITY_THRESHOLD,
    RELIABILITY_DOMINANCE_MARGIN,
    SINGLE_VALUED_ATTRIBUTES,
)
from core.conflict_detector import CandidateAnalysis
from utils.helpers import ExtractedMemory


@dataclass
class DecisionOutcome:
    """Structured decision with target memory references and explainable trace."""

    decision: str  # ADD | REPLACE | MODIFY | COEXIST | REJECT
    sub_decision: str
    is_duplicate: bool
    conflict_type: str
    severity: str
    explanation: str
    rule_trace: List[str] = field(default_factory=list)
    primary_candidate: Optional[CandidateAnalysis] = None
    related_candidates: List[CandidateAnalysis] = field(default_factory=list)
    requires_manual_review: bool = False


class DecisionEngine:
    """Evaluates multi-factor conflict signals and picks a deterministic, explainable action."""

    @staticmethod
    def _build_rule_trace(
        matched_conditions: str,
        confidence_factors: str,
        selected_rule: str,
        decision_reason: str,
        final_decision: str,
    ) -> List[str]:
        """Construct a consistent, human-readable 5-part audit rule trace."""
        return [
            f"Matched Conditions: {matched_conditions}",
            f"Confidence Factors: {confidence_factors}",
            f"Selected Rule: {selected_rule}",
            f"Decision Reason: {decision_reason}",
            f"Final Decision: {final_decision}",
        ]

    @classmethod
    def evaluate(
        cls,
        extracted: ExtractedMemory,
        incoming_reliability: float,
        incoming_confidence: float,
        incoming_verified: bool,
        incoming_timestamp: datetime,
        candidates: List[CandidateAnalysis],
    ) -> DecisionOutcome:
        """
        Evaluate incoming memory against candidate analyses.

        Decision precedence:
        1. Duplicate -> REJECT (sub_decision=DUPLICATE, corroborates existing)
        2. Direct conflict on same (entity, attribute, context):
           a) Reliability / stale check -> REJECT
           b) Refinement or low-confidence correction -> MODIFY
           c) Authoritative update / single-valued supersession -> REPLACE
        3. Context divergence -> COEXIST
        4. Entity divergence / shared attribute -> COEXIST
        5. No conflict/related candidates -> ADD
        """
        incoming_factors = (
            f"incoming_reliability={incoming_reliability:.2f}, "
            f"verified={incoming_verified}, incoming_confidence={incoming_confidence:.2f}"
        )

        if not candidates:
            return DecisionOutcome(
                decision="ADD",
                sub_decision="NEW_KNOWLEDGE",
                is_duplicate=False,
                conflict_type="NONE",
                severity="LOW",
                explanation=(
                    f"Stored new active memory for '{extracted.entity}' "
                    f"({extracted.attribute} = '{extracted.value}', context='{extracted.context}') "
                    f"with confidence {incoming_confidence:.2f}."
                ),
                rule_trace=cls._build_rule_trace(
                    matched_conditions=(
                        f"0 overlapping or conflicting active memories found for "
                        f"entity='{extracted.entity}', attribute='{extracted.attribute}', context='{extracted.context}'."
                    ),
                    confidence_factors=incoming_factors,
                    selected_rule="RULE_NEW_KNOWLEDGE_ADD",
                    decision_reason="No duplicate, contradiction, or context/entity divergence detected.",
                    final_decision="ADD (NEW_KNOWLEDGE)",
                ),
            )

        # 1. Duplicate Detection
        duplicates = [c for c in candidates if c.conflict_type == "DUPLICATE"]
        if duplicates:
            top = duplicates[0]
            ex = top.existing_memory
            return DecisionOutcome(
                decision="REJECT",
                sub_decision="DUPLICATE",
                is_duplicate=True,
                conflict_type="DUPLICATE",
                severity="LOW",
                explanation=(
                    f"Duplicate detected against active Memory #{ex.id} "
                    f"('{ex.raw_content}'). Rejected redundant entry and boosted "
                    f"existing memory corroboration."
                ),
                rule_trace=cls._build_rule_trace(
                    matched_conditions=(
                        f"Matched Memory #{ex.id} on entity='{ex.entity_name}' (score={top.entity_match_score:.2f}), "
                        f"attribute='{ex.attribute}' (score={top.attribute_match_score:.2f}), "
                        f"context='{ex.context}' (score={top.context_match_score:.2f}), "
                        f"value_match={top.value_match_score:.2f}, sem_sim={top.semantic_similarity:.2f}, "
                        f"conflict_type=DUPLICATE."
                    ),
                    confidence_factors=(
                        f"existing_confidence={ex.confidence:.2f} (corroborations={ex.corroboration_count}), "
                        f"{incoming_factors}"
                    ),
                    selected_rule="RULE_DUPLICATE_REJECT",
                    decision_reason=(
                        f"Incoming claim duplicates active Memory #{ex.id}; blocked redundant insertion "
                        f"and corroborated existing record."
                    ),
                    final_decision="REJECT (DUPLICATE)",
                ),
                primary_candidate=top,
                related_candidates=duplicates,
            )

        # 2. Direct Same-Entity, Same-Attribute, Same-Context Conflicts
        direct_conflicts = [
            c
            for c in candidates
            if c.conflict_type in {"VALUE_CONTRADICTION", "PARTIAL_REFINEMENT"}
        ]
        if direct_conflicts:
            top = direct_conflicts[0]
            existing = top.existing_memory
            pair_conditions = (
                f"Direct match with Memory #{existing.id} on entity='{existing.entity_name}' "
                f"(score={top.entity_match_score:.2f}), attribute='{existing.attribute}' "
                f"(score={top.attribute_match_score:.2f}), context='{existing.context}' "
                f"(score={top.context_match_score:.2f}); existing='{existing.value}' vs "
                f"incoming='{extracted.value}' (value_sim={top.value_match_score:.2f}, "
                f"sem_sim={top.semantic_similarity:.2f}, conflict_type={top.conflict_type})."
            )
            pair_factors = (
                f"existing(rel={existing.reliability:.2f}, conf={existing.confidence:.2f}, "
                f"verified={existing.is_verified}) vs incoming(rel={incoming_reliability:.2f}, "
                f"conf={incoming_confidence:.2f}, verified={incoming_verified})"
            )

            # 2a. Reliability / Verification Gate -> REJECT (evaluated before supersession)
            unreliable_below_min = (
                not incoming_verified
                and incoming_reliability < MIN_RELIABILITY_THRESHOLD
                and (
                    existing.is_verified
                    or (existing.reliability - incoming_reliability) >= RELIABILITY_DOMINANCE_MARGIN
                )
            )
            significantly_weaker = (
                not incoming_verified
                and existing.is_verified
                and (existing.reliability - incoming_reliability) >= 0.30
            )
            unverified_against_verified = (
                not incoming_verified
                and incoming_reliability < HIGH_RELIABILITY_THRESHOLD
                and existing.is_verified
            )
            stale_weaker_claim = (
                incoming_timestamp < existing.event_timestamp
                and incoming_reliability <= existing.reliability
                and not (incoming_verified and not existing.is_verified)
            )
            unverified_weaker_contradiction = (
                top.conflict_type == "VALUE_CONTRADICTION"
                and not incoming_verified
                and incoming_reliability < HIGH_RELIABILITY_THRESHOLD
                and (
                    incoming_confidence < existing.confidence
                    or incoming_reliability < existing.reliability
                )
            )

            if unreliable_below_min or significantly_weaker or unverified_against_verified:
                return DecisionOutcome(
                    decision="REJECT",
                    sub_decision="UNRELIABLE_SOURCE",
                    is_duplicate=False,
                    conflict_type="LOW_RELIABILITY_CLAIM",
                    severity="HIGH",
                    explanation=(
                        f"Rejected incoming claim '{extracted.value}' for '{extracted.entity}' "
                        f"(source reliability {incoming_reliability:.2f}, verified={incoming_verified}) because it contradicts "
                        f"higher-authority Memory #{existing.id} ('{existing.value}', reliability {existing.reliability:.2f}, "
                        f"verified={existing.is_verified})."
                    ),
                    rule_trace=cls._build_rule_trace(
                        matched_conditions=pair_conditions,
                        confidence_factors=pair_factors,
                        selected_rule="RULE_UNRELIABLE_SOURCE_REJECT",
                        decision_reason=(
                            f"Reliability gate triggered: unverified incoming source (rel={incoming_reliability:.2f}, "
                            f"verified={incoming_verified}) cannot override Memory #{existing.id} "
                            f"(rel={existing.reliability:.2f}, verified={existing.is_verified})."
                        ),
                        final_decision="REJECT (UNRELIABLE_SOURCE)",
                    ),
                    primary_candidate=top,
                    related_candidates=direct_conflicts,
                )

            if stale_weaker_claim:
                return DecisionOutcome(
                    decision="REJECT",
                    sub_decision="STALE_CLAIM",
                    is_duplicate=False,
                    conflict_type="VALUE_CONTRADICTION",
                    severity="MEDIUM",
                    explanation=(
                        f"Rejected outdated claim '{extracted.value}' dated {incoming_timestamp.strftime('%Y-%m-%d %H:%M')} "
                        f"because newer Memory #{existing.id} ('{existing.value}') already holds authoritative state."
                    ),
                    rule_trace=cls._build_rule_trace(
                        matched_conditions=(
                            f"{pair_conditions} Temporal check: incoming={incoming_timestamp.isoformat()} "
                            f"< existing={existing.event_timestamp.isoformat()}."
                        ),
                        confidence_factors=pair_factors,
                        selected_rule="RULE_STALE_CLAIM_REJECT",
                        decision_reason=(
                            f"Temporal gate triggered: incoming timestamp precedes Memory #{existing.id} "
                            f"without superior source reliability."
                        ),
                        final_decision="REJECT (STALE_CLAIM)",
                    ),
                    primary_candidate=top,
                    related_candidates=direct_conflicts,
                )

            if unverified_weaker_contradiction:
                return DecisionOutcome(
                    decision="REJECT",
                    sub_decision="UNRELIABLE_SOURCE",
                    is_duplicate=False,
                    conflict_type="LOW_RELIABILITY_CLAIM",
                    severity="HIGH",
                    explanation=(
                        f"Rejected unverified contradictory claim '{extracted.value}' for '{extracted.entity}' "
                        f"(reliability {incoming_reliability:.2f}, confidence {incoming_confidence:.2f}, verified=False) "
                        f"because it does not meet high reliability ({HIGH_RELIABILITY_THRESHOLD:.2f}) and has weaker "
                        f"standing than Memory #{existing.id} ('{existing.value}', reliability {existing.reliability:.2f}, "
                        f"confidence {existing.confidence:.2f})."
                    ),
                    rule_trace=cls._build_rule_trace(
                        matched_conditions=(
                            f"{pair_conditions} unverified_below_threshold=True "
                            f"(rel={incoming_reliability:.2f} < {HIGH_RELIABILITY_THRESHOLD:.2f})."
                        ),
                        confidence_factors=pair_factors,
                        selected_rule="RULE_UNRELIABLE_SOURCE_REJECT",
                        decision_reason=(
                            f"Unverified contradiction rejected: incoming claim (conf={incoming_confidence:.2f}, "
                            f"rel={incoming_reliability:.2f}) is weaker than existing Memory #{existing.id} "
                            f"(conf={existing.confidence:.2f}, rel={existing.reliability:.2f})."
                        ),
                        final_decision="REJECT (UNRELIABLE_SOURCE)",
                    ),
                    primary_candidate=top,
                    related_candidates=direct_conflicts,
                )

            # 2b. Partial Refinement or Correction of Low-Confidence Record -> MODIFY
            authoritative_update = (
                incoming_verified
                or incoming_reliability >= HIGH_RELIABILITY_THRESHOLD
            )
            is_low_conf_correction = (
                existing.confidence < LOW_CONFIDENCE_THRESHOLD
                and (authoritative_update or incoming_confidence > existing.confidence + 0.05)
                and not (
                    extracted.attribute in SINGLE_VALUED_ATTRIBUTES
                    and top.conflict_type == "VALUE_CONTRADICTION"
                    and authoritative_update
                )
            )
            if top.conflict_type == "PARTIAL_REFINEMENT" or is_low_conf_correction:
                return DecisionOutcome(
                    decision="MODIFY",
                    sub_decision="REFINEMENT_CORRECTION",
                    is_duplicate=False,
                    conflict_type=top.conflict_type,
                    severity="MEDIUM",
                    explanation=(
                        f"Modified/refined Memory #{existing.id} for '{extracted.entity}' ({extracted.attribute}): "
                        f"'{existing.value}' updated to more precise/corrected value '{extracted.value}' "
                        f"while archiving previous snapshot."
                    ),
                    rule_trace=cls._build_rule_trace(
                        matched_conditions=(
                            f"{pair_conditions} Low-confidence correction={is_low_conf_correction}."
                        ),
                        confidence_factors=pair_factors,
                        selected_rule="RULE_REFINEMENT_CORRECTION_MODIFY",
                        decision_reason=(
                            f"Incoming value '{extracted.value}' refines or corrects Memory #{existing.id} "
                            f"('{existing.value}'); previous version archived as MODIFIED."
                        ),
                        final_decision="MODIFY (REFINEMENT_CORRECTION)",
                    ),
                    primary_candidate=top,
                    related_candidates=direct_conflicts,
                )

            # 2c. Authoritative / Temporal Update -> REPLACE
            is_single_valued = extracted.attribute in SINGLE_VALUED_ATTRIBUTES
            if is_single_valued and authoritative_update:
                return DecisionOutcome(
                    decision="REPLACE",
                    sub_decision="TEMPORAL_SUPERSESSION",
                    is_duplicate=False,
                    conflict_type="VALUE_CONTRADICTION",
                    severity="HIGH",
                    explanation=(
                        f"Replaced Memory #{existing.id} ('{existing.value}') with newer authoritative value "
                        f"'{extracted.value}' for '{extracted.entity}' ({extracted.attribute}, context='{extracted.context}'). "
                        f"Historical memory preserved with closed validity interval."
                    ),
                    rule_trace=cls._build_rule_trace(
                        matched_conditions=(
                            f"{pair_conditions} single_valued={is_single_valued}, authoritative_update={authoritative_update}."
                        ),
                        confidence_factors=pair_factors,
                        selected_rule="RULE_TEMPORAL_SUPERSESSION_REPLACE",
                        decision_reason=(
                            f"Single-valued attribute '{extracted.attribute}' received authoritative update "
                            f"(verified={incoming_verified}, rel={incoming_reliability:.2f}) superseding Memory #{existing.id} "
                            f"while closing its validity window."
                        ),
                        final_decision="REPLACE (TEMPORAL_SUPERSESSION)",
                    ),
                    primary_candidate=top,
                    related_candidates=direct_conflicts,
                )

            # Fallback for non-single-valued attributes or confidence supersession
            if incoming_confidence > existing.confidence + 0.10:
                return DecisionOutcome(
                    decision="REPLACE",
                    sub_decision="CONFIDENCE_SUPERSESSION",
                    is_duplicate=False,
                    conflict_type="VALUE_CONTRADICTION",
                    severity="MEDIUM",
                    explanation=(
                        f"Replaced Memory #{existing.id} ('{existing.value}') with higher-confidence "
                        f"value '{extracted.value}'."
                    ),
                    rule_trace=cls._build_rule_trace(
                        matched_conditions=(
                            f"{pair_conditions} confidence_delta={incoming_confidence - existing.confidence:+.2f} (> +0.10)."
                        ),
                        confidence_factors=pair_factors,
                        selected_rule="RULE_CONFIDENCE_SUPERSESSION_REPLACE",
                        decision_reason=(
                            f"Incoming confidence ({incoming_confidence:.2f}) significantly exceeds "
                            f"Memory #{existing.id} ({existing.confidence:.2f})."
                        ),
                        final_decision="REPLACE (CONFIDENCE_SUPERSESSION)",
                    ),
                    primary_candidate=top,
                    related_candidates=direct_conflicts,
                )

            return DecisionOutcome(
                decision="COEXIST",
                sub_decision="CONFLICT_PENDING_REVIEW",
                is_duplicate=False,
                conflict_type="VALUE_CONTRADICTION",
                severity="MEDIUM",
                explanation=(
                    f"Stored alongside Memory #{existing.id} with conflict flag for human review because "
                    f"both sources have comparable reliability ({existing.reliability:.2f} vs {incoming_reliability:.2f})."
                ),
                rule_trace=cls._build_rule_trace(
                    matched_conditions=pair_conditions,
                    confidence_factors=pair_factors,
                    selected_rule="RULE_CONFLICT_PENDING_REVIEW_COEXIST",
                    decision_reason=(
                        "Comparable confidence/reliability on conflicting claim; retained both and flagged PENDING_REVIEW."
                    ),
                    final_decision="COEXIST (CONFLICT_PENDING_REVIEW)",
                ),
                primary_candidate=top,
                related_candidates=direct_conflicts,
                requires_manual_review=True,
            )

        # 3. Context Divergence (Same Entity + Attribute, Different Contexts) -> COEXIST
        context_divs = [c for c in candidates if c.conflict_type == "CONTEXT_DIVERGENCE"]
        if context_divs:
            top = context_divs[0]
            ex = top.existing_memory
            return DecisionOutcome(
                decision="COEXIST",
                sub_decision="CONTEXT_ISOLATION",
                is_duplicate=False,
                conflict_type="CONTEXT_DIVERGENCE",
                severity="LOW",
                explanation=(
                    f"Coexists with Memory #{ex.id} because contexts differ "
                    f"('{ex.context}' vs '{extracted.context}'). Both remain valid in their scopes."
                ),
                rule_trace=cls._build_rule_trace(
                    matched_conditions=(
                        f"Matched Memory #{ex.id} on entity='{ex.entity_name}' (score={top.entity_match_score:.2f}) "
                        f"and attribute='{ex.attribute}' (score={top.attribute_match_score:.2f}), "
                        f"but contexts differ ('{ex.context}' vs '{extracted.context}', ctx_score={top.context_match_score:.2f})."
                    ),
                    confidence_factors=f"existing_confidence={ex.confidence:.2f}, {incoming_factors}",
                    selected_rule="RULE_CONTEXT_ISOLATION_COEXIST",
                    decision_reason="Context isolation allows distinct values across separate environments/scopes.",
                    final_decision="COEXIST (CONTEXT_ISOLATION)",
                ),
                primary_candidate=top,
                related_candidates=context_divs,
            )

        # 4. Entity Divergence (Different Entities Sharing Domain/Attribute) -> COEXIST
        entity_divs = [c for c in candidates if c.conflict_type == "ENTITY_DIVERGENCE"]
        if entity_divs:
            top = entity_divs[0]
            ex = top.existing_memory
            return DecisionOutcome(
                decision="COEXIST",
                sub_decision="ENTITY_ISOLATION",
                is_duplicate=False,
                conflict_type="NONE",
                severity="LOW",
                explanation=(
                    f"Coexists cleanly with Memory #{ex.id}: distinct entity "
                    f"('{extracted.entity}' vs '{ex.entity_name}') introduces no contradiction."
                ),
                rule_trace=cls._build_rule_trace(
                    matched_conditions=(
                        f"Semantic/attribute overlap with Memory #{ex.id} (sem_sim={top.semantic_similarity:.2f}, "
                        f"attr_score={top.attribute_match_score:.2f}), but entities differ "
                        f"('{ex.entity_name}' vs '{extracted.entity}', entity_score={top.entity_match_score:.2f})."
                    ),
                    confidence_factors=f"existing_confidence={ex.confidence:.2f}, {incoming_factors}",
                    selected_rule="RULE_ENTITY_ISOLATION_COEXIST",
                    decision_reason="Distinct entities do not conflict; both remain independently active.",
                    final_decision="COEXIST (ENTITY_ISOLATION)",
                ),
                primary_candidate=top,
                related_candidates=entity_divs,
            )

        # Fallback ADD
        return DecisionOutcome(
            decision="ADD",
            sub_decision="NEW_KNOWLEDGE",
            is_duplicate=False,
            conflict_type="NONE",
            severity="LOW",
            explanation=f"Added new memory for '{extracted.entity}' ({extracted.attribute} = '{extracted.value}').",
            rule_trace=cls._build_rule_trace(
                matched_conditions=(
                    f"Evaluated {len(candidates)} candidate(s) for entity='{extracted.entity}', "
                    f"attribute='{extracted.attribute}', context='{extracted.context}'; no actionable conflict matched."
                ),
                confidence_factors=incoming_factors,
                selected_rule="RULE_NEW_KNOWLEDGE_ADD",
                decision_reason="No conflict rule triggered; storing as new active memory.",
                final_decision="ADD (NEW_KNOWLEDGE)",
            ),
        )
