from dataclasses import dataclass

from app.db.connection import get_pool


@dataclass
class DocumentMatch:
    id: int
    title: str
    text: str
    distance: float


async def insert_document(title: str, text: str, embedding: list[float]) -> int:
    pool = get_pool()
    async with pool.connection() as conn:
        cur = await conn.execute(
            "INSERT INTO documents (title, text, embedding) VALUES (%s, %s, %s) RETURNING id",
            (title, text, embedding),
        )
        row = await cur.fetchone()
        return row[0]


async def similarity_search(query_embedding: list[float], top_k: int = 3) -> list[DocumentMatch]:
    """Cosine distance search (`<=>`). Lower distance = more similar.

    pgvector also supports `<->` (Euclidean/L2) and `<#>` (negative inner
    product) - cosine is the standard choice for text embeddings since it
    ignores magnitude and compares direction only.

    The `%s::vector` cast is required: unlike an INSERT (where the target
    column's declared type drives the cast), Postgres can't infer a type for
    a bare parameter next to `<=>` and defaults to `double precision[]`,
    which has no matching operator overload against `vector`.
    """
    pool = get_pool()
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            SELECT id, title, text, embedding <=> %s::vector AS distance
            FROM documents
            ORDER BY distance
            LIMIT %s
            """,
            (query_embedding, top_k),
        )
        rows = await cur.fetchall()
        return [DocumentMatch(id=r[0], title=r[1], text=r[2], distance=r[3]) for r in rows]
