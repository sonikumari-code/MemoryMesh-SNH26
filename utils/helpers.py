"""Lightweight NLP extraction, normalization, and datetime helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Optional

from dateutil import parser as date_parser


@dataclass
class ExtractedMemory:
    """Structured representation parsed from raw memory text."""

    entity: str
    attribute: str
    value: str
    context: str
    entity_type: str = "general"


CONTEXT_SYNONYMS = {
    "prod": "production",
    "production": "production",
    "live": "production",
    "dev": "development",
    "development": "development",
    "local": "development",
    "stage": "staging",
    "staging": "staging",
    "qa": "qa",
    "test": "testing",
    "testing": "testing",
    "uat": "uat",
    "dr": "disaster_recovery",
    "global": "global",
}

ATTRIBUTE_SYNONYMS = {
    "python": "python_version",
    "python version": "python_version",
    "python_version": "python_version",
    "py version": "python_version",
    "node": "node_version",
    "nodejs": "node_version",
    "node version": "node_version",
    "java": "java_version",
    "java version": "java_version",
    "database": "database_engine",
    "db": "database_engine",
    "db engine": "database_engine",
    "database engine": "database_engine",
    "database_engine": "database_engine",
    "port": "port",
    "host": "host",
    "ip": "ip_address",
    "ip address": "ip_address",
    "os": "os_version",
    "operating system": "os_version",
    "framework": "framework",
    "runtime": "runtime",
    "status": "status",
    "state": "status",
    "health": "status",
    "owner": "owner",
    "maintainer": "owner",
    "lead": "lead",
    "region": "region",
    "tier": "deployment_tier",
    "environment": "environment",
    "version": "version",
    "endpoint": "api_endpoint",
    "api endpoint": "api_endpoint",
    "budget": "budget",
    "deadline": "deadline",
    "role": "role",
    "location": "location",
}

ENTITY_TYPE_HINTS = {
    "server": "server",
    "node": "server",
    "host": "server",
    "cluster": "infrastructure",
    "db": "database",
    "database": "database",
    "postgres": "database",
    "redis": "database",
    "service": "service",
    "api": "service",
    "gateway": "service",
    "worker": "service",
    "pipeline": "pipeline",
    "app": "application",
    "model": "ai_model",
}


def normalize_entity_name(name: str) -> str:
    """Canonical lowercase key for entity matching."""
    cleaned = re.sub(r"[^a-zA-Z0-9\s_-]", "", name.strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
    return cleaned or "unknown_entity"


def infer_entity_type(entity_name: str) -> str:
    """Guess a clean entity category from its name."""
    lowered = entity_name.lower()
    for keyword, etype in ENTITY_TYPE_HINTS.items():
        if keyword in lowered:
            return etype
    return "general"


def normalize_context(context: Optional[str]) -> str:
    """Normalize context labels such as prod -> production."""
    if not context or not context.strip():
        return "global"
    cleaned = re.sub(r"[^a-zA-Z0-9_\s-]", "", context.strip()).lower()
    cleaned = re.sub(r"[\s-]+", "_", cleaned).strip("_")
    return CONTEXT_SYNONYMS.get(cleaned, cleaned or "global")


def normalize_attribute(attr: str) -> str:
    """Normalize attribute names to canonical snake_case keys."""
    cleaned = re.sub(r"[^a-zA-Z0-9_\s-]", " ", attr.strip()).lower()
    spaced = re.sub(r"[\s_-]+", " ", cleaned).strip()
    if spaced in ATTRIBUTE_SYNONYMS:
        return ATTRIBUTE_SYNONYMS[spaced]
    snake = re.sub(r"[\s-]+", "_", spaced).strip("_")
    return ATTRIBUTE_SYNONYMS.get(snake, snake or "fact")


def normalize_value(val: str) -> str:
    """Normalize value strings while preserving meaningful version numbers & text."""
    cleaned = re.sub(r"\s+", " ", val.strip()).rstrip(".")
    # Normalize "Python 3.10" inside value when attribute is python_version
    cleaned = re.sub(r"^v(?=\d)", "", cleaned, flags=re.IGNORECASE)
    return cleaned


def compute_string_similarity(a: str, b: str) -> float:
    """Return normalized [0, 1] similarity between two strings."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return round(SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio(), 4)


def _extract_context_from_text(text: str) -> tuple[str, str]:
    """Extract environment/context prefix or suffix from natural text."""
    # Pattern 1: Leading "In Production, ..." or "On Dev: ..." or "[Staging] ..."
    prefix_match = re.match(
        r"^(?:\[(?P<bctx>[^\]]+)\]\s*|(?P<prep>in|on|for|during)\s+(?P<ctx>[A-Za-z0-9_-]+(?:\s+environment)?)\s*[,:]\s*)(?P<rest>.+)$",
        text,
        flags=re.IGNORECASE,
    )
    if prefix_match:
        raw_ctx = prefix_match.group("bctx") or prefix_match.group("ctx")
        raw_ctx = re.sub(r"\s+environment$", "", raw_ctx, flags=re.IGNORECASE)
        return normalize_context(raw_ctx), prefix_match.group("rest").strip()

    # Pattern 2: Leading "Production: ..." or "Development - ..."
    colon_match = re.match(
        r"^(?P<ctx>production|prod|development|dev|staging|stage|testing|test|qa|uat|global)\s*[:\-]\s*(?P<rest>.+)$",
        text,
        flags=re.IGNORECASE,
    )
    if colon_match:
        return normalize_context(colon_match.group("ctx")), colon_match.group("rest").strip()

    # Pattern 3: Trailing "... in production" or "... in development environment"
    suffix_match = re.match(
        r"^(?P<rest>.+?)\s+(?:in|on|for)\s+(?:the\s+)?(?P<ctx>production|prod|development|dev|staging|stage|testing|test|qa|uat)\s*(?:environment|env)?\.?$",
        text,
        flags=re.IGNORECASE,
    )
    if suffix_match:
        return normalize_context(suffix_match.group("ctx")), suffix_match.group("rest").strip()

    # Pattern 4: Inline "Production Server A ..." or "Development Server A ..."
    inline_prefix = re.match(
        r"^(?P<ctx>production|prod|development|dev|staging|stage)\s+(?P<rest>(?:server|service|db|database|api|node|cluster|app)\b.+)$",
        text,
        flags=re.IGNORECASE,
    )
    if inline_prefix:
        return normalize_context(inline_prefix.group("ctx")), inline_prefix.group("rest").strip()

    return "global", text


def _extract_tech_or_version_pattern(statement: str) -> Optional[tuple[str, str, str]]:
    """Detect common technology/version/port/database claims cleanly."""
    # e.g., "Server A runs Python 3.10", "Server B uses Python 3.12", "Server A Python 3.10"
    tech_match = re.match(
        r"^(?P<entity>.+?)\s+(?:(?:currently\s+)?(?:runs|uses|has|is\s+running|is\s+on|upgraded\s+to|downgraded\s+to|at)\s+)?(?P<tech>python|node\.?js|node|java|go|golang|rust|ruby|php|postgresql|postgres|mysql|mongodb|redis|ubuntu|debian|docker|kubernetes)\s*(?:version\s*)?(?P<val>v?\d+(?:\.\d+)*[^\s,;]*(?:\s+with\s+.+)?)?$",
        statement,
        flags=re.IGNORECASE,
    )
    if tech_match and tech_match.group("val"):
        entity = tech_match.group("entity").strip(" ,:-")
        tech = tech_match.group("tech").lower().replace(".", "")
        val = normalize_value(tech_match.group("val"))
        if tech in {"python", "node", "nodejs", "java", "go", "golang", "rust", "ruby", "php"}:
            attr = normalize_attribute(f"{tech} version")
        elif tech in {"postgresql", "postgres", "mysql", "mongodb", "redis"}:
            attr = "database_engine"
            val = f"{tech_match.group('tech')} {val}".strip()
        elif tech in {"ubuntu", "debian"}:
            attr = "os_version"
            val = f"{tech_match.group('tech')} {val}".strip()
        else:
            attr = normalize_attribute(tech)
        return entity, attr, val

    # e.g., "Payment API runs on port 8080"
    port_match = re.match(
        r"^(?P<entity>.+?)\s+(?:runs\s+on|listens\s+on|uses|is\s+on)\s+port\s+(?P<val>\d{2,5})$",
        statement,
        flags=re.IGNORECASE,
    )
    if port_match:
        return port_match.group("entity").strip(), "port", port_match.group("val").strip()

    return None


def extract_memory_components(
    raw_content: str,
    entity_hint: Optional[str] = None,
    attribute_hint: Optional[str] = None,
    value_hint: Optional[str] = None,
    context_hint: Optional[str] = None,
) -> ExtractedMemory:
    """
    Parse natural-language or semi-structured memory text into (entity, attribute, value, context).
    Explicit user hints always take precedence when provided.
    """
    text = raw_content.strip().rstrip(".")
    detected_context, remainder = _extract_context_from_text(text)
    final_context = normalize_context(context_hint) if context_hint else detected_context

    extracted_entity: Optional[str] = None
    extracted_attr: Optional[str] = None
    extracted_val: Optional[str] = None

    # 1. Explicit "Entity | attribute = value" or "Entity: attribute is value"
    kv_match = re.match(
        r"^(?P<entity>[A-Za-z0-9_ .-]{2,60}?)\s*(?:\||->|:)\s*(?P<attr>[A-Za-z0-9_ .-]{2,50}?)\s*(?:=|is|:)\s*(?P<val>.+)$",
        remainder,
        flags=re.IGNORECASE,
    )
    if kv_match:
        extracted_entity = kv_match.group("entity").strip()
        extracted_attr = normalize_attribute(kv_match.group("attr"))
        extracted_val = normalize_value(kv_match.group("val"))

    # 2. "<Entity> <attribute> is/equals/was <value>"
    if not extracted_entity:
        attr_is_match = re.match(
            r"^(?P<entity>[A-Za-z0-9_ .-]{2,50}?)\s+(?P<attr>python\s+version|node\s+version|database\s+engine|os\s+version|status|owner|lead|port|host|ip\s+address|region|tier|framework|runtime|version|endpoint|budget|deadline|role|location)\s+(?:is|was|equals|=|set\s+to)\s+(?P<val>.+)$",
            remainder,
            flags=re.IGNORECASE,
        )
        if attr_is_match:
            extracted_entity = attr_is_match.group("entity").strip()
            extracted_attr = normalize_attribute(attr_is_match.group("attr"))
            extracted_val = normalize_value(attr_is_match.group("val"))

    # 3. Technology/version heuristic ("Server A runs Python 3.10")
    if not extracted_entity:
        tech_parsed = _extract_tech_or_version_pattern(remainder)
        if tech_parsed:
            extracted_entity, extracted_attr, extracted_val = tech_parsed

    # 4. General verb triple: "<Entity> runs/uses/has/is <Value>"
    if not extracted_entity:
        verb_match = re.match(
            r"^(?P<entity>[A-Za-z0-9_ .-]{2,50}?)\s+(?P<verb>runs|uses|has|is|supports|requires|owns|manages|targets|hosts|deploys)\s+(?P<val>.+)$",
            remainder,
            flags=re.IGNORECASE,
        )
        if verb_match:
            extracted_entity = verb_match.group("entity").strip()
            verb = verb_match.group("verb").lower()
            val_text = normalize_value(verb_match.group("val"))
            # Infer attribute from value keywords if possible
            lower_val = val_text.lower()
            if "postgres" in lower_val or "mysql" in lower_val or "mongo" in lower_val or "sqlite" in lower_val or "redis" in lower_val:
                extracted_attr = "database_engine"
            elif "python" in lower_val:
                extracted_attr = "python_version"
                val_text = re.sub(r"^python\s+", "", val_text, flags=re.IGNORECASE)
            elif verb == "is":
                extracted_attr = "status" if len(val_text.split()) <= 2 else "description"
            elif verb in {"runs", "uses"}:
                extracted_attr = "runtime"
            else:
                extracted_attr = normalize_attribute(verb)
            extracted_val = val_text

    # 5. Fallback if text has no obvious structure
    if not extracted_entity:
        words = remainder.split()
        extracted_entity = " ".join(words[:2]) if len(words) >= 2 else (words[0] if words else "General")
        extracted_attr = "statement"
        extracted_val = normalize_value(remainder)

    final_entity = entity_hint.strip() if entity_hint else extracted_entity
    final_attr = normalize_attribute(attribute_hint) if attribute_hint else (extracted_attr or "fact")
    final_val = normalize_value(value_hint) if value_hint else (extracted_val or remainder)

    return ExtractedMemory(
        entity=final_entity,
        attribute=final_attr,
        value=final_val,
        context=final_context,
        entity_type=infer_entity_type(final_entity),
    )


def parse_datetime_safe(value: object) -> datetime:
    """Parse ISO string or datetime into timezone-naive UTC datetime."""
    if value is None or value == "":
        return datetime.now(timezone.utc).replace(tzinfo=None)
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    if isinstance(value, str):
        parsed = date_parser.parse(value)
        if parsed.tzinfo is not None:
            return parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed
    raise ValueError(f"Unsupported datetime format: {value!r}")


def format_datetime(dt: Optional[datetime]) -> str:
    """Format a datetime cleanly for UI display."""
    if dt is None:
        return "Present"
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")
