from langchain_core.messages import SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Checkpointer

from app.core.llm import get_chat_model
from app.graph.state import AgentState
from app.graph.tools import get_tools

SYSTEM_PROMPT = (
    "You are a customer support assistant with two separate knowledge bases - "
    "pick the one that actually matches the question, don't guess from memory. "
    "Use retrieve_docs for customer-support policy questions (refunds, "
    "shipping, warranty, account security). Use graph_retrieve for AI or "
    "graph-technology concept questions (vector databases, RAG, knowledge "
    "graphs, graph neural networks) - it combines vector similarity with "
    "graph-expanded related entities, so prefer it over retrieve_docs for "
    "that domain. "
    "Use calculator for arithmetic instead of computing it yourself. Use "
    "sensitive_action only for things that need human approval, like issuing "
    "a refund or deleting an account - never claim you've done one of these "
    "without actually calling that tool."
)


async def _agent_node(state: AgentState) -> dict:
    llm = get_chat_model().bind_tools(get_tools())
    messages = state["messages"]
    if not messages or not isinstance(messages[0], SystemMessage):
        messages = [SystemMessage(content=SYSTEM_PROMPT), *messages]
    response = await llm.ainvoke(messages)
    return {"messages": [response]}


def build_graph(checkpointer: Checkpointer):
    graph = StateGraph(AgentState)
    graph.add_node("agent", _agent_node)
    graph.add_node("tools", ToolNode(get_tools()))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    return graph.compile(checkpointer=checkpointer)
