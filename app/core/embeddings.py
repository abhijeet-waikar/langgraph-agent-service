from functools import lru_cache

from langchain_core.embeddings import Embeddings

from app.core.config import get_settings


@lru_cache
def get_embeddings() -> Embeddings:
    settings = get_settings()

    if settings.llm_provider == "openai":
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(
            model=settings.openai_embedding_model, api_key=settings.openai_api_key
        )

    from langchain_ollama import OllamaEmbeddings

    return OllamaEmbeddings(model=settings.ollama_embedding_model, base_url=settings.ollama_base_url)
