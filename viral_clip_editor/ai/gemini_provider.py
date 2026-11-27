"""Google Gemini (Generative Language API)."""

from __future__ import annotations

from .base import AIError, AIProvider
from .http import request_json

BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider(AIProvider):
    key = "gemini"

    def __init__(self, api_key: str = "", model: str = "gemini-2.0-flash",
                 timeout: int = 60, temperature: float = 0.7):
        super().__init__(model, timeout, temperature)
        self.api_key = (api_key or "").strip()

    @property
    def label(self) -> str:
        return f"Gemini · {self.model}"

    def _headers(self) -> dict:
        if not self.api_key:
            raise AIError("Gemini API key is missing (Settings -> AI & Hooks).")
        return {"x-goog-api-key": self.api_key}

    def list_models(self) -> list[str]:
        data = request_json("GET", f"{BASE}/models?pageSize=100", headers=self._headers(), timeout=20)
        names = []
        for m in data.get("models", []):
            if "generateContent" in (m.get("supportedGenerationMethods") or []):
                names.append(str(m.get("name", "")).replace("models/", ""))
        return sorted(n for n in names if n)

    def generate(self, prompt: str, system: str = "", max_tokens: int = 100) -> str:
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            # generous budget: "thinking" models also spend tokens on reasoning
            "generationConfig": {"temperature": self.temperature,
                                 "maxOutputTokens": max(256, max_tokens)},
        }
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        data = request_json("POST", f"{BASE}/models/{self.model}:generateContent", payload,
                            headers=self._headers(), timeout=self.timeout)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
        except (KeyError, IndexError, TypeError) as exc:
            reason = (data.get("promptFeedback") or {}).get("blockReason", "")
            raise AIError(f"Gemini returned no text{f' (blocked: {reason})' if reason else ''}") from exc
