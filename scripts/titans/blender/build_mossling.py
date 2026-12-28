"""Builds Mossling (the little moss sprite, Thornbeast's first stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_mossling.py -- \
      --out assets/titans/mossling.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the nature parts in nature_kit.py; the recipe is docs/titan-bar.md.

From the card: a small, round, fluffy creature of soft moss (a bean shape, the head as wide as the
body), green with lighter yellow-green flecks and a shaggy lighter front; a big bright leaf worn as a
cap over its head, its tip over the brow, a sprout of two round leaves standing on top; big eyes
with whites and dark irises, apricot cheeks and a small open smile. The short arms curl around
two straps holding a big acorn with a diamond-patterned cup on its back. About 0.72 m
to the sprout (Thornbeast, its next stage, is 1.3 times taller or more); front faces -Y.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (2.5 s: a soft
bounce of breathing, the head tilting, the sprout swaying a beat late), `attack` (1.4 s: it winds
up, then bashes forward with both arms in a hop of its body, overshoots and settles), `hit`
(0.8 s: knocked back, a squash) and `walk` (0.8 s: a toddling waddle).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import nature_kit as nk  # noqa: E402

TITAN_ID = "mossling"
PALETTE = {  # linear colour, roughness, metallic, emission
    k.EYE_MATERIAL: ((1, 1, 1), 0.76, 0.0, 0.0),
    "M_Iris": ((0.081, 0.049, 0.002), 0.3, 0.0, 0.0),
    "M_Pupil": ((0.028, 0.014, 0.001), 0.3, 0.0, 0.0),
    "M_Dark": ((0.012, 0.004, 0.001), 0.8, 0.0, 0.0),
    "M_Mouth": ((1, 1, 1), 0.9, 0.0, 0.0),
    "M_Moss": ((0.193, 0.255, 0.008), 0.85, 0.0, 0.0),
    "M_Leaf": ((0.201, 0.324, 0.009), 0.76, 0.0, 0.0),
    "M_Stem": ((0.015, 0.078, 0.003), 0.75, 0.0, 0.0),
    "M_Rib": ((0.085, 0.153, 0.005), 0.75, 0.0, 0.0),
    "M_Midrib": ((0.235, 0.314, 0.014), 0.8, 0.0, 0.0),
    "M_Nut": ((0.345, 0.158, 0.039), 0.51, 0.0, 0.0),
    "M_Cup": ((0.07, 0.016, 0.005), 0.85, 0.0, 0.0),
    "M_Bark": ((0.025, 0.004, 0.001), 0.8, 0.0, 0.0),
    "M_Strap": ((0.082, 0.022, 0.007), 0.78, 0.0, 0.0),
}
SHADE = Vector((0.009, 0.047, 0.013))
MOSS = Vector((0.021, 0.089, 0.012))
BELLY = Vector((0.082, 0.156, 0.003))
FACE = Vector((0.257, 0.305, 0.001))
FLECK = (0.295, 0.325, 0.007)

HEAD = Vector((0, -0.019, 0.426))
HEAD_HALF = Vector((0.201, 0.179, 0.156))
ARM = [(0.165, -0.02, 0.33), (0.215, -0.05, 0.27), (0.215, -0.09, 0.22), (0.19, -0.12, 0.2)]
LEG = [(0.08, 0.0, 0.13), (0.085, -0.005, 0.085), (0.085, 0.0, 0.045), (0.085, -0.085, 0.02)]
TRI_BUDGET_BODY = 10400
VOXEL = 0.004
RELAX = 14


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Body", [((0, 0, 0.272), (0.197, 0.173, 0.178)),
                                ((0, -0.009, 0.194), (0.194, 0.166, 0.134))])
    blobs += k.labelled("Head", [(tuple(HEAD), tuple(HEAD_HALF))])
    for s in (1, -1):
        # Little bunches of moss stepping out from the temples and over the hips.
        for x, y, z, r, tilt in [(0.198, -0.028, 0.46, 0.037, 16), (0.207, -0.035, 0.418, 0.039, 13),
                                  (0.205, -0.04, 0.378, 0.037, 24), (0.207, 0, 0.164, 0.036, 38),
                                  (0.188, -0.02, 0.122, 0.036, 58), (0.17, 0.099, 0.173, 0.04, 50)]:
            blobs += k.labelled("Head" if z > 0.3 else "Body",
                                [((x * s, y, z), (r, r, r * 0.58), (0, s * tilt, 0))])
        blobs += k.labelled(f"{k.side(s)} leg", k.chain((0.092 * s, 0, 0.116), (0.096 * s, 0, 0.049),
                                                        0.05, 0.042, 2), "Legs")
        blobs += k.labelled(f"{k.side(s)} foot", [((0.096 * s, -0.028, 0.043), (0.047, 0.066, 0.052))], "Feet")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    high = k.smoothstep(0.055, 0.36, co.z)
    return tuple(SHADE.lerp(MOSS, (0.58 + 0.42 * n.z) * high))


def masks(co: Vector, n: Vector) -> tuple:
    """A scalloped bib, lemon face and light on the fronts of the feet."""
    x, y, z = co

    def patch(centre, width, height, count):
        u, v = x / width, (z - centre) / height
        a = math.atan2(v, u)
        shag = 0.098 * (abs(math.sin(a * count / 2 + 0.4)) - 0.4) + 0.023 * math.cos(a * (count + 5))
        return k.smoothstep(1.24, 0.76, math.hypot(u, v) + shag) * k.smoothstep(-0.04, -0.115, y)

    bib = patch(0.255, 0.174, 0.134, 18)
    face = patch(0.411, 0.186, 0.11, 22)
    toe = k.smoothstep(0.089, 0.051, z) * k.smoothstep(-0.05, -0.083, y)
    return bib, face, toe


def shade(sh: k.Shader) -> None:
    # Keep the brightest yellow on the face, a second, cooler green low on the belly.
    bib = sh.edge(0, 0.14)
    face = sh.edge(1, 0.12)
    sh.colour = sh.mix(sh.colour, sh.mix((0.036, 0.103, 0.006), tuple(BELLY), sh.ramp(sh.comp(2), 0.13, 0.28)), bib)
    sh.tint(sh.masks[2], (0.071, 0.146, 0.012), 0.8)
    nk.moss(sh, 0.34, size=0.046, light=(0.074, 0.16, 0.009), dark=tuple(SHADE), depth=0.0016)
    sh.spots(sh.math("SUBTRACT", 1.0, bib), 0.081, 0.18, (0.08, 0.14, 0.008), amount=0.75)
    sh.tint(face, (0.164, 0.218, 0.002))
    sun = sh.oval((0, 0, 0.407), (0, -1, 0), (0.157, 0.101), soft=0.65)
    sh.tint(sun, FACE)
    sh.add_glow(sun, (0.24, 0.231, 0.002))
    sh.noise(1.0, size=0.024, amount=0.065, depth=0.00017)
    for s in (-1, 1):
        cheek = sh.oval((s * 0.128, 0, 0.383), (0, -1, 0), (0.024, 0.0125), turn=s * 10, soft=0.24)
        sh.tint(cheek, (0.77, 0.268, 0.02))
    # Three curls where the moss bunches up on the chest, and smaller ones on the cheeks.
    for x, z, w, h, turn in [(0.004, 0.196, 0.017, 0.018, -6),
                             (-0.018, 0.208, 0.013, 0.014, -18), (0.026, 0.205, 0.013, 0.014, 22),
                             (-0.076, 0.262, 0.009, 0.012, -54), (-0.086, 0.318, 0.012, 0.014, 198),
                             (0.087, 0.316, 0.012, 0.014, 154), (0.105, 0.327, 0.01, 0.013, 160),
                             (-0.032, 0.498, 0.012, 0.013, 36), (0.156, 0.401, 0.011, 0.011, 95)]:
        curl = sh.oval((x, 0, z), (0, -1, 0), (0.0048, w), turn=turn + 90, bend=-0.82 * h / 0.0048)
        sh.tint(curl, (0.009, 0.042, 0.007), 0.94)
    for x, z, w, h, turn in [(-0.111, 0.282, 0.015, 0.011, 18), (-0.091, 0.245, 0.008, 0.014, -30),
                             (-0.082, 0.218, 0.005, 0.009, -20), (0.058, 0.26, 0.006, 0.011, 32),
                             (0.077, 0.244, 0.009, 0.013, 24), (0.112, 0.278, 0.01, 0.015, -33),
                             (0.067, 0.184, 0.005, 0.006, 0), (-0.09, 0.162, 0.007, 0.009, 15)]:
        speck = sh.oval((x, 0, z), (0, -1, 0), (w, h), turn=turn)
        sh.tint(speck, FLECK)
        sh.add_glow(speck, FLECK)


# ---- 3. hard parts ---------------------------------------------------------------------------
def smile(bvh, mat):
    """A strip across the muzzle, painted in rows so the tongue stays inside the curved lip."""
    bm = bmesh.new()
    paint = {}
    strips = []
    ink, throat, pink = (0.018, 0.003, 0.002), (0.105, 0.009, 0.006), (0.77, 0.14, 0.073)
    for i in range(29):
        a = math.radians(-87 + i * 174 / 28)
        u, v = math.sin(a), math.cos(a)
        x = 0.038 * u
        lower = 0.402 - 0.03 * v
        upper = 0.402 + (0.006 + 0.02 * u * u) * v
        rim = min(0.27, 0.0045 / (upper - lower))
        tongue = 0.59 - 0.97 * (u - 0.25) ** 2
        edge = max(rim + 0.045, tongue)
        inside = throat if abs(u) < 0.91 else ink
        coral = pink if tongue > rim else inside
        row = []
        for t, c in [(0, ink), (rim, ink), (rim + 0.025, coral), (edge, coral),
                     (edge + 0.03, inside), (0.97 - rim, inside), (1 - rim, ink), (1, ink),
                     (1, ink), (0, ink)]:
            p, _ = k.surface(bvh, (x, 0, lower + (upper - lower) * t), (0, -1, 0))
            p.y += 0.008 if len(row) >= 8 else -0.004
            row.append(bm.verts.new(p))
            paint[row[-1]] = c
        strips.append(row)
    for a, b in zip(strips, strips[1:]):
        for i in range(len(a)):
            bm.faces.new((a[i - 1], a[i], b[i], b[i - 1]))
    bm.faces.new(strips[0])
    bm.faces.new(strips[-1][::-1])
    return k.part("Smile", bm, mat, smooth=True, colours=paint, label="Mouth", facing=Vector((0, -1, 0)))


def build_face(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = [smile(bvh, mats["M_Mouth"])]
    for s in (-1, 1):
        parts += k.cartoon_eye(bvh, HEAD, (0.515 * s, -1, 0.048), mats, s, size=(0.046, 0.045),
                               white=(0.96, 0.84, 0.49), iris_share=(0.705, 0.712), look=(-0.123, 0.078),
                               segs=36, lid_width=0.0045)
    return parts


def leaf_paint(colour):
    # Use the leaf material for the overall hue. The vertex colours shade it from root to tip.
    return Vector(min(1, (c / peak)**0.65) for c, peak in zip(colour, PALETTE["M_Leaf"][0]))


def brim(a, t):
    """A leaf draped over the forehead, flaring and turning up at the sides."""
    x, y = math.sin(a), -math.cos(a)
    wave = math.sin(5 * a + 0.25)
    curl = (0.5 + 0.5 * math.cos(6 * a)) ** 2
    radius = 0.25 * t + (0.016 * wave - 0.012 * curl) * t**5
    height = 0.608 - 0.136 * t * t + 0.036 * t**7
    height += (0.026 * -y + 0.012 * wave + 0.03 * (curl - 0.4)) * t**3
    height += (0.028 - 0.012 * x) * x * x * t**10
    return Vector((x * radius, y * radius * 0.965 - 0.01, height))


def build_cap(mats: dict) -> list:
    bm = bmesh.new()
    colours = {}
    rows = []
    # From the crown out over the rolled edge and back underneath it.
    for t, dz, colour in [(0.10, 0, (0.225, 0.345, 0.006)), (0.31, 0, (0.138, 0.274, 0.003)),
                          (0.55, 0, (0.077, 0.202, 0.002)), (0.75, 0, (0.039, 0.138, 0.004)),
                          (0.88, 0, (0.02, 0.086, 0.007)), (0.97, 0, (0.055, 0.162, 0.003)),
                          (1, -0.003, (0.074, 0.182, 0.005)), (1, -0.012, (0.005, 0.041, 0.006)),
                          (0.96, -0.018, (0.005, 0.054, 0.008)), (0.82, -0.019, (0.005, 0.04, 0.006)),
                          (0.61, -0.021, (0.01, 0.065, 0.005)), (0.32, -0.034, (0.01, 0.065, 0.005)),
                          (0.10, -0.037, (0.01, 0.065, 0.005))]:
        ring = []
        for j in range(60):
            a = math.tau * j / 60
            v = bm.verts.new(brim(a, t) + Vector((0, 0, dz)))
            colours[v] = leaf_paint(colour) * (0.84 + 0.11 * math.cos(6 * a) - 0.05 * math.sin(3 * a))
            ring.append(v)
        rows.append(ring)
    for r, q in zip(rows, rows[1:]):
        for j in range(len(r)):
            bm.faces.new((r[j - 1], r[j], q[j], q[j - 1]))
    bm.faces.new(rows[0])
    bm.faces.new(rows[-1])
    tag = {"label": "Leaf cap", "group": "Leaves"}
    parts = [k.part("Cap", bm, mats["M_Leaf"], colours=colours, smooth=True, **tag)]
    # One pale midrib, with darker side veins curving out of it towards the brim.
    lift = Vector((0, 0, 0.001))
    for j, a in enumerate((0, math.pi)):
        rib = [brim(a, t) + lift for t in (0, 0.1, 0.31, 0.55, 0.75, 0.88)]
        parts.append(nk.stem(rib, 0.0055, 0.0025, mats, "M_Midrib", f"Rib{j}", **tag))
        for s in (-1, 1):
            vein = [brim(a + s * angle, t) + lift for angle, t in
                    [(0, 0.31), (0.34, 0.36), (0.56, 0.45), (0.68, 0.55), (0.76, 0.65), (0.8, 0.75)]]
            parts.append(nk.stem(vein, 0.0036, 0.0015, mats, "M_Rib", f"Vein{j}_{s}", **tag))
    return parts


def build_sprout(mats: dict) -> list:
    """The two leaves turn their wide faces outwards so both show when the sprout nods."""
    tag = {"label": "Sprout", "group": "Leaves"}
    fork = Vector((0.009, -0.009, 0.638))
    parts = [nk.stem([(0, -0.01, 0.59), (0, -0.01, 0.618), fork], 0.012, 0.008,
                     mats, "M_Stem", "SproutStem", **tag)]
    for s in (-1, 1):
        d = Vector((s, 0.36 * s, 0.55 if s > 0 else 0.78)).normalized()
        face = Vector((0, -1, 0.34))
        leaf = nk.veined_leaf(fork, d, face, 0.128 if s > 0 else 0.099, 0.081 if s > 0 else 0.071,
                              curl=-0.12, fold=0.32, thickness=0.011, steps=10)
        paint = {}
        for v in leaf.verts:
            low = k.smoothstep(0.71, 0.65, v.co.z)
            paint[v] = leaf_paint(Vector((0.237, 0.368, 0.008)).lerp(MOSS, low))
        ob = k.part(f"Sprout{s}", leaf, mats["M_Leaf"], smooth=True, colours=paint, **tag)
        ob.data.materials.append(mats["M_Rib"])
        parts.append(ob)
    return parts


def build_arms(mats: dict) -> list:
    """Swept mittens. Keep the inside of each elbow free of the belly during the bash."""
    arms = []
    for s, side in [(1, "L"), (-1, "R")]:
        centres = [k.mirror(p, s) for p in [(0.16, -0.033, 0.312), (0.203, -0.061, 0.288),
                                            (0.222, -0.093, 0.248), (0.211, -0.144, 0.24),
                                            (0.179, -0.176, 0.259), (0.132, -0.184, 0.278)]]
        path = nk.smooth_path(centres, per=4)
        radii = [0.043, 0.046, 0.049, 0.05, 0.05, 0.05, 0.048, 0.047, 0.047, 0.046, 0.044,
                 0.043, 0.043, 0.045, 0.046, 0.045, 0.044, 0.041, 0.035, 0.026, 0.012]
        sides = 16
        bm = nk.vine_tube(path, radii, sides)
        paint = {}
        for i, v in enumerate(bm.verts):
            wrist = k.smoothstep(8, 15, i // sides)
            light = k.smoothstep(0.188, 0.282, v.co.z)
            tip = Vector((0.36, 0.68, 0.45)).lerp(Vector((1.0, 1.0, 0.31)), wrist)
            paint[v] = Vector((0.12, 0.45, 0.68)).lerp(tip, light)
            fleck = k.smoothstep(0.017, 0.006, (v.co - Vector((s * 0.197, -0.214, 0.252))).length)
            paint[v] = paint[v].lerp(Vector((0.42, 0.63, 0.48)), 0.65 * fleck)
        ob = k.part("Arm." + side, bm, mats["M_Moss"], smooth=True, colours=paint, label=k.side(s)+" arm", group="Arms")
        groups = [ob.vertex_groups.new(name=b) for b in ["chest", "upperarm."+side, "forearm."+side, "hand."+side]]
        for i in range(len(path)):
            shoulder = k.smoothstep(0, 8, i)
            fore = k.smoothstep(7, 14, i)
            hand = k.smoothstep(13, 19, i)
            for g, w in zip(groups, (1 - shoulder, shoulder - fore, fore - hand, hand)):
                if w > 0:
                    g.add(list(range(sides * i, sides * (i + 1))), w, "REPLACE")
        arms.append(ob)
    return arms


def build_acorn(mats: dict) -> list:
    """Chestnut shell, rolled cup edge and two crossing rows of scales."""
    centre = Vector((0.122, 0.204, 0.3))
    up = Vector((0.19, 0.08, 1)).normalized()
    frame = k.frame_to(up, Vector()).to_3x3()

    def point(r, a, z):
        return centre + frame @ Vector((r * math.cos(a), r * math.sin(a), z))

    pieces = []

    def turned(name, profile, material):
        bm = bmesh.new()
        last = None
        paint = {}
        for z, radius in profile:
            row = [bm.verts.new(point(radius, math.tau * j / 32, z)) for j in range(32)]
            if material == "M_Nut":
                # A streak of honey-coloured light down the varnished side.
                for v in row:
                    u = (v.co - centre).normalized()
                    shine = k.smoothstep(0.86, 1, u.x) * k.smoothstep(-0.09, 0.01, z)
                    tone = 0.72 + 0.28 * k.smoothstep(-0.125, 0, z)
                    paint[v] = (Vector((0.8, 0.61, 0.46)) * tone).lerp(Vector((1, 1, 1)), 0.72 * shine)
            if last is None:
                bm.faces.new(row)
            else:
                for i in range(32):
                    bm.faces.new((last[i - 1], last[i], row[i], row[i - 1]))
            last = row
        bm.faces.new(last)
        pieces.append(k.part(name, bm, mats[material], smooth=True, label="Acorn", colours=paint))

    turned("Nut", [(-0.156, 0.006), (-0.146, 0.023), (-0.125, 0.054), (-0.099, 0.08),
                   (-0.07, 0.099), (-0.033, 0.115), (0, 0.121), (0.04, 0.121), (0.069, 0.116)], "M_Nut")
    profile = [(0.051, 0.13), (0.069, 0.13), (0.092, 0.123), (0.114, 0.109),
               (0.133, 0.086), (0.148, 0.055), (0.154, 0.028), (0.155, 0.014)]
    turned("Cup", profile, "M_Cup")
    turned("CupEdge", [(0.043, 0.119), (0.044, 0.129), (0.05, 0.135),
                       (0.058, 0.134), (0.061, 0.128)], "M_Bark")
    lattice = bmesh.new()
    for i in range(12):
        for s in (-1, 1):
            line = [point(r - 0.0002, i * math.tau / 12 + s * 0.142 * j, z) for j, (z, r) in enumerate(profile[:6])]
            nk.merge(lattice, nk.vine_tube(line, [0.004, 0.0048, 0.0048, 0.0046, 0.0036, 0.0018], 6))
    pieces.append(k.part("CupScales", lattice, mats["M_Bark"], smooth=True, label="Acorn"))
    stem = nk.smooth_path([centre + up * 0.14, centre + up * 0.174,
                           centre + up * 0.2 + Vector((0.018, 0.014, 0))], per=3)
    pieces.append(nk.stem(stem, 0.012, 0.016, mats, "M_Cup", "Twig", "Acorn"))
    return pieces


def build_straps(body, mats: dict) -> list:
    """Fit two shoulder loops to the sculpt. Each returns under a mitten to the acorn."""
    bvh = k.body_bvh(body)
    straps = []
    for s in (1, -1):
        path = [k.mirror(p, s) for p in [(0.045, 0.19, 0.338), (0.159, 0.108, 0.36),
                                         (0.208, 0, 0.342), (0.192, -0.093, 0.344),
                                         (0.15, -0.146, 0.318), (0.14, -0.164, 0.245),
                                         (0.17, -0.145, 0.187), (0.211, -0.069, 0.182),
                                         (0.209, 0.039, 0.193), (0.16, 0.12, 0.211),
                                         (0.045, 0.19, 0.224)]]
        if s < 0:
            path[0].x = path[-1].x = 0.067
        line = nk.smooth_path(path, per=3)
        for i, p in enumerate(line[1:-1], 1):
            d = Vector((p.x, p.y, 0)).normalized()
            surface, _ = k.surface(bvh, (0, 0, p.z), d)
            line[i] = surface + 0.006 * d
        band = nk.vine_tube(line, 0.015, 10)
        straps.append(k.part(f"Strap{s}", band, mats["M_Strap"], smooth=True, label="Strap"))
    return straps


def bend_torso(ob) -> None:
    """Use the same smooth bend on the straps and the moss under them. The front
    follows the head up to the smile, the back follows the pack. Leave the soles alone."""
    groups = ob.vertex_groups
    for name in ("hips", "spine", "chest", "head"):
        if name not in groups:
            groups.new(name=name)
    for v in ob.data.vertices:
        _, y, z = v.co
        blend = k.smoothstep(0.065, 0.14, z)
        if blend == 0:
            continue
        rear = k.smoothstep(0.05, 0.18, y)
        chest = k.smoothstep(0.14, 0.35, z)
        hips = k.smoothstep(0.29, 0.12, z) * (1 - chest)
        head = k.smoothstep(0.23 + 0.15 * rear, 0.366 + 0.126 * rear, z)
        weights = {"hips": hips * (1 - rear), "spine": (1 - hips - chest) * (1 - rear),
                   "chest": chest * (1 - rear) + rear}
        for g in v.groups:
            g.weight *= 1 - blend
        for name, weight in weights.items():
            if weight > 0:
                groups[name].add([v.index], blend * (1 - head) * weight, "ADD")
        if head > 0:
            groups["head"].add([v.index], blend * head, "ADD")


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0, 0.14), (0, 0, 0.23), (0, 0, 0.32), (0, 0, 0.36), (0, 0, 0.38), (0, 0, 0.6)]
SPROUT = [("sprout", (0, 0.0, 0.62), (0, 0.01, 0.7), "head")]
SPECS, LEGS = k.biped_bones(SPINE, ARM, LEG, extra=SPROUT)
GROUND = 0.04
FLOOR = 0.02


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 75


def idle_pose(t: float) -> tuple:
    """A soft bounce of breathing, the head tilting one way then the other, the sprout swaying late."""
    w = 2 * math.pi * t
    b = math.sin(2 * w)
    tilt = math.sin(w)
    rot = {
        "spine": (1.0 * b, 1.5 * tilt, 0),
        "chest": (-1.2 * b, -1.0 * tilt, 0),
        "head": (2.0 * math.sin(2 * w + 0.8), 6.0 * math.sin(w - 0.5), 3.0 * math.sin(w + 0.3)),
        "sprout": (6 * math.sin(2 * w - 1.6), 10 * math.sin(w - 1.6), 0),
        "upperarm.L": (3 * math.sin(2 * w - 0.6), 3 * b, 0), "upperarm.R": (3 * math.sin(2 * w - 0.8), -3 * b, 0),
    }
    loc = {"hips": (0, 0, -0.005 * (1 - math.cos(2 * w)) / 2)}
    return rot, loc, {"spine": 1.0 + 0.015 * b}


ATTACK_FRAMES = 42
ATTACK_KEYS = [  # wind up, bash forward with both arms in a hop, overshoot, settle
    (0, {}, {}, {}),
    (10, {"spine": (-8, 0, 0), "chest": (-8, 0, 0), "head": (-5, 0, 0), "upperarm.L": (40, 0, 20), "upperarm.R": (40, 0, -20),
          "forearm.L": (-20, 0, 0), "forearm.R": (-20, 0, 0), "sprout": (-10, 0, 0)},
     {"hips": (0, 0.02, -0.025)}, {"spine": 0.93}),
    (15, {"spine": (14, 0, 0), "chest": (12, 0, 0), "head": (-12, 0, 0), "upperarm.L": (-44, 0, 4), "upperarm.R": (-44, 0, -4),
          "forearm.L": (-4, 0, 0), "forearm.R": (-4, 0, 0), "sprout": (12, 0, 0)},
     {"hips": (0, -0.03, 0.0)}, {"spine": 1.06}),
    (18, {"spine": (18, 0, 0), "chest": (14, 0, 0), "head": (-13, 0, 0), "upperarm.L": (-47, 0, 2), "upperarm.R": (-47, 0, -2),
          "hand.L": (-6, 0, 0), "hand.R": (-6, 0, 0), "sprout": (22, 0, 0)},
     {"hips": (0, -0.035, -0.01)}, {"spine": 1.04}),
    (25, {"spine": (-4, 0, 0), "chest": (-3, 0, 0), "head": (-3, 0, 0), "upperarm.L": (8, 0, 0), "upperarm.R": (8, 0, 0),
          "sprout": (-14, 0, 0)},
     {"hips": (0, -0.005, -0.012)}, {"spine": 0.97}),
    (33, {"spine": (1.5, 0, 0), "head": (1, 0, 0), "sprout": (6, 0, 0)}, {"hips": (0, 0, 0.003)}, {}),
    (42, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"spine": (-12, 0, 5), "chest": (-8, 0, 0), "head": (-10, 0, -8), "upperarm.L": (0, 0, 30), "upperarm.R": (0, 0, -30),
         "sprout": (-20, 0, 0)},
     {"hips": (0, 0.025, -0.02)}, {"spine": 0.92}),
    (9, {"spine": (4, 0, -2), "chest": (3, 0, 0), "head": (3, 0, 3), "sprout": (14, 0, 0)}, {"hips": (0, 0.01, -0.004)}, {"spine": 1.04}),
    (15, {"spine": (-1.5, 0, 1), "sprout": (-5, 0, 0)}, {"hips": (0, 0.003, -0.002)}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 24


def walk_pose(t: float) -> tuple:
    """A toddling waddle: short steps, the body swaying over the standing foot, the sprout bouncing."""
    rot, loc, scale = k.biped_walk(t, swing=16, fold=32, bob=0.008, sink=0.012, arm_swing=14, sway=0.016)
    w = 2 * math.pi * t
    rot["spine"] = (rot["spine"][0], 5 * math.sin(w), rot["spine"][2])
    rot["sprout"] = (8 * math.sin(2 * w - 1.5), -6 * math.sin(w - 1.0), 0)
    return rot, loc, scale


def clips(rig, body) -> None:
    k.build_clips(rig, idle_pose, k.sampled(attack_pose, ATTACK_FRAMES), idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(hit_pose, HIT_FRAMES), "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    print("planted feet, out of reach (m):", k.plant_feet(rig, ["attack", "hit", "idle"], LEGS, GROUND, FLOOR, release=5))
    print("feet raised to the ground (m):", k.lift_feet(rig, ["walk", "attack", "hit", "idle"], LEGS, FLOOR))
    print("soles raised to the ground (m):", k.ground_soles(rig, body, ["walk", "attack", "hit", "idle"], LEGS))


def main() -> None:
    a = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = k.soft_body("Mossling", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.iron_folds(body)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.85, ao=0.45, top=0.07, rich=0.4, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.115)
    face = build_face(body, mats)
    cap = build_cap(mats)
    sprout = build_sprout(mats)
    pack = build_acorn(mats)
    straps = build_straps(body, mats)
    arms = build_arms(mats)
    rig = k.build_rig("Mossling", SPECS)
    k.skin_body(body, rig)
    k.merge_groups(body, {"sprout": "head"})
    nk.drop_bones(body, ("upperarm", "forearm", "hand"), "chest")
    bend_torso(body)
    for strap in straps:
        bend_torso(strap)
    k.attach_parts(body, {"head": face + cap, "sprout": sprout, "chest": pack})
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, face + cap + sprout + pack + straps + arms)


main()
