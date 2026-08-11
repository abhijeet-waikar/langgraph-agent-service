from app.core.config import Settings


def test_embedding_dimensions_follows_provider() -> None:
    openai_settings = Settings(llm_provider="openai")
    assert openai_settings.embedding_dimensions == openai_settings.openai_embedding_dimensions

    ollama_settings = Settings(llm_provider="ollama")
    assert ollama_settings.embedding_dimensions == ollama_settings.ollama_embedding_dimensions
