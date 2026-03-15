# 🏥 RosterIQ — Provider Roster Pipeline Intelligence Agent

> An autonomous AI agent for healthcare provider roster operations. Operates over two CSVs, maintains layered memory across sessions, uses domain-aware tools to diagnose pipeline failures, and communicates insights through dynamic visualizations and structured reports.

---

## Overview

RosterIQ answers the question: *why are roster operations failing, and what should we do about it?*

It operates over two datasets:

| Dataset | Description |
|---|---|
| `roster_processing_details.csv` | File-level pipeline data — one row per Roster Operation (RO), capturing stage durations, health flags, stuck/failed status, org name, state, and LOB |
| `aggregated_operational_metrics.csv` | Market-level transaction data — monthly aggregate success/failure counts and SCS% by state |

The agent can:

- Answer natural language questions about pipeline status, stage durations, health flags, and record quality
- Correlate file-level rejection rates with market-level transaction success percentages
- Remember past queries and findings across sessions (episodic memory)
- Execute and improve pre-built diagnostic workflows (procedural memory)
- Explain pipeline concepts and status codes in plain language (semantic memory)
- Search for regulatory context, provider org details, and compliance standards (web search)
- Generate charts, heatmaps, trend analyses, and anomaly reports
- Produce structured Pipeline Health Reports as markdown or styled PDF

---

## Architecture

![Alt text](architecture.png)

---

## Memory Architecture

RosterIQ implements three distinct memory types that run simultaneously on every query.

**Episodic Memory** (DuckDB + ChromaDB) stores every query and response with a timestamp. On each new query, DuckDB retrieves semantically similar past sessions and injects them into the system prompt — enabling cross-session state change detection, trend tracking, and history queries like *"Have we investigated this org before?"*

**Procedural Memory** (YAML store) encodes four named diagnostic workflows — `triage_stuck_ros`, `market_health_report`, `retry_effectiveness_analysis`, and `record_quality_breakdown`. These are executable on demand via a single command and improvable at runtime: users can refine procedure logic in natural language and the agent rewrites the stored definition immediately.

**Semantic Memory** (knowledge base) holds domain concepts — pipeline stage meanings, health flag definitions, LOB abbreviations, FILE_STATUS_CD values, and IS_STUCK vs IS_FAILED semantics. This makes the agent's reasoning explainable: *"I flagged this RO because its DART_GEN_DURATION is 3x its historical average — this typically indicates a data volume spike or a downstream validation bottleneck."*

---

## Tool Suite

| Tool | Purpose |
|---|---|
| `query_data` | Filter, aggregate, join both CSVs using DuckDB SQL. 9 named methods. |
| `visualize` | 7 chart types via Plotly: health heatmap, duration anomaly, market trend, retry lift, stuck tracker, quality breakdown, bar chart |
| `web_search` | 4 domain-aware modes via Tavily: `regulatory_context`, `provider_org`, `lob_compliance`, `validation_error` |
| `run_procedure` | Execute any stored named diagnostic workflow |
| `generate_report` | Full structured markdown Pipeline Health Report (5 sections) |
| `generate_report_pdf` | Same report rendered as styled PDF with embedded charts via ReportLab |
| `transform` | 8 in-memory transform actions: filter, sort, derive_retry_lift, add_composite_health, etc. |
| `update_procedure` | Rewrite a stored procedure's steps or description live |

---

## Project Structure

```
rosteriq-agent/
├── agents/
│   ├── agent_controller.py      # Main reasoning loop — tool dispatch, memory injection, loop cap
│   ├── _prompt_builder.py       # Builds system prompt with tool schema + memory context
│   ├── _response_parser.py      # Parses LLM JSON decisions, handles fallbacks
│   └── _tool_runner.py          # Dispatches tool calls, manages working dataframe
│
├── app/
│   ├── main.py                  # System initializer — wires all components together
│   └── ui.py                    # Streamlit two-column chat UI with live activity panel
│
├── memory/
│   ├── episodic_memory.py       # ChromaDB-backed past query/answer store with semantic search
│   ├── procedural_memory.py     # YAML procedure registry with versioned update history
│   └── semantic_memory.py       # Domain knowledge base — pipeline stages, status codes, LOBs
│
├── tools/
│   ├── query_tool.py            # DuckDB/Pandas — 9 named query methods over both CSVs
│   ├── visualization_tool.py    # Plotly — 7 chart types rendered as interactive HTML
│   ├── web_search_tool.py       # Tavily — 4 domain-aware search modes with query enrichment
│   ├── procedure_tool.py        # Executes and updates stored YAML procedures
│   ├── report_tool.py           # Generates scoped 5-section pipeline health reports
│   └── transforms.py            # 8 in-memory dataframe transforms (filter, derive, aggregate)
│
├── procedures/
│   ├── triage_stuck_ros.yaml
│   ├── market_health_report.yaml
│   ├── retry_effectiveness_analysis.yaml
│   ├── pipeline_bottleneck_analysis.yaml
│   └── versions/                # Auto-archived procedure versions on every update
│
├── utils/
│   ├── llm_client.py            # LLM initialization (OpenRouter / OpenAI-compatible)
│   ├── rate_limiter.py          # RPM throttle + retry logic for LLM calls
│   ├── embeddings.py            # Embedding client for ChromaDB memory stores
│   ├── pdf_exporter.py          # ReportLab PDF builder for pipeline health reports
│   └── logging.py               # Structured logger setup
│
├── knowledge/
│   └── pipeline_knowledge.txt   # Seed document for semantic memory (pipeline domain facts)
│
├── data/                        
│   ├── roster_processing_details.csv
│   └── aggregated_operational_metrics.csv
│
├── reports/                     # gitignored - generated at runtime
├── architecture.png
├── pyproject.toml
├── .env                         # gitignored - store actual keys here
├── .env.example
└── README.md
```

---

## Setup & Installation

### Prerequisites

- Python 3.10+
- pip

### 1. Clone the repository

```bash
git clone https://github.com/your-org/rosteriq-agent.git
cd rosteriq-agent
```

### 2. Create a virtual environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install .
```

### 4. Set up environment variables

```bash
cp .env.example .env
# Edit .env with your actual API keys
```

---

## Environment Variables

Create a `.env` file in the project root. Example:

### `.env.example`

```env
LLM_API_KEY=your_api_key_here
LLM_MODEL=your_model_name_here
LLM_BASE_URL=https://openrouter.ai/api/v1   # optional — leave unset for default OpenAI
TAVILY_API_KEY=your_tavily_api_key_here
```

---

## Running the Agent

```bash
streamlit run app/ui.py
```

Opens at `http://localhost:8501`

---

## Design Decisions

**DuckDB over pandas for queries** — DuckDB runs columnar SQL directly on in-memory pandas DataFrames, making filtered aggregations significantly faster than chained pandas operations. It also supports JOIN syntax naturally for cross-CSV correlation, and all queries are auditable — the SQL strings are visible in logs.

**ChromaDB for both memory stores** — `EpisodicMemory` uses a `PersistentClient` backed by a local directory (memory/db/episodic), so query history survives process restarts. `SemanticMemory` uses an in-memory `chromadb.Client()` that reloads from knowledge files on each startup — since domain knowledge is static, persistence adds no value there. Both stores run with zero external server dependencies and work fully offline.

**Separate ReportTool and ReportPDFExporter** — ReportPDFExporter is late-imported only when a PDF is requested, so `reportlab` is not a hard dependency for text-only usage. A shared `_build_report_data()` method guarantees markdown and PDF content are always identical.

**MAX_TOOL_LOOPS = 8** — Queries chaining procedure + web search + transforms + visualisation legitimately need 5–7 steps. The previous cap of 6 caused the agent to hit the limit before reaching `final` on complex queries.

**Mandatory web search trigger rules** — Without explicit rules in the system prompt, the LLM rarely searched even for questions that clearly needed regulatory context. Rules like *"MUST call web_search with mode=regulatory_context before final"* enforce the right behaviour reliably.

**`_wrap_if_bare_answer()` in the response parser** — The LLM occasionally returns `{"answer": "..."}` without an `"action"` key. Without this fix, it produces repeated `Unknown action: None` errors and wastes loop iterations hitting the rate limit. The wrapper catches this in all three parse paths and routes it to `final` instantly.

---

*Built for the AI Agent Hackathon 2026 — Healthcare Operations Track*
