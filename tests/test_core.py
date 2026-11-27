import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from viral_clip_editor.core.layers import (layer_active, new_image_layer, new_text_layer,
                                           normalize_layer)
from viral_clip_editor.core.presets import load_preset, save_preset
from viral_clip_editor.core.render import render_text_layer, should_reframe
from viral_clip_editor.settings import Settings


class CoreTests(unittest.TestCase):
    def test_subtitle_is_centered_on_xy(self):
        layer = new_text_layer("subtitle")
        r = render_text_layer(layer, 1, "Centered subtitle text")
        bx, by, bw, bh = r.box
        self.assertAlmostEqual(bx + bw / 2, layer["x"], delta=1.5)
        self.assertAlmostEqual(by + bh / 2, layer["y"], delta=1.5)

    def test_empty_text_renders_nothing(self):
        self.assertIsNone(render_text_layer(new_text_layer("text") | {"text": "  "}, 1))

    def test_should_reframe(self):
        self.assertFalse(should_reframe("auto", 1080, 1920))
        self.assertTrue(should_reframe("auto", 1920, 1080))
        self.assertTrue(should_reframe("always", 1080, 1920))
        self.assertFalse(should_reframe("never", 1920, 1080))

    def test_layer_timing(self):
        layer = new_text_layer("text")
        layer.update(start=2.0, end=5.0)
        self.assertFalse(layer_active(layer, 1.0))
        self.assertTrue(layer_active(layer, 3.0))
        self.assertFalse(layer_active(layer, 5.0))
        layer.update(visible=False)
        self.assertFalse(layer_active(layer, 3.0))

    def test_preset_roundtrip_and_v1_upgrade(self):
        with tempfile.TemporaryDirectory() as td:
            img = Path(td) / "logo.png"
            Image.new("RGBA", (40, 20), (255, 0, 0, 255)).save(img)
            logo = new_image_layer("logo", str(img), 80)
            self.assertEqual(logo["height"], 40)
            path = Path(td) / "p.json"
            save_preset(path, [logo, new_text_layer("hook")], "never")
            loaded = load_preset(path)
            self.assertEqual(loaded.reframe, "never")
            self.assertEqual([l["type"] for l in loaded.layers], ["logo", "hook"])

            # a v1 preset (minimal keys) must still load with defaults filled in
            v1 = {"layers": [{"type": "subtitle", "x": 135, "y": 420, "size": 24,
                              "color": "#FFFF00", "stroke": 2, "stroke_color": "#000000"}]}
            (Path(td) / "v1.json").write_text(json.dumps(v1), encoding="utf-8")
            sub = load_preset(Path(td) / "v1.json").layers[0]
            self.assertEqual(sub["y"], 420)
            self.assertIn("opacity", sub)

    def test_normalize_rejects_unknown(self):
        self.assertIsNone(normalize_layer({"type": "nope"}))

    def test_settings_merge_and_dotted_access(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.json"
            p.write_text(json.dumps({"ai": {"provider": "gemini"}}), encoding="utf-8")
            s = Settings(p)
            self.assertEqual(s.get("ai.provider"), "gemini")
            self.assertEqual(s.get("ai.ollama.model"), "llama3.2:3b")  # default kept
            s.set("ai.openai.model", "x")
            s.save()
            self.assertEqual(Settings(p).get("ai.openai.model"), "x")


if __name__ == "__main__":
    unittest.main()
