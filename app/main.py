from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.embeddings import get_embeddings
from app.core.llm import get_chat_model
from app.db.connection import close_pool, init_pool
from app.graph.runtime import close_graph, init_graph
from app.graph.tools import get_tools, init_tools
from app.routers import documents, health, threads


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await init_pool()

    # Both are @lru_cache'd, so this is the ONE construction per process -
    # every later call (from the agent node, from /documents) just returns
    # this same instance. Building them here rather than lazily on first use
    # means switching LLM_PROVIDER in .env + restarting is what actually
    # reloads the model - the whole point of separating provider choice from
    # code - and /health can report the truth immediately instead of
    # "not built yet".
    settings = get_settings()
    get_chat_model()
    get_embeddings()
    print(
        f"[startup] LLM provider={settings.llm_provider!r} "
        f"chat_model={settings.active_chat_model!r} "
        f"embedding_model={settings.active_embedding_model!r}"
    )

    # Must happen before init_graph(): build_graph() calls get_tools() while
    # assembling the ToolNode, so the tool list (static + whatever the
    # graphrag MCP server discovery adds) has to exist first.
    await init_tools(settings)
    print(f"[startup] tools loaded: {[t.name for t in get_tools()]}")

    await init_graph()
    yield
    await close_graph()
    await close_pool()


app = FastAPI(
    title="LangGraph Agent Service",
    description=(
        "A tool-using, RAG-grounded agent with persistent multi-turn memory and "
        "a human-in-the-loop approval gate, built on LangGraph + Postgres/pgvector."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(health.router)
app.include_router(documents.router)
app.include_router(threads.router)
