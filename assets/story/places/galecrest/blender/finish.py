"""Paint and relief for Galecrest. Coordinates in metres, +z faces the street camera."""
import math
import random

import bmesh
from bkit import C, at


def tone(colour, gain):
    return tuple(min(1, c * gain) for c in colour)


def wash(part, name="Body", strength=0.18):
    """Cool shade at the foot of each piece, warmer on top, keeping neon unchanged."""
    ob = part.mesh(name)
    mesh = ob.data
    attr = mesh.color_attributes["Color"]
    colours = []
    # Shade over a whole connected piece. Two faces meeting at a leaf tip
    # must agree on its colour or the crown gets dark horizontal stripes.
    heights = [0.0] * len(part.verts)
    for begin, end in part.pieces:
        zs = [v.z for v in part.verts[begin:end]]
        if zs:
            high = max(zs)
            span = max(0.25, high - min(zs))
            heights[begin:end] = [(z - high) / span for z in zs]
    for face in mesh.polygons:
        for loop, i in zip(face.loop_indices, face.vertices):
            p = mesh.vertices[i].co
            r, g, b, a = attr.data[loop].color
            if not face.material_index:
                t = heights[i]
                shade = strength * (t + 0.13 * math.sin(3 * p.x + 2 * p.y + p.z))
                r, g, b = r * (1 + shade * 1.25), g * (1 + shade), b * (1 + shade * 0.55)
            colours.extend((min(r, 1), min(g, 1), min(b, 1), a))
    attr.data.foreach_set("color", colours)
    return ob


def panel(m, points, colour, normal=(0, 0, 1)):
    """Single painted face with explicit outward normal. No hidden back or sides."""
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new(at(*p)) for p in points])
    face.normal_update()
    if face.normal.dot(at(*normal)) < 0:
        face.normal_flip()
    m.add(bm, colour, recalc=False)


def tile(m, x, y, z, w, h, colour, side=0):
    normal = (side, 0, 0) if side else (0, 0, 1)
    panel(m, [(x if side else x + u, y + v, z + u if side else z)
              for u, v in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))], colour, normal)


def disc(m, x, y, z, radius, colour, n=12):
    panel(m, [(x + radius * math.cos(i * math.tau / n), y + radius * math.sin(i * math.tau / n), z)
              for i in range(n)], colour)


def brick(m, x0, x1, y0, y1, plane, colour, side=0):
    """Broken running bond. Let the wall show through between clusters of bricks."""
    rng = random.Random(71)
    y = y0 + 0.12
    while y < y1 - 0.1:
        u = x0 + rng.uniform(0.22, 0.62)
        while u < x1 - 0.21:
            if rng.random() < 0.54:
                x, z = (plane, u) if side else (u, plane)
                tile(m, x, y, z, 0.4, 0.17, tone(colour, rng.choice((0.78, 0.88, 1.11, 1.17))), side)
            u += 0.44
        y += 0.215


def slate(m, c, w, d, rise, ridge, colour):
    """Four slopes of a hip. Taper the tile rows into each hip and cap the seams."""
    rng = random.Random(42)
    x, y, z = c
    for side in (-1, 1):
        for end in (True, False):
            def point(t, u):
                t = t * 0.966 + 0.012
                if end:
                    return (x + side * (w + (ridge - w) * t) / 2, y + t * rise + 0.012, z + d * (1 - t) * u / 2)
                return (x + (w + (ridge - w) * t) * u / 2, y + t * rise + 0.012, z + side * (1 - t) * d / 2)

            for row in range(5):
                n = (6 - row if end else round(w * 1.65) - row)
                for i in range(n):
                    u, v = -1 + 2 * (i + 0.025) / n, -1 + 2 * (i + 0.975) / n
                    a, b = row / 5, (row + 0.93) / 5
                    panel(m, [point(a, u), point(a, v), point(b, v), point(b, u)],
                          tone(colour, rng.uniform(0.88, 1.12)), (0, 1, 0))
        for sz in (-1, 1):
            m.beam((x + side * w / 2, y, z + sz * d / 2), (x + side * ridge / 2, y + rise, z),
                   0.09, 0.09, tone(colour, 1.16))
    m.box((x, y + rise, z), (ridge + 0.08, 0.12, 0.15), tone(colour, 1.25))


def crag(m, rng, c, size, colour, moss=False, corners=8):
    """A broken limestone bed with a chipped upper rim, cut corners and a moss crown."""
    x, y, z = c
    w, h, d = size
    bm = bmesh.new()
    rings = [[], [], []]
    for k in range(corners):
        a = (k + 0.5) * math.tau / corners + rng.uniform(-0.11, 0.11)
        cs, sn = math.cos(a), math.sin(a)
        r = rng.uniform(0.88, 1.0) / max(abs(cs), abs(sn))
        dx, dz = w / 2 * r * cs, d / 2 * r * sn
        for row, (t, scale) in enumerate(((0, 0.94), (rng.uniform(0.61, 0.85), 1), (1, rng.uniform(0.76, 0.94)))):
            rings[row].append(bm.verts.new(at(x + dx * scale, y + h * (t - 0.5), z + dz * scale)))
    for lo, hi in zip(rings, rings[1:]):
        for i in range(corners):
            bm.faces.new((lo[i - 1], lo[i], hi[i], hi[i - 1]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])
    first = len(m.faces)
    m.add(bm, colour)
    for i in range(first, len(m.faces)):
        rim = i - first >= corners
        col = (C("73943d") if i == len(m.faces) - 1 else C("899552")) if moss and rim else colour
        m.colours[i] = tone(col, rng.uniform(0.92, 1.08) * (1.08 if rim else 0.93))
