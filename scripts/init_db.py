"""Create the pgvector extension/table and LangGraph's own checkpoint tables.

    uv run python -m scripts.init_db

Run once after `docker compose up -d`, and again any time you change
LLM_PROVIDER (the embedding dimension is baked into the documents table's
vector column - switching providers means dropping and recreating it).
"""

import asyncio

import psycopg
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.core.config import get_settings


async def init_documents_table(database_url: str, dimensions: int) -> None:
    async with await psycopg.AsyncConnection.connect(database_url, autocommit=True) as conn:
        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        await conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS documents (
                id SERIAL PRIMARY KEY,
                title TEXT NOT NULL,
                text TEXT NOT NULL,
                embedding vector({dimensions}) NOT NULL
            )
            """
        )
    print(f"documents table ready (embedding dim={dimensions})")


async def init_checkpointer(database_url: str) -> None:
    async with AsyncPostgresSaver.from_conn_string(database_url) as saver:
        await saver.setup()
    print("LangGraph checkpoint tables ready")


async def main() -> None:
    settings = get_settings()
    await init_documents_table(settings.database_url, settings.embedding_dimensions)
    await init_checkpointer(settings.database_url)


if __name__ == "__main__":
    asyncio.run(main())
