import json

from fastapi.testclient import TestClient

from tests.conftest import requires_backends


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    # SSE frames are separated by a blank line and use CRLF on the wire, so
    # normalize before splitting - splitting a CRLF stream on "\n\n" silently
    # yields one giant block whose last data: line is the final event, which
    # looks like "the agent only emitted one event" rather than a parse bug.
    normalized = text.replace("\r\n", "\n").strip()
    events = []
    for block in normalized.split("\n\n"):
        if not block.strip():
            continue
        event_type = "message"
        data = None
        for line in block.splitlines():
            if line.startswith(":"):  # comment/keep-alive ping
                continue
            if line.startswith("event:"):
                event_type = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data = line.split(":", 1)[1].strip()
        if data is not None:
            events.append((event_type, json.loads(data)))
    return events


@requires_backends
def test_calculator_tool_call_flow(client: TestClient) -> None:
    # Odd decimals rather than a memorizable product like "6 * 7": small local
    # models will often answer trivial arithmetic straight from training data
    # without bothering to call the tool.
    thread_id = client.post("/threads").json()["thread_id"]
    response = client.post(
        f"/threads/{thread_id}/messages",
        json={"content": "What is 742.3 * 18.9 + 55.02? I need the exact number."},
    )
    assert response.status_code == 200
    events = _parse_sse(response.text)
    assert events[-1][0] == "done"

    tool_calls = [d for e, d in events if e == "message" and d.get("tool_calls")]
    assert any(tc["name"] == "calculator" for call in tool_calls for tc in call["tool_calls"])

    final_ai_messages = [d for e, d in events if e == "message" and d.get("type") == "ai" and d.get("content")]
    assert any("14084" in m["content"] for m in final_ai_messages)


@requires_backends
def test_second_message_does_not_replay_prior_turns(client: TestClient) -> None:
    # astream(..., stream_mode="values")'s first yielded value each call is
    # the full accumulated state, not just this call's delta - a stateless
    # client re-printing everything each call won't notice, but a stateful
    # UI that appends every "message" event it receives will silently
    # duplicate the entire prior conversation on every turn after the first
    # unless the streaming offset accounts for history already on the thread.
    thread_id = client.post("/threads").json()["thread_id"]

    first = client.post(f"/threads/{thread_id}/messages", json={"content": "hi"})
    assert first.status_code == 200
    first_events = _parse_sse(first.text)
    first_human_count = sum(
        1 for e, d in first_events if e == "message" and d.get("type") == "human"
    )
    assert first_human_count == 1

    second = client.post(f"/threads/{thread_id}/messages", json={"content": "hi again"})
    assert second.status_code == 200
    second_events = _parse_sse(second.text)
    human_messages = [d for e, d in second_events if e == "message" and d.get("type") == "human"]
    assert human_messages == [{"type": "human", "content": "hi again"}]


@requires_backends
def test_human_in_the_loop_approval_flow(client: TestClient) -> None:
    thread_id = client.post("/threads").json()["thread_id"]

    paused = client.post(
        f"/threads/{thread_id}/messages",
        json={"content": "Please issue a refund of $10 for order 999, damaged in transit."},
    )
    assert paused.status_code == 200
    events = _parse_sse(paused.text)
    assert events[-1][0] == "interrupt"

    blocked = client.post(f"/threads/{thread_id}/messages", json={"content": "hi"})
    assert blocked.status_code == 409

    approved = client.post(f"/threads/{thread_id}/approve", json={"approved": True})
    assert approved.status_code == 200
    approve_events = _parse_sse(approved.text)
    assert approve_events[-1][0] == "done"

    history = client.get(f"/threads/{thread_id}/history").json()
    assert len(history) > 0
    assert any(msg["type"] == "tool" for step in history for msg in step["messages"])
