import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./talent.db")
AUTH_URL = os.getenv("AUTH_URL", "http://localhost:8000").rstrip("/")
RESUME_URL = os.getenv("RESUME_URL", "http://localhost:8002").rstrip("/")
CHAIN_URL = os.getenv("CHAIN_URL", "http://localhost:8001").rstrip("/")
CREDENTIAL_GRANT_SECRET = os.getenv("CREDENTIAL_GRANT_SECRET", "")
CORS_ORIGINS = [o.strip() for o in os.getenv(
    "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]

# Optional. Leave OLLAMA_MODEL empty to run without an LLM.
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "").strip()

# Ranking weights. Override with e.g. SCORE_WEIGHTS="required=40,projects=20".
SCORE_WEIGHTS = {"required": 35.0, "projects": 20.0, "experience": 20.0, "verified": 15.0, "preferred": 10.0}
for _item in filter(None, os.getenv("SCORE_WEIGHTS", "").split(",")):
    _name, _, _value = _item.partition("=")
    if _name.strip() not in SCORE_WEIGHTS or float(_value) < 0:
        raise RuntimeError(f"Invalid SCORE_WEIGHTS entry: {_item!r}")
    SCORE_WEIGHTS[_name.strip()] = float(_value)
MAX_EVALUATED = 100  # candidates whose credentials are checked in one search

# Change this when what recruiters can see changes, so consent is recorded against it.
POLICY_VERSION = "2026-12"
SHARED_FIELDS = ["name", "graduation year", "availability", "skills", "projects",
                 "experience", "education", "credentials"]
