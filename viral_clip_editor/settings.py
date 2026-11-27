"""Persistent user settings (JSON in the user data directory).

Settings are *not* stored inside the project folder, so API keys can never be
committed to GitHub by accident.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

from .config import SETTINGS_PATH
from .logging_setup import get_logger

log = get_logger("settings")

DEFAULTS: dict[str, Any] = {
    "appearance": "dark",
    "last_dir": "",
    "view": {"safe": False, "grid": False, "snap": True},
    "ai": {
        "provider": "ollama",  # ollama | openai | gemini | anthropic | none
        "ollama": {"host": "http://localhost:11434", "model": "llama3.2:3b"},
        "openai": {"base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini", "api_key": ""},
        "gemini": {"model": "gemini-2.0-flash", "api_key": ""},
        "anthropic": {"model": "claude-3-5-haiku-latest", "api_key": ""},
        "hook": {
            "style": "Curiosity",
            "language": "English",
            "min_words": 4,
            "max_words": 6,
            "temperature": 0.7,
            "timeout": 120,
            "extra": "",
        },
    },
    "export": {
        "encoder": "libx264",
        "crf": 23,
        "preset": "veryfast",
        "audio_bitrate": "160k",
        "suffix": "_styled",
        "output_dir_name": "processed",
        "skip_existing": False,
        "verify_duration": True,
    },
}

ENV_KEYS = {
    "openai": ("OPENAI_API_KEY",),
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "anthropic": ("ANTHROPIC_API_KEY",),
}


def env_api_key(provider: str) -> str:
    for name in ENV_KEYS.get(provider, ()):
        val = os.environ.get(name, "").strip()
        if val:
            return val
    return ""


def _merge(base: dict, override: dict) -> dict:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


class Settings:
    def __init__(self, path: Path = SETTINGS_PATH):
        self.path = Path(path)
        self.data: dict[str, Any] = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self.data = _merge(copy.deepcopy(DEFAULTS), loaded)
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            log.warning("Could not read settings (%s) - using defaults", exc)

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        except OSError as exc:
            log.error("Could not save settings: %s", exc)

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.data
        for part in dotted.split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                return default
        return node

    def set(self, dotted: str, value: Any) -> None:
        parts = dotted.split(".")
        node = self.data
        for part in parts[:-1]:
            if not isinstance(node.get(part), dict):
                node[part] = {}
            node = node[part]
        node[parts[-1]] = value

    def section(self, dotted: str) -> dict:
        val = self.get(dotted, {})
        return val if isinstance(val, dict) else {}

    def get_api_key(self, provider: str) -> str:
        key = str(self.get(f"ai.{provider}.api_key", "") or "").strip()
        return key or env_api_key(provider)
