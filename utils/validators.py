"""Input validation and sanitization utilities for MemoryMesh."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, Optional

from config import SOURCE_RELIABILITY_DEFAULTS
from utils.helpers import parse_datetime_safe


class ValidationError(ValueError):
    """Raised when incoming memory input fails schema or domain validation."""


def sanitize_text(text: Optional[str]) -> str:
    """Collapse excessive whitespace and strip control characters."""
    if text is None:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(text))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def validate_memory_payload(
    raw_content: str,
    source_name: str = "User Input",
    source_type: str = "user_input",
    reliability: Optional[float] = None,
    entity_name: Optional[str] = None,
    attribute: Optional[str] = None,
    value: Optional[str] = None,
    context: Optional[str] = None,
    event_timestamp: Optional[Any] = None,
    valid_from: Optional[Any] = None,
    valid_to: Optional[Any] = None,
) -> Dict[str, Any]:
    """Validate and normalize raw ingestion inputs before processing."""
    cleaned_content = sanitize_text(raw_content)
    if len(cleaned_content) < 3:
        raise ValidationError("Memory content must be at least 3 characters long.")
    if len(cleaned_content) > 4000:
        raise ValidationError("Memory content exceeds maximum length of 4000 characters.")

    cleaned_source = sanitize_text(source_name) or "User Input"
    cleaned_source_type = sanitize_text(source_type).lower() or "user_input"
    if cleaned_source_type not in SOURCE_RELIABILITY_DEFAULTS:
        cleaned_source_type = "user_input"

    if reliability is None:
        resolved_reliability = SOURCE_RELIABILITY_DEFAULTS[cleaned_source_type]
    else:
        try:
            resolved_reliability = float(reliability)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Reliability must be a numeric value between 0.0 and 1.0.") from exc
        if not (0.0 <= resolved_reliability <= 1.0):
            raise ValidationError("Reliability must be between 0.0 and 1.0.")

    parsed_event_ts = parse_datetime_safe(event_timestamp)
    parsed_valid_from = parse_datetime_safe(valid_from) if valid_from else parsed_event_ts
    parsed_valid_to: Optional[datetime] = parse_datetime_safe(valid_to) if valid_to else None

    if parsed_valid_to is not None and parsed_valid_from is not None:
        if parsed_valid_to < parsed_valid_from:
            raise ValidationError("'valid_to' cannot be earlier than 'valid_from'.")

    return {
        "raw_content": cleaned_content,
        "source_name": cleaned_source,
        "source_type": cleaned_source_type,
        "reliability": round(resolved_reliability, 4),
        "entity_name": sanitize_text(entity_name) or None,
        "attribute": sanitize_text(attribute) or None,
        "value": sanitize_text(value) or None,
        "context": sanitize_text(context) or None,
        "event_timestamp": parsed_event_ts,
        "valid_from": parsed_valid_from,
        "valid_to": parsed_valid_to,
    }
