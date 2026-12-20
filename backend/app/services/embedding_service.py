"""Local embedding adapter, independent of the generation provider."""
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction, SentenceTransformerEmbeddingFunction

from app.core.config import EMBEDDING_MODEL


def create_embedding_function():
    if EMBEDDING_MODEL == "all-MiniLM-L6-v2":
        return DefaultEmbeddingFunction()
    return SentenceTransformerEmbeddingFunction(model_name=EMBEDDING_MODEL)
