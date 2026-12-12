import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_env_file(env_path=None):
    """Load simple KEY=VALUE pairs from a .env file into os.environ."""
    target = Path(env_path) if env_path else PROJECT_ROOT / ".env"

    if not target.exists():
        return

    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key and key not in os.environ:
            os.environ[key] = value


def _resolve_path(env_var, default_relative):
    raw_value = os.environ.get(env_var, "").strip()
    path = Path(raw_value) if raw_value else PROJECT_ROOT / default_relative
    return path if path.is_absolute() else PROJECT_ROOT / path


def _parse_positive_int(env_var, default_value):
    raw_value = os.environ.get(env_var, "").strip()
    if not raw_value:
        return default_value

    parsed = int(raw_value)
    if parsed <= 0:
        raise ValueError(f"{env_var} must be a positive integer.")
    return parsed


load_env_file()

DATABASE_PATH = _resolve_path("WALLETWISE_DB_PATH", "data/walletwise.db")
FRANKFURTER_API_URL = os.environ.get(
    "FRANKFURTER_API_URL",
    "https://api.frankfurter.dev/v2",
).strip().rstrip("/")
FRANKFURTER_TIMEOUT_SECONDS = _parse_positive_int(
    "FRANKFURTER_TIMEOUT_SECONDS",
    15,
)
ETL_INPUT_CSV = _resolve_path(
    "ETL_INPUT_CSV",
    "data/foreign_transactions.csv",
)
