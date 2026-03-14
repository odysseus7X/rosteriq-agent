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
                # if procedure returned a dataframe, keep it for a follow-up visualize
                if hasattr(result, "to_string"):  # it's a dataframe
                    self._last_df = result
                    preview = result.head(10).to_string(index=False)
                    return f"Procedure '{name}' completed.\n\n{preview}"
                return str(result)
            elif action == "update_procedure":
                name = inp.get("name", "")
                logger.info(f"Updating procedure: '{name}'")
                result = self.procedure_tool.update(inp)
                logger.debug(f"Procedure '{name}' updated.")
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
            return f"Transform '{action}' applied. Shape: {df.shape[0]} rows × {df.shape[1]} columns\n\n{preview}"

        except (KeyError, ValueError) as e:
            logger.error(f"Transform '{action}' failed: {e}")
            return f"Transform '{action}' failed: {e}"
        except Exception as e:
            logger.exception(f"Transform '{action}' unexpected error: {e}")
            return f"Transform '{action}' failed: {e}"
