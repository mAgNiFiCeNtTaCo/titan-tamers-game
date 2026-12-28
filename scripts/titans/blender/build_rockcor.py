"""Builds Rockcor (the mossy boulder with three face-buddies) in headless Blender and
exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_rockcor.py -- \
      --out assets/titans/rockcor.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the parts it shares with six others in titans6_kit.py; the recipe
is docs/titan-bar.md.

From the card: a round, pale cream boulder with
warm flecks, a thick cap of bright green moss in cloud-shaped clumps over its top and shoulders,
four stubby moss-covered feet. Its face: two big dark patches like a panda's, each round a big eye
with an olive-green iris and big catch lights, and a tiny "v" smile. On its back sit three little
face-buddies, each a round cream stone with a moss tuft for hair and big brown eyes: the middle one,
highest, has a small dark beak; the two at the shoulders smile with open mouths. About 0.97 m tall to
the middle buddy's moss, 1 m wide; front faces -Y.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (3 s: slow breathing,
the buddies bobbing and looking round, each on its own beat), `attack` (1.4 s: it rocks back, then
rolls its whole weight forward in a body slam, the buddies whipping back a beat late, overshoot and
settle), `hit` (0.8 s: knocked back, the buddies wobble) and `walk` (0.9 s: a slow, rolling
waddle on its four stubs, the buddies bouncing).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import titans6_kit as t6  # noqa: E402

TITAN_ID = "rockcor"
PALETTE = {  # linear colour, roughness, metallic, emission
    k.EYE_MATERIAL: ((1, 1, 1), 1.0, 0.0, 0.0),
    "M_Iris": ((0.072, 0.118, 0.001), 0.8, 0.0, 0.0),
    "M_BudIris": ((0.095, 0.069, 0.001), 0.8, 0.0, 0.0),
    "M_Pupil": ((0.014, 0.004, 0.001), 0.8, 0.0, 0.0),
    "M_Dark": ((0.009, 0.002, 0.001), 0.85, 0.0, 0.0),
    "M_Mouth": ((1, 1, 1), 0.9, 0.0, 0.0),
    "M_Beak": ((0.009, 0.008, 0.011), 0.75, 0.0, 0.0),
}
STONE_LOW = Vector((0.122, 0.091, 0.066))
STONE = Vector((0.435, 0.301, 0.154))
STONE_TOP = Vector((0.755, 0.519, 0.284))
PATCH = (0.009, 0.002, 0.001)
MOSS_DARK = (0.0004, 0.043, 0.014)
MOSS = (0.001, 0.18, 0.013)
MOSS_LIGHT = (0.115, 0.342, 0.001)
TIPS = (0.58, 0.673, 0.002)

BODY_C = Vector((0, 0, 0.356))
BODY_H = Vector((0.398, 0.346, 0.292))
HEAD = Vector((0, -0.05, 0.362))
# Each little stone nestles into the cap. Tilt the whole stone, including its fringe and face.
# Name, bone, centre, radius, lean to the side in degrees.
BUDDIES = [
    ("Middle buddy", "bud.C", (0, -0.052, 0.769), 0.133, -6),
    ("Left buddy", "bud.L", (0.344, -0.107, 0.652), 0.12, 26),
    ("Right buddy", "bud.R", (-0.344, -0.099, 0.658), 0.121, -24),
]
FEET = [(0.25, -0.19, 0.063), (0.25, 0.189, 0.063)]
TRI_BUDGET_BODY = 10200
VOXEL = 0.005
RELAX = 10


# ---- 1. the soft body ------------------------------------------------------------------------
def moss_edge(angle: float) -> float:
    """The cap rises over the eyes and trails down each flank."""
    front = max(0, math.cos(angle))
    return 0.354 + 0.225 * front ** 2 + 0.086 * max(0, -math.cos(angle)) + 0.012 * math.sin(7 * angle)


def cap_lobes() -> list:
    lobes = []
    for i in range(27):
        a = 2 * math.pi * i / 27 + 0.024 * math.sin(i * 1.7)
        r = 0.042 + 0.018 * math.sin(1.91 * i + 0.4) ** 2
        z = moss_edge(a) + 0.018 * math.sin(2.3 * i) - 0.032 * math.cos(a) ** 16
        phi = math.degrees(math.asin((z - BODY_C.z) / BODY_H.z))
        p = t6.on_ellipsoid(BODY_C, BODY_H, math.degrees(a), phi, 0.992)
        lobes.append((p, r))
    return lobes


RIM = cap_lobes()


def body_blobs() -> list:
    blobs = k.labelled("Boulder", [(tuple(BODY_C), tuple(BODY_H)),
                                    ((0, 0, 0.291), (0.327, 0.285, 0.157))])
    moss = [(tuple(p), (r, r, r * 1.38)) for p, r in RIM]
    for i in range(17):
        a = i * 360 / 17
        p = t6.on_ellipsoid(BODY_C, BODY_H, a, 32 + 27 * max(0, math.cos(math.radians(a))), 0.982)
        r = 0.071 + 0.015 * math.sin(i * 2.4)
        moss.append((tuple(p), (r, r, r)))
    moss.append(((0, 0, 0.603), (0.246, 0.202, 0.084)))
    blobs += k.labelled("Moss cap", moss)
    for s in (1, -1):
        for j, f in enumerate(FEET):
            name = f"{k.side(s)} {'front' if j == 0 else 'back'} foot"
            root = k.mirror(f, s)
            blobs += k.labelled(name, [(tuple(root), (0.089, 0.094, 0.086)),
                                       ((0.231 * s, f[1] * 0.91, 0.149), (0.081, 0.086, 0.088))], "Feet")
    return blobs


def little_stone(name: str, r: float):
    """Sculpt each buddy separately so the chin stays round where it meets the moss."""
    blobs = k.labelled(name, [((0, 0, 0), (r, 0.93 * r, 0.94 * r))], "Buddies")
    hair = [((0, 0.013, 0.77 * r), (0.97 * r, 0.925 * r, 0.52 * r))]
    for i in range(11):
        t = i * 2 * math.pi / 11
        h = 0.57 + 0.14 * math.cos(t) + 0.16 * math.sin(4 * t + 0.2)
        size = r * (0.313 + 0.067 * math.cos(i * 2.3))
        hair.append(((0.96 * r * math.sin(t), -0.899 * r * math.cos(t), r * h), (size, size, 1.17 * size)))
    for x, y, z, w in [(-0.54, -0.18, 1.07, 0.38), (0.03, -0.26, 1.19, 0.36),
                       (0.59, 0.04, 1.06, 0.39), (-0.19, 0.43, 1.06, 0.38)]:
        hair.append(((x * r, y * r, z * r), (w * r, w * r, 0.83 * w * r)))
    blobs += k.labelled(name + " moss", hair, "Buddy moss")
    ob = k.soft_body(name, blobs, 0.0035, 1700, sole=False, relax=7)
    # Cut shallow notches between the locks that the metaballs smooth together.
    for v in ob.data.vertices:
        x, y, z = v.co
        a = math.atan2(x, -y)
        edge = k.smoothstep(0.24, 0.63, z / r)
        wave = math.cos(10 * a + 1.4 * z / r) + 0.34 * math.sin(7 * a)
        v.co.xy *= 1 + 0.075 * edge * wave
        v.co.z += r * edge * 0.083 * math.sin(8 * a) * min(1, math.hypot(x, y) / r)
    ob.data.update()
    return ob


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    c = STONE_LOW.lerp(STONE, k.smoothstep(-0.82, 0.12, n.z))
    return tuple(c.lerp(STONE_TOP, k.smoothstep(-0.1, 0.55, n.z)))


def masks(co: Vector, n: Vector) -> tuple:
    """Panda markings, moss coverage and light over the clumps."""
    x, y, z = co
    angle = math.atan2(x, -y)
    level = z - moss_edge(angle)
    for p, r in RIM:
        level = max(level, r * 1.31 - (co - p).length)
    toe = math.hypot(abs(x) - 0.248, abs(y) - 0.196)
    feet = k.smoothstep(0.25, 0.155, z) * k.smoothstep(0.16, 0.096, toe)
    moss = max(feet, k.smoothstep(-0.03, 0.03, level))
    # Narrow at the lower tip, flaring out slightly across the cheek.
    dx = abs(x) - 0.161 + 0.119 * (z - 0.365)
    d = math.hypot(dx / 0.091, (z - 0.365) / 0.131)
    d += 0.066 * math.cos(dx * 177) * math.sin(z * 148)
    patch = k.smoothstep(1.32, 0.68, d) * k.smoothstep(-0.1, -0.19, y)
    sun = 0.62 * k.smoothstep(-0.65, 0.95, n.z) + 0.38 * k.smoothstep(-0.04, 0.15, level)
    if z < 0.24:
        sun = 0.49 * k.smoothstep(-0.6, 0.65, n.z) + 0.55 * k.smoothstep(0.005, 0.153, z)
        sun += 0.17 * max(0, n.x)
    return patch, moss, sun


def hair_masks(co: Vector, n: Vector) -> tuple:
    angle = math.atan2(co.x, -co.y)
    line = 0.015 + 0.04 * math.cos(angle) + 0.016 * math.sin(7 * angle)
    sun = 0.58 * k.smoothstep(-0.64, 0.86, n.z) + 0.42 * k.smoothstep(line - 0.04, 0.15, co.z)
    return 0, k.smoothstep(line - 0.021, line + 0.021, co.z), sun


def shade(sh: k.Shader) -> None:
    moss = sh.edge(1, 0.14)
    stone = sh.math("SUBTRACT", 1.0, moss)
    # Flecks of sandstone, with broad planes in paint to keep the silhouette smooth.
    facets = sh.node("ShaderNodeTexVoronoi", feature="F1")
    sh.link(sh.scaled_pos((15, 14, 16)), facets.inputs["Vector"])
    value = sh.node_out_bw(facets.outputs["Color"])
    sh.tint(sh.ramp(value, 0.46, 0.86), STONE_TOP, 0.42)
    sh.tint(sh.ramp(value, 0.42, 0.12), STONE_LOW, 0.38)
    sh.noise(stone, size=0.104, amount=0.19, depth=0.00038)
    sh.spots(stone, size=0.064, radius=0.143, colour=(0.19, 0.11, 0.043), amount=0.33)
    sh.region(0, PATCH, width=0.1)
    for s in (-1, 1):
        accent = sh.oval((s * 0.172, 0, 0.313), (0, -1, 0), (0.006, 0.009), turn=-31 * s)
        sh.tint(accent, (0.55, 0.391, 0.118), 0.85)
    # The left marking flicks towards the nose, tapering just below eye level.
    sh.tint(sh.oval((-0.079, 0, 0.342), (0, -1, 0), (0.059, 0.01), turn=19, soft=0.19), PATCH)
    sh.tint(sh.oval((-0.047, 0, 0.355), (0, -1, 0), (0.028, 0.004), turn=32), PATCH)

    # Break the big light-to-dark sweep into overlapping daubs. The same strokes go
    # from forest green to grass green in shade and from lime to gold on a crest.
    light = sh.masks[2]
    for scale, strength in [((16, 16, 12), 0.299), ((33, 33, 25), 0.14)]:
        tuft = sh.node("ShaderNodeTexVoronoi", feature="F1")
        sh.link(sh.scaled_pos(scale), tuft.inputs["Vector"])
        tip = sh.ramp(tuft.outputs["Distance"], 0.516, 0.41)
        lift = sh.math("MULTIPLY", strength, sh.math("SUBTRACT", tip, 0.48))
        light = sh.math("ADD", light, lift)
        sh.add_height(sh.math("MULTIPLY", moss, tip), 0.00033)
    green = sh.mix(MOSS_DARK, MOSS, sh.ramp(light, 0.17, 0.65))
    green = sh.mix(green, MOSS_LIGHT, sh.ramp(light, 0.63, 1.02))
    green = sh.mix(green, TIPS, sh.ramp(light, 1.016, 1.244))
    sh.colour = sh.mix(sh.colour, green, moss)
    sh.noise(moss, size=0.062, amount=0.15, depth=0.00036)
    # Short streaks on the sunward side of the front clumps.
    for x, z, w, h, angle in [(-0.287, 0.507, 0.011, 0.03, -39), (-0.26, 0.528, 0.007, 0.012, -31),
                              (-0.095, 0.579, 0.011, 0.031, -42), (-0.064, 0.593, 0.008, 0.013, -25),
                              (0.071, 0.563, 0.012, 0.024, 39), (0.094, 0.576, 0.007, 0.016, 48),
                              (0.24, 0.514, 0.009, 0.024, 35), (0.275, 0.083, 0.009, 0.026, 28),
                              (-0.235, 0.117, 0.008, 0.024, -21)]:
        brush = sh.oval((x, 0, z), (0, -1, 0), (w, h), turn=angle, soft=0.4)
        sh.tint(sh.math("MULTIPLY", moss, brush), TIPS, 0.64)


# ---- 3. faces --------------------------------------------------------------------------------
def eyes(bvh, centre, mats, tag="") -> list:
    small = bool(tag)
    parts = []
    for s in (1, -1):
        direction = (0.515 * s, -1, 0.051) if small else (0.54 * s, -1, 0.122)
        parts += k.cartoon_eye(bvh, centre, direction, mats, s, tag=tag,
                               size=(0.042, 0.044) if small else (0.068, 0.081),
                               iris="M_BudIris" if small else "M_Iris", white=(0.96, 0.79, 0.47),
                               iris_share=(0.71, 0.84) if small else (0.58, 0.794),
                               look=(-0.176 if small else -0.31, -0.018),
                               lid_width=0.004 if small else 0.008, segs=16 if small else 30)
    return parts


def smile(bvh, mat):
    """A short V with rounded ends and a soft point at the bottom."""
    line = []
    for x, z in [(-0.037, 0.284), (-0.033, 0.283), (-0.025, 0.276), (-0.01, 0.26),
                 (0, 0.254), (0.01, 0.26), (0.025, 0.276), (0.033, 0.283), (0.037, 0.284)]:
        loc, normal = k.surface(bvh, (x, 0, z), (0, -1, 0))
        line.append(loc + normal * 0.002)
    widths = [0.004, 0.009, 0.011, 0.012, 0.012, 0.012, 0.011, 0.009, 0.004]
    return k.part("VSmile", k.tube(line, widths, 9), mat, smooth=True, label="Mouth")


def little_smile(bvh, mat, name):
    """A dark lip around a triangular opening, and a pink tongue in the lower curve."""
    bm = bmesh.new()
    colours = {}
    strips = []
    ink, inside, pink = (0.008, 0.001, 0), (0.112, 0.008, 0.004), (0.69, 0.066, 0.049)
    for i in range(17):
        t = math.radians(-84 + 168 * i / 16)
        u, h = math.sin(t), math.cos(t)
        low, high = -0.032 - 0.041 * h, -0.032 + 0.008 * h
        rim = min(0.29, 0.005 / (high - low))
        tongue = 0.47 - 0.81 * u * u
        edge = max(rim + 0.04, tongue)
        row = []
        for a, lift, colour in [(0, 0.003, ink), (rim, 0.004, ink),
                                (rim + 0.022, 0.004, pink if tongue > rim else inside),
                                (edge, 0.005, pink if tongue > rim else inside),
                                (edge + 0.03, 0.005, inside), (0.97 - rim, 0.004, inside),
                                (1 - rim, 0.004, ink), (1, 0.003, ink), (1, -0.007, ink), (0, -0.007, ink)]:
            loc, _ = k.surface(bvh, (0.028 * u, 0, low + a * (high - low)), (0, -1, 0))
            v = bm.verts.new(loc - Vector((0, lift, 0)))
            colours[v] = colour
            row.append(v)
        strips.append(row)
    for a, b in zip(strips, strips[1:]):
        for j in range(len(a)):
            bm.faces.new((a[j - 1], a[j], b[j], b[j - 1]))
    bm.faces.new(strips[0])
    bm.faces.new(strips[-1][::-1])
    return k.part(name + " smile", bm, mat, smooth=True, colours=colours,
                  label=name + " mouth", group="Buddy mouths", facing=Vector((0, -1, 0)))


def buddy(name, bone, centre, radius, lean, mats):
    stone = little_stone(name, radius)
    k.paint_fields(stone, base_colour, hair_masks)
    bvh = k.body_bvh(stone)
    parts = eyes(bvh, Vector(), mats, bone[-1])
    if bone == "bud.C":
        loc, _ = k.surface(bvh, Vector(), (0, -1, -0.38))
        path = [loc + Vector(offset) for offset in [(0, 0.016, 0), (0, -0.013, -0.008),
                                                    (0, -0.05, -0.037), (0, -0.079, -0.077)]]
        beak = k.tube(path, [0.034, 0.038, 0.026, 0.004], 10)
        parts.append(k.part("Beak", beak, mats["M_Beak"], smooth=True, label="Beak"))
    else:
        parts.append(little_smile(bvh, mats["M_Mouth"], name))
    turn = Matrix.Rotation(math.radians(lean), 4, 'Y')
    # The two smiles tip upwards, clear of the moss even as the boulder breathes.
    yaw = 19 if bone == "bud.C" else math.copysign(4, lean)
    pitch = -11 if bone == "bud.C" else -19
    place = (Matrix.Translation(Vector(centre)) @ Matrix.Rotation(math.radians(yaw), 4, 'Z')
             @ turn @ Matrix.Rotation(math.radians(pitch), 4, 'X'))
    for ob in [stone] + parts:
        ob.data.transform(place)
        ob.data.update()
        k.ride(ob, {bone: 1})
    return stone, parts


def hold_face(body):
    """Keep the stone under the markings and smile on the same bone as the eyes during the slam."""
    for v in body.data.vertices:
        x, y, z = v.co
        weight = k.smoothstep(-0.102, -0.243, y) * k.smoothstep(0.138, 0.223, z) * k.smoothstep(0.616, 0.493, z)
        if weight:
            for g in v.groups:
                g.weight *= 1 - weight
            body.vertex_groups["head"].add([v.index], weight, "ADD")


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.2, 0.34), (0, 0.04, 0.34), (0, -0.1, 0.35), (0, -0.15, 0.37), (0, -0.19, 0.38), (0, -0.34, 0.38)]
FRONT = [(0.2, -0.16, 0.25), (0.2, -0.06, 0.16), (0.2, -0.1, 0.05), (0.2, -0.25, 0.02)]  # the wrist at the stub's back
HIND = [(0.2, 0.15, 0.25), (0.2, 0.26, 0.16), (0.2, 0.21, 0.05), (0.2, 0.06, 0.02)]
BUD_BONES = [("bud.C", (0, 0.04, 0.55), (0, 0.06, 0.92), "spine"),
             ("bud.L", (0.24, 0.01, 0.46), (0.33, 0.0, 0.8), "spine"),
             ("bud.R", (-0.24, 0.01, 0.46), (-0.33, 0.0, 0.8), "spine")]
SPECS, LEGS = k.quadruped_bones(SPINE, FRONT, HIND, None, BUD_BONES)
GROUND = 0.04
FLOOR = 0.02


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90


def idle_pose(t: float) -> tuple:
    """Slow breathing (the boulder swells), a little sway, the buddies bobbing and looking round on
    beats of their own."""
    w = 2 * math.pi * t
    b = math.sin(w)
    rot = {
        "hips": (0, 1.5 * math.sin(w + 0.4), 0),
        "spine": (1.2 * b, 0, 1.0 * math.sin(w - 0.5)),
        "chest": (-1.0 * b, 0, 0),
        "head": (-2.0 * math.sin(w + 1.0), 0, 2.5 * math.sin(w)),
        "bud.C": (5 * math.sin(2 * w + 0.3), 0, 9 * math.sin(w + 0.9)),
        "bud.L": (4 * math.sin(2 * w + 1.6), 6 * math.sin(w + 2.0), 12 * math.sin(w - 0.4)),
        "bud.R": (4 * math.sin(2 * w + 2.7), -6 * math.sin(w + 0.6), -10 * math.sin(w + 1.9)),
    }
    loc = {"hips": (0.003 * math.sin(w + 0.4), 0, -0.004 * (1 - math.cos(w)) / 2)}
    return rot, loc, {"spine": 1.0 + 0.012 * b, "bud.C": 1.0 + 0.03 * math.sin(2 * w + 1.0),
                      "bud.L": 1.0 + 0.03 * math.sin(2 * w + 2.0), "bud.R": 1.0 + 0.03 * math.sin(2 * w)}


ATTACK_FRAMES = 42
ATTACK_KEYS = [  # rock back, roll forward in a body slam, buddies late, overshoot, settle
    (0, {}, {}, {}),
    (10, {"hips": (0, 0, 0), "spine": (7, 0, 0), "chest": (4, 0, 0), "head": (5, 0, 0),
          "bud.C": (-6, 0, 0), "bud.L": (-5, 0, 6), "bud.R": (-5, 0, -6)},
     {"hips": (0, 0.02, -0.012)}, {"spine": 0.95}),
    (16, {"hips": (-5, 0, 0), "spine": (-9, 0, 0), "chest": (-6, 0, 0), "head": (-6, 0, 0),
          "bud.C": (18, 0, 0), "bud.L": (16, 0, -4), "bud.R": (16, 0, 4)},
     {"hips": (0, -0.025, -0.006)}, {"spine": 1.06}),
    (19, {"hips": (-6, 0, 0), "spine": (-12, 0, 0), "chest": (-8, 0, 0), "head": (-8, 0, 0),
          "bud.C": (24, 0, 0), "bud.L": (22, 0, -8), "bud.R": (22, 0, 8)},
     {"hips": (0, -0.03, -0.012)}, {"spine": 0.94}),
    (25, {"hips": (3, 0, 0), "spine": (3, 0, 0), "head": (2, 0, 0), "bud.C": (-10, 0, 0), "bud.L": (-12, 0, 4), "bud.R": (-12, 0, -4)},
     {"hips": (0, -0.02, -0.008)}, {"spine": 1.02}),
    (32, {"hips": (-1, 0, 0), "bud.C": (5, 0, 0), "bud.L": (4, 0, 0), "bud.R": (4, 0, 0)}, {"hips": (0, -0.004, 0.0)}, {}),
    (42, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"hips": (2, 0, 3), "spine": (8, 0, 0), "head": (8, 0, -4), "bud.C": (-22, 0, 8), "bud.L": (-18, 10, 10), "bud.R": (-18, -10, -12)},
     {"hips": (0, 0.03, -0.01)}, {"spine": 0.94}),
    (8, {"hips": (2, 0, 0), "spine": (-2, 0, 0), "bud.C": (12, 0, -6), "bud.L": (10, -6, -8), "bud.R": (10, 6, 8)},
     {"hips": (0, 0.015, -0.004)}, {}),
    (14, {"bud.C": (-5, 0, 2), "bud.L": (-4, 2, 3), "bud.R": (-4, -2, -3)}, {"hips": (0, 0.004, 0)}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 27


def walk_pose(t: float) -> tuple:
    """A slow rolling waddle on four stubs, the buddies bouncing a beat after each step."""
    rot, loc, scale = k.quad_walk(t, swing=11, fold=26, bob=0.008, sink=0.006, roll=3)
    w = 2 * math.pi * t
    rot["bud.C"] = (6 * math.cos(2 * w - 1.0), 0, 4 * math.sin(w - 0.6))
    rot["bud.L"] = (5 * math.cos(2 * w - 1.4), 0, 7 * math.sin(w - 0.9))
    rot["bud.R"] = (5 * math.cos(2 * w - 1.2), 0, 7 * math.sin(w - 0.3))
    return rot, loc, scale


def clips(rig, body) -> None:
    k.build_clips(rig, idle_pose, k.sampled(attack_pose, ATTACK_FRAMES), idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(hit_pose, HIT_FRAMES), "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    print("planted feet, out of reach (m):", k.plant_feet(rig, ["attack", "hit", "idle"], LEGS, GROUND, FLOOR, release=5))
    print("feet raised to the ground (m):", k.lift_feet(rig, ["walk", "attack", "hit", "idle"], LEGS, FLOOR))
    print("soles raised to the ground (m):", t6.ground_soles(rig, body, ["walk", "attack", "hit", "idle"], LEGS))


def main() -> None:
    a = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    # Leave the eye reflections to the two painted highlights in the showcase as well.
    eye_shader = next(n for n in mats[k.EYE_MATERIAL].node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    eye_shader.inputs["Specular IOR Level"].default_value = 0
    body = k.soft_body("Rockcor", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    bvh = k.body_bvh(body)
    face = eyes(bvh, HEAD, mats) + [smile(bvh, mats["M_Dark"])]
    rig = k.build_rig("Rockcor", SPECS)
    k.skin_body(body, rig)
    hold_face(body)
    k.attach_parts(body, {"head": face})
    stones = []
    for spec in BUDDIES:
        stone, parts = buddy(*spec, mats)
        stones.append(stone)
        face.extend(parts)
    k.join_all(body, stones)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size,
                roughness=0.86, ao=0.48, top=0.07, rich=0.48)
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, face)


main()
