# MemoryMesh Architecture & Technical Design (`SNH-AI-03`)

This document describes the implemented architecture, data model, ingestion workflow, and core reasoning engines of **MemoryMesh**.

---

## 1. System Architecture

MemoryMesh is organized as a modular four-layer Python application:

1. **Presentation Layer (`app.py`, `pages/`, `utils/ui_theme.py`)**: Dark-themed 8-page Streamlit interface providing KPI dashboards, dry-run previews, conflict resolution controls, interactive graphs, semantic/As-Of search, timelines, audit exports, and live scenario simulations.
2. **Orchestration & NLP Utilities (`core/memory_manager.py`, `utils/validators.py`, `utils/helpers.py`)**: Validates payloads, extracts structured `(entity, attribute, value, context)` tuples, coordinates engine calls, and commits outcomes transactionally.
3. **Intelligence & Graph Engines (`core/*.py`, `graph/memory_graph.py`)**:
   - `ConfidenceEngine`: Computes and boosts multi-factor confidence scores.
   - `ConflictDetector`: Computes TF-IDF cosine similarity and canonical field match scores.
   - `DecisionEngine`: Evaluates ordered conflict rules and produces structured 5-part Rule Traces.
   - `TemporalEngine`: Manages `[valid_from, valid_to)` intervals and point-in-time queries.
   - `ProvenanceTracker`: Tracks source reliability and immutable lifecycle history.
   - `RetrievalEngine`: Executes hybrid context-aware and As-Of retrieval.
   - `MemoryGraphBuilder`: Builds NetworkX `MultiDiGraph` structures and renders PyVis HTML graphs.
4. **Persistence Layer (`database/db.py`, `database/models.py`)**: SQLAlchemy 2.0 ORM backed by SQLite in WAL mode with foreign-key enforcement.

### Mermaid Architecture Diagram

```mermaid
flowchart TD
    User["User / AI Agent"] --> UI["Streamlit 8-Page Dark UI (app.py + pages/)"]
    UI --> MM["MemoryManager (core/memory_manager.py)"]
    UI --> RET["RetrievalEngine (core/retrieval_engine.py)"]
    UI --> GR["MemoryGraphBuilder (graph/memory_graph.py)"]

    MM --> VAL["Validator & Extractor (validators.py, helpers.py)"]
    VAL --> CONF["ConfidenceEngine (confidence_engine.py)"]
    MM --> CD["ConflictDetector: TF-IDF + Field Matching"]
    CD --> DE["DecisionEngine: ADD / REPLACE / MODIFY / COEXIST / REJECT"]

    DE --> TE["TemporalEngine (valid_from / valid_to)"]
    DE --> PT["ProvenanceTracker (sources & lineage)"]
    DE --> RT["5-Part Structured Rule Trace"]

    MM --> DB[("SQLite WAL Database (database/models.py)")]
    RET --> TE
    RET --> DB
    GR --> NX["NetworkX MultiDiGraph + PyVis HTML"]
    DB --> GR
```

---

## 2. Application Workflow (Memory Ingestion Pipeline)

When a claim enters `MemoryManager.ingest_memory(...)` (or `MemoryManager.preview_ingestion(...)` for dry-run previews):

1. **Validation & Sanitization** (`validate_memory_payload`): Checks length (`3..4000` chars), normalizes `source_type` against `SOURCE_RELIABILITY_DEFAULTS`, validates `reliability` in `[0.0, 1.0]`, and parses `event_timestamp`, `valid_from` (defaults to `event_timestamp`), and optional `valid_to`.
2. **Structured Triple & Context Extraction** (`extract_memory_components`): Applies context prefix/suffix extraction (`prod` → `production`, `dev` → `development`, default `global`), key-value patterns, technology/version/port regexes, and verb-triple fallbacks. Explicit user overrides always take precedence.
3. **Source Registration** (`ProvenanceTracker.get_or_create_source`): Looks up or creates the `Source` record and resolves effective `reliability` and `is_verified`.
4. **Confidence Scoring** (`ConfidenceEngine.score_memory`): Computes initial confidence in `[0.05, 0.99]`:
   $$\text{confidence} = \text{clamp}_{[0.05, 0.99]}\Big(0.50 \cdot \text{reliability} + 0.15 \cdot e^{-\text{age\_days}/180} + 0.12 \cdot \text{specificity} + \text{corroboration\_bonus} + \text{verified\_bonus}\Big)$$
   where `specificity` is `1.0` for structured triples (`0.65` otherwise), `corroboration_bonus = min(0.13, 0.05 * log1p(corroboration_count - 1))`, and `verified_bonus = 0.12` (`VERIFIED_CONFIDENCE_BONUS`) when verified.
5. **Candidate Comparison** (`ConflictDetector.analyze_candidates`): Compares the incoming claim against all current `ACTIVE` and `CONFLICTING` memories.
6. **Rule Evaluation** (`DecisionEngine.evaluate`): Selects `ADD`, `REPLACE`, `MODIFY`, `COEXIST`, or `REJECT` and emits a 5-part structured `rule_trace`.
7. **Transactional Persistence**: Updates `memories`, `entities`, `sources`, `provenance_records`, `relationships`, `conflict_records`, and `decision_logs` atomically inside `get_session()`.

---

## 3. Database Tables & Relationships

Defined in `database/models.py`:

| Table | Key Columns | Purpose |
| :--- | :--- | :--- |
| `entities` | `id`, `name`, `normalized_name` (unique), `entity_type` | Canonical subjects (e.g., `Server A`, `Gateway Proxy`). |
| `sources` | `id`, `name` (unique), `source_type`, `base_reliability`, `is_verified`, `total_claims`, `accepted_claims`, `rejected_claims` | Tracks source trust and `dynamic_reliability` (`0.70 * base + 0.30 * acceptance_rate` once `total_claims >= 2`). |
| `memories` | `id`, `entity_id` (FK), `source_id` (FK), `entity_name`, `attribute`, `value`, `raw_content`, `context`, `status`, `is_current`, `confidence`, `reliability`, `is_verified`, `corroboration_count`, `version`, `event_timestamp`, `valid_from`, `valid_to`, `tags` | Stores every memory version with lifecycle status (`ACTIVE`, `SUPERSEDED`, `MODIFIED`, `REJECTED`, `CONFLICTING`) and temporal validity bounds. |
| `provenance_records` | `id`, `memory_id` (FK), `source_id` (FK), `action`, `actor`, `source_reliability_at_time`, `notes`, `timestamp` | Immutable audit log of `CREATED`, `CORROBORATED`, `SUPERSEDED`, `MODIFIED`, and `REJECTED` events. |
| `relationships` | `id`, `source_memory_id` (FK), `target_memory_id` (FK), `relationship_type`, `confidence`, `explanation` | Directed edges between memories (`SUPERSEDES`, `MODIFIES`, `COEXISTS_WITH`, `CONTEXT_VARIANT`, `CONTRADICTS`). |
| `conflict_records` | `id`, `incoming_memory_id` (FK nullable), `existing_memory_id` (FK), `conflict_type`, `severity`, `similarity_score`, `resolution_status`, `resolution_decision`, `explanation`, `resolved_at` | Records conflict events (`AUTO_RESOLVED`, `PENDING_REVIEW`, `MANUALLY_RESOLVED`). `incoming_memory_id` is `NULL` for blocked duplicates. |
| `decision_logs` | `id`, `memory_id` (FK nullable), `related_memory_id` (FK nullable), `decision`, `sub_decision`, `confidence_before`, `confidence_after`, `entity_match_score`, `attribute_match_score`, `context_match_score`, `semantic_similarity`, `reliability_score`, `explanation`, `rule_trace` | Immutable ledger of every engine and manual-override decision with similarity scores and JSON-serialized `rule_trace`. |

---

## 4. Contradiction Detection & Decision Rules

### Conflict Classification (`core/conflict_detector.py`)
`ConflictDetector` computes:
- **TF-IDF Semantic Similarity**: `TfidfVectorizer(lowercase=True, ngram_range=(1, 2), token_pattern=r"(?u)\b[a-zA-Z0-9_.]+\b")` + `cosine_similarity` over `"entity attribute value context raw_content"` (with `SequenceMatcher` fallback).
- **Field Match Scores**: `entity_match_score` (`same_entity >= 0.88`), `attribute_match_score` (`same_attr >= 0.85`), `context_match_score` (`1.0` if equal, `0.0` otherwise), `value_match_score` (`same_value >= 0.96`).

Candidate pairs are classified in priority order:
1. **`DUPLICATE`**: Same `(entity, attribute, context, value)`, or same entity + context with `semantic_similarity >= 0.90` and `value_match_score >= 0.85`.
2. **`PARTIAL_REFINEMENT`**: Same `(entity, attribute, context)` with differing values where the incoming value extends/refines the existing one (e.g., `3.11` → `3.11.9`) without a major/minor version jump.
3. **`VALUE_CONTRADICTION`**: Same `(entity, attribute, context)` with conflicting distinct values (e.g., `3.13` vs. `3.8`).
4. **`CONTEXT_DIVERGENCE`**: Same entity and attribute, different contexts (`production` vs. `development`).
5. **`ENTITY_DIVERGENCE`**: Different entities sharing an attribute or `semantic_similarity >= 0.55` (or same entity, different attribute with `semantic_similarity >= 0.55`).

### Decision Precedence & Thresholds (`core/decision_engine.py`, `config.py`)
Key thresholds:
- `DUPLICATE_SIMILARITY_THRESHOLD = 0.90`
- `SEMANTIC_CONFLICT_THRESHOLD = 0.55`
- `MIN_RELIABILITY_THRESHOLD = 0.45`
- `HIGH_RELIABILITY_THRESHOLD = 0.75`
- `RELIABILITY_DOMINANCE_MARGIN = 0.25`
- `LOW_CONFIDENCE_THRESHOLD = 0.60`

Exact rule evaluation order:
1. **No Candidates** → **`ADD` (`NEW_KNOWLEDGE`)** (`RULE_NEW_KNOWLEDGE_ADD`).
2. **Duplicate** → **`REJECT` (`DUPLICATE`)** (`RULE_DUPLICATE_REJECT`): Does not insert a redundant `Memory` row; increments `corroboration_count` and boosts confidence via `ConfidenceEngine.boost_on_corroboration`.
3. **Direct Conflicts (`VALUE_CONTRADICTION` / `PARTIAL_REFINEMENT`)**:
   - **Reliability & Verification Gate (evaluated before supersession)**:
     - Triggers **`REJECT` (`UNRELIABLE_SOURCE`)** (`RULE_UNRELIABLE_SOURCE_REJECT`) if:
       - `not incoming_verified and incoming_reliability < 0.45` and `(existing.is_verified or (existing.reliability - incoming_reliability) >= 0.25)`, **or**
       - `not incoming_verified and existing.is_verified and (existing.reliability - incoming_reliability) >= 0.30`, **or**
       - `not incoming_verified and incoming_reliability < 0.75 and existing.is_verified`.
   - **Temporal Gate**:
     - Triggers **`REJECT` (`STALE_CLAIM`)** (`RULE_STALE_CLAIM_REJECT`) if `incoming_timestamp < existing.event_timestamp` and `incoming_reliability <= existing.reliability` and not `(incoming_verified and not existing.is_verified)`.
   - **Unverified Weaker Contradiction Gate**:
     - Triggers **`REJECT` (`UNRELIABLE_SOURCE`)** if `conflict_type == "VALUE_CONTRADICTION"`, `not incoming_verified`, `incoming_reliability < 0.75`, and `(incoming_confidence < existing.confidence or incoming_reliability < existing.reliability)`.
   - **Refinement / Correction Gate**:
     - Triggers **`MODIFY` (`REFINEMENT_CORRECTION`)** (`RULE_REFINEMENT_CORRECTION_MODIFY`) on `PARTIAL_REFINEMENT`, or when `existing.confidence < 0.60` with higher incoming authority/confidence (without overriding single-valued authoritative replacements).
   - **Authoritative Temporal Supersession Gate**:
     - Requires `authoritative_update = incoming_verified or incoming_reliability >= 0.75` (a newer timestamp alone is **never** sufficient).
     - When `attribute in SINGLE_VALUED_ATTRIBUTES` and `authoritative_update` → **`REPLACE` (`TEMPORAL_SUPERSESSION`)** (`RULE_TEMPORAL_SUPERSESSION_REPLACE`).
   - **Confidence Supersession Fallback**:
     - If `incoming_confidence > existing.confidence + 0.10` → **`REPLACE` (`CONFIDENCE_SUPERSESSION`)** (`RULE_CONFIDENCE_SUPERSESSION_REPLACE`).
   - **Ambiguous / Equal-Strength Conflict Fallback**:
     - When neither unverified claim has superior authority/confidence → **`COEXIST` (`CONFLICT_PENDING_REVIEW`)** (`RULE_CONFLICT_PENDING_REVIEW_COEXIST`), storing both as `CONFLICTING` and creating a `PENDING_REVIEW` conflict record.
4. **Context Divergence** → **`COEXIST` (`CONTEXT_ISOLATION`)** (`RULE_CONTEXT_ISOLATION_COEXIST`).
5. **Entity Divergence** → **`COEXIST` (`ENTITY_ISOLATION`)** (`RULE_ENTITY_ISOLATION_COEXIST`).

---

## 5. Temporal Reasoning (`core/temporal_engine.py`)

- When a memory is superseded or modified (`REPLACE` or `MODIFY`), `TemporalEngine.mark_superseded(...)` sets `status` to `"SUPERSEDED"` or `"MODIFIED"`, sets `is_current = False`, and closes `valid_to` to the new memory's `valid_from` (clamped so `valid_to >= valid_from`). Old records are never deleted.
- Point-in-time reconstruction (`TemporalEngine.get_memories_at_timestamp`) returns all records matching:
  - `valid_from <= target_time`
  - `valid_to is None OR valid_to > target_time`
  - `status != "REJECTED"` (unless `include_rejected=True`)

---

## 6. Provenance Tracking (`core/provenance.py`)

- Every source is stored once in `sources` and updated on each claim (`total_claims`, `accepted_claims`, `rejected_claims`).
- Every memory lifecycle transition writes an immutable `ProvenanceRecord` (`CREATED`, `CORROBORATED`, `SUPERSEDED`, `MODIFIED`, `REJECTED`).
- `ProvenanceTracker.get_memory_lineage(session, memory_id)` returns the memory dictionary, chronological provenance events, and incoming/outgoing `Relationship` edges.

---

## 7. Context-Aware Retrieval (`core/retrieval_engine.py`)

`RetrievalEngine.search(...)` retrieves either:
- Point-in-time valid memories via `TemporalEngine.get_memories_at_timestamp` when `as_of_time` is provided, **or**
- Current (`is_current == True`) or all historical (`include_historical=True`) memories when `as_of_time` is `None`.

Candidates are ranked using a weighted hybrid score over:
- **TF-IDF Semantic Similarity** (`0.45` weight) over `entity_name`, `attribute`, `attribute.replace("_", " ")`, `value`, `context`, `tags`, and `raw_content`
- **Context Score** (`0.22` weight): `1.0` for exact target context match, `0.40` for `global`, `-0.35` (with `-0.15` penalty) for mismatched context
- **Entity Match Boost** (`0.18` weight): `1.0` for full entity name in query, `0.45` for token overlap
- **Confidence Weight** (`0.15` weight), scaled by `status_factor` (`1.0` for `ACTIVE`, `0.78` for `SUPERSEDED`/`MODIFIED`, `0.25` for `REJECTED`)

---

## 8. Rule Trace Generation & Auditability

- `DecisionEngine._build_rule_trace` and `MemoryManager.resolve_conflict_manually` generate a consistent 5-part list persisted as JSON in `decision_logs.rule_trace`:
  1. `Matched Conditions: ...`
  2. `Confidence Factors: ...`
  3. `Selected Rule: ...`
  4. `Decision Reason: ...`
  5. `Final Decision: ...`
- `DecisionLog.has_rule_trace()` distinguishes recorded traces (`trace_available: true` in JSON/CSV exports) from unavailable historical traces (`rule_trace` is `NULL`, empty, or `[]`, exported as `trace_available: false` and displayed as `Historical Trace Unavailable` in `pages/audit_log.py` without fabrication).
