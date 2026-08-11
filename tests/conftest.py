import socket
from collections.abc import Iterator
from urllib.parse import urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app


def _tcp_reachable(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _backends_reachable() -> bool:
    settings = get_settings()
    parsed = urlparse(settings.database_url)
    db_ok = _tcp_reachable(parsed.hostname or "localhost", parsed.port or 5432)
    if not db_ok:
        return False
    if settings.llm_provider == "ollama":
        try:
            httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=2.0).raise_for_status()
        except httpx.HTTPError:
            return False
    return True


requires_backends = pytest.mark.skipif(
    not _backends_reachable(),
    reason="Postgres and/or the configured LLM provider aren't reachable in this environment",
)


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    # Session-scoped deliberately: the app's DB pool and LangGraph checkpointer
    # spin up background asyncio tasks tied to the event loop active when the
    # lifespan starts. Re-entering the lifespan per-test (a fresh TestClient
    # each time) tears down and recreates that loop repeatedly, which orphans
    # those background tasks and surfaces as "Event loop is closed" errors in
    # whichever test runs next - sharing one lifespan avoids it entirely.
    with TestClient(app) as test_client:
        yield test_client
