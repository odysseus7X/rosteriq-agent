from tools.query_tool import QueryTool
from tools.visualization_tool import VisualizationTool
from tools.web_search_tool import WebSearchTool
from tools.procedure_tool import ProcedureTool
from tools.transforms import apply_transform
from utils.logging import setup_logging

logger = setup_logging("tool_runner")


class ToolRunner:
    def __init__(
        self,
        query_tool: QueryTool,
        visualization_tool: VisualizationTool,
        web_search_tool: WebSearchTool,
        procedure_tool: ProcedureTool,
    ):
        self._last_df = None
        self.query_tool = query_tool
        self.visualization_tool = visualization_tool
        self.web_search_tool = web_search_tool
        self.procedure_tool = procedure_tool

    def dispatch(self, action: str, inp: dict) -> str:
        try:
            if action == "query_data":
                return self._run_query(inp)
            elif action == "transform":
                return self._run_transform(inp)
            elif action == "visualize":
                return self._run_visualize(inp)
            elif action == "web_search":
                return self._run_web_search(inp)
            elif action == "run_procedure":
                name = inp.get("name", "")
                logger.info(f"Running procedure: '{name}'")
                result = self.procedure_tool.run(name)
                logger.debug(f"Procedure '{name}' completed.")
                if hasattr(result, "to_string"):
                    self._last_df = result
                    preview = result.head(10).to_string(index=False)
                    return f"Procedure '{name}' completed.\n\n{preview}"
                return str(result)
            
            elif action == "update_procedure":
                name = inp.get("name", "")
                logger.info(f"Updating procedure: '{name}'")
                # Use a simple flag to fetch current procedure first on the initial call
                fetch_key = f"_procedure_fetched_{name}"
                if not getattr(self, fetch_key, False):
                    setattr(self, fetch_key, True)
                    current = self.procedure_tool.procedural_memory.get_procedure(name)
                    if current:
                        import yaml
                        return (
                            f"Current procedure '{name}':\n"
                            f"{yaml.dump(current, default_flow_style=False)}\n\n"
                            "Now call update_procedure again with the full updated steps, "
                            "keeping all existing steps and applying the user's requested changes."
                        )
                    return f"Procedure '{name}' not found."
                
                # Second call — clear the flag and apply the update
                delattr(self, fetch_key)
                result = self.procedure_tool.update(inp)
                logger.debug(f"Procedure update result: {result}")
                return result
            
            else:
                logger.warning(f"Unknown action from LLM: '{action}'")
                return (
                    f"Unknown action: '{action}'. "
                    "Valid actions: query_data, transform, visualize, web_search, run_procedure, final."
                )
        except Exception as e:
            logger.exception(f"Tool dispatch error for action='{action}': {e}")
            return f"Error executing '{action}': {e}"

    # ------------------------------------------------------------------
    # Web search — structured, domain-aware output for the LLM
    # ------------------------------------------------------------------

    def _run_web_search(self, inp: dict) -> str:
        """
        Dispatch to WebSearchTool and format the structured result into a
        clean, LLM-ready context block.

        The LLM can pass an optional `mode` to trigger a specialised search:
            regulatory_context  — CMS / state Medicaid rule changes
            provider_org        — business context for an org name from the data
            lob_compliance      — LOB-specific data submission standards
            validation_error    — what a FILE_STATUS_CD / error term means
            general             — fallback ad-hoc search (default)

        Extra kwargs forwarded to the search method:
            state   — two-letter state code for regulatory / LOB searches
            lob     — line-of-business string for lob_compliance searches
        """
        query_str = inp.get("query", "").strip()
        if not query_str:
            return "web_search requires a non-empty 'query' field."

        mode  = inp.get("mode", "general")
        state = inp.get("state")
        lob   = inp.get("lob")

        logger.info(f"Web search | mode='{mode}' | query='{query_str}'")

        result = self.web_search_tool.search(
            query_str,
            mode=mode,
            state=state,
            lob=lob,
        )

        return _format_search_result(result)

    # ------------------------------------------------------------------
    # Existing helpers (unchanged)
    # ------------------------------------------------------------------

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

        logger.info(
            f"query_data '{method_name}' → {df.shape[0]} rows × {df.shape[1]} cols"
        )
        col_summary = ", ".join(f"{c}({str(df[c].dtype)[0]})" for c in df.columns)
        preview = df.head(5).to_string(index=False)
        return (
            f"Shape: {df.shape[0]} rows × {df.shape[1]} columns\n"
            f"Columns: {col_summary}\n\n"
            f"Sample (5 rows):\n{preview}"
        )

    def _run_visualize(self, inp: dict) -> str:
        method_name = inp.get("method", "")
        args = {k: v for k, v in inp.get("args", {}).items() if k != "df"}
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

        try:
            df = apply_transform(self._last_df, action, args)
            self._last_df = df

            if df.empty:
                logger.info(f"Transform '{action}' produced empty dataframe.")
                return "Transform produced an empty dataframe."

            logger.info(
                f"Transform '{action}' → {df.shape[0]} rows × {df.shape[1]} cols"
            )
            preview = df.head(30).to_string(index=False)
            return (
                f"Transform '{action}' applied. "
                f"Shape: {df.shape[0]} rows × {df.shape[1]} columns\n\n{preview}"
            )

        except (KeyError, ValueError) as e:
            logger.error(f"Transform '{action}' failed: {e}")
            return f"Transform '{action}' failed: {e}"
        except Exception as e:
            logger.exception(f"Transform '{action}' unexpected error: {e}")
            return f"Transform '{action}' failed: {e}"


# ------------------------------------------------------------------
# Formatting helper — converts structured search result → LLM string
# ------------------------------------------------------------------

def _format_search_result(result: dict) -> str:
    """
    Convert the structured dict returned by WebSearchTool.search() into a
    compact, information-dense string that the LLM can reason over directly.

    Layout:
        [WEB SEARCH — <MODE>]
        Query: ...

        CONTEXT:
        <context_for_agent paragraph>

        TOP SOURCES:
        1. <title> — <url>
           <snippet>
        ...
    """
    mode    = result.get("mode", "general").upper().replace("_", " ")
    query   = result.get("query", "")
    context = result.get("context_for_agent", result.get("summary", "No results."))
    sources = result.get("sources", [])

    lines = [
        f"[WEB SEARCH — {mode}]",
        f"Query: {query}",
        "",
        "CONTEXT:",
        context,
    ]

    # Optional metadata fields
    if result.get("state"):
        lines.insert(2, f"State: {result['state']}")
    if result.get("lob"):
        lines.insert(2, f"LOB: {result['lob']}")
    if result.get("states_mentioned"):
        lines.append(f"\nStates mentioned in results: {', '.join(result['states_mentioned'])}")

    if sources:
        lines.append("\nTOP SOURCES:")
        for i, src in enumerate(sources[:5], 1):
            lines.append(f"{i}. {src['title']} — {src['url']}")
            if src.get("snippet"):
                # Indent snippet for readability
                lines.append(f"   {src['snippet'][:300]}")

    lines.append(
        "\nUse this context to enrich your analysis. "
        "Cross-reference with pipeline data before drawing conclusions."
    )

    return "\n".join(lines)