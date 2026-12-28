"""Vertex-painted masonry, shingles and metalwork for Cinder Hollow's Blender builders.
All measurements use hollow_kit's Godot axes. Thin inlays only need the outward face.
"""
import math
import random

import hollow_kit as K
from hollow_kit import Vector, hexc

COPPER = hexc("C66A36")
GILT = hexc("FFBC49")
PETROL = hexc("155664")
JADE = hexc("228D84")
SLATE = hexc("303D59")
WINE = hexc("912335")
GLASS = hexc("6093A4")
INK = hexc("202339")


def shade(colour, strength):
    return tuple(min(1, c * strength) for c in colour)


def finish(p):
    """Paint up from cool shadows at the foot of each solid to a warm sunward edge.
    Leave the beams, flames, lettering and already painted gradients alone."""
    for ob, _ in p.parts:
        if ob.name in p.glow_parts:
            continue
        mesh = ob.data
        heights = [v.co.z for v in mesh.vertices]
        lo, hi = min(heights), max(heights)
        if hi - lo < 0.18:
            continue
        colours = mesh.color_attributes["Color"].data
        base = tuple(colours[0].color[:3])
        if any(tuple(c.color[:3]) != base for c in colours):
            continue
        low = K.mix(shade(base, 0.66), INK, 0.16)
        high = K.mix(shade(base, 1.1), K.GOLD, 0.055)
        for loop in mesh.loops:
            t = (heights[loop.vertex_index] - lo) / (hi - lo)
            colours[loop.index].color = (*K.mix(low, high, t), 1)
    return p.finish()


def panel(p, x, y, z, w, h, colour, top=None):
    p.gpane((x, y, z), (w / 2, 0, 0), (0, h / 2, 0), colour, top or colour)


def lozenge(p, x, y, z, w, h, colour):
    p.gmesh([(x, y - h, z), (x + w, y, z), (x, y + h, z), (x - w, y, z)],
            [(0, 1, 2, 3)], [shade(colour, 0.7), colour, K.CREAM, colour])


def masonry(p, start, across, height, colour, rows, cols, share=0.42):
    """Broken runs of stretcher bond. The start is just outside the wall's lower left."""
    rng = random.Random(19)
    step = Vector(across) / cols
    up = Vector((0, height / rows, 0))
    for j in range(rows):
        for i in range(cols - j % 2):
            if rng.random() > share:
                continue
            centre = Vector(start) + step * (i + 0.5 + 0.5 * (j % 2)) + up * (j + 0.5)
            tint = shade(colour, rng.uniform(0.77, 1.16) * (0.81 + 0.24 * j / rows))
            p.gpane(centre, step * 0.46, up * 0.41, tint, shade(tint, 1.13))


def shingles(p, half, front, back, eave, ridge, colour, cols, rows, hip=0, x=0):
    """Stagger the tile joints and paint a shadow where each course laps the next."""
    mid = (front + back) / 2
    rng = random.Random(24)
    for end, sign in ((front, 1), (back, -1)):
        for j in range(rows):
            t0, t1 = j / rows, (j + 0.98) / rows
            joints = [0] + [(i + (0.5 if j % 2 else 1)) / cols for i in range(cols - 1 + j % 2)] + [1]
            for left, right in zip(joints, joints[1:]):
                pts = [(x + sign * (u * 2 - 1) * (half - hip * t),
                        eave + (ridge - eave) * t + 0.012, end + (mid - end) * t)
                       for u, t in ((left, t0), (right - 0.001, t0), (right - 0.001, t1), (left, t1))]
                c = shade(colour, rng.uniform(0.9, 1.12))
                p.gmesh(pts, [(0, 1, 2, 3)], [shade(c, 1.16), shade(c, 1.1), shade(c, 0.76), shade(c, 0.8)])
        p.gbox((half * 2, 0.11, 0.06), (x, eave - 0.04, end), shade(colour, 0.62))
    p.gbox((2 * (half - hip), 0.12, 0.16), (x, ridge + 0.01, mid), COPPER)
    if hip:
        for sign in (-1, 1):
            for j in range(rows):
                lo, hi = j / rows, (j + 0.98) / rows
                pts = [(x + sign * (half - hip * t), eave + (ridge - eave) * t + 0.012,
                        mid + sign * (front - mid) * side * (1 - t))
                       for t, side in ((lo, 1), (lo, -1), (hi, -1), (hi, 1))]
                p.gmesh(pts, [(0, 1, 2, 3)], [colour, colour, shade(colour, 0.72), shade(colour, 0.72)])
            for end in (front, back):
                p.gbeam((x + sign * half, eave, end), (x + sign * (half - hip), ridge, mid),
                        0.046, COPPER, sides=4)


def band(p, x, z, y, radius, height, colour, sides=12):
    """An open metal hoop around a vertical cylinder."""
    points = [(x + radius * math.sin(math.tau * i / sides), y + dy, z + radius * math.cos(math.tau * i / sides))
              for i in range(sides) for dy in (0, height)]
    faces = [(i, (i + 2) % len(points), (i + 3) % len(points), i + 1) for i in range(0, len(points), 2)]
    p.gmesh(points, faces, [shade(colour, 0.64), colour] * sides)
