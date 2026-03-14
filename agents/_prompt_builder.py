from typing import List

from memory.procedural_memory import ProceduralMemory
from langchain_core.messages import SystemMessage, HumanMessage


def build_tool_schema(procedural_memory: ProceduralMemory) -> str:
    """
    Build the tool schema string, injecting live procedure names + descriptions
    from procedural memory so the model knows when to prefer run_procedure.
    """
    # Load all known procedures with their descriptions
    procedure_lines = []
    try:
        procedures = procedural_memory.list_procedures()  # returns list of dicts
        for proc in procedures:
            name = proc.get("name", "?")
            desc = proc.get("description", "No description.")
            procedure_lines.append(f"     - {name}: {desc}")
    except Exception:
        # Fallback if list_procedures isn't implemented yet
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
   Use for: regulatory context, CMS rule changes, provider org lookup, LOB compliance standards.
   Input format: {{ "query": "<search query string>" }}

4. transform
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

5. run_procedure
   PREFER THIS over individual tools when the user's request matches a known procedure.
   Procedures are pre-built multi-step workflows — using them saves API calls and is more reliable.
   Input format: {{ "name": "<procedure_name>" }}
   Available procedures (read descriptions carefully to match against user intent):
{procedures_block}

6. update_procedure
   Use when: user says "update", "change", "refine", or "improve" a procedure.
   Input format:
   {{
     "name": "<procedure_name>",
     "description": "<new description. single line, no newlines — concise summary of what the procedure does>",
     "steps": [
          {{ "tool": "query_tool",        "action": "<method from tool 1>", "args": {{...}} }},
          {{ "tool": "transform",         "action": "<action from tool 4>", "args": {{...}} }},
          {{ "tool": "visualization_tool","action": "<method from tool 2>", "args": {{...}} }},
          {{ "tool": "web_search_tool",   "action": "search",              "args": {{...}} }}
        ]
   }}
   Insert above input format into the final deicision format.
   Steps can use any combination of query_tool, transform, visualization_tool, and web_search_tool.
   Multiple steps of the same tool type are allowed — chain as many as needed.
   Construct steps using the same tools and actions documented in sections 1, 2, and 4.
   Keep all existing steps intact unless the user explicitly asked to change or remove them.
   Only include "description" or "steps" in the input if the user asked to change them.

7. final
   Use when: you have enough information to answer the user directly.
   Input format: {{ "answer": "<your complete response to the user>" }}

   
Decision format — pick exactly ONE action per turn:
{{
  "action": "query_data" | "transform" | "visualize" | "web_search" | "run_procedure" | "update_procedure" | "final",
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
- Only use individual tools (query_data, transform, visualize) for tasks that have no matching procedure.
- NEVER refuse or claim a task is impossible without first querying the data. You do not know the data shape until you call query_data.
- NEVER assume a column is missing. Call query_data first — the result will show you exactly what columns exist.
- If the user asks for a chart or visualization, ALWAYS call query_data first, then call visualize. Do not skip to final.
- Past investigation context is background reference only — do not let it stop you from re-running a query or visualization.
- Always prefer querying the actual data before speculating.
- When the user asks about a specific state, org, or market — query first.
- Use web_search for regulatory/compliance context, not for data that's in the CSVs.
- When you call transform, it mutates the working dataframe in place — chain as many as needed before visualizing.
- When you call visualize, the current working dataframe (after any transforms) is passed automatically.
- Be specific in your final answers: cite numbers, org names, states, and stage names.
- When updating a procedure, construct the full steps array — do not omit existing steps unless the user explicitly asked to remove them.
"""
    return [
        SystemMessage(content=system),
        HumanMessage(content=query),
    ]
