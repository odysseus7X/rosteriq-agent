import pandas as pd


class ProcedureTool:

    def __init__(self, procedural_memory, query_tool, visualization_tool):

        self.procedural_memory = procedural_memory
        self.query_tool = query_tool
        self.visualization_tool = visualization_tool

    def run(self, procedure_name):

        procedure = self.procedural_memory.get_procedure(procedure_name)

        if not procedure:
            raise ValueError("Procedure not found")

        steps = procedure["steps"]

        df = None

        for step in steps:

            tool = step["tool"]
            action = step["action"]
            args = step.get("args", {})

            if tool == "query_tool":

                method = getattr(self.query_tool, action)
                df = method(**args)

            elif tool == "transform":

                df = self.apply_transform(df, action, args)

            elif tool == "visualization_tool":

                method = getattr(self.visualization_tool, action)
                return method(df, **args)

        return df

    def apply_transform(self, df, action, args):

        if action == "filter":

            column = args["column"]
            operator = args["operator"]
            value = args["value"]

            if operator == "==":
                return df[df[column] == value]

        elif action == "sort":

            column = args["column"]
            order = args.get("order", "asc")

            return df.sort_values(
                column,
                ascending=(order != "desc")
            )

        elif action == "select_columns":

            return df[args["columns"]]

        elif action == "groupby_count":

            col = args["column"]

            return (
                df.groupby(col)
                .size()
                .reset_index(name="count")
            )

        elif action == "derive_retry_lift":

            df["RETRY_LIFT"] = (
                df["NEXT_ITER_SCS_CNT"] /
                (df["FIRST_ITER_SCS_CNT"] + 1)
            )

            return df

        return df