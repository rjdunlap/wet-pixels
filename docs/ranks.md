# Depth ranks

Depth ranks let compatible actors share a lighting surface. They are opt-in per stage with
`"ranks": true`. The default leaves actors on separate surfaces. Each actor keeps its name and
its own pose and wind state.

## Try a small stage

Run this from the repository root with the project's Python environment. It creates a solid test
drawing, a plan and compiled data in a new directory. No art is required.

```sh
PYTHONPATH=skills/pixel/scripts .venv/bin/python - <<'PY'
import json
from pathlib import Path
from wet_pixels import Drawing, stage

root = Path('build/ranks-example')
root.mkdir(parents=True, exist_ok=False)
drawing = Drawing(12, 16, pivot=(6, 16))
drawing.cel().image.paste((72, 140, 80, 255), (3, 2, 9, 16))
drawing.save(root / 'plant')
plan = {
    'size': [160, 96], 'horizon': 40, 'ranks': True,
    'actors': [
        {'name': 'left', 'source': 'plant', 'at': [48, 70]},
        {'name': 'right', 'source': 'plant', 'at': [58, 70]},
    ],
}
(root / 'room.json').write_text(json.dumps(plan, indent=2) + '\n')
report = stage.build(plan, root / 'compiled', root=root, godot=False)
print(report['ranks'])
PY
```

The report describes ranks, member actors, lighting surfaces, reserved spares, estimated
composition time and any hold adjustments. To make a viewable Godot project from the same plan,
use `pixel stage build/ranks-example/room.json -o build/ranks-example-view` with `pixel` installed.
Choose a fresh output directory.

## Grouping and limits

A rank member needs composed ink or a qualifying still drawing. A still needs one cel, binary
alpha, a cell at most 510 by 510 pixels, and no separate maps or relief. Animated composition
has its own eligibility rules described in [Layered motion and corrections](corrections.md).
Actors with `attach`, `drift`, `footsteps`, `fabric` or `drape` remain separate. An actor can
still have other actors attached to it. Set `"rank": false` on an actor that needs its own
surface, such as one your game frequently moves.

Members share depth, scale, shadow casting and `snow_catch`. At scales above one, their positions
must also align to the same scaled grid. Members paint in plan order, with later actors covering
earlier ones at equal depth. An intervening actor at the same depth can split a rank to preserve
that order. A gap over 64 pixels or a page size limit can also split a rank.

A stage with ranks supports up to 512 actors and 32 lighting surfaces, including the wall, floor, other
separate surfaces and reserved spares. A rank uses one lighting surface. Rank pages and spares
also share a pose page budget. Without ranks the limit is 50 surfaces. The build reports an error if these limits cannot accommodate the
stage.

Set `"rank_snap": 1` or `2` to group nearby depths. The default is `0`, and the maximum is `2`.
Snap shifts shading depth by at most that many rows while preserving each drawing's screen
position. Shadows and contact shade can shift, so inspect the result at native size.

## Motion and spare surfaces

The compiler estimates composition work against `"compose_budget_ms"`, which defaults to 2.0 ms
per 60 Hz frame. When the estimate exceeds the budget, it doubles the hold times of moving
wind tracks, starting with ranks furthest back, until the estimate fits. Drawn clips keep
their original holds. Raise the budget or opt them out if those alone exceed it. The report lists each
adjustment. Review the resulting rhythm by eye and adjust the plan or budget as needed. Treat
the estimate as a planning aid and measure the built stage.

`actor_pose()`, `play_actor()`, `pose_actor()` and `set_relative_wind()` retain their usual actor
IDs and requirements. Calling `place_actor()`, `flip_actor()` or `set_surface_light()` on a rank
member moves it to a spare surface. The default reservation is two, configurable with
`"spare_surfaces"`. Once spares are exhausted, these calls return `false` for a member that
needs separation and the runtime issues one warning. Reserve enough spares or use `"rank": false`
for actors that need independent changes.

## Verify and profile

Use Godot 4.8 stable and new output directories. Run the engine checks sequentially. Set
`WET_PIXELS_GODOT` to the executable if needed, or pass `--bin` to either command.

```sh
.venv/bin/python tools/verify_ranks.py --graphics -o build/ranks-verification
.venv/bin/python tools/bench_stage.py --ranks 120 -o build/ranks-benchmark
```

The verification checks rank redraw and runtime behavior, and `--graphics` compares rendered
frames. The benchmark uses a generated moving two-part fixture and writes timings, device details
and captures to its output directory. Assess the results on the intended machine. Target
integrated-laptop performance and human review of motion rhythm still need validation.
