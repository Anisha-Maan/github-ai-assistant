import os
from dotenv import load_dotenv

load_dotenv()

# GitHub Configuration
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

# Gemini Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# Analyzer Configuration
MAX_FILES = _env_int("MAX_FILES", 1000)
MAX_FILE_SIZE = _env_int("MAX_FILE_SIZE", 100000)
MAX_INDEX_FILES = _env_int("MAX_INDEX_FILES", 300)
MAX_CHUNK_CHARS = _env_int("MAX_CHUNK_CHARS", 5000)
INDEX_CONCURRENCY = _env_int("INDEX_CONCURRENCY", 6)
CHROMA_PERSIST_DIRECTORY = os.getenv("CHROMA_PERSIST_DIRECTORY", "./data/chroma")
CHROMA_HOST = os.getenv("CHROMA_HOST", "")
CHROMA_PORT = _env_int("CHROMA_PORT", 8000)
CHROMA_BATCH_SIZE = _env_int("CHROMA_BATCH_SIZE", 32)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
EMBED_BATCH_SIZE = _env_int("EMBED_BATCH_SIZE", 4)
ONNX_LOW_MEMORY = _env_bool("ONNX_LOW_MEMORY", True)
RETRIEVAL_TOP_K = _env_int("RETRIEVAL_TOP_K", 6)
RETRIEVAL_CANDIDATES = _env_int("RETRIEVAL_CANDIDATES", 30)
RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
RERANK_ENABLED = _env_bool("RERANK_ENABLED", True)
BACKGROUND_INDEXING = _env_bool("BACKGROUND_INDEXING", False)
ASYNC_INDEX_IN_PROCESS = _env_bool("ASYNC_INDEX_IN_PROCESS", False)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
LLM_PROVIDER = (os.getenv("LLM_PROVIDER") or "gemini").strip().lower()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL") or "gpt-4o-mini"
INPUT_COST_PER_MILLION = os.getenv("INPUT_COST_PER_MILLION")
OUTPUT_COST_PER_MILLION = os.getenv("OUTPUT_COST_PER_MILLION")
GEMINI_MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"

_DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
)
_raw_cors = os.getenv("CORS_ORIGINS", "")
CORS_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in (_raw_cors.split(",") if _raw_cors.strip() else _DEFAULT_CORS_ORIGINS)
    if origin.strip()
]
CORS_ORIGIN_REGEX = (os.getenv("CORS_ORIGIN_REGEX") or "").strip() or None

IGNORED_DIRECTORIES = {
    ".git",
    "node_modules",
    "__pycache__",
    ".next",
    "dist",
    "build",
    "out",
    "target",
    "vendor",
    "coverage",
    "venv",
    ".venv",
    ".nuxt",
    ".svelte-kit",
    ".turbo",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".eggs",
    "site-packages",
    "bower_components",
    "Pods",
    "DerivedData",
    ".gradle",
    "storybook-static",
    "__snapshots__",
}
