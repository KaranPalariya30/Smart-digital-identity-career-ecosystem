"""Optional local LLM. Every caller must work when this returns None."""
import logging

import httpx

from app.config import OLLAMA_MODEL, OLLAMA_URL

log = logging.getLogger("talent.llm")


def generate(prompt: str) -> str | None:
    if not OLLAMA_MODEL:
        return None
    try:
        response = httpx.post(
            f"{OLLAMA_URL}/api/generate",
            json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False, "options": {"temperature": 0}},
            timeout=60,
        )
        response.raise_for_status()
        return str(response.json()["response"]).strip() or None
    except (httpx.HTTPError, KeyError, ValueError):
        log.warning("Ollama is unavailable", exc_info=True)
        return None
