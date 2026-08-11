from contextlib import AsyncExitStack

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph.state import CompiledStateGraph

from app.core.config import get_settings
from app.graph.graph import build_graph

_graph: CompiledStateGraph | None = None
_exit_stack: AsyncExitStack | None = None


async def init_graph() -> CompiledStateGraph:
    global _graph, _exit_stack
    settings = get_settings()
    _exit_stack = AsyncExitStack()
    saver = await _exit_stack.enter_async_context(
        AsyncPostgresSaver.from_conn_string(settings.database_url)
    )
    _graph = build_graph(saver)
    return _graph


async def close_graph() -> None:
    global _graph, _exit_stack
    if _exit_stack is not None:
        await _exit_stack.aclose()
        _exit_stack = None
    _graph = None


def get_graph() -> CompiledStateGraph:
    if _graph is None:
        raise RuntimeError("Graph not initialized. Did the app lifespan run?")
    return _graph
