"""Outside development/test the resume service must require a login."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SERVICE_DIR = Path(__file__).resolve().parent.parent


def load_config(**env):
    clean = {k: v for k, v in os.environ.items()
             if k not in ("APP_ENV", "AUTH_ENABLED", "JWT_SECRET")}
    clean.update(env)
    return subprocess.run([sys.executable, "-c", "import app.config"], cwd=SERVICE_DIR,
                          env=clean, capture_output=True, text=True)


def test_local_development_is_unchanged():
    result = load_config()
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("env", [
    {},
    {"AUTH_ENABLED": "true"},
    {"JWT_SECRET": "x" * 40},
])
def test_production_refuses_to_start_without_auth(env):
    result = load_config(APP_ENV="production", **env)
    assert result.returncode != 0
    assert "AUTH_ENABLED=true and JWT_SECRET are required" in result.stderr


def test_production_starts_with_auth_configured():
    result = load_config(APP_ENV="production", AUTH_ENABLED="true", JWT_SECRET="x" * 40)
    assert result.returncode == 0, result.stderr
