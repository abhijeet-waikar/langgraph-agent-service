from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # No user/password: libpq defaults to the OS user + local trust auth, which
    # is how Postgres.app (and most native local Postgres installs) are set up
    # out of the box. Override in .env if your instance needs credentials or
    # runs on a different port.
    database_url: str = "postgresql://localhost:5432/agent"

    # "openai": needs OPENAI_API_KEY. "ollama": fully local/free, needs `ollama serve`
    # running with the configured model already pulled.
    llm_provider: Literal["openai", "ollama"] = "openai"

    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_embedding_dimensions: int = 1536

    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "qwen2.5:7b"
    ollama_embedding_model: str = "nomic-embed-text"
    ollama_embedding_dimensions: int = 768

    # The sibling GraphRAG/Neo4j project's MCP endpoint - :8001, not :8000,
    # since both FastAPI apps default there and would collide run side by side.
    # Scoped server-side to the hybrid-search operation only (see that
    # project's app/main.py) - not the read/write CRUD surface.
    # Path is /sse, not /mcp: that server mounts SSE transport, and fastapi-mcp
    # serves SSE at /sse while reserving /mcp for streamable HTTP. Both sides
    # must agree on transport *and* path - a mismatch is a 404, not a
    # negotiation.
    neo4j_mcp_url: str = "http://localhost:8001/sse"

    @property
    def embedding_dimensions(self) -> int:
        return (
            self.openai_embedding_dimensions
            if self.llm_provider == "openai"
            else self.ollama_embedding_dimensions
        )

    @property
    def active_chat_model(self) -> str:
        return self.openai_chat_model if self.llm_provider == "openai" else self.ollama_chat_model

    @property
    def active_embedding_model(self) -> str:
        return (
            self.openai_embedding_model
            if self.llm_provider == "openai"
            else self.ollama_embedding_model
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
