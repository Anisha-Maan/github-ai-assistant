"""Local embedding adapter, independent of the generation provider."""
from app.core.config import EMBEDDING_MODEL


def create_embedding_function():
    if EMBEDDING_MODEL == "all-MiniLM-L6-v2":
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
        return DefaultEmbeddingFunction()
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
    return SentenceTransformerEmbeddingFunction(model_name=EMBEDDING_MODEL)
