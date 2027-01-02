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

# Change this when what recruiters can see changes, so consent is recorded against it.
POLICY_VERSION = "2026-12"
SHARED_FIELDS = ["name", "graduation year", "availability", "skills", "projects",
                 "experience", "education", "credentials"]
