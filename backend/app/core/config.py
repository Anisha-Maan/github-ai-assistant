import os
from dotenv import load_dotenv

load_dotenv()

# GitHub Configuration
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

# Gemini Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Analyzer Configuration
MAX_FILES = int(os.getenv("MAX_FILES", "1000"))
MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE", "100000"))
MAX_INDEX_FILES = int(os.getenv("MAX_INDEX_FILES", "300"))
MAX_CHUNK_CHARS = int(os.getenv("MAX_CHUNK_CHARS", "5000"))
CHROMA_PERSIST_DIRECTORY = os.getenv("CHROMA_PERSIST_DIRECTORY", "./data/chroma")
CHROMA_HOST = os.getenv("CHROMA_HOST", "")
CHROMA_PORT = int(os.getenv("CHROMA_PORT", "8000"))
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
RETRIEVAL_TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "6"))
RETRIEVAL_CANDIDATES = int(os.getenv("RETRIEVAL_CANDIDATES", "30"))
RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
RERANK_ENABLED = os.getenv("RERANK_ENABLED", "true").lower() == "true"
BACKGROUND_INDEXING = os.getenv("BACKGROUND_INDEXING", "false").lower() == "true"
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").lower()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
INPUT_COST_PER_MILLION = os.getenv("INPUT_COST_PER_MILLION")
OUTPUT_COST_PER_MILLION = os.getenv("OUTPUT_COST_PER_MILLION")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

IGNORED_DIRECTORIES = {
    ".git",
    "node_modules",
    "__pycache__",
    ".next",
    "dist",
    "build",
    "coverage",
    "venv",
    ".venv",
}
