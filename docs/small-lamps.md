# Small lamps

Candles, neon tubes, shop windows, sparks and spells need more lights than the eight a stage
carries. Small lamps are a second set of up to 32. They light floors, walls and sprites through
the same normals as the other lamps, so rounded art turns toward them. They are off unless a
plan or a game asks for them, and a stage without them renders as it did before.

## In a plan

Use `small_lamps` for lights that stay where they are.

```json
{
  "small_lamps": [
    {"at": [40, 146], "height": 5, "color": "#ff9a3c", "radius": 30, "power": 2.6, "flicker": 0.45},
    {"at": [120, 114], "height": 40, "color": "#46e8ff", "radius": 56, "power": 1.7}
  ]
}
```

| Key | Meaning | Default |
|---|---|---|
| `at` | `[x, y]` ground contact in screen pixels, as for an actor | middle of the floor |
| `height` | pixels above that contact | 8 |
| `color` | `#rrggbb` | `#ffeac0` |
| `radius` | reach in pixels | 40 |
| `power` | brightness, 0 to 48, on the same scale as `lights` | 1 |
| `flicker` | 0 is steady, 1 can dip to dark | 0 |
| `seed` | which flicker pattern | its place in the list |

## From a game

```gdscript
stage.set_small_lamps([
    {"at": spark.pos, "height": 10.0, "color": Color("ffa040"), "radius": 44.0, "power": 1.4},
])
```

`at` is a `Vector2` and `color` a `Color`. Each call replaces the lamps from the previous call,
so pass the whole list every tick while they move, and `[]` to put them out. Plan lamps stay and
count towards the 32. The call returns how many entries it took, in order, so list the important
ones first. Give a moving lamp that flickers its own `seed`, or its pattern changes when its place
in the list does. With `defer_updates` on, the lamps appear at the next tick or
`wet_pixels_seek()`, like other edits.

## What they leave out

Small lamps cast no shadows, draw no halo and send no bounced light. A shadow-casting lamp traces
a ray for every pixel it reaches. A small lamp only measures distance and facing. On a wet floor
with `reflections` on they still leave a ribbon, which is not blocked by what stands in front.
Draw the flame, tube or spark itself as art with an emitting `response`, or with your own effect.
`set_surface_light(id, emission, lamps)` scales how much a surface receives from them, as it does
for other lamps. A `distant` backdrop receives none.

## Cost

`python tools/verify_small_lamps.py` checks and times them. On a 480 × 270 wet side view drawn in
software (llvmpipe, no GPU) the median frame took about 17 ms with none, 19.5 ms with 8 and 24 ms
with 32. A GPU has not been measured.
