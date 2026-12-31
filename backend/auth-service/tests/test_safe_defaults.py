"""Dev mode must be opt-in and must never run outside development/test."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SERVICE_DIR = Path(__file__).resolve().parent.parent
# Ignore any local .env so the real code defaults are what gets tested.
CODE = (
    "import dotenv; dotenv.load_dotenv = lambda *a, **k: None\n"
    "from app.core import config; print(config.EMAIL_VERIFICATION_DEV_MODE)"
)


def load_config(**env):
    clean = {k: v for k, v in os.environ.items()
             if k not in ("APP_ENV", "EMAIL_VERIFICATION_DEV_MODE")}
    clean["SECRET_KEY"] = "x" * 40
    clean.update(env)
    return subprocess.run([sys.executable, "-c", CODE], cwd=SERVICE_DIR,
                          env=clean, capture_output=True, text=True)


def test_dev_mode_is_off_by_default():
    result = load_config()
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"


def test_dev_mode_can_be_enabled_for_local_development():
    result = load_config(EMAIL_VERIFICATION_DEV_MODE="true")
    assert result.stdout.strip() == "True", result.stderr


@pytest.mark.parametrize("app_env", ["production", "prod", "staging"])
def test_dev_mode_refuses_to_start_outside_development(app_env):
    result = load_config(APP_ENV=app_env, EMAIL_VERIFICATION_DEV_MODE="true")
    assert result.returncode != 0
    assert "EMAIL_VERIFICATION_DEV_MODE must be false" in result.stderr


def test_production_starts_with_dev_mode_off():
    assert load_config(APP_ENV="production").returncode == 0
