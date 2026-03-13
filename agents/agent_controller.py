from memory.episodic_memory import EpisodicMemory
from memory.procedural_memory import ProceduralMemory
from memory.semantic_memory import SemanticMemory
from tools.procedure_tool import ProcedureTool
from tools.query_tool import QueryTool


class AgentController:

    def __init__(self,
                 episodic_memory: EpisodicMemory,
                 semantic_memory: SemanticMemory,
                 procedural_memory: ProceduralMemory,
                 query_tool: QueryTool,
                 procedure_tool: ProcedureTool,
                 visualization_tool):

        self.episodic_memory = episodic_memory
        self.semantic_memory = semantic_memory
        self.procedural_memory = procedural_memory

        self.query_tool = query_tool
        self.procedure_tool = procedure_tool
        self.visualization_tool = visualization_tool

    def handle_query(self, query: str):

        past_context = self.episodic_memory.search(query)
        semantic_context = self.semantic_memory.retrieve(query)

        if "stuck" in query.lower():
            result = self.procedure_tool.run("triage_stuck_ros")
            response = f"Found stuck ROs:\n{result}"
        else:
            response = "I don't know how to answer yet."

        self.episodic_memory.store(query, response)

        return response