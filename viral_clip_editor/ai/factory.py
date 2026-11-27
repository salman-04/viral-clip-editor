"""Creates the configured AI provider from settings."""

from __future__ import annotations

from typing import Optional

from ..settings import Settings, env_api_key
from .anthropic_provider import AnthropicProvider
from .base import AIProvider
from .gemini_provider import GeminiProvider
from .ollama_provider import OllamaProvider
from .openai_provider import OpenAICompatProvider

PROVIDER_LABELS = {
    "ollama": "Local - Ollama (pick any installed model)",
    "openai": "API - OpenAI-compatible (OpenAI, Groq, OpenRouter, LM Studio...)",
    "gemini": "API - Google Gemini",
    "anthropic": "API - Anthropic Claude",
    "none": "No AI (simple built-in hooks)",
}

ENDPOINT_PRESETS = {
    "OpenAI": "https://api.openai.com/v1",
    "Groq": "https://api.groq.com/openai/v1",
    "OpenRouter": "https://openrouter.ai/api/v1",
    "Together AI": "https://api.together.xyz/v1",
    "LM Studio (local)": "http://localhost:1234/v1",
    "Custom": "",
}

SUGGESTED_MODELS = {
    "ollama": ["llama3.2:3b", "llama3.2:1b", "llama3.1:8b", "qwen2.5:3b", "mistral", "gemma2:2b"],
    "openai": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"],
    "gemini": ["gemini-2.0-flash", "gemini-1.5-flash", "gemini-1.5-pro"],
    "anthropic": ["claude-3-5-haiku-latest", "claude-3-5-sonnet-latest"],
}


def build_provider(key: str, cfg: dict, timeout: int = 60,
                   temperature: float = 0.7) -> Optional[AIProvider]:
    if key == "ollama":
        return OllamaProvider(cfg.get("host", ""), cfg.get("model", "llama3.2:3b"),
                              timeout, temperature)
    if key == "openai":
        return OpenAICompatProvider(cfg.get("base_url", ""), cfg.get("api_key", ""),
                                    cfg.get("model", "gpt-4o-mini"), timeout, temperature)
    if key == "gemini":
        return GeminiProvider(cfg.get("api_key", ""), cfg.get("model", "gemini-2.0-flash"),
                              timeout, temperature)
    if key == "anthropic":
        return AnthropicProvider(cfg.get("api_key", ""),
                                 cfg.get("model", "claude-3-5-haiku-latest"), timeout, temperature)
    return None


def create_provider(settings: Settings) -> Optional[AIProvider]:
    key = str(settings.get("ai.provider", "ollama"))
    cfg = dict(settings.section(f"ai.{key}"))
    if key in ("openai", "gemini", "anthropic"):
        cfg["api_key"] = (cfg.get("api_key") or "").strip() or env_api_key(key)
    hook = settings.section("ai.hook")
    return build_provider(key, cfg, int(hook.get("timeout", 120)), float(hook.get("temperature", 0.7)))


def describe_provider(settings: Settings) -> str:
    p = create_provider(settings)
    return p.label if p else "AI off"
