"""
Shared transform logic used by both ToolRunner (agent loop)
and ProcedureTool (YAML procedure execution).

Add new transform actions here — they automatically work in both paths.
"""

from utils.logging import setup_logging

logger = setup_logging("transforms")


def apply_transform(df, action: str, args: dict):
    """
    Apply a named transform action to df and return the resulting dataframe.
    Raises ValueError for unknown actions or missing columns.
    Raises KeyError if a required arg is missing.
    """
    if action == "filter":
        col = args["column"]
        op  = args["operator"]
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
            raise ValueError(f"Unknown filter operator: {op}")
        return ops[op](df)

    elif action == "sort":
        col = args["column"]
        asc = args.get("order", "asc") != "desc"
        return df.sort_values(col, ascending=asc)

    elif action == "select_columns":
        return df[args["columns"]]

    elif action == "groupby_count":
        col = args["column"]
        return df.groupby(col).size().reset_index(name="count")

    elif action == "derive_retry_lift":
        df = df.copy()
        df["RETRY_LIFT"] = df["NEXT_ITER_SCS_CNT"] / (df["FIRST_ITER_SCS_CNT"] + 1)
        return df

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
        return df

    elif action == "add_composite_health":
        df = df.copy()
        health_cols = [c for c in df.columns if c.endswith("_HEALTH")]
        if not health_cols:
            raise ValueError("No *_HEALTH columns found in the current dataframe.")
        df["COMPOSITE_HEALTH"] = df[health_cols].apply(
            lambda row: sum(1 for v in row if str(v).strip().lower() == "red"),
            axis=1,
        )
        return df

    elif action == "derive_current_stage_duration":
        df = df.copy()
        stage_duration_map = {
            "PRE_PROCESSING":     "PRE_PROCESSING_DURATION",
            "MAPPING_APPROVAL":   "MAPPING_APROVAL_DURATION",
            "ISF_GENERATION":     "ISF_GEN_DURATION",
            "DART_GENERATION":    "DART_GEN_DURATION",
            "DART_REVIEW":        "DART_REVIEW_DURATION",
            "DART_UI_VALIDATION": "DART_UI_VALIDATION_DURATION",
            "SPS_LOAD":           "SPS_LOAD_DURATION",
        }
        def pick_duration(row):
            col = stage_duration_map.get(str(row["LATEST_STAGE_NM"]).strip())
            return row[col] if col and col in row.index else float("nan")
        df["CURRENT_STAGE_DURATION"] = df.apply(pick_duration, axis=1)
        return df

    else:
        raise ValueError(f"Unknown transform action: '{action}'")
