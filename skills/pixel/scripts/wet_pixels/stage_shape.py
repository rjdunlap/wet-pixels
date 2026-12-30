"""Rounded normals and contact shadows for flat sprites. Both are opt-in, per actor or for a whole plan."""

from __future__ import annotations

from math import hypot, sqrt

from PIL import Image, ImageChops, ImageFilter

REACH = 14  # A form stops curving this many pixels in, so a wide canopy keeps a broad flat front.
HEIGHT = 15  # Grey levels per pixel of height. REACH * HEIGHT must stay below 256.
STEPS = 5  # Snap directions, so light falls in clean bands instead of soft gradients.
STEM = 0.5  # Rows at the foot narrower than this share of the widest row are a stem.


def _mean(image, mask, radius):
    """Blur inside the silhouette only, so transparent pixels never darken an edge."""
    blur = ImageFilter.GaussianBlur(radius)
    ink = ImageChops.multiply(image, mask).filter(blur).tobytes()
    cover = mask.filter(blur).tobytes()
    return [255 * v / c if c else 0 for v, c in zip(ink, cover, strict=True)]


def _masses(mask):
    """Separate a stem from what it carries. A round crown should not flow into its trunk."""
    w, h = mask.size
    solid = mask.tobytes()
    widths = [w - solid[y * w : (y + 1) * w].count(0) for y in range(h)]
    limit = STEM * max(widths)
    bottom = max(y for y in range(h) if widths[y])
    top = bottom
    while top >= 0 and 0 < widths[top] < limit:
        top -= 1
    top += 1
    if bottom - top < 3 or top == 0 or not widths[top - 1]:
        return [mask]
    crown, stem = Image.new("L", mask.size), Image.new("L", mask.size)
    crown.paste(mask.crop((0, 0, w, top)), (0, 0))
    stem.paste(mask.crop((0, top, w, h)), (0, top))
    return [crown, stem]


def _dome(part):
    """Distance from the edge, turned into the height of a rounded form."""
    w, h = part.size
    level = Image.new("L", (w + 2, h + 2))
    level.paste(part, (1, 1))
    depth = [0] * (level.width * level.height)
    plus = ImageFilter.Kernel((3, 3), (0, 1, 0, 1, 1, 1, 0, 1, 0), scale=5)
    for step in range(REACH):
        inside = level.tobytes()
        if not any(inside):
            break
        for i, v in enumerate(inside):
            if v:
                depth[i] += 1
        # Alternate a square and a plus. The result is close to a round distance.
        if step % 2:
            level = level.filter(ImageFilter.MinFilter(3))
        else:
            level = level.filter(plus).point(lambda v: 255 if v == 255 else 0)
            edge = Image.new("L", level.size)
            edge.paste(level.crop((1, 1, w + 1, h + 1)), (1, 1))
            level = edge
    top = max(depth)
    curve = [0] + [round(HEIGHT * top * sqrt(1 - (1 - d / top) ** 2)) for d in range(1, top + 1)]
    form = Image.frombytes("L", level.size, bytes(curve[d] for d in depth))
    return form.filter(ImageFilter.GaussianBlur(max(0.6, top * 0.22)))


def _gradient(field, size):
    """Signed slope per pixel in each axis, in units of 1/4 grey level."""
    kernels = ((-1, 0, 1, -2, 0, 2, -1, 0, 1), (-1, -2, -1, 0, 0, 0, 1, 2, 1))
    box = (1, 1, size[0] + 1, size[1] + 1)
    result = []
    for kernel in kernels:
        # Pillow applies kernels bottom to top. The second result grows towards the top edge.
        plane = field.filter(ImageFilter.Kernel((3, 3), kernel, scale=2, offset=128)).crop(box)
        result.append([(v - 128) / 4 for v in plane.tobytes()])
    return result


def normals(cel, mask, amount):
    """Return tangent normals for one cel, red to the right and green up, in the atlas encoding."""
    size = cel.size
    solid = mask.tobytes()
    nx, ny = [0.0] * len(solid), [0.0] * len(solid)
    if any(solid):
        light = cel.convert("RGB").convert("L")
        for part in _masses(mask):
            right, up = _gradient(_dome(part), size)
            for i, v in enumerate(part.tobytes()):
                if v:
                    # A form rises away from its edge. Its surface faces back towards that edge.
                    nx[i], ny[i] = -0.85 * right[i] / HEIGHT, -0.85 * up[i] / HEIGHT
        # The drawing's own clusters stand out a little. A lit leaf catches light before its gap.
        fine, broad = _mean(light, mask, 0.8), _mean(light, mask, 4)
        bump = bytes(
            round(min(255, max(0, 128 + a - b))) if m else 128
            for a, b, m in zip(fine, broad, solid, strict=True)
        )
        field = Image.new("L", (size[0] + 2, size[1] + 2), 128)
        field.paste(Image.frombytes("L", size, bump), (1, 1))
        right, up = _gradient(field, size)
        nx = [a - 0.036 * b for a, b in zip(nx, right, strict=True)]
        ny = [a - 0.036 * b for a, b in zip(ny, up, strict=True)]
    out = bytearray()
    for x, y, m in zip(nx, ny, solid, strict=True):
        if not m:
            out += b"\x80\x80\xff"
            continue
        x, y = x * amount, y * amount
        length = sqrt(1 + x * x + y * y)
        x, y = round(x / length * STEPS) / STEPS, round(y / length * STEPS) / STEPS
        limit = max(1.0, hypot(x, y) / 0.92)
        out += bytes((round(128 + 127 * x / limit), round(128 + 127 * y / limit), 255))
    return Image.frombytes("RGB", size, bytes(out))


def amount(value):
    """True, false or a strength from 0 to 1."""
    if type(value) is bool:
        return float(value)
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise ValueError("shape must be true, false or a number in [0, 1]")
    return float(value)


def grounding(value):
    """A soft shade that hugs the foot of a sprite. Returns strength, spread and base rows, or None."""
    if value is False:
        return None
    if value is True:
        value = {}
    if not isinstance(value, dict) or set(value) - {"strength", "spread", "base"}:
        raise ValueError("ground_shadow must be true, false or an object with strength, spread and base")
    result = []
    for key, default, high in (("strength", 0.55, 1), ("spread", 3, 6), ("base", 8, 64)):
        number = value.get(key, default)
        whole = key != "strength"
        if type(number) not in ((int,) if whole else (int, float)) or not int(whole) <= number <= high:
            raise ValueError(f"ground_shadow {key} must be between {int(whole)} and {high}")
        result.append(number)
    return result if result[0] else None
