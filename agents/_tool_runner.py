from tools.query_tool import QueryTool
from tools.visualization_tool import VisualizationTool
from tools.web_search_tool import WebSearchTool
from tools.procedure_tool import ProcedureTool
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
    
        # Show columns + types so the model knows exactly what's available,
        # then a small sample. Avoid dumping all 53 columns raw — it confuses the model.
        col_summary = ", ".join(f"{c}({str(df[c].dtype)[0]})" for c in df.columns)
        preview = df.head(5).to_string(index=False)
        return (
            f"Shape: {df.shape[0]} rows × {df.shape[1]} columns\n"
            f"Columns: {col_summary}\n\n"
            f"Sample (5 rows):\n{preview}"
        )
    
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
    