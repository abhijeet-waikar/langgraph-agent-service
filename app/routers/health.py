from typing import Any

from fastapi import APIRouter

from app.core.config import get_settings
from app.db.connection import get_pool

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, Any]:
    settings = get_settings()
    llm_info = {
        "llm_provider": settings.llm_provider,
        "llm_chat_model": settings.active_chat_model,
        "llm_embedding_model": settings.active_embedding_model,
    }

    try:
        pool = get_pool()
        async with pool.connection() as conn:
            await conn.execute("SELECT 1")
    except Exception as exc:  # noqa: BLE001
        return {"status": "degraded", "database": "unreachable", "detail": str(exc), **llm_info}
    return {"status": "ok", "database": "connected", **llm_info}
