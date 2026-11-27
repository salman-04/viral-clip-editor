"""Anthropic Claude (Messages API)."""

from __future__ import annotations

from .base import AIError, AIProvider
from .http import request_json

BASE = "https://api.anthropic.com/v1"


class AnthropicProvider(AIProvider):
    key = "anthropic"

    def __init__(self, api_key: str = "", model: str = "claude-3-5-haiku-latest",
                 timeout: int = 60, temperature: float = 0.7):
        super().__init__(model, timeout, temperature)
        self.api_key = (api_key or "").strip()

    @property
    def label(self) -> str:
        return f"Claude · {self.model}"

    def _headers(self) -> dict:
        if not self.api_key:
            raise AIError("Anthropic API key is missing (Settings -> AI & Hooks).")
        return {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}

    def list_models(self) -> list[str]:
        data = request_json("GET", f"{BASE}/models?limit=100", headers=self._headers(), timeout=20)
        return [m.get("id", "") for m in data.get("data", []) if m.get("id")]

    def generate(self, prompt: str, system: str = "", max_tokens: int = 100) -> str:
        payload = {
            "model": self.model, "max_tokens": max_tokens,
            "temperature": max(0.0, min(1.0, self.temperature)),
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            payload["system"] = system
        data = request_json("POST", f"{BASE}/messages", payload,
                            headers=self._headers(), timeout=self.timeout)
        try:
            return "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
        except (KeyError, TypeError) as exc:
            raise AIError("Unexpected response from Anthropic") from exc
