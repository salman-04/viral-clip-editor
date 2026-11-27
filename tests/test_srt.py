import unittest

from viral_clip_editor.core.srt import Cue, active_cue, parse_srt_text, split_cues

SAMPLE = """1
00:00:00,000 --> 00:00:02,500
Hello <i>world</i>

2
00:00:02,500 --> 00:00:06,000
This is a longer subtitle line
that spans two lines
"""


class SrtTests(unittest.TestCase):
    def test_parse(self):
        cues = parse_srt_text(SAMPLE)
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0].text, "Hello world")
        self.assertAlmostEqual(cues[1].start, 2.5)
        self.assertEqual(cues[1].text, "This is a longer subtitle line that spans two lines")

    def test_parse_handles_crlf_and_dots(self):
        cues = parse_srt_text(SAMPLE.replace("\n", "\r\n").replace(",", "."))
        self.assertEqual(len(cues), 2)

    def test_active_cue_end_is_exclusive(self):
        cues = parse_srt_text(SAMPLE)
        self.assertEqual(active_cue(cues, 1.0).text, "Hello world")
        self.assertTrue(active_cue(cues, 2.5).text.startswith("This is"))
        self.assertIsNone(active_cue(cues, 7.0))

    def test_split_cues_keeps_total_duration(self):
        cues = [Cue(0.0, 6.0, "one two three four five six seven")]
        out = split_cues(cues, 3)
        self.assertGreater(len(out), 1)
        self.assertAlmostEqual(out[0].start, 0.0)
        self.assertAlmostEqual(out[-1].end, 6.0)
        for a, b in zip(out, out[1:]):
            self.assertAlmostEqual(a.end, b.start)

    def test_split_disabled(self):
        cues = [Cue(0.0, 1.0, "a b c d")]
        self.assertEqual(split_cues(cues, 0), cues)


if __name__ == "__main__":
    unittest.main()
