import os
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")


def positive(key, default):
    value = int(os.getenv(key, str(default)))
    if value <= 0:
        raise ValueError(f"{key} must be a positive integer.")
    return value


SECRET_KEY = os.getenv("SECRET_KEY", "")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = positive("ACCESS_TOKEN_EXPIRE_HOURS", 12)
DEFAULT_ADMIN_USERNAME = os.getenv("DEFAULT_ADMIN_USERNAME", "admin").strip()
DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
CHAT_MODEL = os.getenv("CHAT_MODEL", "qwen2.5:3b")
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{(BASE / 'company.db').as_posix()}")
CHROMA_PATH = os.getenv("CHROMA_PATH", str(BASE / "chroma_data"))
MAX_UPLOAD_MB = positive("MAX_UPLOAD_MB", 12)
MAX_CHUNKS = positive("MAX_CHUNKS", 1500)
TOP_K = min(positive("TOP_K", 5), 10)
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]
DEFAULT_DEPARTMENTS = ["finance", "pm", "hr", "it", "sales", "operations"]
