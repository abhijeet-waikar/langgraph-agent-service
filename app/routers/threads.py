import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from sse_starlette.sse import EventSourceResponse

from app.db.thread_store import list_thread_ids_with_activity
from app.graph.runtime import get_graph
from app.models.schemas import (
    ApprovalRequest,
    CheckpointOut,
    MessageCreate,
    ThreadOut,
    ThreadStateOut,
    ThreadSummaryOut,
)

router = APIRouter(prefix="/threads", tags=["threads"])

PREVIEW_LENGTH = 80


def _flatten_content(content: Any) -> str:
    """Normalizes LangChain message content to a plain string.

    Our own hand-written tools (calculator, retrieve_docs) return a plain
    string, so .content is already a str. MCP-adapted tools (graph_retrieve,
    via langchain-mcp-adapters) return content in MCP's native multi-content
    format instead - a list of content blocks (text/image/etc), even for a
    plain text result. The frontend's ChatMessage.content: string contract
    assumes every message is a string; without this, an MCP tool's result
    reaches the browser as a list of dicts, React tries to render it as
    children, and the whole tree crashes ("Objects are not valid as a React
    child", surfacing as an opaque Fragment error with a blank page - the
    lack of an error boundary on the frontend hides the real cause).
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return str(content)


def _serialize_message(msg: BaseMessage) -> dict[str, Any]:
    data: dict[str, Any] = {"type": msg.type, "content": _flatten_content(msg.content)}
    if isinstance(msg, AIMessage) and msg.tool_calls:
        data["tool_calls"] = [{"name": tc["name"], "args": tc["args"]} for tc in msg.tool_calls]
    if isinstance(msg, ToolMessage):
        data["tool_call_id"] = msg.tool_call_id
    return data


def _preview_from_messages(messages: list[BaseMessage]) -> str | None:
    for msg in messages:
        if msg.type == "human" and isinstance(msg.content, str) and msg.content:
            text = msg.content.strip()
            return text if len(text) <= PREVIEW_LENGTH else text[:PREVIEW_LENGTH] + "…"
    return None


async def _stream_graph(
    graph: CompiledStateGraph, input_: Any, config: dict
) -> AsyncIterator[dict[str, str]]:
    """Streams one SSE event per new message, then a final `interrupt` or
    `done` event depending on whether the run paused for human approval.

    `seen` must start at however many messages the thread already had, not 0:
    `astream(..., stream_mode="values")`'s first yielded value is the full
    accumulated state (prior turns included), not just this turn's delta. A
    stateless client re-printing everything each call won't notice getting
    the same history twice - a stateful UI that appends every "message"
    event it receives will silently duplicate the entire prior conversation
    on every turn after the first. Only a fresh thread has nothing prior, so
    this was invisible until a real UI accumulated messages across turns.
    """
    existing_state = await graph.aget_state(config)
    seen = len(existing_state.values.get("messages", []))
    async for state in graph.astream(input_, config, stream_mode="values"):
        messages = state["messages"]
        for msg in messages[seen:]:
            yield {"event": "message", "data": json.dumps(_serialize_message(msg))}
        seen = len(messages)

    snapshot = await graph.aget_state(config)
    if snapshot.interrupts:
        yield {"event": "interrupt", "data": json.dumps(snapshot.interrupts[0].value)}
    else:
        yield {"event": "done", "data": "{}"}


@router.post("", response_model=ThreadOut, status_code=201)
async def create_thread() -> ThreadOut:
    # No DB write here - the checkpointer creates its rows lazily on the
    # first message, so a thread_id is just a key nothing points to yet.
    return ThreadOut(thread_id=str(uuid4()))


@router.get("", response_model=list[ThreadSummaryOut])
async def list_threads() -> list[ThreadSummaryOut]:
    graph = get_graph()
    rows = await list_thread_ids_with_activity()

    summaries = []
    for thread_id, last_activity in rows:
        config = {"configurable": {"thread_id": thread_id}}
        snapshot = await graph.aget_state(config)
        preview = _preview_from_messages(snapshot.values.get("messages", []))
        summaries.append(
            ThreadSummaryOut(thread_id=thread_id, last_activity=last_activity, preview=preview)
        )
    return summaries


@router.get("/{thread_id}/state", response_model=ThreadStateOut)
async def get_thread_state(thread_id: str) -> ThreadStateOut:
    """Current messages + any pending interrupt - the hydration endpoint for
    switching to a thread in the sidebar. Distinct from /history: this is
    "where things stand right now," not the full step-by-step timeline."""
    graph = get_graph()
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = await graph.aget_state(config)

    messages = [_serialize_message(m) for m in snapshot.values.get("messages", [])]
    pending_interrupt = snapshot.interrupts[0].value if snapshot.interrupts else None
    return ThreadStateOut(thread_id=thread_id, messages=messages, pending_interrupt=pending_interrupt)


@router.post("/{thread_id}/messages")
async def send_message(thread_id: str, payload: MessageCreate) -> EventSourceResponse:
    graph = get_graph()
    config = {"configurable": {"thread_id": thread_id}}

    current_state = await graph.aget_state(config)
    if current_state.interrupts:
        raise HTTPException(
            status_code=409,
            detail="Thread is paused awaiting approval - POST /threads/{id}/approve first",
        )

    input_ = {"messages": [{"role": "user", "content": payload.content}]}
    return EventSourceResponse(_stream_graph(graph, input_, config))


@router.post("/{thread_id}/approve")
async def approve(thread_id: str, payload: ApprovalRequest) -> EventSourceResponse:
    graph = get_graph()
    config = {"configurable": {"thread_id": thread_id}}

    current_state = await graph.aget_state(config)
    if not current_state.interrupts:
        raise HTTPException(status_code=409, detail="No pending approval for this thread")

    return EventSourceResponse(_stream_graph(graph, Command(resume=payload.approved), config))


@router.get("/{thread_id}/history", response_model=list[CheckpointOut])
async def get_history(thread_id: str) -> list[CheckpointOut]:
    graph = get_graph()
    config = {"configurable": {"thread_id": thread_id}}

    history = [
        CheckpointOut(
            step=(snapshot.metadata or {}).get("step", -1),
            next=list(snapshot.next),
            messages=[_serialize_message(m) for m in snapshot.values.get("messages", [])],
        )
        async for snapshot in graph.aget_state_history(config)
    ]
    return list(reversed(history))
