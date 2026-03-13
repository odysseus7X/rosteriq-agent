import os
from dotenv import load_dotenv

from tools.web_search_tool import WebSearchTool

load_dotenv()

from agents.agent_controller import AgentController

from memory.episodic_memory import EpisodicMemory
from memory.semantic_memory import SemanticMemory
from memory.procedural_memory import ProceduralMemory

from tools.query_tool import QueryTool
from tools.procedure_tool import ProcedureTool
from tools.visualization_tool import VisualizationTool


def initialize_system():

    # memories
    episodic_memory = EpisodicMemory()
    semantic_memory = SemanticMemory()
    procedural_memory = ProceduralMemory()

    # tools
    query_tool = QueryTool()
    visualization_tool = VisualizationTool()
    web_search_tool = WebSearchTool()
    
    procedure_tool = ProcedureTool(
        procedural_memory,
        query_tool,
        visualization_tool,
        web_search_tool
    )
    
    #agent
    agent = AgentController(
        episodic_memory,
        semantic_memory,
        procedural_memory,
        query_tool,
        procedure_tool,
        visualization_tool,
        web_search_tool,
    )

    return agent


def run_cli(agent: AgentController):

    print("\nRoster Intelligence Agent (CLI)")
    print("Type 'exit' to quit\n")

    while True:

        user_query = input(">> ")

        if user_query.lower() in ["exit", "quit"]:
            print("Exiting...")
            break

        try:
            response = agent.handle_query(user_query)
            print("\n", response, "\n")

        except Exception as e:
            print("Error:", e)


def main():

    agent = initialize_system()
    run_cli(agent)


if __name__ == "__main__":
    main()
