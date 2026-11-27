"""Provider interface. Add a new AI backend by subclassing AIProvider."""

from __future__ import annotations

from abc import ABC, abstractmethod


class AIError(RuntimeError):
    """Any failure talking to an AI backend (network, auth, model missing...)."""


class AIProvider(ABC):
    key = "base"

    def __init__(self, model: str = "", timeout: int = 60, temperature: float = 0.7):
        self.model = model
        self.timeout = timeout
        self.temperature = temperature

    @property
    def label(self) -> str:
        return f"{self.key} · {self.model}"

    @abstractmethod
    def generate(self, prompt: str, system: str = "", max_tokens: int = 100) -> str:
        """Return the model's text reply."""

    def list_models(self) -> list[str]:
        return []

    def test(self) -> str:
        """Verify the connection. Returns a human-readable message or raises AIError."""
        reply = self.generate("Reply with the single word: OK", max_tokens=16)
        return f"Connected. Model replied: {reply.strip()[:40]!r}"
