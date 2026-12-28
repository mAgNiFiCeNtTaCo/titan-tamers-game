"""Builds Galeforce (the cocky tornado, Gustling's next stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_galeforce.py -- \
      --out assets/titans/galeforce.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the storm parts in storm_kit.py; the recipe is docs/titan-bar.md.

From the card: a living tornado, a funnel of blue wind wide and open at the top (dark and swirling
inside) narrowing to a slim, curved and pointed tail; layered wisps of wind peeling off it to
points (they break its outline), streaks of purple and orange wind winding round it; a smug face near
the top, big glowing cyan eyes slanted under heavy scowling brows and a sly smirk; swept arms crossed
snug over its chest, ending in fists; leaves, pebbles and little orange cogs caught in its wind. It hovers.
About 1.41 m tall (Gustling, the stage before, is 0.83 m); front faces -Y.

A floater has no feet to plant: its weight shows in the sway, the spin and the tail lagging.
`idle` (3 s: swaying in an S, the tail whipping a beat later, a slow turn), `attack` (1.6 s: it
leans back, then spins a full turn as it lunges forward, overshoots and settles), `hit` (0.8 s)
and `walk` (1 s: tipped forward, swaying, the tail streaming).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import storm_kit as st  # noqa: E402

TITAN_ID = "galeforce"
INK = (0.001, 0.001, 0.012)
VIOLET = (0.126, 0.038, 0.345)
BLUE = (0.024, 0.123, 0.49)
SKY = (0.009, 0.315, 0.82)
ICE = (0.038, 0.69, 1.0)
PEACH = (1.0, 0.219, 0.057)
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Dark": (INK, 0.85, 0.0, 0.0),
    "M_Iris": ((1, 1, 1), 0.8, 0.0, 0.0),
    "M_Wind": ((1, 1, 1), 0.8, 0.0, 0.0),
    "M_Leaf": ((0.105, 0.39, 0.015), 0.7, 0.0, 0.0),
    "M_Rock": ((0.13, 0.092, 0.14), 0.85, 0.0, 0.0),
    "M_Cog": ((0.79, 0.138, 0.015), 0.72, 0.05, 0.13),
}

FLOAT = 0.08
TOP = 1.42
BOTTOM = 0.12
HEAD = Vector((0.0, -0.05, 1.12))
EYE_DIR = (0.5, -1.0, 0.1)
SMIRK_DIR = (0.0, -1.0, -0.4)


def axis(z: float) -> Vector:
    """The original bone centres. The tip of the wind curls a little beyond them."""
    low = max(0.0, (0.75 - z) / (0.75 - BOTTOM))
    return Vector((0.13 * math.sin(low * 2.6) * low, 0.04 * low, z))


def centre(z):
    c = axis(z)
    c.x -= 0.061 * k.smoothstep(0.22, 0.036, z)
    return c


def radius(z):
    return 0.005 + 0.426 * ((z - 0.07) / 1.25) ** 0.98


def radial(a):
    return Vector((math.sin(a), -math.cos(a), 0))


def close_rings(bm, rings):
    for a, b in zip(rings, rings[1:]):
        for j in range(len(a)):
            bm.faces.new((a[j - 1], a[j], b[j], b[j - 1]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])


# ---- 1. the soft body ------------------------------------------------------------------------
def funnel():
    """Turn the outside back into the vortex in one skin. A forward rake opens the
    rolled rim to the game camera. Keep the area under the moving face smooth."""
    bm = bmesh.new()
    rings = []
    for i in range(61):
        z = 0.07 + 1.25 * i / 60
        row = []
        for j in range(56):
            a = math.tau * j / 56
            d = radial(a)
            wave = math.sin(32 * z - 2 * a)
            face = k.smoothstep(0.92, 1.01, z) * k.smoothstep(-0.42, -0.76, d.y)
            r = radius(z) + 0.014 * wave * (1 - face) * k.smoothstep(0.07, 0.42, z) * k.smoothstep(1.32, 1.21, z)
            p = centre(z) + d * r
            p.z += 0.30 * p.y * k.smoothstep(0.94, 1.32, z)
            row.append(bm.verts.new(p))
        rings.append(row)
    for r, h in [(0.428, 1.338), (0.418, 1.353), (0.401, 1.359), (0.382, 1.355),
                 (0.367, 1.343), (0.353, 1.316), (0.33, 1.29), (0.30, 1.265),
                 (0.26, 1.238), (0.22, 1.215), (0.18, 1.198), (0.14, 1.184),
                 (0.1, 1.174), (0.06, 1.167), (0.025, 1.164)]:
        row = []
        for j in range(56):
            p = radial(math.tau * j / 56) * r
            p.z = h + 0.30 * p.y
            row.append(bm.verts.new(p))
        rings.append(row)
    close_rings(bm, rings)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new("Galeforce")
    bm.to_mesh(mesh)
    bm.free()
    body = k.link("Galeforce", mesh)
    for f in mesh.polygons:
        f.use_smooth = True
    k.label_soft(body, k.labelled("Funnel", [((0, 0, 1.1), (0.4, 0.4, 0.45))]) +
                 k.labelled("Tail", [((0.06, 0, 0.36), (0.16, 0.16, 0.35))]))
    return body


def skin(ob):
    """Identical weights at equal heights keep the wind's edge smooth through a spin."""
    levels = [(0.16, "tail.4"), (0.24, "tail.3"), (0.38, "tail.2"), (0.605, "tail.1"),
              (0.81, "core"), (0.96, "top")]
    groups = [ob.vertex_groups.new(name=name) for z, name in levels]
    for v in ob.data.vertices:
        z = v.co.z
        for i in range(1, len(levels)):
            if z <= levels[i][0] or i == len(levels) - 1:
                t = k.smoothstep(levels[i - 1][0], levels[i][0], z)
                if t < 1:
                    groups[i - 1].add([v.index], 1 - t, "REPLACE")
                if t > 0:
                    groups[i].add([v.index], t, "REPLACE")
                break


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co, n):
    _, y, z = co
    face = k.smoothstep(-0.10, -0.30, y) * k.smoothstep(0.88, 1.01, z)
    return tuple(Vector(BLUE).lerp(Vector(SKY), face * 0.84))


def masks(co, n):
    _, y, z = co
    d = co - centre(z)
    a = math.atan2(d.x, -d.y)
    r = d.length
    h = z - 0.30 * y
    inside = k.smoothstep(1.12, 1.16, h) * k.smoothstep(0.395, 0.351, r)
    face = k.smoothstep(-0.48, -0.86, -math.cos(a)) * k.smoothstep(0.86, 0.99, z) * k.smoothstep(1.335, 1.265, h)
    phase = 32 * z - 2 * a + 0.4 * math.sin(a * 3 + z * 9)
    wave = 0.5 + 0.5 * math.sin(phase + 1.15)
    lip = k.smoothstep(1.30, 1.353, h)
    return wave * (1 - face) * (1 - lip), lip, inside


def shade(sh):
    wave, rim, inside = sh.masks
    sh.tint(sh.ramp(wave, 0.32, 0.69), VIOLET)
    sh.tint(sh.ramp(wave, 0.73, 0.97), (0.043, 0.015, 0.148))
    sh.tint(rim, SKY)
    sh.tint(sh.ramp(rim, 0.65, 0.96), ICE)
    sh.add_glow(rim, (0.008, 0.36, 0.65))
    # The dark well spirals down from the lip. Work in texture space for a crisp thin crest.
    x, y = sh.comp(0), sh.comp(1)
    angle = sh.math("ARCTAN2", y, x)
    r = sh.math("SQRT", sh.math("ADD", sh.math("MULTIPLY", x, x), sh.math("MULTIPLY", y, y)))
    swirl = sh.math("SINE", sh.math("SUBTRACT", sh.math("MULTIPLY", r, 49), angle))
    sh.tint(inside, (0.013, 0.003, 0.067))
    stripe = sh.math("MULTIPLY", inside, sh.ramp(swirl, 0.36, 0.93))
    sh.tint(stripe, (0.054, 0.025, 0.215))
    sh.add_height(stripe, 0.0012)
    sh.tint(sh.math("MULTIPLY", inside, sh.ramp(r, 0.23, 0.10)), INK)
    for s in (-1, 1):
        halo = sh.oval((s * 0.124, 0, 1.076), (0, -1, 0), (0.166, 0.097), turn=s * 17, soft=0.73)
        sh.tint(halo, (0.008, 0.51, 0.94))
        sh.add_glow(halo, (0, 0.62, 0.95))
    # Short broken brush strokes carried on the long helix. Leave a clear window for the smirk.
    for deg, z, length, width, tilt, colour in [
        (-57, 1.137, 0.104, 0.015, 17, VIOLET), (54, 1.063, 0.127, 0.017, 17, VIOLET),
        (-41, 0.944, 0.105, 0.010, -10, SKY), (43, 0.923, 0.12, 0.012, 11, SKY),
        (149, 1.267, 0.233, 0.018, 12, SKY), (-142, 1.081, 0.214, 0.016, 18, PEACH),
        (117, 1.044, 0.14, 0.011, 14, ICE), (184, 0.826, 0.19, 0.02, 18, SKY),
        (-93, 0.721, 0.14, 0.012, 15, PEACH), (83, 0.593, 0.118, 0.013, 22, SKY),
        (8, 0.503, 0.133, 0.009, 15, SKY), (-28, 0.399, 0.084, 0.012, 22, PEACH),
        (164, 0.472, 0.112, 0.014, 19, ICE), (-52, 0.304, 0.068, 0.007, 21, SKY),
    ]:
        mark = sh.oval(centre(z), radial(math.radians(deg)), (length, width), turn=tilt, soft=0.39)
        sh.tint(mark, colour, 0.86)
    sh.noise(1.0, size=0.16, amount=0.085, stretch=(1, 1, 0.21), depth=0.0005)
    sh.noise(1.0, size=0.044, amount=0.045, stretch=(1, 1, 0.29))


# ---- 3. hard parts ---------------------------------------------------------------------------
def sweep(name, path, mat, label, colours, sides=12, up=(0, 0, 1)):
    """Closed, oval sections. Paint each strand from its underside up to a light edge."""
    bm = bmesh.new()
    rings, paint = [], {}
    for i, (p, w, h) in enumerate(path):
        tangent = (path[min(i + 1, len(path) - 1)][0] - path[max(i - 1, 0)][0]).normalized()
        out = Vector(up).cross(tangent).normalized()
        high = tangent.cross(out)
        row = []
        for j in range(sides):
            a = math.tau * j / sides
            u, v = math.cos(a), math.sin(a)
            vert = bm.verts.new(p + out * (w * u) + high * (h * v))
            row.append(vert)
            paint[vert] = colours(i / (len(path) - 1), u, v)
        rings.append(row)
    close_rings(bm, rings)
    return k.part(name, bm, mat, smooth=True, label=label, colours=paint)


def face_point(bvh, x, z, lift):
    p, _ = k.surface(bvh, (x, -0.54, z), (0, 1, 0))
    return p - Vector((0, lift, 0))


def eye(bvh, s, mats):
    """A low, straight upper lid cuts across a round pool of cyan. The luminous
    centre is clipped by the same lid so the eyes look forward even from the side."""
    bm = bmesh.new()
    paint, rings = {}, []
    for i in range(37):
        t = 0.5 - 0.498 * math.cos(math.pi * i / 36)
        x = 0.018 + 0.207 * t
        height = math.sin(math.pi * t) ** 0.65
        upper = 1.051 + 0.095 * t + 0.005 * math.sin(math.tau * (0.5 - t))
        lower = upper - height * 0.099
        row = []
        for f in (0, 0.14, 0.16, 0.26, 0.38, 0.5, 0.63, 0.74, 0.76, 1):
            z = lower + f * (upper - lower)
            lift = 0.007 + 0.015 * height * math.sin(math.pi * f)
            v = bm.verts.new(face_point(bvh, s * x, z, lift))
            row.append(v)
            dist = math.hypot((x - 0.118) / 0.034, (z - 1.056) / 0.032)
            light = k.smoothstep(1.07, 0.78, dist)
            c = Vector((0, 0.028, 0.285)).lerp(Vector((0, 0.275, 0.70)), k.smoothstep(2.26, 1.04, dist))
            paint[v] = INK if f <= 0.14 or f >= 0.76 or t < 0.11 or t > 0.89 else tuple(c.lerp(Vector((0.085, 0.98, 1)), light))
        for z in (upper, lower):
            v = bm.verts.new(face_point(bvh, s * x, z, -0.016))
            paint[v] = INK
            row.append(v)
        rings.append(row)
    close_rings(bm, rings)
    label = f"{k.side(s)} eye"
    iris = k.part("Eye" + str(s), bm, mats["M_Iris"], smooth=True, label=label, colours=paint,
                  facing=Vector((0, -1, 0)))
    brow = []
    for i in range(19):
        t = i / 18
        x = 0.014 + 0.253 * t
        z = 1.061 + 0.104 * t + 0.015 * math.sin(math.pi * t) - 0.040 * t ** 6
        w = 0.002 + 0.031 * math.sin(math.pi * t) ** 0.53
        brow.append((face_point(bvh, s * x, z, 0.011), 1.12 * w, w))
    return [iris, sweep("Brow" + str(s), brow, mats["M_Wind"], label, cool_wind)]


def cool_wind(t, u, v):
    if v < -0.68:
        return (0.021, 0.005, 0.084)
    if v < -0.22:
        return VIOLET
    if v < 0.27:
        return BLUE
    if v > 0.87:
        return SKY
    return ICE if v > 0.52 + 0.18 * math.cos(11 * t) else SKY


def build_face(bvh, mats):
    parts = {"eye.L": eye(bvh, 1, mats), "eye.R": eye(bvh, -1, mats)}
    # The short upturned cheek stroke gives the smirk its dimple.
    mouth = []
    for j in range(2):
        line, radii = [], []
        for i in range(21):
            t = i / 20
            if j == 0:
                x, z = -0.107 + 0.219 * t, 0.943 - 0.033 * t + 0.081 * t ** 3
            else:
                x, z = 0.080 + 0.052 * t, 0.980 + 0.012 * math.sin(math.pi * t) - 0.004 * t ** 4
            line.append(face_point(bvh, x, z, 0.003))
            radii.append(0.001 + (0.007 if j else 0.009) * math.sin(math.pi * t) ** 0.7)
        mouth.append(k.part(f"Smirk{j}", k.tube(line, radii, 7), mats["M_Dark"], smooth=True, label="Mouth"))
    parts["mouth"] = mouth
    return parts


def curved_path(keys, steps=4):
    """Interpolate the centre and both radii together through rounded elbows."""
    keys = [keys[0]] + keys + [keys[-1]]
    path = []
    for i in range(1, len(keys) - 2):
        for j in range(steps):
            t = j / steps
            row = [b + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)))
                   for a, b, c, d in zip(*keys[i - 1:i + 3])]
            path.append((Vector(row[:3]), *row[3:]))
    path.append((Vector(keys[-1][:3]), *keys[-1][3:]))
    return path


def arms(mats):
    """One forearm crosses the other in depth. The far hand curls back over the near wrist."""
    far = [(-0.187, -0.093, 0.825, 0.055, 0.059), (-0.277, -0.151, 0.775, 0.068, 0.074),
           (-0.309, -0.234, 0.709, 0.064, 0.070), (-0.263, -0.306, 0.664, 0.069, 0.066),
           (-0.159, -0.316, 0.673, 0.067, 0.065), (-0.024, -0.304, 0.719, 0.067, 0.061),
           (0.113, -0.290, 0.808, 0.066, 0.063), (0.171, -0.293, 0.801, 0.043, 0.047),
           (0.201, -0.300, 0.794, 0.008, 0.009)]
    near = [(0.190, -0.090, 0.832, 0.056, 0.067), (0.279, -0.139, 0.818, 0.071, 0.080),
            (0.313, -0.228, 0.739, 0.083, 0.086), (0.267, -0.315, 0.677, 0.077, 0.071),
            (0.156, -0.372, 0.672, 0.071, 0.069), (0.035, -0.422, 0.730, 0.071, 0.068),
            (-0.094, -0.403, 0.798, 0.061, 0.057), (-0.171, -0.354, 0.801, 0.056, 0.051),
            (-0.213, -0.311, 0.765, 0.039, 0.039), (-0.224, -0.292, 0.732, 0.011, 0.012)]
    mat = mats["M_Wind"]
    parts = [sweep("Under", curved_path(far), mat, "Right arm", storm_wind, sides=18),
             sweep("Over", curved_path(near), mat, "Left arm", storm_wind, sides=18)]
    for j in range(3):
        path = []
        for i in range(15):
            t = i / 14
            x = 0.046 + 0.044 * j + 0.089 * t
            y = -0.299 - 0.145 * math.sin(1.99 * t) + 0.008 * j
            z = 0.802 + 0.033 * math.sin(math.pi * t) - 0.076 * t + 0.009 * j
            r = 0.03 * (1 - 0.73 * k.smoothstep(0.85, 1, t))
            path.append((Vector((x, y, z)), r, r))
        parts.append(sweep("Finger" + str(j), path, mat, "Fist", cool_wind, sides=12))
    for s in (-1, 1):
        path = curved_path([(0.166 * s, -0.321, 0.68, 0.018, 0.024),
                            (0.282 * s, -0.345, 0.632, 0.034, 0.036),
                            (0.362 * s, -0.351, 0.634, 0.019, 0.021),
                            (0.425 * s, -0.321, 0.688, 0.002, 0.002)])
        parts.append(sweep("Elbow" + str(s), path, mat, "Elbow wind", storm_wind))
    return parts


def storm_wind(t, u, v):
    if v < -0.82:
        return (0.029, 0.004, 0.057)
    if v < -0.24:
        warmth = k.smoothstep(-0.31, -0.62, v - 0.13 * math.sin(13 * t))
        return tuple(Vector(VIOLET).lerp(Vector(PEACH), warmth))
    return cool_wind(t, u, v)


def streamers(mats):
    """Stagger the sweeps. Each has one buried end and a long fine tip.
    Angles run from the front towards the titan's left."""
    parts = []
    # start angle, end angle, start/end heights, flare, half height, paint
    for j, (a0, a1, z0, z1, flare, width, paint) in enumerate([
        (-155, 36, 1.27, 1.351, 0.075, 0.031, storm_wind),
        (15, 212, 1.30, 1.316, 0.047, 0.026, cool_wind),
        (154, 27, 1.18, 0.992, 0.129, 0.029, cool_wind),
        (-156, -29, 1.105, 0.955, 0.133, 0.021, cool_wind),
        (63, 276, 0.84, 1.057, 0.061, 0.045, storm_wind),
        (-88, -295, 0.614, 0.809, 0.071, 0.035, cool_wind),
        (87, -138, 0.537, 0.389, 0.116, 0.027, cool_wind),
        (-18, 235, 0.301, 0.523, 0.103, 0.026, storm_wind),
        (-135, 85, 0.192, 0.353, 0.106, 0.018, cool_wind),
        (64, 202, 1.232, 1.391, 0.082, 0.016, lambda t, u, v: PEACH),
        (-67, -154, 1.224, 1.336, 0.079, 0.012, cool_wind),
        (63, -131, 0.461, 0.373, 0.112, 0.011, lambda t, u, v: PEACH),
    ]):
        path = []
        steps = max(18, round(abs(a1 - a0) / 7))
        for i in range(steps + 1):
            t = i / steps
            a = math.radians(a0 + (a1 - a0) * t)
            z = z0 + (z1 - z0) * t
            r = radius(z) - 0.041 * (1 - t) ** 6 + flare * math.sin(math.pi * t) ** 1.3
            p = centre(z) + radial(a) * r
            if j < 2:
                p.z += 0.286 * p.y
            else:
                p.z -= (0.048 if j in (2, 3) else 0.035) * math.sin(math.pi * t)
                if j in (2, 3):
                    p.z += 0.021 * math.sin(math.tau * t)
            h = width * (0.045 + math.sin(math.pi * t) ** 0.77)
            path.append((p, 0.59 * h, h))
        parts.append(sweep("Gust" + str(j), path, mats["M_Wind"], "Wind", paint, sides=10))
    return parts


def debris(bvh, mats):
    parts = []
    lab = {"label": "Caught in the wind"}
    for j, (kind, z, deg, size) in enumerate([
        ("cog", 0.539, -23, 0.057), ("rock", 0.501, 38, 0.039),
        ("leaf", 0.302, 53, 0.115), ("leaf", 1.124, 118, 0.137),
        ("leaf", 0.544, 79, 0.135), ("rock", 1.180, 55, 0.043),
        ("rock", 0.90, 154, 0.048), ("cog", 1.145, -142, 0.074),
        ("leaf", 0.593, -141, 0.103),
    ]):
        d = radial(math.radians(deg))
        p, _ = k.surface(bvh, centre(z), d)
        if kind == "leaf":
            aim = (d + Vector((0.24, 0, 0.86))).normalized()
            bm = k.leaf(p - d * 0.019, aim, (0, -1, 0.3), size, size * 0.58, thickness=0.009)
            parts.append(k.part("Leaf" + str(j), bm, mats["M_Leaf"], smooth=True, **lab))
        elif kind == "rock":
            bm = k.rock(p + d * size * 0.55, (size, size * 0.87, size * 0.73), seed=j)
            parts.append(k.part("Rock" + str(j), bm, mats["M_Rock"], **lab))
        else:
            bm = st.cog(p + d * 0.012, d, size, thickness=0.032, hole=0.39)
            parts.append(k.part("Cog" + str(j), bm, mats["M_Cog"], **lab))
    # A gear and leaf just inside the far wall of the vortex.
    p, _ = k.surface(bvh, (-0.19, 0, 1.338), (0, 1, 0))
    parts.append(k.part("InnerCog", st.cog(p + Vector((0, -0.031, 0.013)), (0.38, -1, 0.37),
                                         0.071, thickness=0.033, hole=0.41), mats["M_Cog"], **lab))
    p, _ = k.surface(bvh, (-0.058, 0, 1.374), (0, 1, 0))
    parts.append(k.part("InnerLeaf", k.leaf(p + Vector((0, 0.01, 0)), (0.7, -0.65, 0.53),
                                           (0, -1, 0.3), 0.110, 0.058), mats["M_Leaf"], smooth=True, **lab))
    return parts


# ---- 4. skeleton -----------------------------------------------------------------------------
def bone_specs() -> list:
    FACE_PIVOT = HEAD + Vector((0, 0.1, 0))
    return [
        ("root", (0, 0, 0), (0, 0.25, 0), None),
        ("core", tuple(axis(0.75)), tuple(axis(1.05)), "root"),
        ("top", tuple(axis(1.05)), tuple(axis(TOP + 0.05)), "core"),
        ("tail.1", tuple(axis(0.75)), tuple(axis(0.48)), "core"),
        ("tail.2", tuple(axis(0.48)), tuple(axis(0.28)), "tail.1"),
        ("tail.3", tuple(axis(0.28)), tuple(axis(0.2)), "tail.2"),
        ("tail.4", tuple(axis(0.2)), tuple(axis(BOTTOM)), "tail.3"),
        # the face's bones turn about a point inside the funnel, so the eyes and smirk slide over it
        ("eye.L", tuple(FACE_PIVOT), tuple(FACE_PIVOT + Vector(EYE_DIR).normalized() * 0.2), "top"),
        ("eye.R", tuple(FACE_PIVOT), tuple(FACE_PIVOT + Vector((-EYE_DIR[0], EYE_DIR[1], EYE_DIR[2])).normalized() * 0.2), "top"),
        ("mouth", tuple(FACE_PIVOT), tuple(FACE_PIVOT + Vector(SMIRK_DIR).normalized() * 0.2), "top"),
    ]


TAILS = ("tail.1", "tail.2", "tail.3", "tail.4")


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90  # 3 s


def idle_pose(t: float) -> tuple:
    """Swaying in an S, the tail whipping after the body (each bone later), a slow turn."""
    w = 2 * math.pi * t
    lift, size = k.float_bob(t, FLOAT, bob=0.03, squash=0.01)
    rot = {
        "core": (2.0 * math.sin(w + 0.4), 3.0 * math.sin(w), 4.0 * math.sin(w)),
        "top": (-2.5 * math.sin(w - 0.4), 0, -3.0 * math.sin(w - 0.6)),
    }
    for i, bone in enumerate(TAILS, start=1):
        rot[bone] = (5 * math.sin(w - 0.6 * i), 0, 9 * math.sin(w - 0.8 * i))
    glance = 2.0 * math.sin(w + 1.2)  # the eyes look about, the smirk a little after
    rot.update({"eye.L": (0, 0, glance), "eye.R": (0, 0, glance), "mouth": (0, 0, 1.0 * math.sin(w + 0.6))})
    return rot, {"core": (0, 0, lift)}, {"core": size}


ATTACK_FRAMES = 48
ATTACK_KEYS = [
    (0, {}, {"core": (0, 0, FLOAT)}, {}),
    # anticipation: it leans back and draws up, the tail coiling
    (12, {"core": (-10, 0, -40), "top": (-4, 0, 0), "tail.1": (14, 0, 0), "tail.2": (12, 0, 0)}, {"core": (0, 0.08, FLOAT + 0.03)}, {}),
    # the spin: a full turn as it lunges forward, the tail flung out
    (18, {"core": (12, 0, 140), "top": (6, 0, 0), "tail.1": (-18, 0, 20), "tail.2": (-14, 0, 25)}, {"core": (0, -0.16, FLOAT)}, {}),
    (24, {"core": (14, 0, 320), "top": (8, 0, 0), "tail.1": (-20, 0, -15), "tail.2": (-16, 0, -20)}, {"core": (0, -0.22, FLOAT - 0.01)}, {}),
    (30, {"core": (6, 0, 368), "top": (2, 0, 0), "tail.1": (-6, 0, 10), "tail.2": (-4, 0, 14)}, {"core": (0, -0.18, FLOAT)}, {}),
    (39, {"core": (-2, 0, 358), "tail.1": (3, 0, -4)}, {"core": (0, -0.03, FLOAT)}, {}),
    (48, {"core": (0, 0, 360)}, {"core": (0, 0, FLOAT)}, {}),
]

HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {"core": (0, 0, FLOAT)}, {}),
    (3, {"core": (-14, 0, 8), "top": (-8, 0, 6), "tail.1": (12, 0, 0)}, {"core": (0, 0.12, FLOAT)}, {"core": 0.95}),
    (9, {"core": (-5, 0, -3), "top": (4, 0, -2), "tail.1": (-6, 0, 0)}, {"core": (0, 0.1, FLOAT + 0.01)}, {"core": 1.02}),
    (15, {"core": (2, 0, 1)}, {"core": (0, 0.03, FLOAT)}, {}),
    (24, {}, {"core": (0, 0, FLOAT)}, {}),
]

WALK_FRAMES = 30


def walk_pose(t: float) -> tuple:
    """Tipped forward, swaying side to side twice a loop, the tail streaming back and whipping."""
    w = 2 * math.pi * t
    rot = {"core": (9 + 2 * math.sin(2 * w), 4 * math.sin(w), 5 * math.sin(w)), "top": (-3, 0, -3 * math.sin(w - 0.5))}
    for i, bone in enumerate(TAILS, start=1):
        rot[bone] = (-8 + 4 * math.sin(2 * w - 0.7 * i), 0, 12 * math.sin(w - 0.8 * i))
    loc = {"core": (0, -0.015 * math.sin(2 * w), FLOAT + 0.015 + 0.015 * math.sin(2 * w - 0.6))}
    return rot, loc, {}


def lagged(keys: list, frames: int):
    """A key-pose move with a full spin about the vertical (z): the last key's 360 degrees is the
    same pose as 0, written as 0 on the last frame, so the move ends exactly where it started."""
    def pose(t: float) -> tuple:
        rot, loc, scale = k.keyed(keys, t * frames)
        if "core" in rot:
            x, y, z = rot["core"]
            rot["core"] = (x, y, z % 360.0 if t >= 1.0 else z)
        return rot, loc, scale
    return pose


def main() -> None:
    a = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = funnel()
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.79,
                ao=0.45, top=0.05, rich=0.35, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.22)
    bvh = k.body_bvh(body)
    parts = build_face(bvh, mats)
    parts["core"] = arms(mats)
    parts["body"] = debris(bvh, mats)
    wind = streamers(mats)
    rig = k.build_rig("Galeforce", bone_specs())
    body.parent = rig
    body.modifiers.new("Armature", "ARMATURE").object = rig
    skin(body)
    for ribbon in wind:
        skin(ribbon)
    k.attach_parts(body, parts)
    k.build_clips(rig, idle_pose, k.sampled(lagged(ATTACK_KEYS, ATTACK_FRAMES), ATTACK_FRAMES),
                  idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(lambda t: k.keyed(HIT_KEYS, t * HIT_FRAMES), HIT_FRAMES),
                         "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    k.finish(TITAN_ID, a, body, rig, [p for group in parts.values() for p in group] + wind)


main()
