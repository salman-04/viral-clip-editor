"""Local models through Ollama (https://ollama.com)."""

from __future__ import annotations

import subprocess
import time
from urllib.parse import urlparse

from ..core.ffmpeg_tools import NO_WINDOW
from .base import AIError, AIProvider
from .http import request_json


class OllamaProvider(AIProvider):
    key = "ollama"

    def __init__(self, host: str = "http://localhost:11434", model: str = "llama3.2:3b",
                 timeout: int = 120, temperature: float = 0.7):
        super().__init__(model, timeout, temperature)
        self.host = (host or "http://localhost:11434").rstrip("/")

    @property
    def label(self) -> str:
        return f"Ollama · {self.model}"

    def is_alive(self, timeout: float = 2) -> bool:
        try:
            request_json("GET", f"{self.host}/api/tags", timeout=timeout)
            return True
        except AIError:
            return False

    def _is_local(self) -> bool:
        return (urlparse(self.host).hostname or "") in ("localhost", "127.0.0.1", "::1")

    def ensure_running(self) -> bool:
        """Start `ollama serve` automatically for a local host that is not running."""
        if self.is_alive():
            return True
        if not self._is_local():
            return False
        try:
            subprocess.Popen(["ollama", "serve"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=NO_WINDOW)
        except (FileNotFoundError, OSError):
            return False
        for _ in range(40):
            time.sleep(0.5)
            if self.is_alive():
                return True
        return False

    def list_models(self) -> list[str]:
        data = request_json("GET", f"{self.host}/api/tags", timeout=10)
        return sorted(m.get("name", "") for m in data.get("models", []) if m.get("name"))

    def generate(self, prompt: str, system: str = "", max_tokens: int = 100) -> str:
        if not self.ensure_running():
            raise AIError("Ollama is not running and could not be started "
                          f"(host: {self.host}). Install Ollama or start it manually.")
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        data = request_json("POST", f"{self.host}/api/chat", {
            "model": self.model, "messages": messages, "stream": False,
            "keep_alive": "10m",
            "options": {"temperature": self.temperature, "num_predict": max_tokens, "num_ctx": 4096},
        }, timeout=self.timeout)
        return str((data.get("message") or {}).get("content", ""))

    def test(self) -> str:
        if not self.ensure_running():
            raise AIError(f"Cannot reach Ollama at {self.host}")
        models = self.list_models()
        if self.model not in models and f"{self.model}:latest" not in models:
            raise AIError(f"Model '{self.model}' is not installed. Run:  ollama pull {self.model}")
        return f"Connected to Ollama. {len(models)} local model(s) installed; '{self.model}' is ready."
