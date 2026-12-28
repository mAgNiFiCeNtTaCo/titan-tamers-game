"""Builds Crownadon (the golden cosmic legend at the top of the ladder) in headless Blender and exports
it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_crownadon.py -- \
      --out assets/titans/crownadon.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the ladder titans' extra parts in ladder_kit.py; the recipe is
docs/titan-bar.md.

From the card: a towering golden kaiju standing upright on thick legs: a broad chest of big rounded
armour plates, a belly of wide horizontal plates, short strong arms with claws, a long heavy tail
curling up behind with a ridge of plates. A friendly dragon head with a long smiling snout,
bright amber eyes, and a crown of faceted gold crystals. Two great golden feathered wings raised high
from its back and dusted with stars. Pale yellow through amber to plum in the deepest shadows.
About 4 m to the wing tips (3.55 m to the crown). A stage 3 titan with no evolution line. Front faces -Y.
The sparkles glow (titan_kit.bake_glow).

Moves with weight, sampled on every frame, feet held where they stand: `idle` (3 s: breathing, the
wings slowly lifting, the tail swaying), `attack` (1.6 s: "smash": it rears back with the wings spread
wide and slams its arms down, the wings beating forward), `hit` (0.8 s) and `walk` (1.3 s: a
stomping stride, the tail swinging).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import ladder_kit as lk  # noqa: E402

TITAN_ID = "crownadon"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((0.25, 0.066, 0.034), 0.3, 0.0, 0.0),
    "M_Pupil": ((0.021, 0.002, 0.014), 0.3, 0.0, 0.0),
    "M_Dark": ((0.016, 0.001, 0.005), 0.8, 0.0, 0.0),
    "M_Plate": ((0.84, 0.463, 0.0), 0.4, 0.49, 0.0),
    "M_Armour": ((1, 1, 1), 0.386, 0.63, 0.0),
    "M_Feather": ((1, 1, 1), 0.425, 0.56, 0.0),
    "M_Spark": ((1, 0.86, 0.47), 0.4, 0.0, 1.8),
    "M_Crystal": ((1, 1, 1), 0.36, 0.48, 0.0),
    "M_Claw": ((0.98, 0.76, 0.126), 0.38, 0.0, 0.0),
}
PLUM = Vector((0.134, 0.012, 0.052))
COPPER = Vector((0.68, 0.136, 0.0))
GOLD = Vector((0.82, 0.474, 0.0))
LIGHT = Vector((1.0, 0.766, 0.0))
GLEAM = Vector((1.0, 0.96, 0.274))
SPARK = (1.0, 0.92, 0.6)

# Keep the original joints. Sculpt the longer neck, outstretched hands and curled tail around them.
HEAD = Vector((0.0, -0.32, 2.32))
SKULL = Vector((0, -0.32, 2.77))
SNOUT = Vector((0, -0.686, 2.605))

ARM = [(0.42, -0.12, 1.72), (0.6, -0.2, 1.42), (0.56, -0.42, 1.28), (0.54, -0.55, 1.2)]  # shoulder, elbow, wrist, fingertips
LEG = [(0.34, 0.08, 0.86), (0.42, -0.1, 0.5), (0.4, 0.04, 0.14), (0.4, -0.3, 0.03)]  # hip, knee, ankle, toe
HAND = (0.737, -0.497, 1.222)
FOOT = (0.4, -0.12, 0.09)
TAIL = [((0, 0.36, 0.84), 0.32), ((0.06, 0.78, 0.6), 0.27), ((0.22, 1.12, 0.45), 0.21), ((0.48, 1.32, 0.38), 0.16),
        ((0.78, 1.36, 0.38), 0.12), ((1.02, 1.24, 0.46), 0.08), ((1.16, 1.02, 0.58), 0.05)]
WROOT = [(0.22, 0.26, 1.88), (0.7, 0.42, 2.3), (1.12, 0.46, 2.72)]  # wing root, elbow, wrist (+X side)
CURL = [TAIL[0], ((0.10, 0.76, 0.62), 0.285), ((0.42, 1.02, 0.44), 0.248),
        ((0.78, 1.12, 0.41), 0.217), ((1.12, 1.11, 0.5), 0.2), ((1.27, 1.04, 0.76), 0.169),
        ((1.25, 0.94, 1.03), 0.14), ((1.17, 0.84, 1.27), 0.108), ((1.18, 0.76, 1.47), 0.077),
        ((1.3, 0.72, 1.63), 0.054), ((1.46, 0.71, 1.7), 0.027)]
SHOULDER, ELBOW = (0.47, -0.115, 1.87), (0.748, -0.19, 1.55)
TRI_BUDGET_BODY = 9400
VOXEL = 0.01
RELAX = 14


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Hips", [((0, 0.1, 0.9), (0.48, 0.4, 0.34))])
    blobs += k.labelled("Belly", [((0, -0.06, 1.28), (0.48, 0.446, 0.57))])
    blobs += k.labelled("Chest", [((0, -0.08, 1.79), (0.56, 0.405, 0.41))])
    blobs += k.labelled("Neck", k.chain((0, -0.055, 1.97), tuple(SKULL), 0.307, 0.236, 4))
    blobs += k.labelled("Head", [(tuple(SKULL), (0.368, 0.354, 0.334))])
    blobs += k.labelled("Snout", [(tuple(SNOUT), (0.241, 0.282, 0.154)),
                                  ((0, -0.694, 2.479), (0.215, 0.264, 0.108))])
    for s in (1, -1):
        blobs += k.labelled("Head", [((0.19 * s, -0.47, 2.63), (0.151, 0.194, 0.155))])
        arm, leg = f"{k.side(s)} arm", f"{k.side(s)} leg"
        blobs += k.labelled(arm, [(tuple(sx(SHOULDER, s)), (0.216, 0.219, 0.218))], "Arms")
        blobs += k.labelled(arm, k.chain(sx(SHOULDER, s), sx(ELBOW, s), 0.166, 0.133, 3), "Arms")
        blobs += k.labelled(arm, k.chain(sx(ELBOW, s), sx(HAND, s), 0.158, 0.115, 3), "Arms")
        blobs += k.labelled(f"{k.side(s)} hand", [(tuple(sx(HAND, s)), (0.171, 0.146, 0.13))], "Hands")
        blobs += k.labelled(leg, [(tuple(sx(LEG[0], s)), (0.276, 0.29, 0.3))], "Legs")
        blobs += k.labelled(leg, k.chain(sx(LEG[0], s), sx(LEG[1], s), 0.27, 0.216, 2), "Legs")
        blobs += k.labelled(leg, k.chain(sx(LEG[1], s), sx(LEG[2], s), 0.185, 0.163, 2), "Legs")
        blobs += k.labelled(f"{k.side(s)} foot", [(tuple(sx(FOOT, s)), (0.207, 0.279, 0.112))], "Feet")
    blobs += k.labelled("Tail", k.path_chain(CURL, 5))
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    # A violet bounce under the chin and tail, amber flanks and a warm yellow face.
    face = k.smoothstep(2.39, 2.65, co.z)
    shade = PLUM.lerp(COPPER, k.smoothstep(-1.04, -0.31, n.z))
    light = k.smoothstep(-0.31, 0.58, n.z - n.y * 0.28 + face * 0.19)
    return tuple(shade.lerp(GOLD, light).lerp(LIGHT, 0.17 * light ** 3))


def tail_coordinate(co: Vector) -> float:
    """Position along the curling tail for the seams between bands of armour."""
    if co.y < 0.37:
        return 0.0
    # Blend projections onto neighbouring segments. Choosing the nearest one
    # alone leaves flat spots on the outside of each bend.
    total, along = 0.0, 0.0
    for i, ((a, ra), (b, rb)) in enumerate(zip(CURL, CURL[1:])):
        delta = Vector(b) - Vector(a)
        offset = co - Vector(a)
        t = offset.dot(delta) / delta.length_squared
        width = (ra + rb) * 0.5 + 0.067
        weight = math.exp(-(offset - delta * 0.5).length_squared / width ** 2)
        along += weight * (i + t)
        total += weight
    return max(0, min(1, along / (total * (len(CURL) - 1)))) if total else 0.0


def masks(co: Vector, n: Vector) -> tuple:
    scale = k.smoothstep(-0.12, 0.23, co.y) * k.smoothstep(0.72, 0.41, co.y)
    return scale, k.smoothstep(2.44, 2.14, co.z), tail_coordinate(co)


def shade(sh: k.Shader) -> None:
    # One band per section, so the seams get closer as the curl narrows.
    phase = sh.math("MULTIPLY", sh.masks[2], len(CURL) - 1)
    band = sh.math("PINGPONG", phase, 0.5)
    seams = sh.math("MULTIPLY", sh.ramp(band, 0.009, 0.061, 1, 0), sh.ramp(phase, 0.53, 0.81))
    sh.tint(seams, (0.133, 0.016, 0.034), 0.72)
    sh.add_height(seams, -0.002)
    sh.noise(1.0, size=0.18, amount=0.078)
    sh.noise(1.0, size=0.055, amount=0.028, depth=0.0003)
    sh.scales(sh.masks[0], size=0.209, dark=0.21, depth=0.0018, jitter=0.06)
    # Trace the edge of each shoulder plate on the sculpt itself. The line
    # sweeps down over the deltoid and turns up as it wraps around the arm.
    x, y, z = sh.math("ABSOLUTE", sh.comp(0)), sh.comp(1), sh.comp(2)
    offset = sh.math("SUBTRACT", x, 0.575)
    arc = sh.math("MULTIPLY", 1.28, sh.math("MULTIPLY", offset, offset))
    dist = sh.math("SUBTRACT", sh.math("SUBTRACT", z, 1.766), arc)
    arm = sh.math("MULTIPLY", sh.ramp(x, 0.39, 0.49), sh.ramp(y, 0.15, 0.015))
    for at, width, colour, amount in ((0.035, 0.062, COPPER, 0.87), (0.0, 0.021, PLUM, 0.95)):
        edge = sh.math("ABSOLUTE", sh.math("SUBTRACT", dist, at))
        line = sh.math("MULTIPLY", arm, sh.ramp(edge, 0.003, width, 1, 0))
        sh.tint(line, tuple(colour), amount)
        sh.add_height(line, -0.001)
    sh.glow_spots(sh.masks[1], size=0.144, radius=0.132, colour=SPARK, glow=(1, 0.71, 0.22), hot=(1, 1, 0.87))
    front = sh.ramp(y, 0.06, -0.16)
    for s in (1, -1):
        knee = sh.oval((0.422 * s, -0.31, 0.501), (0, -1, 0), (0.158, 0.136), soft=0.17)
        inner = sh.oval((0.422 * s, -0.31, 0.51), (0, -1, 0), (0.146, 0.118), soft=0.18)
        inner = sh.math("MULTIPLY", inner, front)
        sh.tint(sh.math("MULTIPLY", knee, front), tuple(PLUM), 0.92)
        sh.tint(inner, tuple(GOLD), 0.94)
        sh.add_height(inner, 0.004)
        for x, z, w, h, a in [(0.425, 0.83, 0.021, 0.105, 19), (0.49, 0.89, 0.014, 0.025, 20),
                              (0.448, 0.557, 0.041, 0.019, -21), (0.527, 1.971, 0.054, 0.019, -29),
                              (0.605, 1.918, 0.017, 0.015, 0),
                              (0.078, 2.71, 0.035, 0.013, -14), (0.171, 2.65, 0.029, 0.011, 9)]:
            shine = sh.oval((x * s, 0, z), (0, -1, 0), (w, h), turn=a * s, soft=0.35)
            shine = sh.math("MULTIPLY", shine, front)
            sh.tint(shine, SPARK)
            sh.add_glow(shine, (0.6, 0.35, 0.06))


# ---- 3. hard parts ---------------------------------------------------------------------------
def eye_seats(body) -> None:
    """Give each eye a nearly upright plane above the muzzle, easing it into the cheek."""
    for s in (1, -1):
        centre = sx((0.208, -0.632, 2.841), s)
        n = Vector((0.60 * s, -0.8, 0.055)).normalized()
        for v in body.data.vertices:
            rel = v.co - centre
            falloff = k.smoothstep(0.245, 0.099, rel.length)
            v.co -= n * (rel.dot(n) * falloff)
    body.data.update()


def build_head(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = []
    for s in (1, -1):
        parts += k.cartoon_eye(bvh, sx((0.208, -0.32, 2.841), s), (0, -1, 0), mats, s,
                               size=(0.113, 0.093),
                               white=(1, 0.92, 0.81), iris_share=(0.655, 0.83), look=(-0.217, -0.041),
                               lid_width=0.018, slant=3, segs=32)
        # Arched gold brow and a pair of swept cheek scales framing the face.
        brow = []
        for j in range(11):
            a = math.radians(158 - j * 13)
            x = 0.201 + 0.142 * math.cos(a)
            z = 2.848 + 0.13 * math.sin(a) + 0.012 * math.cos(a)
            p, _ = k.surface(bvh, (x * s, -0.32, z), (0, -1, 0))
            brow.append(p)
        parts.append(k.part(f"Brow{s}", k.tube(brow, [0.012 + 0.019 * math.sin(math.pi * j / 10)
                                                      for j in range(11)], 7), mats["M_Plate"],
                            smooth=True, label="Brow ridges"))
        for j in range(2):
            loc, _ = k.surface(bvh, (0, -0.377, 2.663 + j * 0.108), (s, 0, 0))
            d = Vector((0.75 * s, 0.9, 0.38 + j * 0.14)).normalized()
            bm = lk.feather(loc - d * 0.072, d, (0.74 * s, -0.6, 0), 0.215, 0.119, 0.079, steps=5)
            parts.append(k.part(f"Cheek{s}.{j}", bm, mats["M_Plate"], smooth=True, label="Cheek scales"))
        loc, nrm = k.surface(bvh, SNOUT, (0.41 * s, -1, 0.29))
        parts.append(k.part(f"Nostril{s}", k.ellipsoid(loc - nrm * 0.007, Vector((0.019, 0.018, 0.031)),
                                                        (10, 6), Matrix.Rotation(0.53 * s, 3, 'Y')),
                            mats["M_Dark"], smooth=True, label="Nostrils"))
    # A shallow smile, flicking upwards at the cheeks.
    pts, radii = [], []
    for i in range(-16, 17):
        t = abs(i) / 16
        a = i * math.pi / 30
        z = 2.51 + 0.009 * math.sin(t * 3 * math.pi) + 0.118 * k.smoothstep(0.21, 1, t)
        p, n = k.surface(bvh, (0, -0.71, z), (math.sin(a), -math.cos(a), 0))
        pts.append(p + n * 0.005)
        radii.append(0.009 + 0.003 * t if abs(i) != 16 else 0.003)
    parts.append(k.part("Smile", k.tube(pts, radii, 7), mats["M_Dark"], smooth=True, label="Smile"))
    # Jewel facets change from violet reflections at the roots to sunlight at the tips.
    crest = [(0, 0, 0.539, 0.122), (0, -0.31, 0.215, 0.067)]
    for s in (-1, 1):
        crest += [(0.146 * s, 0.056, 0.424, 0.089), (0.238 * s, -0.018, 0.472, 0.104),
                  (0.301 * s, 0.028, 0.264, 0.075)]
    for i, (x, y, h, r) in enumerate(crest):
        loc, _ = k.surface(bvh, SKULL + Vector((x, y, 0)), (0, 0, 1))
        d = Vector((x * 3.4, 0.18 if i != 1 else -0.53, 1 if abs(x) < 0.3 else 0.42)).normalized()
        root = loc - d * 0.058
        bm = lk.crystal(root, d, h, r, sides=5, twist=0.18 * i)
        colours = {}
        for v in bm.verts:
            t = (v.co - root).dot(d) / h
            c = PLUM.lerp(GOLD, k.smoothstep(0.13, 0.64, t))
            sheen = 0.35 * k.smoothstep(0.0, r * 0.77, -(v.co - root).y + t * h * d.y)
            colours[v] = c.lerp(GLEAM, min(1, sheen + k.smoothstep(0.28, 0.96, t)))
        parts.append(k.part(f"Crown{i}", bm, mats["M_Crystal"], colours=colours, label="Crown", group="Crystal"))
    return parts


def build_plates(body, mats: dict) -> list:
    """A ridge of golden plates down the back of the neck and along the tail, standing up from the skin,
    smaller towards the tail tip; one joined part that follows the skin under each plate."""
    bvh = k.body_bvh(body)
    bms = []
    for (y, z, size) in ((-0.01, 2.66, 0.16), (0.05, 2.427, 0.15), (0.12, 2.22, 0.15),
                         (0.19, 1.99, 0.15), (0.24, 1.75, 0.15), (0.3, 1.5, 0.15), (0.36, 1.25, 0.15)):
        hit, hn = k.surface(bvh, Vector((0, y - 0.3, z)), Vector((0, 1.0, 0.25)))
        bms.append(k.fang(hit - hn * 0.02, hn, Vector((0, 0, 1)), size * 1.2, size * 0.9, flat=0.7))
    path = k.path_chain(CURL, 2)
    for i in range(1, len(path) - 2):
        c, r = Vector(path[i][0]), path[i][1][0]
        along = (Vector(path[i + 1][0]) - c).normalized()
        guide = Vector((-k.smoothstep(0.68, 1.22, c.x), 0, max(0.14, 1 - c.z))) if i > 5 else Vector((0, 0, 1))
        up = (guide - along * along.dot(guide)).normalized()
        hit, hn = k.surface(bvh, c, up)
        size = 0.046 + 0.57 * r
        along = Matrix.Rotation(math.radians(5 if i % 2 else -5), 3, hn) @ along  # neighbours never share a plane
        bms.append(k.fang(hit - hn * (0.02 + 0.004 * (i % 2)), hn, along, size * 1.1, size * 0.79, flat=0.64))
    return [k.part("Plates", lk.join(bms, "back plates"), mats["M_Plate"], label="Back plates", group="Plates")]


def wing_spar(path, radii):
    """Lay the curve flat while sweeping so that the tube always uses the
    same up axis, even where the wing turns nearly vertical."""
    turn = Matrix.Rotation(math.pi / 2, 3, "X")
    bm = k.tube([turn @ v for v in path], radii, 10)
    bmesh.ops.transform(bm, matrix=turn.transposed().to_4x4(), verts=bm.verts)
    return bm


def wing(s: int, mats: dict) -> list:
    """Overlapping sweeps of gold. Each feather grows from the same rising curve,
    with a shorter row over the roots and a dark, starry fold against the leading edge."""
    side = k.side(s)
    w = {"label": f"{side} wing", "group": "Wings", "smooth": True}
    parts = []
    # Trace the leading edge from the shoulder to the high inside point.
    arc = [(0.186, 0.122, 1.89), (0.45, 0.256, 2.072), (0.666, 0.324, 2.26),
           (0.79, 0.382, 2.51), (0.856, 0.42, 2.8), (0.948, 0.456, 3.06),
           (1.11, 0.49, 3.239), (1.343, 0.53, 3.44), (1.53, 0.568, 3.64)]
    edge = [sx(p, s) for p in arc]
    parts.append(k.part(f"WingArm{s}", wing_spar(edge, [0.13, 0.135, 0.129, 0.127, 0.121, 0.127, 0.091, 0.06, 0.006]),
                        mats["M_Plate"], **w))
    # A gold lip hides the square feather roots on the inside of the fan.
    rim = [v + Vector((0, -0.112, 0)) for v in edge[:-1]] + [edge[-1]]
    parts.append(k.part(f"WingRim{s}", wing_spar(rim, [0.071, 0.068, 0.059, 0.052, 0.047, 0.053, 0.055, 0.041, 0.004]),
                        mats["M_Plate"], **w))
    # Tip, width and point of attachment along the curve.
    fan = [(2.025, 3.987, 0.483, 5.46), (2.119, 3.622, 0.451, 4.93), (2.058, 3.232, 0.45, 4.28),
           (1.945, 2.925, 0.406, 3.67), (1.85, 2.647, 0.392, 3.1), (1.728, 2.37, 0.36, 2.63),
           (1.582, 2.142, 0.32, 2.28), (1.38, 1.971, 0.312, 1.996), (1.167, 1.848, 0.287, 1.68),
           (0.967, 1.79, 0.266, 1.41), (0.779, 1.754, 0.247, 1.08)]
    stars = []
    for row in range(2):
        for i, (x, z, width, at) in enumerate(fan):
            base = edge[int(at)].lerp(edge[int(at) + 1], at % 1)
            base.x += s * 0.062
            base.y += 0.008 - row * 0.062
            tip = sx((x, base.y + 0.154 + i * 0.018, z), s)
            if row:
                tip = base.lerp(tip, 0.521)
                tip.y -= 0.112
                width *= 0.78
            delta = tip - base
            length, d = delta.length, delta.normalized()
            flat = Vector((0, 1, 0))
            normal = (flat - d * d.y).normalized()
            bm = lk.feather(base, d, flat, length, width, 0.105 if not row else 0.08, curl=0.03, steps=7, sides=8)
            colours = {}
            for v in bm.verts:
                t = (v.co - base).dot(d) / length
                across = abs((v.co - base).dot(d.cross(normal))) / width
                if row:
                    c = PLUM.lerp(COPPER, k.smoothstep(0.11, 0.51, t))
                    c = c.lerp(GOLD, k.smoothstep(0.24, 0.68, t)).lerp(LIGHT, k.smoothstep(0.65, 1, t))
                else:
                    c = COPPER.lerp(GOLD, k.smoothstep(0.04, 0.47, t))
                    c = c.lerp(LIGHT, k.smoothstep(0.39, 0.86, t)).lerp(GLEAM, k.smoothstep(0.87, 1, t))
                colours[v] = c.lerp(COPPER, k.smoothstep(0.34, 0.48, across) * 0.66)
            parts.append(k.part(f"Feather{s}.{row}.{i}", bm, mats["M_Feather"], colours=colours, **w))
            if (row and i % 2) or (not row and i == 10):
                continue
            t = (0.34 if row else 0.73) + 0.065 * math.sin(i * 4.2)
            c = base + delta * t + normal * (0.03 * length * t * t - (0.04 if row else 0.052) * (1 - 0.6 * t))
            r = 0.05 if i % 3 == 0 else 0.022
            # Four points, with a deep keel sunk into the feather.
            star = bmesh.new()
            top, bottom = star.verts.new(c - 0.015 * normal), star.verts.new(c + 0.034 * normal)
            rays = [star.verts.new(c + Vector((math.cos(j * math.pi / 4), 0, 1.35 * math.sin(j * math.pi / 4)))
                                   * r * (0.29 if j % 2 else 1)) for j in range(8)]
            for j in range(8):
                star.faces.new((rays[j - 1], rays[j], top))
                star.faces.new((rays[j], rays[j - 1], bottom))
            stars.append(star)
    parts.append(k.part(f"Starlight{s}", lk.join(stars, "stars"), mats["M_Spark"], **w))
    return parts


def build_armour(body, mats: dict) -> dict:
    """Thin overlapping plates fitted to the front of the sculpt."""
    bvh = k.body_bvh(body)
    out = {"skin": []}

    def plate(name, label, profile, bone="skin", warmth=0.0):
        # A section gives x, z and relief above the surface. The upper edge
        # beds into the skin and the lower edge stands proud over the next row.
        bm = bmesh.new()
        colours = {}
        grid = []
        cols = (-1, -0.974, -0.88, -0.69, -0.46, -0.22, -0.05, 0, 0.05, 0.22, 0.46, 0.69, 0.88, 0.974, 1)
        for t in (0, 0.05, 0.12, 0.31, 0.56, 0.8, 0.91, 0.966, 1):
            row = []
            for u in cols:
                x, z, depth = profile(u, t)
                hit, _, _, _ = bvh.ray_cast(Vector((x, -1, z)), Vector((0, 1, 0)))
                edge = min(1 - abs(u), t, 1 - t)
                lift = depth * (0.59 + 0.41 * k.smoothstep(0, 0.11, edge))
                v = bm.verts.new(hit - Vector((0, lift, 0)))
                # A dark cut, a thin reflected edge and a broad face. The
                # centre fold catches light down the length of the belly.
                c = LIGHT.lerp(GOLD, k.smoothstep(0.24, 0.78, t))
                c = c.lerp(COPPER, min(1, warmth + 0.44 * abs(u) ** 3 + 0.43 * t ** 4))
                if u == 0 and bone == "skin":
                    c = c.lerp(GLEAM, 0.63)
                if t == 0.91:
                    c = c.lerp(LIGHT, 0.67)
                colours[v] = PLUM.lerp(c, k.smoothstep(0, 0.068, edge))
                row.append(v)
            if grid:
                for i in range(1, len(row)):
                    bm.faces.new((grid[-1][i - 1], grid[-1][i], row[i], row[i - 1]))
            grid.append(row)
        # Sink a skirt around the outline, then close it inside the body.
        border = grid[0] + [r[-1] for r in grid[1:-1]] + grid[-1][::-1] + [r[0] for r in grid[-2:0:-1]]
        back = [bm.verts.new(v.co + Vector((0, 0.087, 0))) for v in border]
        centre = bm.verts.new(sum((v.co for v in back), Vector()) / len(back) + Vector((0, 0.052, 0)))
        colours[centre] = PLUM
        for i, v in enumerate(back):
            colours[v] = PLUM
            bm.faces.new((border[i - 1], border[i], v, back[i - 1]))
            bm.faces.new((back[i - 1], v, centre))
        obj = k.part(name, bm, mats["M_Armour"], colours=colours, label=label, group="Armour", smooth=True)
        out.setdefault(bone, []).append(obj)
        return obj

    def band(name, label, bottom, height, width, rise, warmth=0.0):
        def profile(u, t):
            # The pointed front flattens into swept corners at the flanks.
            x = width * u * (1 - 0.18 * t ** 4 - 0.09 * (1 - t) ** 4)
            z = bottom + height * (1 - t) + rise * (abs(u) - 0.11 * u ** 6)
            return x, z, 0.013 + 0.046 * t + 0.016 * (1 - abs(u))
        plate(name, label, profile, warmth=warmth)

    for j, (z, h, width, rise, warmth) in enumerate(((0.686, 0.335, 0.321, 0.17, 0.34),
                                                     (0.934, 0.362, 0.382, 0.18, 0.08),
                                                     (1.209, 0.362, 0.414, 0.19, 0.0),
                                                     (1.482, 0.273, 0.387, 0.161, 0.0))):
        band(f"Belly{j}", "Belly plates", z, h, width, rise, warmth)
    band("Collar0", "Collar", 1.91, 0.212, 0.295, 0.134)
    band("Collar1", "Collar", 2.065, 0.218, 0.281, 0.132)

    for s, side in ((1, "L"), (-1, "R")):
        def breast(u, t):
            a = (u + 1) / 2
            x = 0.003 + 0.481 * a - 0.101 * a * (1 - t) ** 3 - 0.074 * a * t ** 5
            top = 1.943 + 0.151 * (1 - (1 - a) ** 2) - 0.065 * a ** 6
            bottom = 1.69 - 0.113 * (1 - (1 - a) ** 2) + 0.084 * a ** 6
            z = top * (1 - t) + bottom * t - 0.051 * a ** 5 * (1 - t) ** 3
            return s * x, z, 0.068 + 0.032 * t - 0.045 * a ** 3

        pec = plate(f"Pec{side}", "Chest plates", breast, "chest")
        # Paired brush strokes just below the upper bevel.
        face = k.body_bvh(pec)
        for j, (u, t, length) in enumerate(((-0.25, 0.22, 0.062), (0.19, 0.21, 0.018))):
            x, z, _ = breast(u, t)
            hit, normal, _, _ = face.ray_cast(Vector((x, -1, z)), Vector((0, 1, 0)))
            tangent = Vector((s, 0, 0.42))
            tangent = (tangent - normal * tangent.dot(normal)).normalized()
            frame = Matrix((tangent, normal.cross(tangent), normal)).transposed()
            bm = k.ellipsoid(hit, Vector((length, 0.011, 0.006)), (8, 4), frame)
            out["chest"].append(k.part(f"Shine{side}{j}", bm, mats["M_Spark"], smooth=True,
                                       label="Chest plates", group="Armour"))

        def cuff(u, t):
            x = 0.746 + 0.123 * u * (1 - 0.27 * t ** 3 - 0.26 * (1 - t) ** 4)
            z = 1.551 - 0.296 * t - 0.063 * u ** 2 * (1 - t) + 0.067 * abs(u) * t
            return s * x, z, 0.024 + 0.034 * (1 - abs(u))

        plate(f"Cuff{side}", "Gauntlets", cuff, f"forearm.{side}")
    return out


def build_claws(body, mats: dict) -> dict:
    bvh = k.body_bvh(body)
    out: dict = {}
    for s, side in ((1, "L"), (-1, "R")):
        hand = []
        for j, dx in enumerate((-0.096, 0.0, 0.096)):
            d = Vector((dx * s * 2, -1.0, -0.5))
            loc, _ = k.surface(bvh, sx(HAND, s) + Vector((dx * s, 0, 0)), d)
            hand.append(k.part(f"HandClaw{side}{j}", k.claw(loc - d.normalized() * 0.015, d, 0.159, 0.054, curl=0.55, rings=5), mats["M_Claw"],
                               smooth=True, label=f"{k.side(s)} hand claws", group="Claws"))
        out[f"hand.{side}"] = hand
        toes = []
        for j, dx in enumerate((-0.116, 0.0, 0.116)):
            d = Vector((dx * s * 1.5, -1.0, 0.1))
            loc, _ = k.surface(bvh, sx(FOOT, s) + Vector((dx * s, 0, 0)), d)
            toes.append(k.part(f"ToeClaw{side}{j}", k.claw(loc - d.normalized() * 0.02 + Vector((0, 0, 0.015)), d, 0.145, 0.056, rings=5),
                               mats["M_Claw"], smooth=True, label=f"{k.side(s)} toe claws", group="Claws"))
        out[f"foot.{side}"] = toes
    return out


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.08, 0.84), (0, 0.0, 1.2), (0, -0.06, 1.66), (0, -0.1, 1.92), tuple(HEAD + Vector((0, 0.05, -0.12))),
         tuple(HEAD + Vector((0, -0.3, 0.15)))]
WING_SPECS = [(f"wing.{side}", tuple(sx(WROOT[0], s)), tuple(sx(WROOT[2], s)), "chest") for s, side in ((1, "L"), (-1, "R"))]
SPECS, LEGS = k.biped_bones(SPINE, ARM, LEG, tail=[p for p, _ in TAIL], extra=WING_SPECS)
TAILB = k.tail_bones(SPECS)
GROUND = 0.06
FLOOR = 0.03


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90


def idle_pose(t: float) -> tuple:
    """Breathing, the head held proud, the wings slowly lifting and settling, the tail swaying."""
    w = 2 * math.pi * t
    b = math.sin(w)
    rot = {
        "spine": (1.0 * b, 0, 1.0 * math.sin(w - 0.3)), "chest": (-1.5 * b, 0, -1.0 * math.sin(w - 0.3)),
        "neck": (2.0 * math.sin(w + 0.6), 0, 2.0 * math.sin(w - 0.4)),
        "head": (-2.0 * math.sin(w + 1.0), 2.0 * math.sin(w + 0.2), 3.0 * math.sin(w - 0.8)),
        "upperarm.L": (4 * math.sin(w - 0.8), 0, 0), "upperarm.R": (4 * math.sin(w - 1.0), 0, 0),
        "wing.L": (0, 6 * math.sin(w - 0.5), 3 * math.sin(w - 0.5)), "wing.R": (0, -6 * math.sin(w - 0.5), -3 * math.sin(w - 0.5)),
    }
    for i, bone in enumerate(TAILB, start=1):
        rot[bone] = (1.0 * math.sin(w - 0.5 * i), 0, 4.0 * math.sin(w - 0.55 * i))
    return rot, {"hips": (0, 0, -0.008 * (1 - math.cos(w)) / 2)}, {"chest": 1.0 + 0.012 * b}


ATTACK_FRAMES = 48
ATTACK_KEYS = [  # rear back with the wings spread and arms raised, slam the arms down, the wings beating forward, settle
    (0, {}, {}, {}),
    (14, {"spine": (-6, 0, 0), "chest": (-9, 0, 0), "neck": (-6, 0, 0), "head": (18, 0, 0),
          "upperarm.L": (-70, 0, -20), "upperarm.R": (-70, 0, 20), "forearm.L": (-30, 0, 0), "forearm.R": (-30, 0, 0),
          "wing.L": (-15, -20, 0), "wing.R": (-15, 20, 0), "tail.1": (-6, 0, 0)},
     {"hips": (0, 0.05, -0.02)}, {}),
    (22, {"spine": (10, 0, 0), "chest": (14, 0, 0), "neck": (8, 0, 0), "head": (10, 0, 0),
          "upperarm.L": (40, 0, 0), "upperarm.R": (40, 0, 0), "forearm.L": (-10, 0, 0), "forearm.R": (-10, 0, 0),
          "wing.L": (20, 30, 0), "wing.R": (20, -30, 0), "tail.1": (8, 0, 0)},
     {"hips": (0, -0.06, -0.07)}, {}),
    (26, {"spine": (11, 0, 0), "chest": (15, 0, 0), "neck": (9, 0, 0), "head": (11, 0, 0),
          "upperarm.L": (44, 0, 0), "upperarm.R": (44, 0, 0), "forearm.L": (-8, 0, 0), "forearm.R": (-8, 0, 0),
          "wing.L": (22, 34, 0), "wing.R": (22, -34, 0), "tail.1": (9, 0, 0)},
     {"hips": (0, -0.065, -0.08)}, {}),
    (36, {"spine": (3, 0, 0), "chest": (4, 0, 0), "head": (3, 0, 0), "wing.L": (4, 6, 0), "wing.R": (4, -6, 0)},
     {"hips": (0, -0.02, -0.02)}, {}),
    (43, {"head": (-1, 0, 0), "wing.L": (0, -2, 0), "wing.R": (0, 2, 0)}, {"hips": (0, 0, -0.004)}, {}),
    (48, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (4, {"spine": (-5, 0, 3), "chest": (-7, 0, 5), "neck": (-6, 0, 5), "head": (-10, 0, -8),
         "upperarm.L": (0, -12, 0), "upperarm.R": (0, 12, 0), "wing.L": (0, -15, 0), "wing.R": (0, 15, 0)},
     {"hips": (0, 0.04, -0.03)}, {}),
    (10, {"spine": (-3, 0, 2), "chest": (-4, 0, 3), "head": (-4, 0, -3), "wing.L": (0, -5, 0), "wing.R": (0, 5, 0)},
     {"hips": (0, 0.025, -0.02)}, {}),
    (17, {"chest": (2, 0, 0), "head": (2, 0, 0)}, {"hips": (0, 0.004, 0)}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 39


def walk_pose(t: float) -> tuple:
    """A stomping stride, the body rolling over each foot, the tail swinging, the wings bobbing."""
    rot, loc, scale = k.biped_walk(t, swing=16, fold=32, bob=0.02, sink=0.035, arm_swing=10, sway=0.035, tail=TAILB, tail_swing=7)
    w = 2 * math.pi * t
    rot["wing.L"] = (0, -4 * (0.5 - 0.5 * math.cos(2 * w)), 0)
    rot["wing.R"] = (0, 4 * (0.5 - 0.5 * math.cos(2 * w)), 0)
    return rot, loc, scale


def clips(rig, body) -> None:
    k.build_clips(rig, idle_pose, k.sampled(attack_pose, ATTACK_FRAMES), idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(hit_pose, HIT_FRAMES), "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    print("planted feet, out of reach (m):", k.plant_feet(rig, ["attack", "hit", "idle"], LEGS, GROUND, FLOOR, release=5))
    print("feet raised to the ground (m):", k.lift_feet(rig, ["walk", "attack", "hit", "idle"], LEGS, FLOOR))
    print("soles raised to the ground (m):", k.ground_soles(rig, body, ["walk", "attack", "hit", "idle"], LEGS))


def keep_face_and_chest(body) -> None:
    # Keep the face locked to its features. Keep the shoulders from pulling
    # the skin through the breastplates when the arms swing overhead.
    for v in body.data.vertices:
        x, y, z = v.co
        head = k.smoothstep(2.22, 2.395, z)
        chest = (k.smoothstep(1.24, 1.546, z) * k.smoothstep(2.12, 1.94, z)
                 * k.smoothstep(0.574, 0.412, abs(x)) * k.smoothstep(-0.153, -0.317, y))
        if head or chest:
            for g in v.groups:
                g.weight *= 1 - head - chest
            body.vertex_groups["head" if head else "chest"].add([v.index], head + chest, "ADD")


def main() -> None:
    a = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = k.soft_body("Crownadon", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    eye_seats(body)
    k.paint_fields(body, base_colour, masks)
    gold = k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.39,
                       ao=0.45, top=0.04, rich=0.25, keep_paint=True)
    bsdf = next(n for n in gold.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Metallic"].default_value = 0.57
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.66)
    head = build_head(body, mats)
    plates = build_plates(body, mats)
    armour = build_armour(body, mats)
    wings = {f"wing.{side}": wing(s, mats) for s, side in ((1, "L"), (-1, "R"))}
    claws = build_claws(body, mats)
    rig = k.build_rig("Crownadon", SPECS)
    k.skin_body(body, rig)
    k.merge_groups(body, {"wing.L": "chest", "wing.R": "chest"})  # the wings carry only their feathers, never skin
    keep_face_and_chest(body)
    k.attach_parts(body, {"head": head, "skin": plates, **wings, **claws})
    # Give the belly the same bend across its full width. Nearest-skin
    # weights at the edges would drag the corners along with the arms.
    bands = [p for p in armour["skin"] if p.name.startswith("Belly")]
    k.attach_parts(body, {**armour, "skin": [p for p in armour["skin"] if p not in bands]})
    for band in bands:
        hips, spine, chest = [band.vertex_groups.new(name=b) for b in ("hips", "spine", "chest")]
        for v in band.data.vertices:
            low = k.smoothstep(1.19, 0.81, v.co.z)
            high = k.smoothstep(1.24, 1.546, v.co.z)
            for group, weight in ((hips, low), (spine, 1 - low - high), (chest, high)):
                if weight:
                    group.add([v.index], weight, "REPLACE")
    clips(rig, body)
    parts = [p for group in (armour, wings, claws) for pieces in group.values() for p in pieces]
    k.finish(TITAN_ID, a, body, rig, head + plates + parts)


main()
