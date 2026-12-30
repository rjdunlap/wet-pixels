#!/usr/bin/env python3
"""Check fabric, wind, sockets and shelter in a clean, headless Godot project."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from PIL import Image, ImageStat

if __package__:
    from .verify_light import SCENE, check, program_directory, read_frames, same
else:
    from verify_light import SCENE, check, program_directory, read_frames, same

ROOT = Path(__file__).resolve().parents[1]
TIMES = [0, 130, 800, 1300, 2250, 3420, 4020, 4910, 6423, 8200, 9600, 0, 3420, 130]

GRAPHICS = (*range(14), 1, 0)
METER = """extends Node3D
const VIEWS = ["lit", "weather", "bounce", "reflection", "paint", "normals", "shadow"]
@onready var stage = $Stage

func _ready() -> void:
    stage.set_process(false)
    stage.defer_updates = true
    stage.set_weather({"rain":0., "wet":1., "wind":0., "mist":0.})
    stage.set_hour(12.)
    stage.set_fabric_wetness("silk",0.)

func wet_pixels_seek(i: int) -> void:
    stage.view = VIEWS[i >> 1]
    stage.set_fabric_wetness("coat", float(i & 1))
    stage.wet_pixels_seek(0)
"""

# Check the actual state passed to both illumination stages. No display driver
# or screenshot is required. The table coordinates are part of the stage ABI.
PROBE = """extends SceneTree

var stage
var report := {}

func _initialize():
    run.call_deferred()

func inspect_at(ms: int) -> Dictionary:
    stage.wet_pixels_seek(ms)
    var data: Image = stage._table
    var silk := data.get_pixel(0,5)
    var face := data.get_pixel(1,5)
    var frame := data.get_pixel(2,5)
    var loss := 0.
    var start := 60
    for row in range(start, start+int(data.get_pixel(0,59).r)):
        if int(data.get_pixel(0,row).a) == 4:
            loss += data.get_pixel(1,row).g
    var result := {"ms":ms, "pose":[frame.r,frame.g], "placed":[silk.r,silk.g,silk.b,face.b],
        "reflectance":loss, "wind":data.get_pixel(2,58).b}
    for name in ["coat", "silk", "covered", "gap"]:
        var wet: Vector2 = stage.fabric_wetness(name)
        result[name] = [wet.x,wet.y]
    return result

func key(code: Key) -> void:
    var event := InputEventKey.new()
    event.keycode = code
    event.pressed = true
    stage._unhandled_input(event)

func run():
    stage = load("res://stage.tscn").instantiate()
    stage.process_mode = Node.PROCESS_MODE_DISABLED
    root.add_child(stage)
    stage.defer_updates = true
    var args := OS.get_cmdline_user_args()
    var planned := []
    for t in JSON.parse_string(args[0]): planned.append(inspect_at(int(t)))
    report.plan = planned
    inspect_at(0)
    stage.set_weather({"rain":1., "wind":0., "wet":0.})
    report.onset = inspect_at(150)
    report.after = inspect_at(3000)
    stage.set_weather({"rain":0., "wet":1.})
    report.released = inspect_at(3000)
    report.drying = inspect_at(3550)
    report.dry = inspect_at(12000)
    stage.set_weather({"rain":1., "wind":1.})
    report.slant = inspect_at(16400)
    stage.set_weather({"rain":0., "wind":0.}, 3.)
    report.ramp = inspect_at(17567)
    inspect_at(16400)
    for t in range(16400,17567,27): inspect_at(t)
    report.stepped = inspect_at(17567)
    stage.set_weather({})
    report.restored = inspect_at(3420)
    stage.set_fabric_wetness("coat",0.)
    stage.set_fabric_wetness("silk",0.)
    report.clamped = inspect_at(3420)
    stage.set_fabric_wetness("coat",-1.)
    stage.set_fabric_wetness("silk",-1.)
    stage.set_relative_wind("silk",-1.)
    report.local = inspect_at(3420)
    stage.set_relative_wind("silk",0.)
    stage.flip_actor("coat",true)
    stage.place_actor("coat",Vector2i(44,46),3)
    report.moved = inspect_at(3420)
    stage.set_weather({"rain":1.,"wind":0.})
    stage.place_actor("coat",Vector2i(72,46))
    report.entry = inspect_at(3420)
    report.sheltered = inspect_at(13320)
    stage.place_actor("coat",Vector2i(44,46))
    report.exit = inspect_at(13320)
    report.wet_again = inspect_at(16620)
    key(KEY_W)
    report.compare = inspect_at(16620)
    key(KEY_W)
    report.unmuted = inspect_at(16620)
    report.controls = []
    for t in [18420,20220,22020]:
        key(KEY_B)
        report.controls.append(inspect_at(t))
    key(KEY_0)
    report.reset = inspect_at(0)
    stage.set_weather({"wind":.7, "rain":0.})
    report.midpoint = inspect_at(7000)
    var file := FileAccess.open(args[1],FileAccess.WRITE)
    file.store_string(JSON.stringify(report,"  ",true,true))
    file.close()
    quit()
"""


def fixture(root, drawing):
    coat = drawing(12, 18, count=2, pivot=(6, 18), ms=120)
    upper = coat.add_layer("guard")
    for i, frame in enumerate(coat.frames):
        coat.layers[0].images[i].paste((71, 166, 152, 255), (1, 0, 11, 18))
        upper.images[i].paste((245, 204, 76, 255), (2, 8, 11, 10))
        frame.sockets["knot"] = (2 + 2 * i, 3 + i)
    coat.save(root / "coat")
    strip = Image.new("RGBA", (16, 48))
    for group in range(6):
        for phase in range(2):
            x, y = 8 * phase, 8 * group
            strip.paste((225, 58, 61, 255), (x, y, x + 3 + group, y + 7 - group - phase))
    strip.save(root / "band.png")
    roof = Image.new("RGBA", (16, 1))
    roof.paste((60, 75, 96, 255), (0, 0, 8, 1))
    roof.save(root / "roof.png")
    return {
        "size": [96, 60],
        "horizon": 24,
        "wet": 0.95,
        "actors": [
            {"name": "coat", "source": "coat", "at": [32, 46], "fabric": {"layers": ["ink"]}},
            {
                "name": "silk",
                "source": "band.png",
                "cell": [8, 8],
                "pivot": [1, 1],
                "ms": 100,
                "wind": {"phases": 2},
                "fabric": True,
                "attach": {"actor": "coat", "socket": "knot"},
            },
            {"name": "covered", "source": "coat", "at": [72, 46], "fabric": True},
            {"name": "gap", "source": "coat", "at": [80, 46], "fabric": True},
        ],
        "platforms": [{"at": [76, 50], "size": [16, 24, 12], "top": "roof.png"}],
        "lights": [{"at": [50, 52], "height": 26, "power": 2.5, "range": 52, "color": "#ffd197"}],
        "environment": {"bounces": 2},
        "cycle_ms": 9600,
        "keys": [
            {"ms": 0, "rain": 0, "wind": 0},
            {"ms": 1200, "rain": 1, "wind": -1},
            {"ms": 2640, "rain": 1, "wind": 1},
            {"ms": 3600, "rain": 1, "wind": 0.9},
            {"ms": 4400, "rain": 0, "wind": 0},
            {"ms": 9100, "rain": 0, "wind": 0},
        ],
    }


def verify(report, scene, preview, motion):
    data = report["plan"]
    check([s["ms"] for s in data] == TIMES, "Missing or out-of-order state")
    by_time = {s["ms"]: s for s in data}
    check(all(by_time[s["ms"]] == s for s in data), "Reordered seek changed a frame")
    check({**by_time[9600], "ms": 0} == by_time[0], "Weather or pose jumped on the loop")
    for sample in data:
        t = sample["ms"]
        coat, silk = scene["surfaces"][4:6]
        start, flip = motion.wind_pose(scene, silk, t)
        cel = preview._cel(silk, t, start)
        check(cel["uv"] == sample["pose"], f"Wrong wind pose at {t} ms")
        placed = {}
        motion.placement(coat, preview._cel(coat, t), placed)
        x, z, lift, facing = motion.placement(silk, cel, placed, flip)
        check([x, z, lift, -1 if facing else 1] == sample["placed"], f"Socket slipped at {t} ms")
    check(max(report["onset"]["coat"]) < 0.4, "Clothing soaked instantly")
    check(min(report["after"]["coat"]) > 0.8, "Sustained rain did not soak both layers")
    check(max(report["after"]["covered"]) == 0.0, "Rain passed through solid roof")
    check(min(report["after"]["gap"]) > 0.8, "Opening in the roof blocked rain")
    check(min(report["slant"]["covered"]) > 0.8, "Sideways rain never reached the sheltered coat")
    check(max(report["slant"]["gap"]) == 0.0, "Wind failed to carry the roof shadow across the gap")
    check(report["ramp"] == report["stepped"], "Exposure depends on the number of frames in a gust")
    check(0.0 < report["ramp"]["covered"][0] < 1.0, "Sheltered drying did not follow the wind ramp")
    check(report["released"]["coat"] == report["after"]["coat"], "Clearing rain removed stored water")
    check(report["drying"]["coat"][0] < report["drying"]["coat"][1], "Inner folds dried first")
    check(max(report["dry"]["coat"]) < 0.01, "Wet ground soaked dry clothing")
    check(report["restored"] == by_time[3420], "The weather plan did not return")
    check(report["clamped"]["reflectance"] > report["restored"]["reflectance"], "Dye did not affect bounce")
    check(report["clamped"]["pose"] != report["restored"]["pose"], "Wet fabric did not lose lift")
    check(report["local"]["pose"] != report["restored"]["pose"], "Local wind did not affect the silk")
    check(report["local"]["wind"] == report["restored"]["wind"], "Local wind changed the world")
    # At 3420 ms the first pose is active. Its knot is four pixels left
    # of the pivot, so the mirrored knot should be at x=48, y=28.
    x, z, lift, sign = report["moved"]["placed"]
    check(
        [x + (1 if sign > 0 else 7), z - lift - 7] == [48, 28], "Flipped, elevated parent lost its socket"
    )
    check(report["entry"]["coat"] == report["moved"]["coat"], "Shelter instantly dried a wet coat")
    check(max(report["sheltered"]["coat"]) < 0.01, "Covered coat failed to dry")
    check(report["exit"]["coat"] == report["sheltered"]["coat"], "Leaving shelter soaked the coat")
    check(min(report["wet_again"]["coat"]) > 0.8, "Coat stayed dry outside")
    check(report["compare"]["coat"] == [0, 0], "Dry comparison left the dye active")
    check(report["unmuted"] == report["wet_again"], "Dry comparison discarded water")
    check([s["wind"] for s in report["controls"]] == [0, -0.75, 0.75], "Wind presets failed")
    check(report["reset"] == by_time[0], "Reset left stale actor or weather settings")
    # 0.7 puts the six-group strip exactly halfway between rows 3 and 4.
    higher = preview._cel(silk, 7000, 4 * silk["wind"]["phases"])
    check(report["midpoint"]["pose"] == higher["uv"], "Wind rounded down at a half step")
    for step in ("entry", "sheltered", "exit", "wet_again"):
        check(report[step]["coat"] == report[step]["silk"], f"Scarf lost the wearer's shelter at {step}")


def verify_graphics(shots):
    frames = read_frames(shots, GRAPHICS, size=(96, 60))
    for k, view in [(8, "Paint"), (10, "Normals"), (12, "Shadow")]:
        same(frames[k], frames[k + 1], f"{view} changed with moisture")
    guard = (28, 36, 37, 38)
    cloth = (30, 31, 36, 35)
    ground = (24, 46, 43, 60)
    same(frames[2].crop(guard), frames[3].crop(guard), "Cloth selection spilled onto the guard")
    check(frames[2].getpixel((32, 32))[2] < 2, "Wet ground soaked the dry cloth")
    check(frames[3].getpixel((32, 32))[2] >= 253, "Wetness missing in weather view")
    check(frames[3].getpixel((32, 28))[1] > frames[3].getpixel((32, 32))[1], "No sheen on the upper edge")
    readings = {}
    for view, index, box in [("coat", 0, cloth), ("bounce", 4, ground), ("reflection", 6, ground)]:
        dry, wet = (ImageStat.Stat(frames[i].crop(box)).mean for i in (index, index + 1))
        readings[view] = {"box": box, "dry": dry, "wet": wet}
        check(dry[1] - wet[1] > 5, f"Saturated dye did not reduce green in {view}")
    return readings


def run(args):
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    result = {"seeks": TIMES, "headless": not args.graphics}
    with TemporaryDirectory() as work:
        scratch = Path(work).resolve()
        sys.path.insert(0, str(program_directory(args.program.resolve(), scratch)))
        from wet_pixels import Drawing, godot, stage, stage_motion, stage_preview
        from wet_pixels.install import install

        project = scratch / "room"
        stage.build(fixture(scratch, Drawing), project, root=scratch)
        install(project)
        scene = json.loads((project / "stage.json").read_text(encoding="utf-8"))
        if args.graphics:
            (project / "meter.gd").write_text(METER, encoding="utf-8")
            (project / "meter.tscn").write_text(SCENE, encoding="utf-8")
        script = scratch / "probe.gd"
        script.write_text(PROBE, encoding="utf-8")
        env = godot._isolated(scratch / "profile")
        cmd = [godot._engine(args.bin, env), "--headless", "--path", project]
        data = out / "states.json"
        for label, flags in [
            ("import", ["--import"]),
            ("probe", ["--quit-after", "30", "--script", script, "--", json.dumps(TIMES), data]),
        ]:
            log = godot._run([*cmd, *flags], env)
            (out / (label + ".log")).write_text(log, encoding="utf-8")
            godot._errors(log)
        verify(json.loads(data.read_text(encoding="utf-8")), scene, stage_preview, stage_motion)
        if args.graphics:
            shots = out / "shots"
            capture = godot.capture(project, shots, scene="meter.tscn", times=GRAPHICS, executable=args.bin)
            result["samples"] = verify_graphics(shots)
            result.update({k: capture[k] for k in ("engine", "renderer", "gpu")})
    result["passed"] = True
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Fabric, shelter, wind and attachment checks passed in {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", type=Path, default=ROOT)
    parser.add_argument("--bin")
    parser.add_argument(
        "--graphics", action="store_true", help="Also check sixteen tiny views on a graphics device"
    )
    parser.add_argument("-o", "--out", type=Path, required=True)
    try:
        run(parser.parse_args())
    except (OSError, ValueError, RuntimeError, ImportError, BadZipFile) as error:
        parser.exit(1, f"{error}\n")
