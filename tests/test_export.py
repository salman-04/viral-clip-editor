import tempfile
import unittest

from viral_clip_editor.core.exporter import (ExportOptions, build_filter_complex, build_overlays,
                                             encoder_args)
from viral_clip_editor.core.layers import new_text_layer
from viral_clip_editor.core.srt import Cue


class ExportTests(unittest.TestCase):
    def test_filter_locks_timeline_and_enables(self):
        fc = build_filter_complex(
            [{"path": "a.png", "x": 1, "y": 2, "start": None, "end": None},
             {"path": "b.png", "x": 3, "y": 4, "start": 1.0, "end": 2.5}],
            reframe=True, fps_expr="30000/1001")
        self.assertIn("fps=30000/1001,setpts=PTS-STARTPTS", fc)
        self.assertIn("gblur", fc)
        self.assertIn("enable='gte(t,1.000)*lt(t,2.500)'", fc)
        self.assertTrue(fc.endswith("[out]"))

    def test_filter_without_reframe(self):
        fc = build_filter_complex([], reframe=False)
        self.assertNotIn("gblur", fc)
        self.assertIn("crop=1080:1920", fc)

    def test_subtitle_cues_become_timed_overlays(self):
        layer = new_text_layer("subtitle")
        with tempfile.TemporaryDirectory() as td:
            ov = build_overlays([layer], [Cue(0.0, 1.0, "hello there"), Cue(1.0, 2.0, "second one")], td)
        self.assertEqual(len(ov), 2)
        self.assertEqual(ov[0]["end"], 1.0)
        self.assertEqual(ov[1]["start"], 1.0)

    def test_hidden_layers_are_skipped(self):
        layer = new_text_layer("hook")
        layer["visible"] = False
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(build_overlays([layer], [], td), [])

    def test_encoder_args(self):
        self.assertIn("libx264", encoder_args(ExportOptions()))
        self.assertIn("h264_nvenc", encoder_args(ExportOptions(encoder="h264_nvenc")))


if __name__ == "__main__":
    unittest.main()
