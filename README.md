# MemoryMesh — Conflict-Aware Long-Term AI Memory (`SNH-AI-03`)

**SpectoV National Hackathon 2026 | Problem Statement: SNH-AI-03**

---

## 1. Project Overview & Problem Statement

AI agents and long-term memory stores commonly suffer from **memory drift**: naive vector or key-value stores either silently overwrite older facts (erasing historical lineage), blindly append contradictory statements (poisoning retrieval), or store redundant duplicates (skewing confidence).

**MemoryMesh** solves this by acting as a **conflict-aware, temporally grounded, provenance-tracked memory layer** that requires **zero paid APIs** and runs 100% locally. Every incoming claim goes through structured extraction, TF-IDF + rule-based contradiction detection, multi-factor confidence scoring, and an explainable decision engine that chooses one of four conflict-resolution decisions—**`REPLACE`**, **`MODIFY`**, **`COEXIST`**, or **`REJECT`** (plus **`ADD`** for brand-new knowledge)—while preserving every historical record in SQLite.

---

## 2. Core Features & Six Mandatory Hackathon Outputs

### Core Capabilities
- Persistent long-term memory storage in SQLite via SQLAlchemy ORM (`entities`, `sources`, `memories`, `provenance_records`, `relationships`, `conflict_records`, `decision_logs`).
- Automatic extraction of `(entity, attribute, value, context)` from natural language statements with optional structured overrides.
- Duplicate detection and corroboration boosting without inserting redundant active rows.
- Multi-factor confidence scoring combining source reliability, recency decay, structural specificity, corroboration count, and verification status.
- Four explainable conflict decisions (`REPLACE`, `MODIFY`, `COEXIST`, `REJECT`) with recorded Rule Traces.
- Zero silent deletion of historical, superseded, modified, or rejected memories.

### Six Mandatory Hackathon Outputs
1. **Memory Graph** (`graph/memory_graph.py`, Page: **Memory Graph**): Interactive NetworkX + PyVis dark-theme knowledge graph linking Entities, active/historical/rejected Memories, Sources, and directed relationship edges (`SUPERSEDES`, `MODIFIES`, `COEXISTS_WITH`, `CONTEXT_VARIANT`, `CONTRADICTS`, `BELONGS_TO`, `SOURCED_FROM`).
2. **Contradiction Engine** (`core/conflict_detector.py`, Page: **Conflict Detection**): Combines Scikit-Learn `TfidfVectorizer` cosine similarity with canonical `(entity, attribute, context, value)` matching to classify `DUPLICATE`, `VALUE_CONTRADICTION`, `PARTIAL_REFINEMENT`, `CONTEXT_DIVERGENCE`, and `ENTITY_DIVERGENCE`.
3. **Temporal Reasoning System** (`core/temporal_engine.py`, Page: **Timeline**): Tracks `[valid_from, valid_to)` validity intervals and supports point-in-time historical state reconstruction (`get_memories_at_timestamp`).
4. **Provenance Tracker** (`core/provenance.py`, Page: **Audit Log**): Tracks source types, verification status, dynamic claim acceptance rates, and immutable lifecycle actions (`CREATED`, `CORROBORATED`, `SUPERSEDED`, `MODIFIED`, `REJECTED`).
5. **Context-Aware Retrieval** (`core/retrieval_engine.py`, Page: **Memory Explorer**): Ranks memories using TF-IDF semantics, entity boost, context matching/isolation scoring, confidence weighting, and optional `as_of_time` time-travel filtering.
6. **Live Conflicting Information Demo** (`pages/demo.py`, Page: **Demo / Simulation**): Runs all five hackathon scenarios through the actual `MemoryManager` decision pipeline without hardcoded outcomes.

---

## 3. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Application & UI** | Python 3.12, Streamlit (`>=1.38.0`), Plotly (`>=5.22.0`) |
| **Database & ORM** | SQLite (WAL mode + Foreign Keys), SQLAlchemy (`>=2.0.30`) |
| **AI, NLP & Logic** | Scikit-Learn (`TfidfVectorizer`, `cosine_similarity`), NumPy, Pandas, `python-dateutil`, deterministic rule engine |
| **Graph & Network** | NetworkX (`>=3.3`), PyVis (`>=0.3.2`) |
| **Testing** | Pytest (`>=8.2.0`), Streamlit `AppTest` |

No paid API keys or external cloud services are required.

---

## 4. Project Folder Structure

```text
MemoryMesh-SNH26/
├── app.py                        # Streamlit entry point, sidebar telemetry, 8-page router
├── config.py                     # Thresholds, single-valued attributes, source defaults, dark theme palette
├── requirements.txt              # Python package dependencies
├── README.md                     # Project overview, setup, pages, scenarios, and test guide
├── ARCHITECTURE.md               # Detailed system architecture, Mermaid diagram, and engine rules
├── .streamlit/
│   └── config.toml               # Streamlit dark theme & sidebar navigation config
├── core/
│   ├── __init__.py
│   ├── confidence_engine.py      # Multi-factor confidence scoring & corroboration boost
│   ├── conflict_detector.py      # TF-IDF similarity + entity/attribute/context/value matching
│   ├── decision_engine.py        # ADD / REPLACE / MODIFY / COEXIST / REJECT + structured Rule Trace
│   ├── memory_manager.py         # End-to-end ingestion, dry-run preview, & manual conflict override
│   ├── provenance.py             # Source registry, dynamic reliability, & lineage inspection
│   ├── retrieval_engine.py       # Context-aware hybrid search & historical As-Of retrieval
│   └── temporal_engine.py        # Validity window transitions & point-in-time reconstruction
├── database/
│   ├── __init__.py
│   ├── db.py                     # SQLAlchemy engine, WAL pragmas, session factory, init_db/reset_db
│   └── models.py                 # ORM models (Entity, Source, Memory, ProvenanceRecord, Relationship, ConflictRecord, DecisionLog)
├── graph/
│   ├── __init__.py
│   └── memory_graph.py           # NetworkX MultiDiGraph builder, analytics, & PyVis dark HTML renderer
├── pages/
│   ├── __init__.py
│   ├── dashboard.py              # Page 1: KPIs, decision/status/confidence charts, sample loader
│   ├── add_memory.py             # Page 2: Memory ingestion with live Decision Preview
│   ├── conflicts.py              # Page 3: Conflict review & manual resolution override
│   ├── memory_graph.py           # Page 4: Interactive PyVis knowledge graph
│   ├── explorer.py               # Page 5: Context-aware & As-Of search + lineage inspector
│   ├── timeline.py               # Page 6: Validity-interval timeline & point-in-time reconstruction
│   ├── audit_log.py              # Page 7: Decision Log, Rule Traces, Provenance, & JSON/CSV export
│   └── demo.py                   # Page 8: Live runner for the 5 hackathon scenarios
├── utils/
│   ├── __init__.py
│   ├── helpers.py                # Triple/context extractor, canonical normalizers, datetime parsing
│   ├── ui_theme.py               # Dark CSS, badges, Plotly styling, baseline dataset seeder
│   └── validators.py             # Input sanitization & payload validation
├── data/
│   ├── sample_memories.json      # 6 baseline memories + 5 demo scenarios
│   ├── memorymesh.db             # Persistent SQLite database (WAL mode)
│   ├── memorymesh.db.bak_20261201
│   └── memorymesh.db.bak_20261202_1026
└── tests/
    ├── __init__.py
    ├── test_audit_log.py         # Rule Trace persistence, exports, unavailable traces, Audit Log UI
    ├── test_conflicts.py         # Extraction, duplicate detection, contradiction classification
    ├── test_database.py          # SQLite persistence, provenance, & NetworkX/PyVis graph checks
    ├── test_decisions.py         # All 4 decisions, 5 scenarios, authority & stale-claim rules
    ├── test_temporal.py          # Point-in-time retrieval, As-Of queries, context ranking
    └── test_ui_and_e2e.py        # sample_memories.json E2E, manual override, 8-page AppTest render
```

---

## 5. Installation & Setup Steps (Windows PowerShell)

```powershell
# 1. Open PowerShell and navigate to the project folder
cd "C:\Users\SONI KUMARI\.gemini\antigravity\scratch\MemoryMesh-SNH26"

# 2. (Optional) Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install required dependencies
pip install -r requirements.txt
```

---

## 6. How to Run the Application

```powershell
cd "C:\Users\SONI KUMARI\.gemini\antigravity\scratch\MemoryMesh-SNH26"
python -m streamlit run app.py
```

Then open `http://localhost:8501` in your browser.

---

## 7. How to Run Automated Tests

```powershell
cd "C:\Users\SONI KUMARI\.gemini\antigravity\scratch\MemoryMesh-SNH26"
python -m pytest -v
```

**Verified Test Suite Status**: **23 passed** across 6 test files (`tests/test_audit_log.py`, `tests/test_conflicts.py`, `tests/test_database.py`, `tests/test_decisions.py`, `tests/test_temporal.py`, `tests/test_ui_and_e2e.py`).

---

## 8. Application Pages Overview

1. **Dashboard** (`pages/dashboard.py`): Shows Active, Historical, Conflict, Rejected, and Average Confidence metrics, Plotly Decision/Status/Confidence-vs-Reliability charts, Recent Engine Decisions, Source Trust Scorecard, and **Load Sample Dataset** / **Clear / Reset Database** buttons.
2. **Add New Memory** (`pages/add_memory.py`): Ingests natural-language or structured claims with source type, reliability slider, verification toggle, timestamp, optional overrides/tags, a read-only **Preview Engine Decision** dry-run button, and **Ingest & Commit Memory**.
3. **Conflict Detection** (`pages/conflicts.py`): Lists auto-resolved, pending, duplicate, and rejected conflict events with side-by-side Existing vs. Incoming comparison and an interactive **Manual Override / Review** panel (`REPLACE`, `MODIFY`, `COEXIST`, `REJECT`).
4. **Memory Graph** (`pages/memory_graph.py`): Renders an interactive dark-theme PyVis graph with Entity, Context, Source-node, and Rejected-claim filters plus NetworkX hub and connected-component analytics.
5. **Memory Explorer** (`pages/explorer.py`): Provides hybrid context-aware search (`query`, `Target Context`, `Entity Filter`), toggles for **Include Superseded / Modified**, **Include Rejected Claims**, and **Enable Historical As-Of Query**, plus a full Memory Table and Provenance & Lineage Inspector.
6. **Timeline** (`pages/timeline.py`): Displays a Plotly validity-interval timeline (`valid_from` → `valid_to`), a **Point-in-Time Historical State Reconstruction** tool, and a chronological event feed.
7. **Audit Log** (`pages/audit_log.py`): Shows the immutable **Decision Log** (confidence transition `before → after`, reliability, selected rule, structured or legacy Rule Trace, and explicit `Historical Trace Unavailable` badges when never recorded), **Provenance Events**, **Source Registry**, and JSON/CSV download exports (including `trace_available`).
8. **Demo / Simulation** (`pages/demo.py`): Executes all five mandatory hackathon scenarios live through `MemoryManager.ingest_memory` in either an isolated sandbox SQLite DB or the workspace DB.

---

## 9. Five Demonstration Scenarios & Expected Results

Defined in `data/sample_memories.json` and executed directly by the real engine (verified in `tests/test_decisions.py` and `tests/test_ui_and_e2e.py`):

| Scenario | Input Sequence | Engine Decision | Explanation |
| :--- | :--- | :--- | :--- |
| **Scenario 1: Version Upgrade** | `Server A runs Python 3.10` (`monitoring_agent`, `0.90`, verified) → `Server A runs Python 3.12` (`official_pipeline`, `0.95`, verified) | **`REPLACE`** (`TEMPORAL_SUPERSESSION`) | Same entity, single-valued `python_version`, same context; authoritative update closes old `valid_to` and activates `3.12`. |
| **Scenario 2: Multi-Entity Isolation** | `Server A runs Python 3.10` → `Server B runs Python 3.12` | **`COEXIST`** (`ENTITY_ISOLATION`) | Distinct entities (`Server A` vs. `Server B`) share the `python_version` domain without contradiction. |
| **Scenario 3: Duplicate Submission** | `Server A runs Python 3.12` submitted twice (`CI/CD Release Pipeline`, then `Health Check Cron`) | **Duplicate Detected** (`REJECT` / `DUPLICATE`) | Blocks duplicate `Memory` row creation while incrementing `corroboration_count` and boosting existing confidence. |
| **Scenario 4: Context Isolation** | `In Production, Server A runs Python 3.10` → `In Development, Server A runs Python 3.12` | **`COEXIST`** (`CONTEXT_ISOLATION`) | Same entity and attribute under distinct contexts (`production` vs. `development`) remain independently active. |
| **Scenario 5: Unreliable Contradiction** | Verified `Server A runs Python 3.12` (`0.95`, verified) → `Server A runs Python 3.8` (`unverified_claim`, `0.25`, unverified) | **`REJECT`** (`UNRELIABLE_SOURCE`) | Reliability gate rejects the unverified claim, stores it as `REJECTED` for auditability, and keeps `3.12` active. |

---

## 10. Database & Backup Information

- **Active Database**: `data/memorymesh.db` (SQLite with `PRAGMA foreign_keys=ON` and `PRAGMA journal_mode=WAL`).
- **Observed Preserved State** (verified via read-only audit):
  - `memories`: 10 records (`#1`–`#10`)
  - `decision_logs`: 14 records (`#1`–`#14`)
  - `provenance_records`: 16 records (`#1`–`#16`)
  - `sources`: 10 records (`#1`–`#10`)
  - `relationships`: 4 records (`#1`–`#4`)
  - `conflict_records`: 7 records (`#1`–`#7`)
- **Database Backups**:
  - `data/memorymesh.db.bak_20261201`: Snapshot created prior to the Audit Log UI and structured Rule Trace update (7 memories, 7 decision logs).
  - `data/memorymesh.db.bak_20261202_1026`: WAL-consistent snapshot created via `sqlite3.Connection.backup()` prior to the decision-engine authority fix (9 memories, 13 decision logs).
- **Historical Rule Trace Note**: Logs `#1`–`#7` were recorded before structured 5-part Rule Traces were introduced and retain their original 1–2 sentence stored traces (`#1`–`#5`, `#7`: `"No active overlapping or conflicting memories found."`; `#6`: 2-step refinement note). Logs `#8`–`#14` store full 5-part structured traces. Any record with `rule_trace` equal to `NULL`, empty, or `[]` is explicitly shown as unavailable rather than fabricated.

---

## 11. Limitations & Future Scope

### Current Limitations
- **Rule-based / Regex Extraction**: `utils/helpers.py` uses deterministic regex and keyword heuristics (`extract_memory_components`), so unusual phrasing may fall back to generic `statement`/`runtime` attributes unless optional overrides are provided.
- **Lexical TF-IDF Semantics**: `ConflictDetector` and `RetrievalEngine` rely on n-gram TF-IDF cosine similarity rather than dense neural embeddings; synonyms outside `ATTRIBUTE_SYNONYMS` / `CONTEXT_SYNONYMS` are matched fuzzily rather than conceptually.
- **Legacy Audit Logs**: Existing records created prior to the structured Rule Trace update retain their original shorter trace strings, and any external/legacy log without a recorded trace has no retrospective trace reconstruction.
- **Single-Node SQLite Concurrency**: Suitable for local single-user/hackathon workloads, not high-throughput distributed writes.

### Future Scope
- **Local Dense Embeddings**: Optional local ONNX / `sentence-transformers` embedding backend alongside TF-IDF for deeper semantic paraphrase detection without paid APIs.
- **Agent Protocol Integration**: Expose `MemoryManager` and `RetrievalEngine` as a FastAPI microservice or MCP server for multi-agent shared memory.
- **Multi-Attribute & Schema Registry**: Configurable per-attribute cardinality and custom domain ontology packs.
- **Automated Conflict Clustering**: Periodic graph clustering to surface multi-hop indirect contradictions across related entities.
