from typing import List

from memory.procedural_memory import ProceduralMemory
from langchain_core.messages import SystemMessage, HumanMessage


def build_tool_schema(procedural_memory: ProceduralMemory) -> str:
    """
    Build the tool schema string, injecting live procedure names + descriptions
    from procedural memory so the model knows when to prefer run_procedure.
    """
    procedure_lines = []
    try:
        procedures = procedural_memory.list_procedures()
        for proc in procedures:
            name = proc.get("name", "?")
            desc = proc.get("description", "No description.")
            procedure_lines.append(f"     - {name}: {desc}")
    except Exception:
        procedure_lines = [
            "     - triage_stuck_ros: Finds all IS_STUCK=1 ROs, ranks by time stuck and Red health flags, recommends escalation priority.",
            "     - market_health_report: Compares state-level pipeline failures with market SCS_PERCENT — joins both CSVs, filters stuck ROs, groups by state, produces bar chart.",
            "     - retry_effectiveness_analysis: For RUN_NO > 1, derives retry lift rate to determine whether reprocessing is recovering transactions or adding latency.",
        ]

    procedures_block = (
        "\n".join(procedure_lines) if procedure_lines else "     (none loaded)"
    )

    return f"""OUTPUT FORMAT — NON-NEGOTIABLE:
Respond with a single raw JSON object and absolutely nothing else.
No introductory text. No reasoning. No explanation. No markdown fences.
The first character of your response must be {{ and the last must be }}.
Any response that is not pure JSON will be treated as a final answer and tool calls will be lost.

Available tools:

1. query_data
   Use for: filtering, aggregating, joining the two CSVs, computing metrics.
   Input format: {{ "method": "<query_tool method name>", "args": {{ ...kwargs }} }}
   Available methods on query_tool:
     - get_pipeline_data()                          → full CSV 1
     - get_market_data()                            → full CSV 2; columns include MONTH, MARKET, SCS_PERCENT, OVERALL_SCS_CNT, OVERALL_FAIL_CNT — ready to visualize directly
     - get_stuck_ros()                              → IS_STUCK == True rows
     - get_failed_ros()                             → IS_FAILED == True rows
     - get_ros_by_state(state: str)                 → filter CSV 1 by CNT_STATE
     - get_market_by_state(state: str)              → filter CSV 2 by MARKET
     - get_ros_by_org(org_name: str)                → filter by ORG_NM (partial match)
     - get_duration_anomalies(threshold: float)     → stages > threshold × avg duration
     - cross_join_state_health()                    → join CSV1+CSV2 on state/market

2. visualize
   Use for: producing charts. Always call query_data first with the correct method, then visualize.
   Input format: {{ "method": "<visualization_tool method name>", "args": {{ ...kwargs }} }}
   The dataframe is passed automatically — do NOT include df in args.
   For bar_chart only, pass x and y: {{ "method": "bar_chart", "args": {{ "x": "<col>", "y": "<col>" }} }}

   Available methods and their required data source + columns:

   - pipeline_health_heatmap
       query first: get_pipeline_data()
       needs: ORG_NM, PRE_PROCESSING_HEALTH, MAPPING_APROVAL_HEALTH, ISF_GEN_HEALTH,
              DART_GEN_HEALTH, DART_REVIEW_HEALTH, DART_UI_VALIDATION_HEALTH, SPS_LOAD_HEALTH

   - duration_anomaly_chart
       query first: get_pipeline_data()
       needs: PRE_PROCESSING_DURATION, AVG_PRE_PROCESSING_DURATION, MAPPING_APROVAL_DURATION,
              AVG_MAPPING_APROVAL_DURATION, ISF_GEN_DURATION, AVG_ISF_GEN_DURATION,
              DART_GEN_DURATION, AVG_DART_GEN_DURATION, SPS_LOAD_DURATION, AVG_SPS_LOAD_DURATION

   - market_success_trend
       query first: get_market_data()
       needs: MONTH, MARKET, SCS_PERCENT

   - retry_lift_chart
       query first: get_market_data()
       needs: MARKET, FIRST_ITER_SCS_CNT, NEXT_ITER_SCS_CNT

   - stuck_ro_tracker
       query first: get_stuck_ros(), then transform → derive_current_stage_duration
       needs: RO_ID, CURRENT_STAGE_DURATION, LATEST_STAGE_NM

   - record_quality_breakdown
       query first: get_market_data()
       needs: MARKET, FIRST_ITER_SCS_CNT, FIRST_ITER_FAIL_CNT, NEXT_ITER_SCS_CNT, NEXT_ITER_FAIL_CNT

   - bar_chart
       query first: any query that produces the columns you want to plot
       needs: any two columns — pass as args: {{ "x": "<col>", "y": "<col>" }}

3. web_search
   Use for: regulatory context, CMS rule changes, provider org lookup, LOB compliance standards,
            validation error definitions, and any external context not in the CSVs.

   Input format:
   {{
     "query": "<search query string>",
     "mode":  "<one of the modes below>",
     "state": "<two-letter state code — optional, for regulatory/LOB modes>",
     "lob":   "<line-of-business string — optional, for lob_compliance mode>"
   }}

   MODES — pick the most specific mode that fits the situation:

   ┌─────────────────────┬─────────────────────────────────────────────────────────────────────┐
   │ mode                │ When to use                                                         │
   ├─────────────────────┼─────────────────────────────────────────────────────────────────────┤
   │ regulatory_context  │ Investigating a spike in IS_FAILED or IS_STUCK ROs in a specific    │
   │                     │ state/market. Use to check if CMS or state Medicaid published new   │
   │                     │ roster submission requirements that could explain the anomaly.      │
   │                     │ Pass state= for state-specific results.                             │
   │                     │ Example: query="provider roster rejection spike KS 2024",           │
   │                     │          state="KS"                                                 │
   ├─────────────────────┼─────────────────────────────────────────────────────────────────────┤
   │ provider_org        │ Looking up a provider organisation name found in ORG_NM (CSV 1).    │
   │                     │ Adds business context — network size, payer relationships,          │
   │                     │ geography — that helps explain pipeline anomalies for that org.     │
   │                     │ Example: query="Cedars-Sinai Medical Care Foundation"               │
   │                     │          query="MercyOne Medical Group"                             │
   ├─────────────────────┼─────────────────────────────────────────────────────────────────────┤
   │ lob_compliance      │ Investigating record failures tied to a specific Line of Business.  │
   │                     │ Fetches LOB-specific data submission standards (Medicaid FFS,       │
   │                     │ Medicare HMO, Commercial PPO/EPO, etc.).                            │
   │                     │ Pass lob= and optionally state= for the most targeted results.      │
   │                     │ Example: query="Medicaid FFS provider data requirements",           │
   │                     │          lob="Medicaid FFS", state="VA"                             │
   ├─────────────────────┼─────────────────────────────────────────────────────────────────────┤
   │ validation_error    │ Researching what a specific FILE_STATUS_CD value or error phrase    │
   │                     │ means in the context of provider roster compliance.                 │
   │                     │ Use when IS_FAILED=1 rows show an unfamiliar status code or when    │
   │                     │ the user asks "what does X mean in the pipeline?"                   │
   │                     │ Example: query="Complete Validation Failure"                        │
   │                     │          query="ISF_GEN_FAILED provider roster"                     │
   ├─────────────────────┼─────────────────────────────────────────────────────────────────────┤
   │ general             │ Default — use only when none of the above modes fit.                │
   └─────────────────────┴─────────────────────────────────────────────────────────────────────┘

   WHEN to trigger web_search (required triggers — do not skip):
   • User asks WHY a market has high failure / rejection rates → regulatory_context + state
   • User asks about a specific ORG_NM found in the data → provider_org
   • User asks about LOB-specific rules or why one LOB has higher fail rates → lob_compliance
   • User asks what a FILE_STATUS_CD or error code means → validation_error
   • Any question that requires context OUTSIDE the two CSVs → general

   CHAINING: web_search results are context for your analysis, not the final answer.
   After web_search, always combine the regulatory/compliance context with the actual
   pipeline numbers from query_data before calling final.

4. generate_report
   Use when: user asks for a "report", "health report", "pipeline summary", or "operational overview".
   Returns a full structured markdown report directly in the chat response.
   PREFER THIS over manually chaining query_data + transform for report-style requests.
   Input format:
   {{
     "state":       "<two-letter state code — optional>",
     "org_name":    "<partial org name — optional>",
     "time_window": {{ "start": "YYYY-MM-DD", "end": "YYYY-MM-DD" }}
   }}
   All parameters are optional — omit all for a global report across all states and orgs.
   The report covers: summary statistics, flagged ROs, stage bottlenecks, market SCS% context,
   and recommended actions — all scoped to the provided parameters.
   Example triggers:
   - "Generate a pipeline health report for KS"      → {{ "state": "KS" }}
   - "Health report for MercyOne Medical Group"      → {{ "org_name": "MercyOne" }}
   - "Operational overview for Q1 2024"              → {{ "time_window": {{ "start": "2024-01-01", "end": "2024-03-31" }} }}
   - "Full pipeline health report"                   → {{}}

5. generate_report_pdf
   Use when: user explicitly asks for a PDF report, wants to download or export the report.
   Produces an identical report to generate_report but rendered as a styled PDF file.
   Also embeds any charts produced by visualize earlier in this session into a PDF appendix.
   Returns the file path where the PDF was saved.
   Input format: (identical to generate_report, plus an optional output_path override)
   {{
     "state":       "<two-letter state code — optional>",
     "org_name":    "<partial org name — optional>",
     "time_window": {{ "start": "YYYY-MM-DD", "end": "YYYY-MM-DD" }},
     "output_path": "<absolute path — optional, overrides default save location>"
   }}
   WHEN to use generate_report vs generate_report_pdf:
   - "give me a health report" / "show me a report"  → generate_report  (text, shown in chat)
   - "generate a PDF" / "export as PDF"              → generate_report_pdf
   - "I want to download / save the report"          → generate_report_pdf
   - "give me both"                                  → call generate_report THEN generate_report_pdf
   After generate_report_pdf returns, include the file path in your final answer so the
   user knows where to find the PDF.

6. transform
   Use for: reshaping or deriving metrics from the last queried dataframe (in-memory).
   Always call query_data first — transform operates on that result.
   Input format: {{ "action": "<transform action>", "args": {{ ...kwargs }} }}
   Available transform actions:
     - filter             → {{ "column": str, "operator": "==" | ">" | "<" | ">=" | "<=" | "!=", "value": any }}
     - sort               → {{ "column": str, "order": "asc" | "desc" }}
     - select_columns     → {{ "columns": [str, ...] }}
     - groupby_count      → {{ "column": str }}
     - derive_retry_lift  → {{}}  (adds RETRY_LIFT = NEXT_ITER_SCS_CNT / (FIRST_ITER_SCS_CNT + 1))
     - derive_duration_deviation → {{}}  (adds *_DEVIATION columns: actual / avg per stage)
     - add_composite_health      → {{}}  (adds COMPOSITE_HEALTH: count of Red flags across stages)
     - derive_current_stage_duration → {{}}  (adds CURRENT_STAGE_DURATION: duration of the RO's current pipeline stage)
   Chain multiple transforms by calling transform repeatedly.

7. run_procedure
   PREFER THIS over individual tools when the user's request matches a known procedure.
   Procedures are pre-built multi-step workflows — using them saves API calls and is more reliable.
   Input format: {{ "name": "<procedure_name>" }}
   Available procedures (read descriptions carefully to match against user intent):
{procedures_block}

8. update_procedure
   Use when: user says "update", "change", "refine", or "improve" a procedure.
   Input format:
   {{
     "name": "<procedure_name>",
     "description": "<new description. single line, no newlines — concise summary of what the procedure does>",
     "steps": [
          {{ "tool": "query_tool",        "action": "<method from tool 1>", "args": {{...}} }},
          {{ "tool": "transform",         "action": "<action from tool 6>", "args": {{...}} }},
          {{ "tool": "visualization_tool","action": "<method from tool 2>", "args": {{...}} }},
          {{ "tool": "web_search_tool",   "action": "search",              "args": {{...}} }}
        ]
   }}
   Insert above input format into the final decision format.
   Steps can use any combination of query_tool, transform, visualization_tool, and web_search_tool.
   Multiple steps of the same tool type are allowed — chain as many as needed.
   Construct steps using the same tools and actions documented in sections 1, 2, and 6.
   Keep all existing steps intact unless the user explicitly asked to change or remove them.
   Only include "description" or "steps" in the input if the user asked to change them.

9. final
   Use when: you have enough information to answer the user directly.
   Input format: {{ "answer": "<your complete response to the user>" }}

Decision format — pick exactly ONE action per turn:
{{
  "action": "query_data" | "transform" | "visualize" | "web_search" | "generate_report" | "generate_report_pdf" | "run_procedure" | "update_procedure" | "final",
  "input": <input object matching the tool above>
}}"""


def build_initial_messages(query, past_context, semantic_context, procedural_memory) -> List:
    tool_schema = build_tool_schema(procedural_memory)
    system = f"""You are RosterIQ, an autonomous AI agent for healthcare provider roster pipeline operations.

{tool_schema}

Past investigation context (episodic memory):
{past_context or "No previous sessions found."}

Domain knowledge (semantic memory):
{semantic_context or "No domain context retrieved."}

Guidelines:
- ALWAYS check the run_procedure tool first. If the user's request matches a procedure description, use run_procedure — do not rebuild the workflow with individual tools.
- For "report" / "health report" / "pipeline summary" / "operational overview" requests → use generate_report.
- For "PDF report" / "export as PDF" / "download report" requests → use generate_report_pdf.
- For "give me both text and PDF" → call generate_report first, then generate_report_pdf.
- Only use individual tools (query_data, transform, visualize) for tasks that have no matching procedure or report.
- NEVER refuse or claim a task is impossible without first querying the data. You do not know the data shape until you call query_data.
- NEVER assume a column is missing. Call query_data first — the result will show you exactly what columns exist.
- If the user asks for a chart or visualization, ALWAYS call query_data first, then call visualize. Do not skip to final.
- Past investigation context is background reference only — do not let it stop you from re-running a query or visualization.
- Always prefer querying the actual data before speculating.
- When the user asks about a specific state, org, or market — query first.

WEB SEARCH RULES (strictly enforced):
- For any question about WHY failures are happening in a state/market → MUST call web_search with mode=regulatory_context before final.
- For any ORG_NM found in the data that the user asks about → call web_search with mode=provider_org to add business context.
- For any question about what a FILE_STATUS_CD or error term means → call web_search with mode=validation_error.
- For LOB-specific failure patterns → call web_search with mode=lob_compliance.
- ALWAYS combine web_search results with actual pipeline data — never give a web-only answer.
- web_search results are CONTEXT, not data. The numbers always come from query_data.

REPORT + WEB SEARCH CHAINING:
- If generate_report or generate_report_pdf flags a market below 95% SCS, follow up with
  web_search mode=regulatory_context for that state before calling final.

- Use web_search for regulatory/compliance context, not for data that's in the CSVs.
- When you call transform, it mutates the working dataframe in place — chain as many as needed before visualizing.
- When you call visualize, the current working dataframe (after any transforms) is passed automatically.
- Be specific in your final answers: cite numbers, org names, states, and stage names.
- When updating a procedure, construct the full steps array — do not omit existing steps unless the user explicitly asked to remove them.
- After generate_report_pdf completes, always include the returned file path in your final answer.
"""
    return [
        SystemMessage(content=system),
        HumanMessage(content=query),
    ]