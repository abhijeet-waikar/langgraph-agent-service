from app.db.connection import get_pool


async def list_thread_ids_with_activity() -> list[tuple[str, str]]:
    """Distinct thread_ids from LangGraph's own checkpoints table, most recent first.

    Raw SQL against LangGraph's internal schema rather than a library call -
    there's no public API for "list every thread" today, only per-thread state
    (aget_state/aget_state_history), so this reaches directly into the table
    the checkpointer already maintains rather than duplicating a threads
    registry the backend would have to keep in sync itself.
    """
    pool = get_pool()
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            SELECT thread_id, MAX(checkpoint->>'ts') AS last_activity
            FROM checkpoints
            WHERE checkpoint_ns = ''
            GROUP BY thread_id
            ORDER BY last_activity DESC
            """
        )
        rows = await cur.fetchall()
        return [(r[0], r[1]) for r in rows]
