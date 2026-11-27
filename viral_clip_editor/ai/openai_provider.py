"""Any OpenAI-compatible chat API: OpenAI, Groq, OpenRouter, Together, LM Studio, vLLM..."""

from __future__ import annotations

from .base import AIError, AIProvider
from .http import request_json


class OpenAICompatProvider(AIProvider):
    key = "openai"

    def __init__(self, base_url: str = "https://api.openai.com/v1", api_key: str = "",
                 model: str = "gpt-4o-mini", timeout: int = 60, temperature: float = 0.7):
        super().__init__(model, timeout, temperature)
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.api_key = (api_key or "").strip()

    @property
    def label(self) -> str:
        return f"OpenAI-compatible · {self.model}"

    def _headers(self) -> dict:
        # Local servers (LM Studio, etc.) need no key, so the header is optional.
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    def list_models(self) -> list[str]:
        data = request_json("GET", f"{self.base_url}/models", headers=self._headers(), timeout=20)
        return sorted(m.get("id", "") for m in data.get("data", []) if m.get("id"))

    def generate(self, prompt: str, system: str = "", max_tokens: int = 100) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        data = request_json("POST", f"{self.base_url}/chat/completions", {
            "model": self.model, "messages": messages,
            "temperature": self.temperature, "max_tokens": max_tokens,
        }, headers=self._headers(), timeout=self.timeout)
        try:
            return str(data["choices"][0]["message"]["content"] or "")
        except (KeyError, IndexError, TypeError) as exc:
            raise AIError("Unexpected response from the API") from exc
