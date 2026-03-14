"""
AgentController — hybrid tool-dispatch loop.

Model: gemini-2.0-flash-lite  (gemini-2.0-flash has limit:0 on free tier)

The LLM can choose from:
  - Individual tools: query_data, transform, visualize, web_search
  - Stored procedures: run_procedure
  - Or answer directly: final

Rate limiting + retry handled via call_with_retry / gemini_limiter.
"""

import os
import json
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage

from memory.episodic_memory import EpisodicMemory
from memory.procedural_memory import ProceduralMemory
from memory.semantic_memory import SemanticMemory
from tools.procedure_tool import ProcedureTool
from tools.query_tool import QueryTool
from tools.visualization_tool import VisualizationTool
from tools.web_search_tool import WebSearchTool
from utils.rate_limiter import gemini_limiter, call_with_retry, DailyQuotaExceeded
from utils.logging import setup_logging

from dotenv import load_dotenv
load_dotenv()

logger = setup_logging("agent_controller")

MAX_TOOL_LOOPS = 6


TOOL_SCHEMA = """
OUTPUT FORMAT — NON-NEGOTIABLE:
Respond with a single raw JSON object and absolutely nothing else.
No introductory text. No reasoning. No explanation. No markdown fences.
The first character of your response must be { and the last must be }.
Any response that is not pure JSON will be treated as a final answer and tool calls will be lost.

Available tools:

1. query_data
   Use for: filtering, aggregating, joining the two CSVs, computing metrics.
   Input format: { "method": "<query_tool method name>", "args": { ...kwargs } }
   Available methods on query_tool:
     - get_pipeline_data()                          → full CSV 1
     - get_market_data()                            → full CSV 2
     - get_stuck_ros()                              → IS_STUCK == True rows
     - get_failed_ros()                             → IS_FAILED == True rows
     - get_ros_by_state(state: str)                 → filter CSV 1 by CNT_STATE
     - get_market_by_state(state: str)              → filter CSV 2 by MARKET
     - get_ros_by_org(org_name: str)                → filter by ORG_NM (partial match)
     - get_duration_anomalies(threshold: float)     → stages > threshold × avg duration
     - cross_join_state_health()                    → join CSV1+CSV2 on state/market

2. visualize
   Use for: producing charts. Always call query_data first, then visualize.
   Input format: { "method": "<visualization_tool method name>", "args": { ...kwargs } }
   Available methods (all accept a dataframe as first arg, passed automatically):
     - pipeline_health_heatmap(df)
     - duration_anomaly_chart(df)
     - market_success_trend(df)
     - retry_lift_chart(df)
     - stuck_ro_tracker(df)

3. web_search
   Use for: regulatory context, CMS rule changes, provider org lookup, LOB compliance standards.
   Input format: { "query": "<search query string>" }

4. transform
   Use for: reshaping or deriving metrics from the last queried dataframe (in-memory).
   Always call query_data first — transform operates on that result.
   Input format: { "action": "<transform action>", "args": { ...kwargs } }
   Available transform actions:
     - filter             → { "column": str, "operator": "==" | ">" | "<" | ">=" | "<=" | "!=", "value": any }
     - sort               → { "column": str, "order": "asc" | "desc" }
     - select_columns     → { "columns": [str, ...] }
     - groupby_count      → { "column": str }
     - derive_retry_lift  → {}  (adds RETRY_LIFT = NEXT_ITER_SCS_CNT / (FIRST_ITER_SCS_CNT + 1))
     - derive_duration_deviation → {}  (adds *_DEVIATION columns: actual / avg per stage)
     - add_composite_health      → {}  (adds COMPOSITE_HEALTH: count of Red flags across stages)
   Chain multiple transforms by calling transform repeatedly.

5. run_procedure
   Use for: named multi-step diagnostic workflows stored in procedural memory.
   Input format: { "name": "<procedure_name>" }
   Known procedures: triage_stuck_ros, market_health_report, retry_effectiveness_analysis

6. final
   Use when: you have enough information to answer the user directly.
   Input format: { "answer": "<your complete response to the user>" }

Decision format — pick exactly ONE action per turn:
{
  "action": "query_data" | "transform" | "visualize" | "web_search" | "run_procedure" | "final",
  "input": <input object matching the tool above>
}
"""

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage
import json
from dotenv import load_dotenv

from tools.visualization_tool import VisualizationTool
from tools.web_search_tool import WebSearchTool

load_dotenv()


class AgentController:

    def __init__(
        self,
        episodic_memory: EpisodicMemory,
        semantic_memory: SemanticMemory,
        procedural_memory: ProceduralMemory,
        query_tool: QueryTool,
        procedure_tool: ProcedureTool,
        visualization_tool: VisualizationTool,
        web_search_tool: WebSearchTool,
    ):
        
        self.episodic_memory = episodic_memory
        self.semantic_memory = semantic_memory
        self.procedural_memory = procedural_memory

        self.query_tool = query_tool
        self.procedure_tool = procedure_tool
        self.visualization_tool = visualization_tool
        self.web_search_tool = web_search_tool

        # ✅ gemini-2.0-flash has limit:0 on free tier — use flash-lite instead
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-2.5-flash",
            temperature=0,
            google_api_key=os.getenv("GOOGLE_API_KEY"),
        )

        self._last_df = None

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def handle_query(self, query: str) -> str:
        logger.info(f"New query received: '{query}'")

        # Retrieve memory context
        past_context = self.episodic_memory.search(query)
        semantic_context = self.semantic_memory.retrieve(query)
        logger.debug(f"Episodic context retrieved: {str(past_context)[:120]}...")
        logger.debug(f"Semantic context retrieved: {str(semantic_context)[:120]}...")

        messages = self._build_initial_messages(query, past_context, semantic_context)
        final_answer = None

        for loop_count in range(MAX_TOOL_LOOPS):
            logger.info(f"── Loop iteration {loop_count + 1}/{MAX_TOOL_LOOPS} ──")

            gemini_limiter.acquire()
            try:
                raw = call_with_retry(self.llm.invoke, messages).content
            except DailyQuotaExceeded as e:
                logger.error(str(e))
                return (
                    "⛔ Daily API quota exhausted. The Gemini free tier allows 1,500 "
                    "requests per day. Please try again tomorrow or upgrade your API key."
                )

            logger.debug(f"LLM raw response: {raw[:300]}{'...' if len(raw) > 300 else ''}")

            decision = self._parse_decision(raw)
            action = decision.get("action")
            inp = decision.get("input", {})
            logger.info(
                f"LLM decision → action='{action}' | "
                f"input keys={list(inp.keys()) if isinstance(inp, dict) else inp}"
            )

            if action == "final":
                final_answer = inp.get("answer", raw)
                logger.info("LLM reached final answer.")
                break

            logger.info(f"Dispatching tool: '{action}'")
            tool_result = self._dispatch(action, inp)
            logger.debug(
                f"Tool result preview: {str(tool_result)[:300]}"
                f"{'...' if len(str(tool_result)) > 300 else ''}"
            )

            messages.append({"role": "assistant", "content": raw})
            messages.append({
                "role": "user",
                "content": (
                    f"Tool `{action}` returned the following result:\n\n"
                    f"{tool_result}\n\n"
                    "Use this to continue reasoning. "
                    "If you have enough to answer the user, use action=final. "
                    "Otherwise call another tool."
                ),
            })

        else:
            logger.warning(f"Loop cap ({MAX_TOOL_LOOPS}) reached without final answer. Requesting summary.")
            gemini_limiter.acquire()
            try:
                summary_msg = [
                    SystemMessage(content="Summarise the investigation findings for the user concisely."),
                    HumanMessage(content=f"Original query: {query}\n\nConversation so far: {messages}"),
                ]
                final_answer = call_with_retry(self.llm.invoke, summary_msg).content
            except DailyQuotaExceeded:
                final_answer = "⛔ Daily API quota exhausted mid-investigation. Partial results may be incomplete."

        logger.info(f"Storing result to episodic memory. Answer length: {len(final_answer)} chars")
        self.episodic_memory.store(query, final_answer)
        return final_answer

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_initial_messages(self, query, past_context, semantic_context):
        system = f"""You are RosterIQ, an autonomous AI agent for healthcare provider roster pipeline operations.

{TOOL_SCHEMA}

Past investigation context (episodic memory):
{past_context or "No previous sessions found."}

Domain knowledge (semantic memory):
{semantic_context or "No domain context retrieved."}

Guidelines:
- Always prefer querying the actual data before speculating.
- When the user asks about a specific state, org, or market — query first.
- Use web_search for regulatory/compliance context, not for data that's in the CSVs.
- Use run_procedure only for the named diagnostic workflows; use individual tools for everything else.
- When you call transform, it mutates the working dataframe in place — chain as many as needed before visualizing.
- When you call visualize, the current working dataframe (after any transforms) is passed automatically.
- Be specific in your final answers: cite numbers, org names, states, and stage names.
"""
        return [
            SystemMessage(content=system),
            HumanMessage(content=query),
        ]

    def _parse_decision(self, raw: str) -> dict:
        """
        Extract a JSON decision object from the LLM response.

        Handles three cases the model produces in practice:
          1. Pure JSON                     → parse directly
          2. ```json ... ``` fenced block  → strip fences, parse
          3. Text + JSON mixed             → find the first { ... } block and parse that
        """
        text = raw.strip()

        # Case 1: pure JSON — fastest path
        if text.startswith("{"):
            try:
                parsed = json.loads(text)
                logger.debug(f"Parsed pure JSON: action='{parsed.get('action')}'")
                return parsed
            except json.JSONDecodeError:
                pass  # fall through to extraction

        # Case 2: markdown-fenced block
        if "```" in text:
            import re
            fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
            if fence_match:
                try:
                    parsed = json.loads(fence_match.group(1))
                    logger.debug(f"Parsed fenced JSON: action='{parsed.get('action')}'")
                    return parsed
                except json.JSONDecodeError:
                    pass

        # Case 3: text mixed with JSON — find the last { ... } block
        # (model often puts reasoning first, JSON last)
        import re
        json_candidates = re.findall(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)?\}", text, re.DOTALL)
        for candidate in reversed(json_candidates):  # try last match first
            try:
                parsed = json.loads(candidate)
                if "action" in parsed:  # confirm it's a tool decision
                    logger.warning(
                        f"Extracted JSON from mixed response. "
                        f"Model produced non-JSON text before/after — check prompt compliance. "
                        f"action='{parsed.get('action')}'"
                    )
                    return parsed
            except json.JSONDecodeError:
                continue

        # Nothing parseable found — treat whole response as final answer
        logger.warning(f"No valid JSON found in response — treating as final answer. Raw: {raw[:200]}")
        return {"action": "final", "input": {"answer": raw}}

    def _dispatch(self, action: str, inp: dict) -> str:
        try:
            if action == "query_data":
                return self._run_query(inp)
            elif action == "transform":
                return self._run_transform(inp)
            elif action == "visualize":
                return self._run_visualize(inp)
            elif action == "web_search":
                query_str = inp.get("query", "")
                logger.info(f"Web search: '{query_str}'")
                result = self.web_search_tool.search(query_str)
                logger.debug(f"Web search result length: {len(str(result))} chars")
                return str(result)
            elif action == "run_procedure":
                name = inp.get("name", "")
                logger.info(f"Running procedure: '{name}'")
                result = self.procedure_tool.run(name)
                logger.debug(f"Procedure '{name}' completed.")
                return str(result)
            else:
                logger.warning(f"Unknown action from LLM: '{action}'")
                return (
                    f"Unknown action: '{action}'. "
                    "Valid actions: query_data, transform, visualize, web_search, run_procedure, final."
                )
        except Exception as e:
            logger.exception(f"Tool dispatch error for action='{action}': {e}")
            return f"Error executing '{action}': {e}"

    def _run_query(self, inp: dict) -> str:
        method_name = inp.get("method", "")
        args = inp.get("args", {})
        logger.info(f"query_data → method='{method_name}' args={args}")

        method = getattr(self.query_tool, method_name, None)
        if method is None:
            logger.warning(f"query_tool has no method '{method_name}'")
            return f"query_tool has no method '{method_name}'"

        df = method(**args)
        self._last_df = df

        if df is None or (hasattr(df, "empty") and df.empty):
            logger.info(f"query_data '{method_name}' returned empty result.")
            return "Query returned no results."

        logger.info(f"query_data '{method_name}' → {df.shape[0]} rows × {df.shape[1]} cols")
        preview = df.head(30).to_string(index=False)
        return f"Shape: {df.shape[0]} rows × {df.shape[1]} columns\n\n{preview}"

    def _run_visualize(self, inp: dict) -> str:
        method_name = inp.get("method", "")
        args = inp.get("args", {})
        logger.info(f"visualize → method='{method_name}' args={args}")

        if self._last_df is None:
            logger.warning("visualize called but no dataframe in memory.")
            return "No dataframe available. Call query_data first."

        method = getattr(self.visualization_tool, method_name, None)
        if method is None:
            logger.warning(f"visualization_tool has no method '{method_name}'")
            return f"visualization_tool has no method '{method_name}'"

        result = method(self._last_df, **args)
        logger.info(f"Visualization '{method_name}' rendered.")
        return f"Visualization '{method_name}' rendered successfully. Result: {result}"

    def _run_transform(self, inp: dict) -> str:
        if self._last_df is None:
            logger.warning("transform called but no dataframe in memory.")
            return "No dataframe available. Call query_data before transform."

        action = inp.get("action", "")
        args = inp.get("args", {})
        logger.info(f"transform → action='{action}' args={args}")
        df = self._last_df

        try:
            if action == "filter":
                col = args["column"]
                op = args["operator"]
                val = args["value"]
                ops = {
                    "==": lambda d: d[d[col] == val],
                    "!=": lambda d: d[d[col] != val],
                    ">":  lambda d: d[d[col] > val],
                    "<":  lambda d: d[d[col] < val],
                    ">=": lambda d: d[d[col] >= val],
                    "<=": lambda d: d[d[col] <= val],
                }
                if op not in ops:
                    return f"Unknown filter operator: {op}"
                df = ops[op](df)

            elif action == "sort":
                col = args["column"]
                asc = args.get("order", "asc") != "desc"
                df = df.sort_values(col, ascending=asc)

            elif action == "select_columns":
                df = df[args["columns"]]

            elif action == "groupby_count":
                col = args["column"]
                df = df.groupby(col).size().reset_index(name="count")

            elif action == "derive_retry_lift":
                df = df.copy()
                df["RETRY_LIFT"] = df["NEXT_ITER_SCS_CNT"] / (df["FIRST_ITER_SCS_CNT"] + 1)

            elif action == "derive_duration_deviation":
                df = df.copy()
                stage_pairs = [
                    ("PRE_PROCESSING_DURATION",     "AVG_PRE_PROCESSING_DURATION"),
                    ("MAPPING_APROVAL_DURATION",    "AVG_MAPPING_APROVAL_DURATION"),
                    ("ISF_GEN_DURATION",            "AVG_ISF_GEN_DURATION"),
                    ("DART_GEN_DURATION",           "AVG_DART_GEN_DURATION"),
                    ("DART_REVIEW_DURATION",        "AVG_DART_REVIEW_DURATION"),
                    ("DART_UI_VALIDATION_DURATION", "AVG_DART_UI_VALIDATION_DURATION"),
                    ("SPS_LOAD_DURATION",           "AVG_SPS_LOAD_DURATION"),
                ]
                for actual_col, avg_col in stage_pairs:
                    if actual_col in df.columns and avg_col in df.columns:
                        dev_col = actual_col.replace("_DURATION", "_DEVIATION")
                        df[dev_col] = df[actual_col] / df[avg_col].replace(0, float("nan"))

            elif action == "add_composite_health":
                df = df.copy()
                health_cols = [c for c in df.columns if c.endswith("_HEALTH")]
                if health_cols:
                    df["COMPOSITE_HEALTH"] = df[health_cols].apply(
                        lambda row: sum(1 for v in row if str(v).strip().lower() == "red"),
                        axis=1,
                    )
                else:
                    return "No *_HEALTH columns found in the current dataframe."

            else:
                logger.warning(f"Unknown transform action: '{action}'")
                return f"Unknown transform action: '{action}'"

            self._last_df = df

            if df.empty:
                logger.info(f"Transform '{action}' produced empty dataframe.")
                return "Transform produced an empty dataframe."

            logger.info(f"Transform '{action}' → {df.shape[0]} rows × {df.shape[1]} cols")
            preview = df.head(30).to_string(index=False)
            return f"Transform '{action}' applied. Shape: {df.shape[0]} rows × {df.shape[1]} columns\n\n{preview}"

        except KeyError as e:
            logger.error(f"Transform '{action}' failed — missing column or arg: {e}")
            return f"Transform '{action}' failed — missing column or arg: {e}"
        except Exception as e:
            logger.exception(f"Transform '{action}' failed: {e}")
            return f"Transform '{action}' failed: {e}"
