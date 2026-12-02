# MemoryMesh — Conflict-Aware Long-Term AI Memory (`SNH-AI-03`)

**SpectoV National Hackathon 2026 | Problem Statement: SNH-AI-03**

Most AI memory systems store facts by simply appending new text or overwriting old records. Over time, this causes real problems: outdated facts stay mixed with current ones, false or low-trust claims pollute answers, repeated inputs create duplicates, and historical context gets lost.

**MemoryMesh** is a lightweight, conflict-aware memory layer we built and tested for this problem. Whenever a new fact arrives, MemoryMesh extracts its key details, compares it against existing memories using TF-IDF similarity and structured rules, checks source reliability and timestamps, and chooses one of four explainable conflict decisions—**`REPLACE`**, **`MODIFY`**, **`COEXIST`**, or **`REJECT`** (or **`ADD`** for brand-new information). Historical and rejected records are kept in SQLite so nothing is silently deleted.

The entire application runs locally with **zero paid API keys**.

---

## Key Features

- **Structured Extraction**: Parses `(entity, attribute, value, context)` from natural-language statements, with optional manual overrides.
- **Duplicate & Contradiction Detection**: Detects repeated claims to avoid duplicate rows while catching conflicting values across active memories.
- **Explainable Decision Engine**: Makes deterministic **`REPLACE`**, **`MODIFY`**, **`COEXIST`**, **`REJECT`**, and **`ADD`** decisions and logs a rule trace explaining why.
- **Confidence & Source Trust**: Scores each memory using source reliability, verification status, recency, specificity, and corroboration count.
- **Non-Destructive History**: Superseded, modified, and rejected memories stay saved with validity windows (`valid_from` and `valid_to`) for time-travel queries.

---

## Six Mandatory Hackathon Outputs

1. **Memory Graph** (`graph/memory_graph.py`) — Interactive NetworkX and PyVis graph connecting entities, memory versions, sources, and relationship edges.
2. **Contradiction Engine** (`core/conflict_detector.py`) — TF-IDF cosine similarity combined with entity, attribute, context, and value matching.
3. **Temporal Reasoning System** (`core/temporal_engine.py`) — Tracks validity intervals and reconstructs what the system knew at any past date and time.
4. **Provenance Tracker** (`core/provenance.py`) — Records source metadata, verification status, claim acceptance history, and memory lineage.
5. **Context-Aware Retrieval** (`core/retrieval_engine.py`) — Ranks search results using semantic similarity, context matching, entity boost, and confidence.
6. **Live Conflicting Information Demo** (`pages/demo.py`) — Runs all five demonstration scenarios through the real decision engine without hardcoded results.

---

## Technology Stack

| Layer | Tools Used |
| :--- | :--- |
| **Frontend & Charts** | Python 3.12, Streamlit, Plotly |
| **Database** | SQLite (created locally), SQLAlchemy |
| **NLP & Logic** | Scikit-learn (`TfidfVectorizer`), NumPy, Pandas, `python-dateutil` |
| **Graph Visualization** | NetworkX, PyVis |
| **Testing** | Pytest, Streamlit `AppTest` |

---

## Project Structure

```text
MemoryMesh-SNH26/
├── app.py                   # Main Streamlit entry point and sidebar navigation
├── config.py                # Thresholds, source reliability defaults, and theme colors
├── requirements.txt         # Python dependencies
├── README.md                # Project guide
├── ARCHITECTURE.md          # Detailed system design, database schema, and rule specs
├── core/                    # Conflict detection, decision, confidence, temporal, provenance, and retrieval engines
├── database/                # SQLAlchemy models and SQLite session setup
├── graph/                   # NetworkX graph builder and PyVis HTML renderer
├── pages/                   # Eight Streamlit application pages
├── utils/                   # Validation, text extraction helpers, and UI theme utilities
├── data/
│   └── sample_memories.json # Baseline dataset and five demo scenarios
└── tests/                   # Automated pytest suite (6 test files)
```

> **Note on the database:** The SQLite database (`data/memorymesh.db`) is created locally at runtime, and database/backup files are excluded from Git via `.gitignore`. When you launch the app for the first time with an empty database, it automatically loads the starter records from `data/sample_memories.json`.

---

## Setup & Running Locally (Windows PowerShell)

### 1. Clone the repository and install dependencies

```powershell
git clone https://github.com/sonikumari-code/MemoryMesh-SNH26.git
cd MemoryMesh-SNH26

# Optional: create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### 2. Run the application

```powershell
python -m streamlit run app.py
```

Open `http://localhost:8501` in your browser.

### 3. Run automated tests

```powershell
python -m pytest -v
```

**Verified test result:** **23 tests passed** across 6 test files (`tests/test_audit_log.py`, `tests/test_conflicts.py`, `tests/test_database.py`, `tests/test_decisions.py`, `tests/test_temporal.py`, and `tests/test_ui_and_e2e.py`).

---

## Application Pages

1. **Dashboard** — Shows high-level memory metrics, decision and status charts, source reliability scores, and buttons to reload or reset the sample dataset.
2. **Add New Memory** — Lets you enter a new statement with source details and preview the engine's decision before saving it.
3. **Conflict Detection** — Displays detected conflicts side by side and lets you manually override a resolution if needed.
4. **Memory Graph** — Renders an interactive dark-theme graph of entities, sources, active memories, and historical or rejected links.
5. **Memory Explorer** — Provides context-aware semantic search, historical As-Of date queries, and per-memory provenance inspection.
6. **Timeline** — Visualizes validity intervals over time and reconstructs what was true at any chosen timestamp.
7. **Audit Log** — Lists all recorded decisions, rule traces, provenance events, and JSON/CSV export downloads.
8. **Demo / Simulation** — Runs the five demonstration scenarios live through the actual engine in an isolated sandbox or workspace database.

---

## Five Demonstration Scenarios

All five scenarios are defined in `data/sample_memories.json` and evaluated live by the decision engine:

| Scenario | Input Sequence | Expected Decision | Why |
| :--- | :--- | :--- | :--- |
| **1. Version Upgrade** | `Server A runs Python 3.10` (verified, `0.90`) → `Server A runs Python 3.12` (verified, `0.95`) | **`REPLACE`** | Authoritative update on a single-valued attribute closes the old `valid_to` and activates `3.12`. |
| **2. Multi-Entity Isolation** | `Server A runs Python 3.10` → `Server B runs Python 3.12` | **`COEXIST`** | Different entities (`Server A` and `Server B`) do not contradict each other. |
| **3. Duplicate Submission** | `Server A runs Python 3.12` submitted twice | **`REJECT (DUPLICATE)`** | Detects the duplicate, creates no duplicate memory row, and increases corroboration and confidence on the existing record. |
| **4. Context Isolation** | `In Production, Server A runs Python 3.10` → `In Development, Server A runs Python 3.12` | **`COEXIST`** | Different environments (`production` vs. `development`) stay independently valid. |
| **5. Unreliable Claim** | Verified `Server A runs Python 3.12` (`0.95`) → `Server A runs Python 3.8` (unverified, `0.25`) | **`REJECT`** | Low-reliability unverified claim is rejected and logged as `REJECTED` while `3.12` stays active. |

---

## Limitations & Future Improvements

### Current Limitations
- **Rule-based extraction**: The text parser uses regex and keyword heuristics, so unusual sentence phrasing can fall back to generic attributes unless manual overrides are used.
- **TF-IDF similarity**: Matching relies on lexical n-gram TF-IDF cosine similarity rather than dense semantic embeddings, so unfamiliar synonyms may not match strongly.
- **Local SQLite storage**: Works well for single-user local demos and testing, not high-concurrency distributed workloads.

### Future Improvements
- Add optional local embedding models (such as ONNX or `sentence-transformers`) alongside TF-IDF for better paraphrase matching without paid APIs.
- Expose the memory engine over a FastAPI or MCP interface so multiple AI agents can share one conflict-aware store.
- Support custom domain attribute schemas and automated multi-hop contradiction checks on the memory graph.

For deeper technical details, database table definitions, and decision thresholds, see [ARCHITECTURE.md](ARCHITECTURE.md).
