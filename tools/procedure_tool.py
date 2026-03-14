from memory.procedural_memory import ProceduralMemory
from tools.transforms import apply_transform as _apply_transform

class ProcedureTool:

    def __init__(
        self, procedural_memory: ProceduralMemory, query_tool, visualization_tool, web_search_tool
    ):
        self.procedural_memory = procedural_memory
        self.query_tool = query_tool
        self.visualization_tool = visualization_tool
        self.web_search_tool = web_search_tool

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

            if tool == "query_tool" or tool == "query_data":
                method = getattr(self.query_tool, action, None)
                if not method:
                    raise ValueError(f"Unknown query_tool action: {action}")
                df = method(**args)

            elif tool == "transform" or tool=="transform_tool":
                df = self.apply_transform(df, action, args)

            elif tool == "visualization_tool" or tool == "visualize":
                method = getattr(self.visualization_tool, action, None)
                if not method:
                    raise ValueError(f"Unknown visualization action: {action}")
                return method(df, **args)

            elif tool == "web_search_tool" or tool == "web_search":
                method = getattr(self.web_search_tool, action, None)
                if not method:
                    raise ValueError(f"Unknown web search action: {action}")
                return method(**args)

            else:
                raise ValueError(f"Unknown tool: {tool}")

        return df
    
    def update(self, inp: dict) -> str:
        name = inp.get("name", "")
        procedure = self.procedural_memory.get_procedure(name)
        if not procedure:
            return f"Procedure '{name}' not found."
    
        old_desc = procedure.get("description", "")
        old_steps = procedure.get("steps", [])
        changed = []
    
        if "description" in inp and inp["description"] != old_desc:
            procedure["description"] = inp["description"]
            changed.append(f"description: '{old_desc}' → '{inp['description']}'")
    
        if "steps" in inp:
            procedure["steps"] = inp["steps"]
            changed.append(f"steps updated ({len(old_steps)} → {len(inp['steps'])} steps)")
    
        if not changed:
            return f"No changes detected for procedure '{name}'."
    
        self.procedural_memory.save_procedure(name, procedure)
        history = self.procedural_memory.get_procedure_history(name)
    
        return (
            f"Procedure '{name}' updated and saved.\n"
            f"Changes: {'; '.join(changed)}\n"
            f"Previous version archived as: {history[0] if history else 'N/A'}\n"
            f"Total versions: {len(history)}"
        )

    def apply_transform(self, df, action, args):
        return _apply_transform(df, action, args)