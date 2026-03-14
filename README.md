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

## Demo

📹 **Demo Video:** `[YouTube / Loom link here]`

---

## Architecture

![Alt text](architecture.png)

---

## Memory Architecture

RosterIQ implements three distinct memory types that run simultaneously on every query.

**Episodic Memory** (SQLite + FAISS) stores every query and response with a timestamp. On each new query, FAISS retrieves semantically similar past sessions and injects them into the system prompt — enabling cross-session state change detection, trend tracking, and history queries like *"Have we investigated this org before?"*

**Procedural Memory** (JSON store) encodes four named diagnostic workflows — `triage_stuck_ros`, `market_health_report`, `retry_effectiveness_analysis`, and `record_quality_breakdown`. These are executable on demand via a single command and improvable at runtime: users can refine procedure logic in natural language and the agent rewrites the stored definition immediately.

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
│
├── app/
│   ├── main.py                  # Entry point — CLI mode or --ui flag
│   └── ui.py                    # Streamlit frontend
│
├── agents/
│   ├── agent_controller.py      # Main reasoning loop (max 8 iterations)
│   ├── _prompt_builder.py       # System prompt + tool schema construction
│   ├── _response_parser.py      # JSON decision extraction from LLM output
│   └── _tool_runner.py          # Tool dispatch and result formatting
│
├── memory/
│   ├── episodic_memory.py       # SQLite + FAISS query/response store
│   ├── procedural_memory.py     # JSON procedure store with CRUD
│   └── semantic_memory.py       # Domain knowledge base + retrieval
│
├── tools/
│   ├── query_tool.py            # DuckDB SQL over both CSVs
│   ├── visualization_tool.py    # Plotly chart methods
│   ├── web_search_tool.py       # Tavily API with 4 search modes
│   ├── report_tool.py           # Markdown + PDF report generation
│   ├── report_pdf_exporter.py   # ReportLab PDF renderer
│   ├── procedure_tool.py        # Procedure executor
│   └── transforms.py            # Shared in-memory transform logic
│
├── utils/
│   ├── llm_client.py            # LangChain LLM initialisation
│   ├── rate_limiter.py          # RPM rate limiter + retry logic
│   └── logging.py               # Logging setup
│
├── data/
│   ├── roster_processing_details.csv
│   └── aggregated_operational_metrics.csv
│
├── docs/
│   └── rosteriq_documentation.pdf
│
├── reports/                     # Auto-created on first PDF export
│
├── .env                         # API keys (not committed)
├── .env.example                 # Template for required keys
├── requirements.txt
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
pip install -r requirements.txt
```

### 4. Set up environment variables

```bash
cp .env.example .env
# Edit .env with your actual API keys
```

---

## Environment Variables

Create a `.env` file in the project root:

```env
# LLM — required
OPENAI_API_KEY=sk-...

# Web Search — required
TAVILY_API_KEY=tvly-...

# Optional — override default model
OPENAI_MODEL=gpt-4o
```

### `.env.example`

```env
OPENAI_API_KEY=your_openai_api_key_here
TAVILY_API_KEY=your_tavily_api_key_here
OPENAI_MODEL=gpt-4o
```

Get your keys:
- OpenAI: https://platform.openai.com/api-keys
- Tavily: https://app.tavily.com

---

## Running the Agent

```bash
streamlit run app/ui.py
```

Opens at `http://localhost:8501`

---

## Design Decisions

**DuckDB over pandas for queries** — DuckDB runs columnar SQL directly on CSV files with no loading step. At 60k rows it is significantly faster for filtered aggregations and supports JOIN syntax naturally for cross-CSV correlation. Queries are also auditable — the SQL is visible in logs.

**SQLite + FAISS over a hosted vector DB** — Zero external dependencies. SQLite is a single file that survives process restarts. FAISS runs in-process with no server. Works offline and starts instantly.

**Separate ReportTool and ReportPDFExporter** — ReportPDFExporter is late-imported only when a PDF is requested, so `reportlab` is not a hard dependency for text-only usage. A shared `_build_report_data()` method guarantees markdown and PDF content are always identical.

**MAX_TOOL_LOOPS = 8** — Queries chaining procedure + web search + transforms + visualisation legitimately need 5–7 steps. The previous cap of 6 caused the agent to hit the limit before reaching `final` on complex queries.

**Mandatory web search trigger rules** — Without explicit rules in the system prompt, the LLM rarely searched even for questions that clearly needed regulatory context. Rules like *"MUST call web_search with mode=regulatory_context before final"* enforce the right behaviour reliably.

**`_wrap_if_bare_answer()` in the response parser** — The LLM occasionally returns `{"answer": "..."}` without an `"action"` key. Without this fix, it produces repeated `Unknown action: None` errors and wastes loop iterations hitting the rate limit. The wrapper catches this in all three parse paths and routes it to `final` instantly.

---

*Built for the AI Agent Hackathon 2025 — Healthcare Operations Track*
