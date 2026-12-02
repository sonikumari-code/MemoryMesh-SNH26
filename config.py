"""Central configuration for MemoryMesh (SNH-AI-03)."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "memorymesh.db"
DATABASE_URL = f"sqlite:///{DB_PATH}"
SAMPLE_DATA_PATH = DATA_DIR / "sample_memories.json"

# Ensure data directory exists at import time
DATA_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Similarity & Decision Thresholds
# ---------------------------------------------------------------------------
DUPLICATE_SIMILARITY_THRESHOLD = 0.90
SEMANTIC_CONFLICT_THRESHOLD = 0.55
PARTIAL_VALUE_SIMILARITY_THRESHOLD = 0.45

# Source reliability & confidence thresholds
MIN_RELIABILITY_THRESHOLD = 0.45
HIGH_RELIABILITY_THRESHOLD = 0.75
RELIABILITY_DOMINANCE_MARGIN = 0.25
LOW_CONFIDENCE_THRESHOLD = 0.60
VERIFIED_CONFIDENCE_BONUS = 0.12

# Single-valued attributes: only one active value per (entity, context) at a time
SINGLE_VALUED_ATTRIBUTES = {
    "python_version",
    "version",
    "os_version",
    "database_engine",
    "status",
    "owner",
    "lead",
    "port",
    "host",
    "ip_address",
    "region",
    "deployment_tier",
    "runtime",
    "framework",
    "license",
    "role",
    "location",
    "budget",
    "deadline",
    "api_endpoint",
}

# Source reliability defaults
SOURCE_RELIABILITY_DEFAULTS = {
    "official_pipeline": 0.95,
    "monitoring_agent": 0.90,
    "admin_user": 0.88,
    "system_api": 0.85,
    "documentation": 0.80,
    "user_input": 0.65,
    "external_feed": 0.55,
    "unverified_claim": 0.25,
}

# Valid statuses & decisions
MEMORY_STATUSES = {
    "ACTIVE",
    "SUPERSEDED",
    "MODIFIED",
    "REJECTED",
    "CONFLICTING",
    "ARCHIVED",
}

DECISION_TYPES = {
    "ADD",
    "REPLACE",
    "MODIFY",
    "COEXIST",
    "REJECT",
}

RELATIONSHIP_TYPES = {
    "SUPERSEDES",
    "MODIFIES",
    "COEXISTS_WITH",
    "CONTRADICTS",
    "CORROBORATES",
    "CONTEXT_VARIANT",
}

# Dark-mode visual theme palette
THEME_COLORS = {
    "bg_primary": "#0B0F19",
    "bg_secondary": "#111827",
    "bg_card": "#161F30",
    "border": "#263248",
    "text_primary": "#F3F4F6",
    "text_muted": "#9CA3AF",
    "accent_cyan": "#06B6D4",
    "accent_indigo": "#6366F1",
    "success": "#10B981",
    "warning": "#F59E0B",
    "danger": "#EF4444",
    "purple": "#A855F7",
    "slate": "#64748B",
}

DECISION_COLORS = {
    "ADD": "#06B6D4",
    "REPLACE": "#F59E0B",
    "MODIFY": "#A855F7",
    "COEXIST": "#10B981",
    "REJECT": "#EF4444",
}

STATUS_COLORS = {
    "ACTIVE": "#10B981",
    "SUPERSEDED": "#64748B",
    "MODIFIED": "#A855F7",
    "REJECTED": "#EF4444",
    "CONFLICTING": "#F59E0B",
    "ARCHIVED": "#475569",
}
