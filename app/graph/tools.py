import ast
import operator

from langchain_core.tools import BaseTool, tool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.types import interrupt

from app.core.config import Settings
from app.core.embeddings import get_embeddings
from app.db.vector_store import similarity_search

_SAFE_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _safe_eval(node: ast.AST) -> float:
    """Evaluates only numeric literals and +-*/** - never Python's eval().

    A calculator tool that shells out to eval() on LLM-supplied text is a
    textbook code-execution vulnerability (the "expression" is attacker/model
    controlled input). Walking a restricted AST instead means anything that
    isn't a number or a basic arithmetic operator is rejected outright.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPERATORS:
        return _SAFE_OPERATORS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPERATORS:
        return _SAFE_OPERATORS[type(node.op)](_safe_eval(node.operand))
    raise ValueError(f"Unsupported expression: {ast.dump(node)}")


@tool
def calculator(expression: str) -> str:
    """Evaluate a basic arithmetic expression, e.g. '12.5 * 3 + 1'. Supports + - * / ** only."""
    try:
        tree = ast.parse(expression, mode="eval")
        result = _safe_eval(tree.body)
    except Exception as exc:
        return f"Could not evaluate '{expression}': {exc}"
    return str(result)


@tool
async def retrieve_docs(query: str) -> str:
    """Search the customer-support knowledge base (refund policy, shipping,
    warranty, account security) for relevant passages. For AI/graph technology
    questions (vector databases, RAG, knowledge graphs, GNNs), use
    graph_retrieve instead."""
    embeddings = get_embeddings()
    query_embedding = await embeddings.aembed_query(query)
    matches = await similarity_search(query_embedding, top_k=3)
    if not matches:
        return "No matching documents found."
    return "\n\n".join(f"[{m.title}] {m.text}" for m in matches)


@tool
def sensitive_action(action: str, details: str) -> str:
    """Perform a sensitive action that needs human sign-off first, e.g. issuing a refund or deleting an account.

    Calling this pauses the whole agent run via interrupt() until a human
    approves or rejects it through POST /threads/{id}/approve - the tool
    function itself doesn't resume until that decision comes back.
    """
    approved = interrupt({"action": action, "details": details})
    if not approved:
        return f"Action '{action}' was rejected by the human reviewer."
    return f"Action '{action}' approved and executed: {details}"


STATIC_TOOLS = [calculator, retrieve_docs, sensitive_action]

_all_tools: list[BaseTool] | None = None


async def _fetch_mcp_tools(settings: Settings) -> list[BaseTool]:
    """Discovers tools from the Neo4j GraphRAG project's MCP server.

    Failure here doesn't fail app startup - it's a sibling portfolio project,
    not a required dependency. If it's not running, the agent just operates
    without graph_retrieve; calculator/retrieve_docs/sensitive_action still
    work, matching the degrade-don't-crash pattern used elsewhere (Postgres,
    Ollama) in this project's /health and startup code.
    """
    client = MultiServerMCPClient(
        {"graphrag": {"transport": "sse", "url": settings.neo4j_mcp_url}}
    )
    try:
        return await client.get_tools()
    except Exception as exc:  # noqa: BLE001
        print(f"[startup] graphrag MCP server unreachable at {settings.neo4j_mcp_url}: {exc}")
        return []


async def init_tools(settings: Settings) -> list[BaseTool]:
    global _all_tools
    _all_tools = [*STATIC_TOOLS, *await _fetch_mcp_tools(settings)]
    return _all_tools


def get_tools() -> list[BaseTool]:
    if _all_tools is None:
        raise RuntimeError("Tools not initialized. Did the app lifespan run?")
    return _all_tools
