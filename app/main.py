"""
main.py — RosterIQ entry point

Usage:
    python main.py          → CLI mode (original behaviour, unchanged)
    python main.py --ui     → Launch Streamlit UI
    streamlit run app.py    → Launch UI directly (same result)
"""

import sys
import os
from dotenv import load_dotenv

load_dotenv()

from agents.agent_controller import AgentController
from memory.episodic_memory import EpisodicMemory
from memory.semantic_memory import SemanticMemory
from memory.procedural_memory import ProceduralMemory
from tools.query_tool import QueryTool
from tools.procedure_tool import ProcedureTool
from tools.visualization_tool import VisualizationTool
from tools.web_search_tool import WebSearchTool
from tools.report_tool import ReportTool


def initialize_system() -> AgentController:
    """
    Initialise all memories, tools, and the agent controller.
    Called by both CLI mode and the Streamlit UI (via import).
    Nothing here changes — fully backward compatible.
    """
    # memories
    episodic_memory   = EpisodicMemory()
    semantic_memory   = SemanticMemory()
    procedural_memory = ProceduralMemory()

    # tools
    query_tool         = QueryTool()
    visualization_tool = VisualizationTool()
    web_search_tool    = WebSearchTool()
    report_tool        = ReportTool(query_tool)
    procedure_tool     = ProcedureTool(
        procedural_memory,
        query_tool,
        visualization_tool,
        web_search_tool,
    )

    # agent
    agent = AgentController(
        episodic_memory,
        semantic_memory,
        procedural_memory,
        query_tool,
        procedure_tool,
        visualization_tool,
        web_search_tool,
        report_tool,
    )
    return agent


def run_cli(agent: AgentController):
    """Original CLI loop — completely unchanged."""
    print("\n🏥 RosterIQ — Provider Roster Intelligence Agent")
    print("=" * 50)
    print("Type 'exit' to quit\n")

    while True:
        try:
            user_query = input(">> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting...")
            break

        if not user_query:
            continue

        if user_query.lower() in ["exit", "quit"]:
            print("Goodbye.")
            break

        try:
            response = agent.handle_query(user_query)
            print(f"\n{response}\n")
        except Exception as e:
            print(f"[Error] {e}\n")


def run_ui():
    """Launch the Streamlit UI by calling streamlit programmatically."""
    import subprocess
    app_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui.py")

    if not os.path.exists(app_path):
        print(f"[Error] app.py not found at: {app_path}")
        sys.exit(1)

    print("🏥 Launching RosterIQ UI...")
    print(f"   Opening: http://localhost:8501\n")

    cmd = [sys.executable, "-m", "streamlit", "run", app_path, "--server.headless", "false"]
    try:
        subprocess.run(cmd)
    except KeyboardInterrupt:
        print("\nUI server stopped.")


def main():
    if "--ui" in sys.argv:
        run_ui()
    else:
        agent = initialize_system()
        run_cli(agent)


if __name__ == "__main__":
    main()