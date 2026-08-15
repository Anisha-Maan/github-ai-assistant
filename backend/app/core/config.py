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
