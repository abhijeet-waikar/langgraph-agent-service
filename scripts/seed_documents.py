"""Embed and load a small knowledge base so the retrieve_docs tool has
something real to search.

    uv run python -m scripts.seed_documents
"""

import asyncio

from app.core.config import get_settings
from app.core.embeddings import get_embeddings
from app.db.connection import close_pool, init_pool
from app.db.vector_store import insert_document

DOCUMENTS = [
    (
        "Refund policy",
        "Refunds are issued in full within 30 days of purchase if the item is "
        "unused and in its original packaging. After 30 days, only store credit "
        "is offered, not a cash refund. Digital products are non-refundable once "
        "downloaded.",
    ),
    (
        "Shipping times",
        "Standard shipping takes 5-7 business days within the country and "
        "10-14 business days internationally. Express shipping cuts this to "
        "2-3 business days domestically. Orders placed after 2pm ship the "
        "following business day.",
    ),
    (
        "Warranty coverage",
        "All electronics carry a 1-year manufacturer warranty covering defects "
        "in materials and workmanship. Accidental damage, water damage, and "
        "normal wear are not covered. An extended 2-year warranty can be "
        "purchased separately at checkout.",
    ),
    (
        "Account security",
        "Two-factor authentication can be enabled from account settings. "
        "Passwords must be at least 12 characters. Sessions expire after 30 "
        "days of inactivity. Suspicious login attempts trigger an email alert "
        "to the account owner.",
    ),
]


async def seed() -> None:
    get_settings()
    embeddings = get_embeddings()
    await init_pool()
    try:
        for title, text in DOCUMENTS:
            vector = await embeddings.aembed_query(text)
            doc_id = await insert_document(title, text, vector)
            print(f"  + [{doc_id}] {title}")
    finally:
        await close_pool()
    print(f"Seeded {len(DOCUMENTS)} documents.")


if __name__ == "__main__":
    asyncio.run(seed())
