from powermind_rag.config import RAGConfig


def test_default_device_is_gpu():
    assert RAGConfig().device == "cuda"
    assert RAGConfig().cuda_arch == "sm_120"


def test_defaults_use_local_embeddings_and_gemini_crag():
    config = RAGConfig()

    assert config.embedding_provider == "local"
    assert config.relevance_provider == "gemini"
    assert config.chunking_fallback_provider == "none"
