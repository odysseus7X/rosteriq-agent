import os
from langchain_core.messages import SystemMessage, HumanMessage

from memory.episodic_memory import EpisodicMemory
from memory.procedural_memory import ProceduralMemory
from memory.semantic_memory import SemanticMemory
from tools.procedure_tool import ProcedureTool
from tools.query_tool import QueryTool
from tools.report_tool import ReportTool
from tools.visualization_tool import VisualizationTool
from tools.web_search_tool import WebSearchTool
from utils.llm_client import get_llm
from utils.rate_limiter import llm_rate_limiter, call_with_retry, QuotaExceeded
from utils.logging import setup_logging
from agents._prompt_builder import build_initial_messages
from agents._response_parser import parse_decision
from agents._tool_runner import ToolRunner

from dotenv import load_dotenv
load_dotenv()

logger = setup_logging("agent_controller")
MAX_TOOL_LOOPS = 8  # bumped from 6 — report + web search chains need more headroom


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
        report_tool: ReportTool,
    ):
        self.episodic_memory = episodic_memory
        self.semantic_memory = semantic_memory
        self.procedural_memory = procedural_memory
        self.llm = get_llm()
        self.tool_runner = ToolRunner(
            query_tool,
            visualization_tool,
            web_search_tool,
            procedure_tool,
            report_tool,
        )

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def handle_query(self, query: str, activity_callback=None) -> str:
        logger.info(f"New query received: '{query}'")

        past_context     = self.episodic_memory.search(query)
        semantic_context = self.semantic_memory.retrieve(query)
        logger.debug(f"Episodic context retrieved: {str(past_context)[:120]}...")
        logger.debug(f"Semantic context retrieved: {str(semantic_context)[:120]}...")

        messages = build_initial_messages(
            query, past_context, semantic_context, self.procedural_memory
        )
        final_answer = None

        for loop_count in range(MAX_TOOL_LOOPS):
            logger.info(f"{'-'*20} Loop iteration {loop_count + 1}/{MAX_TOOL_LOOPS} {'-'*20}")

            llm_rate_limiter.acquire()
            try:
                raw = call_with_retry(self.llm.invoke, messages).content
                if not raw or not raw.strip():
                    logger.warning("LLM returned empty response — injecting recovery prompt and continuing.")
                    messages.append({
                        "role": "user",
                        "content": (
                            "Your previous response was empty. "
                            "Based on the tool results already in this conversation, "
                            "provide your final answer now using action=final."
                        )
                    })
                    continue
            except QuotaExceeded as e:
                logger.error(str(e))
                return f"⛔ Quota error: {e}"

            logger.debug(f"LLM raw response: {raw[:300]}{'...' if len(raw) > 300 else ''}")
            
            if activity_callback:
                activity_callback({
                    "type": "llm_response",
                    "content": f"{raw[:300]}{'...' if len(raw) > 300 else ''}"
                })
            decision = parse_decision(raw)
            action   = decision.get("action")
            inp      = decision.get("input", {})
            logger.info(
                f"LLM decision → action='{action}' | "
                f"input keys={list(inp.keys()) if isinstance(inp, dict) else inp}"
            )

            if action == "final":
                final_answer = inp.get("answer", raw)
                logger.info("LLM reached final answer.")
                break

            logger.info(f"Dispatching tool: '{action}'")
            
            # ── tell UI: tool is about to run ──
            if activity_callback:
                activity_callback({
                    "type": "tool_call",
                    "tool": action,
                    "input": inp
                })
            
            tool_result = self.tool_runner.dispatch(action, inp)
            logger.debug(
                f"Tool result preview: {str(tool_result)[:300]}"
                f"{'...' if len(str(tool_result)) > 300 else ''}"
            )
            
            # ── tell UI: tool result ──
            if activity_callback:
                activity_callback({
                    "type": "tool_result",
                    "tool": action,
                    "result": tool_result,
                })
            
            MAX_TOOL_RESULT_CHARS = 1500
            truncated = tool_result
            if len(tool_result) > MAX_TOOL_RESULT_CHARS:
                truncated = tool_result[:MAX_TOOL_RESULT_CHARS] + "\n...[truncated for context window]"
                logger.warning(
                    f"Tool result truncated: {len(tool_result)} → {MAX_TOOL_RESULT_CHARS} chars "
                    f"(action='{action}')"
                )
            
            messages.append({"role": "assistant", "content": raw})
            messages.append({
                "role": "user",
                "content": (
                    f"Tool `{action}` returned the following result:\n\n"
                    f"{truncated}\n\n"
                    "Use this to continue reasoning. "
                    "If you have enough to answer the user, use action=final. "
                    "Otherwise call another tool."
                ),
            })

        else:
            logger.warning(
                f"Loop cap ({MAX_TOOL_LOOPS}) reached without final answer. Requesting summary."
            )
            llm_rate_limiter.acquire()
            try:
                summary_msg = [
                    SystemMessage(content="Summarise the investigation findings for the user concisely."),
                    HumanMessage(content=f"Original query: {query}\n\nConversation so far: {messages}"),
                ]
                final_answer = call_with_retry(self.llm.invoke, summary_msg).content
            except QuotaExceeded as e:
                final_answer = f"⛔ Quota error mid-investigation: {e}"

        logger.info(f"Storing result to episodic memory. Answer length: {len(final_answer)} chars")
        self.episodic_memory.store(query, final_answer)
        return final_answer