"""Multi-factor confidence scoring engine for MemoryMesh."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from config import VERIFIED_CONFIDENCE_BONUS


class ConfidenceEngine:
    """Computes and updates memory confidence from reliability, recency, and corroboration."""

    @staticmethod
    def score_memory(
        reliability: float,
        is_verified: bool = False,
        corroboration_count: int = 1,
        event_timestamp: Optional[datetime] = None,
        has_structured_triple: bool = True,
        reference_time: Optional[datetime] = None,
    ) -> float:
        """
        Compute normalized confidence score in [0.05, 0.99].

        Factors:
        - Source reliability (45%)
        - Recency decay (15%)
        - Structural specificity (15%)
        - Corroboration boost (up to +0.13)
        - Verification bonus (+0.12)
        """
        now = reference_time or datetime.now(timezone.utc).replace(tzinfo=None)
        ts = event_timestamp or now
        age_days = max(0.0, (now - ts).total_seconds() / 86400.0)

        # Gentle decay: 180-day half-scale so recent facts score higher without erasing history
        recency_factor = math.exp(-age_days / 180.0)
        specificity = 1.0 if has_structured_triple else 0.65
        corroboration_bonus = min(0.13, 0.05 * math.log1p(max(0, corroboration_count - 1)))
        verification_bonus = VERIFIED_CONFIDENCE_BONUS if is_verified else 0.0

        raw_score = (
            0.50 * reliability
            + 0.15 * recency_factor
            + 0.12 * specificity
            + corroboration_bonus
            + verification_bonus
        )
        # Scale slightly upward for verified high-reliability inputs while clamping strictly
        return round(max(0.05, min(0.99, raw_score)), 4)

    @staticmethod
    def boost_on_corroboration(
        current_confidence: float,
        new_reliability: float,
        new_corroboration_count: int,
    ) -> float:
        """Increase confidence smoothly when an independent or repeat source corroborates a fact."""
        increment = 0.03 * max(0.2, new_reliability) / math.sqrt(max(1, new_corroboration_count - 1))
        return round(min(0.99, current_confidence + increment), 4)

    @staticmethod
    def explain_score(
        reliability: float,
        is_verified: bool,
        corroboration_count: int,
        event_timestamp: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Return a structured breakdown of confidence components for UI explainability."""
        final = ConfidenceEngine.score_memory(
            reliability=reliability,
            is_verified=is_verified,
            corroboration_count=corroboration_count,
            event_timestamp=event_timestamp,
        )
        return {
            "final_confidence": final,
            "source_reliability": round(reliability, 4),
            "verified_bonus": VERIFIED_CONFIDENCE_BONUS if is_verified else 0.0,
            "corroboration_count": corroboration_count,
        }
