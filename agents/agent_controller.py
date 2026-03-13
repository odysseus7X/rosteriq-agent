import os

from memory.episodic_memory import EpisodicMemory
from memory.procedural_memory import ProceduralMemory
from memory.semantic_memory import SemanticMemory
from tools.procedure_tool import ProcedureTool
from tools.query_tool import QueryTool

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage
import json
from dotenv import load_dotenv

from tools.visualization_tool import VisualizationTool
from tools.web_search_tool import WebSearchTool

load_dotenv()


class AgentController:

    def __init__(
        self,
        episodic_memory: EpisodicMemory,
        semantic_memory: SemanticMemory,
        procedural_memory: ProceduralMemory,
        query_tool: QueryTool,
        procedure_tool: ProcedureTool,
        visualization_tool: VisualizationTool,
        web_search_tool: WebSearchTool,
    ):

        self.episodic_memory = episodic_memory
        self.semantic_memory = semantic_memory
        self.procedural_memory = procedural_memory

        self.query_tool = query_tool
        self.procedure_tool = procedure_tool
        self.visualization_tool = visualization_tool
        self.web_search_tool = web_search_tool
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-2.0-flash",
            temperature=0,
            google_api_key=os.getenv("GOOGLE_API_KEY"))

    def handle_query(self, query: str):

        # Retrieve memory context
        past_context = self.episodic_memory.search(query)
        semantic_context = self.semantic_memory.retrieve(query)

        system_prompt = f"""
    You are an AI investigation agent for healthcare roster pipeline operations.

    You can analyze operational data from two CSV datasets.

    Your capabilities include:

    DATA QUERY & ANALYSIS TOOLS
    - Filter, sort, and aggregate records across both datasets.
    - Perform cross-table correlation by joining:
    • CSV 1: state-level pipeline health metrics
    • CSV 2: market SCS_PERCENT metrics
    using the same state and reporting period.

    ADVANCED ANALYTICS
    - Derive new metrics dynamically including:
    • composite pipeline health scores
    • duration deviations from expected values
    • retry lift rates (impact of retries on success)
    • trend deltas across periods

    ANOMALY DETECTION
    - Identify roster operations where any pipeline stage duration
    exceeds a configurable multiple of its historical average.

    You also have access to investigation tools such as:

    triage_stuck_ros → identifies roster operations stuck in the pipeline.

    When responding, you MUST output JSON.

    If a tool is needed:

    {{
    "action": "tool_name",
    "input": "tool_input"
    }}

    If no tool is required:

    {{
    "action": "final",
    "answer": "your explanation"
    }}

    Context from previous investigations:
    {past_context}

    Relevant system knowledge:
    {semantic_context}
    """

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=query)
        ]

        # LLM reasoning step
        llm_response = self.llm.invoke(messages).content

        try:
            decision = json.loads(llm_response)
        except:
            decision = {"action": "final", "answer": llm_response}

        # Tool execution step
        if decision.get("action") != "final":

            tool_name = decision["action"]
            tool_input = decision.get("input", "")

            tool_result = self.procedure_tool.run(tool_name)

            followup_prompt = f"""
    The tool `{tool_name}` returned the following result:

    {tool_result}

    Explain the findings clearly to the user and highlight any
    important operational insights.
    """

            final_response = self.llm.invoke([
                SystemMessage(content="You are a helpful healthcare pipeline investigation assistant."),
                HumanMessage(content=followup_prompt)
            ]).content

        else:
            final_response = decision["answer"]

        # Store episodic memory
        self.episodic_memory.store(query, final_response)

        return final_response
