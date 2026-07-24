"""Project path helpers. Override root with MUSUBI_ROOT for Docker."""

import os
from pathlib import Path


def _default_root() -> Path:
    # src/musubihero/paths.py -> parents[2] == repo / app root
    return Path(__file__).resolve().parents[2]


ROOT = Path(os.environ.get("MUSUBI_ROOT", _default_root()))
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
TOKENS_DIR = ROOT / "tokens"
LOGS_DIR = ROOT / "logs"

CREDS_FILE = CONFIG_DIR / "creds.json"
TRAINED_DB = CONFIG_DIR / "trained_db.json"
IGNORE_WORDS = CONFIG_DIR / "ignore_words.json"
LOG_FILE = LOGS_DIR / "musubi-log.jsonl"


def ensure_runtime_dirs():
    for path in (DATA_DIR, TOKENS_DIR, LOGS_DIR, CONFIG_DIR):
        path.mkdir(parents=True, exist_ok=True)
