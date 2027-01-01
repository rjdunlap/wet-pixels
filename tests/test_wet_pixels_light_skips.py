"""A light can be told which actors it casts no shadow of, so a fire does not shadow its own pit."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/pixel/scripts"))
from wet_pixels import stage


class LightSkips(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        Image.new("RGBA", (6, 8), (120, 150, 110, 255)).save(self.root / "post.png")

    def compile(self, name="stage", **light):
        plan = {"size": [96, 64], "horizon": 24, "actors": [{"name": "post", "source": "post.png"}],
                "lights": [{"name": "fire", **light}]}
        out = self.root / name
        stage.build(plan, out, root=self.root)
        return json.loads((out / "stage.json").read_text(encoding="utf-8"))

    def test_the_names_reach_the_recipe(self):
        self.assertEqual(self.compile(skips=["post"])["lights"][0]["skips"], ["post"])

    def test_a_light_without_them_compiles_as_before(self):
        self.assertNotIn("skips", self.compile()["lights"][0])

    def test_unknown_actors_are_refused(self):
        for bad in (["nobody"], "post", [3], ["ground"]):
            with self.assertRaisesRegex(ValueError, "skips"):
                self.compile(skips=bad)


if __name__ == "__main__":
    unittest.main()
