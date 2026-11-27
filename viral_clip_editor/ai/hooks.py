"""Hook (headline) generation from an SRT transcript."""

from __future__ import annotations

import re
import string
from dataclasses import dataclass

from ..core.srt import Cue
from ..logging_setup import get_logger
from ..settings import Settings
from .factory import create_provider

log = get_logger("hooks")

STYLE_GUIDE = {
    "Curiosity": "Open a curiosity gap - hint at a surprising payoff without revealing it.",
    "Shocking": "Lead with a bold, surprising or counter-intuitive claim.",
    "Question": "Phrase it as an intriguing question the viewer wants answered.",
    "Number / List": "Use a concrete number or list angle (e.g. '3 mistakes ...').",
    "Motivational": "Be energetic and inspiring, speaking directly to the viewer.",
    "Controversial": "Take a strong stance that invites debate (but stay respectful).",
}
HOOK_STYLES = list(STYLE_GUIDE)

DEFAULT_HOOK = "Watch This Till The End"


@dataclass
class HookResult:
    text: str
    source: str = "ai"   # "ai" or "fallback"
    note: str = ""


def clean_hook(raw: str, max_words: int = 6) -> str:
    """Normalise a model reply into a short hook ('' if unusable)."""
    for line in (raw or "").strip().splitlines():
        line = line.strip()
        if not line:
            continue
        line = re.sub(r"^(hook|headline|title)\s*[:\-]\s*", "", line, flags=re.I)
        line = line.strip(" \t\"'\u201c\u201d\u2018\u2019*#`_")
        line = re.sub(r"[^\w\s'?!,\-]", "", line)
        words = line.split()
        if len(words) < 2:
            continue
        hook = " ".join(words[:max_words]).rstrip(" ,-.")
        if hook:
            return hook
    return ""


def fallback_hook(cues: list[Cue]) -> str:
    text = " ".join(c.text for c in cues[:3])
    words = re.sub(r"[^\w\s'\-]", "", text).split()
    if len(words) < 3:
        return DEFAULT_HOOK
    return string.capwords(" ".join(words[:5]))


def build_prompt(transcript: str, cfg: dict) -> tuple[str, str]:
    mn, mx = int(cfg.get("min_words", 4)), int(cfg.get("max_words", 6))
    style = cfg.get("style", "Curiosity")
    extra = str(cfg.get("extra", "") or "").strip()
    system = ("You are an expert short-form video copywriter (TikTok, Reels, Shorts). "
              "You write on-screen hook headlines. You output ONLY the headline text.")
    lines = [
        "Read the transcript of a short video clip and write ONE hook headline that makes "
        "people keep watching.",
        "Requirements:",
        f"- Between {mn} and {mx} words",
        f"- Style: {STYLE_GUIDE.get(style, STYLE_GUIDE['Curiosity'])}",
        f"- Language: {cfg.get('language', 'English') or 'English'}",
        "- No hashtags, emojis, quotation marks or final period",
        "- Do not describe the video; make the viewer curious",
    ]
    if extra:
        lines.append(f"- Extra instructions: {extra}")
    lines += ["", "Transcript:", transcript, "", "Hook:"]
    return system, "\n".join(lines)


class HookGenerator:
    """Generates hooks with whatever provider is currently configured in Settings."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def generate(self, cues: list[Cue]) -> HookResult:
        cfg = self.settings.section("ai.hook")
        transcript = " ".join(c.text for c in cues)[:3500].strip()
        if not transcript:
            return HookResult(DEFAULT_HOOK, "fallback", "no transcript")
        provider = create_provider(self.settings)
        if provider is None:
            return HookResult(fallback_hook(cues), "fallback", "AI disabled in settings")
        system, prompt = build_prompt(transcript, cfg)
        try:
            raw = provider.generate(prompt, system=system, max_tokens=64)
            hook = clean_hook(raw, int(cfg.get("max_words", 6)))
            if not hook:
                raise ValueError("the model returned an unusable reply")
            return HookResult(hook, "ai", provider.label)
        except Exception as exc:
            log.warning("Hook generation failed: %s", exc)
            return HookResult(fallback_hook(cues), "fallback", str(exc)[:160])
