
from memory.procedural_memory import ProceduralMemory
from tools.query_tool import QueryTool


class ProcedureTool:

    def __init__(self, procedural_memory: ProceduralMemory, query_tool: QueryTool):
        self.procedural_memory = procedural_memory
        self.query_tool = query_tool

    def run(self, procedure_name):
        procedure = self.procedural_memory.get_procedure(procedure_name)
        if not procedure:
            return "Procedure not found."

        steps = procedure["steps"]
        df = self.query_tool.get_pipeline_data()

        for step in steps:
            if "filter" in step:
                df = df.query(step["filter"])

            if "sort" in step:
                col, order = step["sort"].split()
                df = df.sort_values(
                    col,
                    ascending=(order != "desc")
                )

        return df.head(10)