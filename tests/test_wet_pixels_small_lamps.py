"""Small unshadowed lamps: plan entries, their limit, and stages that use none."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/pixel/scripts"))
from wet_pixels import stage, values


class SmallLamps(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        Image.new("RGBA", (6, 8), (120, 150, 110, 255)).save(self.root / "post.png")

    def compile(self, name="stage", **plan):
        plan = {"size": [96, 64], "horizon": 24, "actors": [{"name": "post", "source": "post.png"}], **plan}
        out = self.root / name
        stage.build(plan, out, root=self.root)
        text = (out / "stage.tscn").read_text(encoding="utf-8")
        return json.loads((out / "stage.json").read_text(encoding="utf-8")), text

    def test_a_stage_without_them_compiles_as_before(self):
        plain, scene = self.compile("plain")
        empty, same = self.compile("empty", small_lamps=[])
        self.assertEqual(plain, empty)
        self.assertEqual(scene, same)
        self.assertNotIn("small_lamps", scene)

    def test_defaults_and_settings_reach_the_recipe(self):
        lamps = [{}, {"at": [10, 40], "height": 3, "color": "#ff8000", "radius": 20,
                      "power": 2, "flicker": 0.5, "seed": 7}]
        scene, text = self.compile(small_lamps=lamps)
        first, second = scene["small_lamps"]
        self.assertEqual([first["radius"], first["power"], first["flicker"]], [40, 1, 0])
        self.assertEqual(second["color"], [255, 128, 0])
        self.assertEqual(second["seed"], 7)
        recipe = json.loads(text.split("\nrecipe = ", 1)[1])
        self.assertEqual(recipe["small_lamps"], scene["small_lamps"])

    def test_the_preview_viewer_gets_a_runtime_that_knows_them(self):
        self.compile("lit", small_lamps=[{}])
        runtime = self.root / "lit/addons/wet_pixels/stage.gd"
        self.assertIn("func set_small_lamps", runtime.read_text(encoding="utf-8"))

    def test_thirty_two_fit_apart_from_the_eight_lights(self):
        lights = [{"name": f"l{i}"} for i in range(8)]
        scene, _ = self.compile("full", lights=lights, small_lamps=[{}] * 32)
        self.assertEqual((len(scene["lights"]), len(scene["small_lamps"])), (8, 32))
        with self.assertRaisesRegex(ValueError, "32 small lamps"):
            self.compile("over", small_lamps=[{}] * 33)

    def test_unknown_keys_and_bad_values_are_refused(self):
        for bad in ({"range": 4}, {"flicker": 2}, {"radius": 0}, {"power": -1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.compile(small_lamps=[bad])

    def test_the_lamps_off_check_puts_them_out_too(self):
        spec = values.condition({"lights": [{}], "small_lamps": [{}]}, None, "lamps-off")
        self.assertEqual(spec["lights"], [])
        self.assertNotIn("small_lamps", spec)


if __name__ == "__main__":
    unittest.main()
