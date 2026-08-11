# LangGraph Agent Service

A production-shaped LLM agent: tool-using, RAG-grounded, with **persistent
multi-turn memory** and a **human-in-the-loop approval gate**, served over
FastAPI with SSE streaming and backed by Postgres + pgvector.

Runs fully locally and free against Ollama, or against OpenAI by changing one
environment variable. A small chat UI (`ui/`, React + Tailwind) sits on top —
see the "UI" section below.

## Why this shape

A chatbot that calls an LLM in a loop is a weekend project. The things that
make an agent *deployable* are the ones this project is actually built around:

- **Durable state.** Every step is checkpointed to Postgres, so a conversation
  survives a process restart and can be resumed or inspected later.
- **Pausing mid-execution.** Some actions shouldn't happen without a human
  saying yes. LangGraph's `interrupt()` suspends the run *inside* a tool call
  and persists that paused state; a separate HTTP request resumes it. This is
  the single biggest reason to reach for LangGraph over a plain tool-calling
  loop, and it's genuinely hard to retrofit.
- **Grounded answers.** The agent retrieves from a real vector store rather
  than free-associating from training data.
- **Provider portability.** The graph doesn't know or care whether it's
  talking to GPT-4o-mini or a local Qwen.
- **Extensible tooling without importing another codebase.** New tools can
  come from an entirely separate service over MCP, not just from Python
  functions defined in this repo — see "Multi-source tools via MCP" below.

## Stack

| Piece | Choice |
|---|---|
| Agent framework | **LangGraph 1.2** (`StateGraph`, `ToolNode`, `interrupt`) |
| Persistence | **Postgres** via `langgraph-checkpoint-postgres` (`AsyncPostgresSaver`) |
| Vector store | **pgvector** in the same Postgres, queried with raw SQL via `psycopg` |
| API | **FastAPI** + `sse-starlette` for token/step streaming |
| LLM | **Ollama** (default, free/local) or **OpenAI**, one env var apart |
| External tools | **MCP** via `langchain-mcp-adapters` (`MultiServerMCPClient`) |
| Tooling | **uv**, **pytest**, **ruff** |

### Why Postgres for both jobs

LangGraph's checkpointer needs a transactional store; RAG needs a vector
index. Using one Postgres for both — rather than Postgres *plus* a dedicated
vector DB — is a deliberate call, not a compromise. It means one connection
string, one backup story, one thing to run locally, and transactional
consistency between an agent's state and the documents it retrieved. Dedicated
vector databases start earning their keep at a scale (and with filtering/
sharding needs) that most systems never actually reach. "Just use Postgres"
is the boring, correct default until proven otherwise.

## Prerequisites

1. **Postgres with the `vector` extension**, running locally.
   Postgres.app, Homebrew, or Docker all work — this project just needs a
   connection string. Verify with:
   ```sql
   SELECT * FROM pg_available_extensions WHERE name = 'vector';
   ```
2. **uv**
3. **An LLM provider**, either:
   - **Ollama** (default, free): `ollama serve` running, with the models pulled:
     ```bash
     ollama pull qwen2.5:7b
     ollama pull nomic-embed-text
     ```
   - **OpenAI**: an API key.
4. **Node.js + npm** — only if you want the UI in `ui/`.
5. **(Optional) The sibling `graphrag-neo4j-api` project**, running on `:8001`
   — only if you want the `graph_retrieve` tool. Without it, tool discovery
   logs a warning at startup and the agent runs fine with its static tools
   only. See "Multi-source tools via MCP" below.

## Setup

```bash
uv sync
cp .env.example .env
```

Edit `.env` — at minimum point `DATABASE_URL` at your Postgres. Create the
database if it doesn't exist yet:

```bash
createdb agent
```

Then create the schema (pgvector extension, `documents` table, and LangGraph's
own checkpoint tables) and load the sample knowledge base:

```bash
uv run python -m scripts.init_db
uv run python -m scripts.seed_documents
```

Run it:

```bash
uv run fastapi dev app/main.py
```

Swagger UI: http://127.0.0.1:8000/docs

> **Switching `LLM_PROVIDER` changes the embedding dimension** (1536 for
> OpenAI's `text-embedding-3-small` vs 768 for `nomic-embed-text`), and that
> dimension is baked into the `documents` table's `vector(N)` column. After
> switching, drop the table and re-run `init_db` + `seed_documents`.

To switch providers: edit `LLM_PROVIDER` in `.env`, then **restart the
server**. The chat model and embedding client are constructed once at startup
(`app/main.py`'s `lifespan`), not lazily on first use, specifically so a
restart is the whole story — no stale cached client from the old provider
survives it. The active provider and model names are printed to the server
log on every boot and available anytime via `GET /health`.

## API

| Endpoint | Purpose |
|---|---|
| `POST /threads` | Start a conversation, returns a `thread_id` |
| `GET /threads` | List every thread (most recent first), with a preview and last-activity time |
| `POST /threads/{id}/messages` | Send a message; streams the agent's steps as SSE |
| `POST /threads/{id}/approve` | Approve/reject a paused sensitive action, resumes the run |
| `GET /threads/{id}/state` | Current messages + any pending interrupt — the hydration call for switching to a thread in a UI |
| `GET /threads/{id}/history` | Every checkpoint for the thread — step-by-step time travel |
| `POST /documents` | Add a document to the RAG knowledge base |
| `GET /health` | Liveness + DB connectivity + active LLM provider/models |

`GET /threads` reaches directly into the `checkpoints` table LangGraph's own
checkpointer maintains (`SELECT thread_id, MAX(checkpoint->>'ts') ... GROUP BY
thread_id`) rather than keeping a separate threads registry in sync — there's
no public "list every thread" API today, only per-thread state.

The message/approve endpoints emit one `message` event per new step, then
either `done` or an `interrupt` event carrying the action awaiting approval.

### Walkthrough

```bash
THREAD=$(curl -s -X POST localhost:8000/threads | python3 -c 'import json,sys; print(json.load(sys.stdin)["thread_id"])')

# Tool use - the model calls `calculator` rather than doing mental math
curl -N -X POST localhost:8000/threads/$THREAD/messages \
  -H 'content-type: application/json' \
  -d '{"content": "What is 742.3 * 18.9 + 55.02?"}'

# RAG - grounded in the seeded knowledge base
curl -N -X POST localhost:8000/threads/$THREAD/messages \
  -H 'content-type: application/json' \
  -d '{"content": "How long is the electronics warranty?"}'
```

Human-in-the-loop — the run **pauses** and waits:

```bash
# ...ends with an `interrupt` event instead of `done`
curl -N -X POST localhost:8000/threads/$THREAD/messages \
  -H 'content-type: application/json' \
  -d '{"content": "Please issue a refund of $30 for order 456."}'

# Sending another message while paused is rejected with 409
# Approving resumes execution from exactly where it stopped:
curl -N -X POST localhost:8000/threads/$THREAD/approve \
  -H 'content-type: application/json' \
  -d '{"approved": true}'
```

Because state lives in Postgres, you can restart the server between the pause
and the approval and it still resumes correctly.

## Multi-source tools via MCP

Besides its own hand-written tools (`calculator`, `retrieve_docs`,
`sensitive_action`), this agent can pick up a `graph_retrieve` tool at
startup from the sibling [`graphrag-neo4j-api`](../graphrag-neo4j-api) project
— a separate FastAPI service with its own Neo4j-backed hybrid vector+graph
search, exposed as an MCP tool rather than imported as a Python dependency.

**Why MCP and not a hand-rolled HTTP call.** A `requests.post()` to the other
service's `/search/hybrid` endpoint would work too, but every new source
would mean writing another bespoke client, another way to describe the tool
to the LLM, another set of error-handling conventions. MCP (Anthropic, Nov
2024; since adopted by OpenAI, Google DeepMind, Microsoft, and Cursor) is the
industry-standardized version of exactly that pattern: any MCP server
describes its own tools, and any MCP client — here, LangChain's
`MultiServerMCPClient` — discovers and converts them into normal
`BaseTool` objects with no per-tool glue code. Adding a second external
source later would mean adding one more entry to the client's server dict,
not writing a second bespoke integration.

**How discovery works** (`app/graph/tools.py`): at startup, `init_tools()`
combines the static tools with whatever `_fetch_mcp_tools()` discovers from
`settings.neo4j_mcp_url`. If that server is unreachable, discovery logs a
warning and returns an empty list instead of raising — the agent still
boots with its static tools, it just can't answer graph questions. This is
the same graceful-degradation shape used elsewhere in this project for
optional dependencies.

**Server-side scoping.** `graphrag-neo4j-api`'s MCP mount uses
`FastApiMCP(app, include_operations=["graph_retrieve"])` — deliberately
scoped to one read-only search operation. Without `include_operations`,
every route on that FastAPI app (including writes like `POST /documents` or
`DELETE /entities/{id}`) would be exposed as a callable tool, meaning an
agent connected to it could invent write calls on its own. Scope MCP servers
to what an agent should be able to do, not to what the underlying service
can do.

**Routing between sources is prompt-level, not code-level.** The system
prompt in `app/graph/graph.py` tells the model `retrieve_docs` is for
customer-support policy questions and `graph_retrieve` is for AI/graph
concept questions — the model picks per-question, there's no router node.

Run both services locally:

```bash
# terminal 1 - the sibling project, :8001
cd ../graphrag-neo4j-api && uv run fastapi dev app/main.py --port 8001

# terminal 2 - this project, :8000
uv run fastapi dev app/main.py
```

Startup log confirms what got picked up:
`[startup] tools loaded: ['calculator', 'retrieve_docs', 'sensitive_action', 'graph_retrieve']`
— the last entry only appears when the other service was reachable at boot.

> **Version pin gotcha:** both projects pin `mcp==1.29.0` explicitly.
> `fastapi-mcp==0.4.0` calls `Server(self.name, self.description)`
> positionally; `mcp==2.0.0` made `description` keyword-only, which breaks
> that call with `TypeError: Server.__init__() takes 2 positional arguments
> but 3 were given`. `fastapi-mcp`'s own dependency bound (`mcp>=1.12.0`)
> doesn't protect against this, so the pin has to be explicit here too.

> **Content-shape gotcha:** MCP tool results arrive as a list of content
> blocks (`[{"type": "text", "text": "..."}]`), not a plain string — unlike
> this project's own hand-written tools. `threads.py`'s `_flatten_content()`
> normalizes both shapes to `str` before they reach the frontend; without it,
> `graph_retrieve` results crash the UI (see the UI section's notes).

> **Transport/path gotcha:** the server mounts with `mount_sse()`, which
> serves at **`/sse`** — while the deprecated `mount()` it replaced served the
> same SSE transport at `/mcp`. So "fix the deprecation warning" is not a
> drop-in one-liner: swapping the call without pinning `mount_path` silently
> relocates the endpoint and the client gets a 404 at boot, which surfaces
> only as "graph_retrieve missing from the tool list." Client and server have
> to agree on transport *and* path — MCP does not negotiate either. `/mcp` is
> left free here for `mount_http()` (streamable HTTP) if a second transport is
> ever added, so the path says which transport you're getting.

## UI

A small chat interface in `ui/` (React + TypeScript + Vite + Tailwind), built
as a companion to the API rather than a separate project.

| Piece | Choice | Why |
|---|---|---|
| Framework | React + TypeScript + Vite | Still the dominant stack for chat/agent UIs in industry; Vite over CRA for the near-instant dev server |
| Styling | Tailwind v4 | De facto standard utility CSS now, and v4's Vite plugin needs almost no config |
| State | Plain React hooks, no library | One conversation at a time doesn't justify Redux/Zustand |
| Streaming | Hand-rolled `fetch` + `ReadableStream` SSE parser | The browser's built-in `EventSource` only supports GET with no body — it *cannot* call a `POST` endpoint, so `POST /threads/{id}/messages` rules it out entirely. Real chat UIs almost always hand-roll this for exactly that reason. |
| Persistence | None client-side | `GET /threads` always sorts by recency, so "resume where you left off" falls out of the design for free — no `thread_id` in `localStorage` needed |

Run both pieces:

```bash
uv run fastapi dev app/main.py     # backend, :8000
npm --prefix ui install            # once
npm --prefix ui run dev            # frontend, :5173, proxies /api -> :8000
```

Vite's dev-server proxy (`ui/vite.config.ts`) means the browser only ever
talks to `http://localhost:5173/api/...` — no CORS setup needed for local dev.
A real deployment would need either CORS or a reverse proxy in front of both.

## Tests

```bash
uv run pytest
```

Unit tests (calculator safety, config) always run. Integration tests exercise
the real graph — tool calls, the interrupt/approve/resume cycle, checkpoint
history — and skip cleanly if Postgres or the configured LLM provider isn't
reachable.

## Notes / things worth knowing for an interview

- **`astream(..., stream_mode="values")`'s first yielded value is the full
  accumulated state, not this turn's delta.** `_stream_graph`'s `seen` counter
  originally started at 0 on every call. That's correct for a thread's first
  message (nothing prior to skip) but wrong for every message after: LangGraph
  loads the *entire* prior conversation from the checkpointer before running
  the new turn, so a fresh `seen=0` re-emits every past message as if it were
  new. A stateless client like `curl` never notices — it just reprints
  everything each call, which looks like "helpfully showing full context." A
  stateful UI that appends every `message` event it receives duplicates the
  whole prior conversation on every turn after the first. Invisible until a
  real multi-turn UI was actually built against it; fixed by seeding `seen`
  from `len((await graph.aget_state(config)).values.get("messages", []))`
  before streaming, and there's now a regression test for it
  (`test_second_message_does_not_replay_prior_turns`).
- **`sse-starlette` emits CRLF (`\r\n`) line endings over a real HTTP
  connection, not bare `\n`.** The hand-rolled TypeScript SSE parser
  (`ui/src/lib/sse.ts`) initially split on `"\n\n"` and silently found nothing
  — no error, no messages, just an empty chat window, because the real
  separator was `"\r\n\r\n"`. Found by bypassing the app entirely and reading
  the raw stream via `fetch` in the browser console: two full SSE frames came
  back correctly framed with `\r\n`, proving the network layer was fine and
  the bug was purely in how the parser looked for its own delimiter. The
  in-process Python `TestClient` used by the backend's own tests doesn't
  reproduce this (no real HTTP/1.1 wire encoding), which is exactly why this
  needed a real browser talking to a real `uvicorn` process to surface at
  all — normalizing CRLF→LF before framing fixed it in both languages.
- **`interrupt()` suspends *inside* a tool call.** `sensitive_action` calls
  `interrupt()` and only continues once resumed with `Command(resume=...)`.
  The paused state is a real checkpoint row, which is why approval can arrive
  minutes later, from a different process, after a restart.
- **The calculator tool never touches `eval()`.** Tool arguments are
  model-generated, i.e. untrusted input; `eval()` there is a code-execution
  vulnerability. It walks a restricted AST that only permits numeric literals
  and `+ - * / **`, and there's a test asserting that injection-shaped inputs
  are rejected.
- **Small local models are less reliable tool callers.** `qwen2.5:7b` will
  happily answer "what is 6 * 7" from memory instead of calling the tool —
  hence the odd-decimal expression in the integration test. Against
  GPT-4o-class models this is a non-issue. Worth knowing before promising an
  offline-capable agent.
- **The embedding dimension is a schema decision, not a config detail.**
  `vector(768)` vs `vector(1536)` means switching providers is a migration,
  not a toggle. Real systems pin the embedding model per index for this reason.
- **A session-scoped `TestClient` is deliberate.** Re-entering the app
  lifespan per test tears down and rebuilds the event loop the DB pool's
  background tasks are bound to, which surfaces as `Event loop is closed`
  errors in unrelated tests.
- **An MCP tool's result shape silently broke the frontend, with no error
  message at all.** `graph_retrieve`'s content came back as
  `[{"type": "text", "text": "..."}]` — MCP's native multi-content format —
  instead of the plain string every hand-written tool's `.content` had
  always been. React doesn't know how to render a list of dicts as a child
  and the whole component tree unmounted, producing a blank white page with
  no error banner, because nothing was catching the render error in the
  first place. Fixed in two layers: `threads.py`'s `_flatten_content()`
  normalizes both shapes to `str` at the API boundary (same pattern as the
  CRLF fix above — normalize once, at the edge, rather than teach every
  consumer both shapes), and `ui/src/components/ErrorBoundary.tsx` now
  catches render errors so the *next* unexpected shape fails visibly instead
  of blanking the page.

## Possible extensions

- Stream LLM *tokens* (`stream_mode="messages"`) rather than whole steps —
  the UI currently renders one bubble per completed message, not per token.
- Add a summarization node that compacts old messages once a thread grows past
  the context window — the standard fix for long-running agent memory.
- Persist per-user threads and add auth, so `thread_id` isn't a bare UUID
  anyone can guess.
- Add LangSmith tracing (`LANGSMITH_API_KEY`) for step-level observability.
- `GET /threads` fetches each thread's full state via `aget_state` just to
  build a preview string — one query per thread, fine at portfolio scale, a
  real system would denormalize a title/preview column instead of recomputing
  it from checkpoint state on every list call.
