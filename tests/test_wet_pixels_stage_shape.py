"""Rounded normals, ground shadows and the surface limit."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/pixel/scripts"))
from wet_pixels import stage, stage_shape


def sprite(size, *boxes, ellipse=False):
    image = Image.new("RGBA", size)
    draw = ImageDraw.Draw(image)
    for box in boxes:
        (draw.ellipse if ellipse else draw.rectangle)(box, fill=(120, 150, 110, 255))
    return image


def shaped(image, amount=1.0):
    return stage_shape.normals(image, image.getchannel("A"), amount)


class Normals(unittest.TestCase):
    def test_a_ball_faces_out_on_every_side(self):
        out = shaped(sprite((32, 32), (2, 2, 29, 29), ellipse=True))
        left, right = out.getpixel((5, 16)), out.getpixel((26, 16))
        top, bottom = out.getpixel((16, 5)), out.getpixel((16, 26))
        self.assertLess(left[0], 100)
        self.assertGreater(right[0], 156)
        self.assertGreater(top[1], 156)
        self.assertLess(bottom[1], 100)
        for channel in out.getpixel((16, 16))[:2]:
            self.assertAlmostEqual(channel, 128, delta=2)

    def test_transparent_pixels_stay_flat(self):
        out = shaped(sprite((32, 32), (8, 8, 23, 23)))
        self.assertEqual(out.getpixel((0, 0)), (128, 128, 255))
        empty = Image.new("RGBA", (8, 8))
        self.assertEqual(shaped(empty).getcolors(), [(64, (128, 128, 255))])

    def test_a_trunk_is_rounded_apart_from_its_crown(self):
        tree = sprite((40, 48), (2, 2, 37, 27), (16, 28, 23, 46))
        crown, stem = stage_shape._masses(tree.getchannel("A"))
        self.assertEqual(crown.getbbox(), (2, 2, 38, 28))
        self.assertEqual(stem.getbbox(), (16, 28, 24, 47))
        block = sprite((40, 48), (2, 2, 37, 46))
        self.assertEqual(len(stage_shape._masses(block.getchannel("A"))), 1)

    def test_strength_scales_the_tilt(self):
        ball = sprite((32, 32), (2, 2, 29, 29), ellipse=True)
        full, half, none = (abs(shaped(ball, k).getpixel((4, 16))[0] - 128) for k in (1, 0.4, 0))
        self.assertGreater(full, half)
        self.assertGreater(half, none)
        self.assertLessEqual(none, 1)


class ShapedStage(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        sprite((16, 16), (2, 2, 13, 13), ellipse=True).save(self.root / "rock.png")

    def compile(self, name="stage", actors=None, **plan):
        actors = [{"name": "rock", "source": "rock.png"}] if actors is None else actors
        plan = {"size": [96, 64], "horizon": 8, "actors": actors, **plan}
        out = self.root / name
        stage.build(plan, out, root=self.root)
        return json.loads((out / "stage.json").read_text(encoding="utf-8")), {
            p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()
        }

    def rocks(self, count):
        return [{"name": f"rock-{i}", "source": "rock.png", "at": [8 + i, 20 + i % 40]} for i in range(count)]

    def test_switched_off_options_change_nothing(self):
        plain, files = self.compile("plain")
        actor = {"name": "rock", "source": "rock.png", "shape": False, "ground_shadow": False}
        off, same = self.compile("off", [actor], shape=False, ground_shadow=False)
        self.assertEqual(plain, off)
        self.assertEqual(files, same)
        self.assertNotIn("grounding", json.dumps(plain))

    def test_plan_defaults_reach_actors_and_actors_can_opt_out(self):
        actors = [
            {"name": "rock", "source": "rock.png"},
            {"name": "ghost", "source": "rock.png", "at": [70, 40], "ground_shadow": False},
            {"name": "soft", "source": "rock.png", "at": [30, 40], "ground_shadow": {"strength": 0.3, "spread": 2}},
        ]
        scene, _ = self.compile(actors=actors, shape=True, ground_shadow=True)
        by = {face["name"]: face for face in scene["surfaces"] if "name" in face}
        self.assertEqual(by["rock"]["grounding"][:3], [0.55, 3, 8])
        self.assertNotIn("grounding", by["ghost"])
        self.assertEqual(by["soft"]["grounding"][:3], [0.3, 2, 8])

    def test_shape_changes_the_normal_page(self):
        _, flat = self.compile("flat")
        _, round_ = self.compile("round", shape=True)
        changed = [p for p in flat if flat[p] != round_.get(p)]
        self.assertEqual([p.name for p in changed], ["slope.png"])

    def test_invalid_values_are_named(self):
        for key, value in (
            ("shape", 2),
            ("shape", "round"),
            ("ground_shadow", 1),
            ("ground_shadow", {"blur": 2}),
            ("ground_shadow", {"spread": 9}),
            ("ground_shadow", {"base": 0}),
        ):
            with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                self.compile(actors=[{"name": "rock", "source": "rock.png", key: value}])
        with self.assertRaisesRegex(ValueError, "shape or relief"):
            self.compile(actors=[{"name": "rock", "source": "rock.png", "shape": True, "relief": 0.5}])

    def test_fifty_surfaces_fit_and_one_more_is_refused(self):
        scene, _ = self.compile("full", self.rocks(48))
        self.assertEqual(len(scene["surfaces"]), 50)
        with self.assertRaisesRegex(ValueError, "50"):
            self.compile("over", self.rocks(49))


if __name__ == "__main__":
    unittest.main()
