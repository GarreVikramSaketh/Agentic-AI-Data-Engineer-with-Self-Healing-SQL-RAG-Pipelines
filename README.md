# AIDE — Autonomous Intelligent Data Engineer

*An agentic AI framework for self-healing, cost-aware enterprise data engineering with SQL–RAG analytics, built on the TPC-DS benchmark.*

AIDE is a local web application that lets you interrogate a real TPC-DS retail data warehouse in
plain English. It generates and validates SQL, executes it against a real DuckDB warehouse,
explains the result, runs an actual ETL pipeline with genuine failure-detection and self-healing,
and answers documentation questions via a local RAG index built from the official TPC-DS
specification. Everything runs on your laptop — no Docker, no cloud, no fake data.

---

## What's real here (and what needs your API key)

Every SQL result, data-quality score, pipeline run, and RAG answer is computed live against a
genuine 19.5-million-row TPC-DS warehouse — nothing is hard-coded. The one thing that requires
your own Anthropic API key is natural-language understanding: turning your question into SQL,
composing RAG answers, and classifying requests. Without a key, the app runs in a clearly-labeled
**degraded mode** (it tells you in the UI) that still shows real retrieved data/documents, just
without Claude's synthesis on top. Add your key and everything lights up.

---

## Architecture

```
React (Vite + TS + Tailwind + Recharts)
        │  fetch /api/*
        ▼
FastAPI backend
        │
        ├── Planner Agent ─────────► classifies question (sql / rag / sql_rag / pipeline)
        ├── Schema Intelligence ───► live DuckDB catalog + DDL-parsed PK/FK
        ├── SQL Agent ─────────────► Claude generates SQL → sqlglot validates (read-only) → executes
        ├── RAG Agent ─────────────► TF-IDF retrieval over TPC-DS spec + schema docs → Claude composes answer
        ├── Pipeline Agent ────────► real Extract→Transform→Validate→Warehouse→Analytics ETL
        ├── Self-Healing Agent ────► parses real DuckDB errors, tests candidate repairs, validates, recovers
        ├── Data Quality Agent ────► live null/duplicate/FK/schema/row-count checks
        └── Analytics/Viz ─────────► real computed results → chart type selection
        │
        ▼
DuckDB warehouse (data/aide.duckdb) — 25 TPC-DS tables, ~19.5M rows at scale factor 1
```

No Kubernetes, no Docker, no microservices — one Python process, one DuckDB file, one Vite dev server.

---

## Prerequisites

- **Python 3.10+** (developed/tested on 3.12)
- **Node.js 18+** and npm (developed/tested on Node 22)
- **gcc, make, bison, flex** — needed once, to compile the official TPC-DS `dsdgen` data generator
  from source. On Ubuntu/Debian: `sudo apt-get install -y build-essential bison flex`. On macOS:
  `xcode-select --install && brew install bison flex`.
- An **Anthropic API key** (optional but recommended — see above)
- ~2GB free disk space (the generated warehouse is ~1GB; source data ~1.2GB, deleted after loading
  if you want to save space)

---

## 1. Install dependencies

```bash
cd aide
python3 -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install -r requirements.txt

cd frontend
npm install
cd ..
```

## 2. Set up TPC-DS + the RAG index (one command)

This compiles the official TPC-DS `dsdgen` tool (vendored source in `vendor/tpcds_tools/`, taken
from the TPC-DS 4.0.0 distribution), generates scale-factor-1 data (~19.5M rows / ~1.2GB), loads it
into a local DuckDB warehouse using the official schema DDL, and builds the local RAG index from
the official TPC-DS specification PDF plus live schema documentation.

```bash
bash scripts/setup_tpcds.sh 1
```

Takes about 3–4 minutes on a typical laptop. Use `bash scripts/setup_tpcds.sh 0` for a much
smaller/faster sanity-check dataset, or a higher number (e.g. `3`) for a bigger warehouse if you
have the RAM/disk to spare — scale 1 is what this project was developed and tested against.

If `bison`/`flex` are missing, the script tells you exactly what to install and stops (rather than
failing confusingly deep inside a C compile).

## 3. Configure your environment

```bash
cp .env.example .env
```

Edit `.env` and set:

```
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-sonnet-4-6
```

(Leave `ANTHROPIC_API_KEY` blank to run in degraded mode without a key — see above.)

## 4. Run the backend

```bash
python3 -m uvicorn backend.main:app --reload --port 8000
```

Verify it's alive: `curl http://localhost:8000/api/health` — this also reports whether your
Anthropic key is working.

## 5. Run the frontend

In a second terminal:

```bash
cd frontend
npm run dev
```

## 6. Open the app

**http://localhost:5173**

---

## Example questions to try

- "Which state had the highest store sales?" → SQL Agent, real bar chart
- "What does store_sales represent?" → RAG Agent, answer grounded in the official TPC-DS spec
- "Why did sales decrease according to the data and documentation?" → SQL+RAG combined agent
- "What is the primary key of catalog_sales?" → RAG Agent, live schema-derived answer

## Pipelines & self-healing demo

Go to the **Pipelines** page:
- **"Run Sales Pipeline"** runs a real Extract→Transform→Validate→Warehouse→Analytics job against
  the live warehouse (materializes an actual `sales_analytics_mart` table).
- **"Run With Simulated Failure"** intentionally breaks a join column in a sandbox copy of
  `customer` (never touches the real TPC-DS tables) to trigger a genuine DuckDB error. Watch the
  Self-Healing Agent parse the real error, test DuckDB's own suggested candidate columns, validate
  each repair, and recover the pipeline — all real execution, not scripted.

## RAG / Knowledge

Go to the **Knowledge / RAG** page and ask about TPC-DS concepts, table meanings, or benchmark
methodology. Answers are retrieved from a local TF-IDF index built over the actual 146-page TPC-DS
specification (shipped in `data/documents/`) plus documentation generated from your live schema —
never fabricated.

---

## Testing

```bash
pytest tests/ -v
```

31 tests, all running against your real local warehouse and RAG index (2 are automatically skipped
if `ANTHROPIC_API_KEY` isn't set, since they need a live Claude call). Covers:

- SQL safety (destructive statements blocked — DROP/DELETE/UPDATE/TRUNCATE/ALTER/multi-statement injection)
- Real query execution and row-limit enforcement
- Schema intelligence (PK/FK parsing from official DDL/RI scripts)
- Data quality checks (nulls, duplicates, FK integrity, schema drift) against real data
- Full pipeline execution, including the failure → diagnosis → repair → validation → recovery loop
- RAG retrieval quality and ranking
- Graceful degradation when the Claude API is unavailable/unconfigured

## Rebuilding the warehouse from scratch

```bash
rm -rf data/raw data/aide.duckdb data/rag_index
bash scripts/setup_tpcds.sh 1
```

---

## Project structure

```
aide/
├── backend/
│   ├── agents/            # Planner, SQL, RAG agents
│   ├── core/               # config
│   ├── database/           # DuckDB connection, official TPC-DS DDL/RI SQL
│   ├── pipelines/           # ETL pipeline + self-healing
│   ├── quality/             # data quality checks
│   ├── rag/                 # ingestion + retrieval (local TF-IDF)
│   ├── services/            # schema intelligence, SQL safety/execution, Claude client
│   └── main.py               # FastAPI app
├── frontend/
│   └── src/
│       ├── pages/            # Dashboard, AI Analytics, Schema Explorer, Pipelines,
│       │                       Data Quality, SQL, Knowledge/RAG
│       ├── components/       # shared UI
│       └── services/         # API client
├── vendor/tpcds_tools/       # official TPC-DS dsdgen source (from the TPC-DS 4.0.0 distribution)
├── data/
│   ├── documents/            # official TPC-DS spec PDF (RAG source)
│   ├── query_templates/      # official TPC-DS query templates (reference)
│   ├── raw/                  # generated .dat files (gitignored, regenerate via setup script)
│   ├── aide.duckdb           # the warehouse (gitignored, regenerate via setup script)
│   └── rag_index/            # TF-IDF index (gitignored, regenerate via setup script)
├── scripts/
│   ├── setup_tpcds.sh        # one-command full setup
│   └── load_tpcds_duckdb.py  # DuckDB loader
├── tests/test_aide.py
├── requirements.txt
├── .env.example
└── README.md
```

---

## Troubleshooting

**`bison: not found` / `flex: not found`** — install them (see Prerequisites), then rerun
`scripts/setup_tpcds.sh`.

**dsdgen fails to compile with "multiple definition of ..." errors** — this happens on modern GCC
(≥10) because it defaults to `-fno-common`; the setup script already patches the vendored Makefile
with `-fcommon` automatically. If you're building manually, add `-fcommon` to `CFLAGS`.

**`Error: open of distributions failed: tpcds.idx`** — `dsdgen` needs to be told where its
distributions file is if you're not running it from `vendor/tpcds_tools/`; the setup script passes
`-DISTRIBUTIONS vendor/tpcds_tools/tpcds.idx` automatically.

**SQL/RAG questions return a "degraded mode" message** — you haven't set `ANTHROPIC_API_KEY` in
`.env`, or the key is invalid. Check `curl http://localhost:8000/api/health`.

**`/api/dashboard` feels slow on first load** — the data-quality summary scans referential
integrity across the largest fact tables and takes a few seconds cold; it's cached for 60 seconds
after that.

**Port already in use** — change `--port 8000` for the backend or edit `server.port` in
`frontend/vite.config.ts` for the frontend.

---

## What is intentionally out of scope (per project design)

No Docker/Kubernetes/cloud deployment. No BEAVER/ELT-Bench requirement (TPC-DS alone drives the
app). No literature review or academic paper generation. No LLM training. Self-healing is scoped to
a bounded, auditable repair class (renamed/misnamed join columns) rather than unrestricted
auto-SQL-rewriting — a real self-healing system needs a narrow, explainable repair surface, not
blanket permission to rewrite arbitrary queries.
