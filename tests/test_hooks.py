import tempfile
import unittest
from pathlib import Path

from viral_clip_editor.ai.hooks import HookGenerator, build_prompt, clean_hook, fallback_hook
from viral_clip_editor.core.srt import Cue
from viral_clip_editor.settings import Settings


class HookTests(unittest.TestCase):
    def test_clean_strips_quotes_and_prefix(self):
        self.assertEqual(clean_hook('"This changes everything you know"'),
                         "This changes everything you know")
        self.assertEqual(clean_hook("Hook: Never do this again."), "Never do this again")

    def test_clean_truncates(self):
        self.assertEqual(clean_hook("one two three four five six seven eight", 6),
                         "one two three four five six")

    def test_clean_rejects_garbage(self):
        self.assertEqual(clean_hook(""), "")
        self.assertEqual(clean_hook("Wow"), "")

    def test_fallback(self):
        self.assertEqual(fallback_hook([]), "Watch This Till The End")
        self.assertEqual(fallback_hook([Cue(0, 1, "the quick brown fox jumps over")]),
                         "The Quick Brown Fox Jumps")

    def test_prompt_contains_transcript_and_limits(self):
        system, prompt = build_prompt("hello transcript", {"min_words": 3, "max_words": 5,
                                                           "style": "Question", "language": "German"})
        self.assertIn("hello transcript", prompt)
        self.assertIn("Between 3 and 5 words", prompt)
        self.assertIn("German", prompt)
        self.assertTrue(system)

    def test_generator_without_ai_uses_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            s = Settings(Path(td) / "settings.json")
            s.set("ai.provider", "none")
            res = HookGenerator(s).generate([Cue(0, 2, "this is a test of the system today")])
            self.assertEqual(res.source, "fallback")
            self.assertTrue(res.text)


if __name__ == "__main__":
    unittest.main()
