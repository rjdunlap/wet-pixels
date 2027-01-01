#!/usr/bin/env python3
"""Check and time the small lamps in a running stage. Needs Godot 4.8."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/pixel/scripts"))
from wet_pixels import godot, stage  # noqa: E402

PROBE = """extends SceneTree
const COUNTS = [0, 8, 32]
var stage: Node
var failures: Array[String] = []

func _initialize() -> void:
    _run.call_deferred()

func frame(ms: int) -> Image:
    stage.wet_pixels_seek(ms)
    RenderingServer.force_draw(false)
    return root.get_texture().get_image()

func frame_now() -> Image:
    RenderingServer.force_draw(false)
    return root.get_texture().get_image()

func expect(ok: bool, what: String) -> void:
    if not ok: failures.append(what)

func lamps(n: int) -> Array:
    var out := []
    for i in n:
        out.append({"at": Vector2(20 + (i * 37) % 440, 130 + (i * 23) % 130), "height": 10.,
            "color": Color.from_hsv(fmod(i * .13, 1.), .6, 1.), "radius": 60., "power": 1.5,
            "flicker": .4, "seed": i})
    return out

func _run() -> void:
    root.size = Vector2i(480, 270)
    stage = load("res://stage.tscn").instantiate()
    stage.interactive = false
    root.add_child(stage)
    stage.set_process(false)
    await process_frame
    frame(500)
    var dark := frame(500).get_data()
    expect(stage.set_small_lamps(lamps(40)) == 32, "forty lamps must be cut to thirty-two")
    var lit := frame(500).get_data()
    expect(lit != dark, "lamps must change the picture")
    frame(900)
    expect(frame(500).get_data() == lit, "a seek must repeat the flicker")
    var saved: Dictionary = stage.save_state()
    stage.set_small_lamps([])
    expect(frame(500).get_data() == dark, "no lamps must match the untouched stage")
    expect(not stage.save_state().overrides.has("small_lamps"), "unused stages keep the old save shape")
    expect(stage.load_state(saved), "a saved state with lamps must load")
    expect(frame(500).get_data() == lit, "loading must restore the lamps")
    stage.set_small_lamps([{"at": Vector2(240, 200), "radius": NAN}, "junk", {}])
    expect(frame(500).get_data() == dark, "bad entries must be skipped")
    stage.set_small_lamps([])
    stage.journal = true
    frame(2000)
    stage.advance(.2)
    stage.set_small_lamps(lamps(8))
    stage.advance(.2)
    var then := frame_now().get_data()
    var at: float = stage.save_state().ms
    stage.advance(.2)
    stage.set_small_lamps([])
    stage.advance(.2)
    expect(stage.seek_live(at), "the journal must seek back")
    expect(frame_now().get_data() == then, "rewinding must restore the lamps")
    stage.journal = false
    var times := {}
    for n in COUNTS:
        stage.set_small_lamps(lamps(n))
        var samples := []
        for i in @FRAMES@ + 5:
            var start := Time.get_ticks_usec()
            frame(1000 + i * 16)
            if i >= 5: samples.append((Time.get_ticks_usec() - start) / 1000.)
        samples.sort()
        times[str(n)] = samples[samples.size() / 2]
    var report := {"median_frame_ms": times, "failures": failures,
        "adapter": RenderingServer.get_video_adapter_name()}
    var file := FileAccess.open("res://report.json", FileAccess.WRITE)
    file.store_string(JSON.stringify(report))
    file.close()
    quit(0 if failures.is_empty() else 1)
"""


def fixture(root):
    """A side view with a wall, a wet floor and a row of rounded posts."""
    post = Image.new("RGBA", (16, 40))
    ImageDraw.Draw(post).rounded_rectangle((1, 0, 14, 39), 6, fill=(120, 130, 140, 255))
    post.save(root / "post.png")
    return {
        "size": [480, 270],
        "horizon": 120,
        "shape": True,
        "actors": [
            {"name": f"post-{i}", "source": "post.png", "at": [40 + 40 * i, 170 + 20 * (i % 3)]}
            for i in range(11)
        ],
        "lights": [{"at": [380, 200], "height": 90, "range": 300, "power": 0.6, "color": "#6a88c8"}],
        "hour": 23,
        "rain": 0.4,
        "wet": 1,
        "bounce": 0,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", dest="executable", help="Godot 4.8 stable executable")
    parser.add_argument("--frames", type=int, default=40, help="Timed frames at each lamp count")
    args = parser.parse_args(argv)
    executable = godot._engine(args.executable, dict(os.environ))
    with TemporaryDirectory() as work:
        root = Path(work).resolve()
        # One plan lamp makes the build take the current runtime. Its power is zero.
        plan = {**fixture(root), "small_lamps": [{"power": 0}]}
        project = root / "room"
        stage.build(plan, project, root=root)
        text = (project / "stage.tscn").read_text(encoding="utf-8")
        head, recipe = text.split("\nrecipe = ", 1)
        recipe = json.loads(recipe)
        del recipe["small_lamps"]
        (project / "stage.tscn").write_text(head + "\nrecipe = " + json.dumps(recipe) + "\n", encoding="utf-8")
        (project / "probe.gd").write_text(PROBE.replace("@FRAMES@", str(args.frames)), encoding="utf-8")
        run = [str(executable), "--path", str(project), "--audio-driver", "Dummy"]
        subprocess.run([*run, "--headless", "--import"], check=True, capture_output=True)
        done = subprocess.run([*run, "--script", "res://probe.gd"], capture_output=True, text=True)
        report = project / "report.json"
        if not report.is_file():
            raise SystemExit(done.stdout + done.stderr)
        print(report.read_text(encoding="utf-8"))
        return done.returncode


if __name__ == "__main__":
    sys.exit(main())
