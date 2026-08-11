from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from app.core.embeddings import get_embeddings
from app.db.vector_store import insert_document
from app.models.schemas import DocumentCreate, DocumentOut

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentOut, status_code=201)
async def create_document(payload: DocumentCreate) -> DocumentOut:
    embeddings = get_embeddings()
    vector = await run_in_threadpool(embeddings.embed_query, payload.text)
    doc_id = await insert_document(payload.title, payload.text, vector)
    return DocumentOut(id=doc_id, title=payload.title)
