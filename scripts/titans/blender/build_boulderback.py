"""Builds Boulderback (the rock turtle, Pebblump's next stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_boulderback.py -- \
      --out assets/titans/boulderback.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the nature parts in nature_kit.py; the recipe is docs/titan-bar.md.

From the card: a stocky turtle standing on two thick bowed legs, carrying a huge round grey boulder
for a shell, a trailing moss cap and a segmented rim; brown, leathery skin; a
tan belly of plates in rows; rock plates on its forearms and shins with orange seams between them;
a turtle's head pushed forward with a smug, toothy grin and narrow, cocky eyes under heavy brows; its
left fist raised, the other a fist at its side; three blunt toes with pale nails, a stubby tail.
About 1.6 m to the top of the boulder (Pebblump, its first stage, is 0.73 m); front faces -Y.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (3 s: slow, heavy
breathing, the raised fist flexing, the head nodding smugly), `attack` (1.6 s: smash: it rears back
under the boulder and brings the raised fist down in front, the body following through), `hit`
(0.9 s: rocked back under the weight of the shell) and `walk` (1.1 s: a slow, heavy stomp).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import nature_kit as nk  # noqa: E402

TITAN_ID = "boulderback"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((0.34, 0.115, 0.003), 0.4, 0.0, 0.0),
    "M_Pupil": ((0.002, 0.0003, 0.0006), 0.4, 0.0, 0.0),
    "M_Dark": ((0.005, 0.0008, 0.001), 0.8, 0.0, 0.0),
    "M_Mouth": ((1, 1, 1), 0.85, 0.0, 0.0),
    "M_Nail": ((0.34, 0.17, 0.065), 0.75, 0.0, 0.0),
    "M_Rock": ((1, 1, 1), 0.87, 0.0, 0.0),
    "M_Moss": ((1, 1, 1), 0.93, 0.0, 0.0),
}
SKIN = Vector((0.088, 0.034, 0.015))
SKIN_DARK = Vector((0.026, 0.007, 0.006))
OCHRE = Vector((0.236, 0.107, 0.031))
MOSS_LIGHT = (0.155, 0.235, 0.006)
MOSS_DARK = (0.009, 0.034, 0.004)
HEAD = Vector((0.0, -0.345, 1.166))
BOULDER = Vector((0.0, 0.345, 1.005))
BOULDER_HALF = Vector((0.615, 0.445, 0.552))
ARM = [(0.33, 0.0, 1.0), (0.47, 0.0, 0.79), (0.5, -0.06, 0.6), (0.5, -0.1, 0.48)]  # shoulder, elbow, wrist, knuckles
LEG = [(0.17, 0.04, 0.48), (0.25, -0.05, 0.28), (0.22, 0.02, 0.09), (0.23, -0.15, 0.03)]  # hip, knee (bowed), ankle, toe
TAIL = [(0.0, 0.2, 0.46), (0.0, 0.32, 0.38), (0.0, 0.4, 0.33)]
TRI_BUDGET_BODY = 9650
VOXEL = 0.008
RELAX = 14


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Belly", [((0, -0.035, 0.678), (0.33, 0.285, 0.275))])
    blobs += k.labelled("Chest", [((0, -0.045, 0.894), (0.346, 0.263, 0.23))])
    blobs += k.labelled("Hips", [((0, 0.02, 0.51), (0.293, 0.226, 0.15))])
    blobs += k.labelled("Neck", k.chain((0, -0.07, 1.015), (0, -0.23, 1.15), 0.18, 0.165, 2))
    blobs += k.labelled("Head", [(tuple(HEAD), (0.236, 0.209, 0.194)),
                                 ((0, -0.47, 1.14), (0.209, 0.13, 0.117)),
                                 ((0, -0.552, 1.175), (0.095, 0.105, 0.105))])
    blobs += k.labelled("Jaw", [((0, -0.45, 1.065), (0.199, 0.162, 0.112))])
    blobs += k.labelled("Tail", k.path_chain([(TAIL[0], 0.095), ((0, 0.395, 0.36), 0.064),
                                              ((0, 0.575, 0.355), 0.022)], steps=3))
    for s in (1, -1):
        arm, leg = f"{k.side(s)} arm", f"{k.side(s)} leg"
        shoulder, elbow, wrist = [sx(p, s) for p in ((0.346, -0.04, 0.966), (0.515, -0.035, 0.793), (0.56, -0.1, 0.61))]
        blobs += k.labelled(f"{k.side(s)} shoulder", [(tuple(shoulder), (0.135, 0.145, 0.144))], "Shoulders")
        blobs += k.labelled(arm, k.chain(shoulder, elbow, 0.098, 0.09, 3), "Arms")
        blobs += k.labelled(arm, k.chain(elbow, wrist, 0.113, 0.099, 3), "Arms")
        blobs += k.labelled(f"{k.side(s)} fist", [((0.557 * s, -0.122, 0.531), (0.131, 0.121, 0.117))], "Fists")
        hip, knee, ankle = [sx(p, s) for p in ((0.20, 0.04, 0.465), (0.344, -0.06, 0.29), (0.314, 0.01, 0.11))]
        blobs += k.labelled(leg, k.chain(hip, knee, 0.14, 0.117, 3), "Legs")
        blobs += k.labelled(leg, k.chain(knee, ankle, 0.111, 0.129, 2), "Legs")
        foot = [((0.322 * s, -0.054, 0.064), (0.162, 0.179, 0.091))]
        for dx in (-0.095, 0, 0.095):
            foot.append((((0.33 + dx) * s, -0.182 + abs(dx) * 0.22, 0.056), (0.063, 0.081, 0.07)))
        blobs += k.labelled(f"{k.side(s)} foot", foot, "Feet")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    top = k.smoothstep(-0.45, 0.72, n.z)
    face = k.smoothstep(-0.32, -0.56, y) * k.smoothstep(0.94, 1.06, z)
    skin = SKIN_DARK.lerp(SKIN, 0.28 + 0.64 * top)
    bridge = k.smoothstep(-0.588, -0.645, y) * k.smoothstep(1.104, 1.15, z)
    return tuple(skin.lerp(OCHRE, 0.42 * face + (1 - face) * 0.29 * top + 0.32 * bridge))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    tummy = math.hypot(x / 0.302, (z - 0.742) / 0.297)
    belly = k.smoothstep(-0.14, -0.235, y) * k.smoothstep(0.979, 0.919, z) * k.smoothstep(1.08, 0.92, tummy)
    fore = k.smoothstep(0.375, 0.45, abs(x)) * k.smoothstep(0.835, 0.76, z) * k.smoothstep(0.556, 0.62, z)
    shin = k.smoothstep(0.065, 0.138, z) * k.smoothstep(0.36, 0.28, z)
    return 0, belly, max(fore, shin * k.smoothstep(0.16, 0.21, abs(x)))


def shade(sh: k.Shader) -> None:
    sh.noise(1.0, size=0.22, amount=0.19)
    sh.noise(1.0, size=0.044, amount=0.07, depth=0.00045)
    belly = sh.edge(1, 0.12)
    gold = sh.mix((0.16, 0.039, 0.009), (0.49, 0.195, 0.023), sh.ramp(sh.comp(2), 0.52, 0.92))
    sh.colour = sh.mix(sh.colour, (0.021, 0.004, 0.002), sh.ramp(sh.masks[1], 0.13, 0.34))
    sh.colour = sh.mix(sh.colour, gold, belly)
    sh.chevrons(belly, spacing=0.139, slope=0.24, dark=0.86, depth=0.003, z0=0.543, line=0.099, centre_line=0.009)
    plates = sh.edge(2, 0.18)
    sh.colour = sh.mix(sh.colour, (0.036, 0.013, 0.017), plates)
    sh.cracks(plates, size=0.197, width=0.044, colour=(0.6, 0.048, 0.001), hot=(1, 0.18, 0.002),
              glow=(0.98, 0.073, 0.0), depth=0.002)
    # Recessed sockets and the two folds that lift the mouth corners.
    face = sh.ramp(sh.comp(1), -0.35, -0.45)
    for s in (-1, 1):
        for x, z, w, h, angle, colour in [
            (0.134, 1.23, 0.091, 0.053, 15, (0.04, 0.007, 0.002)),
            (0.181, 1.16 - 0.012 * s, 0.025, 0.005, 18, (0.018, 0.003, 0.001)),
            (0.036, 1.213, 0.019, 0.008, -21, (0.452, 0.227, 0.067)),
            (0.202, 1.2, 0.009, 0.011, 16, (0.056, 0.013, 0.006)),
            (0.114, 1.058, 0.024, 0.005, 19, (0.302, 0.13, 0.034)),
        ]:
            oval = sh.oval((s * x, 0, z), (0, -1, 0), (w, h), turn=angle * s, soft=0.32)
            sh.tint(sh.math("MULTIPLY", oval, face), colour)
    stone = sh.edge(0)
    nk.stone(sh, stone, size=0.321, dark=0.83, depth=0.003)
    warp = sh.node("ShaderNodeTexNoise", noise_dimensions="3D")
    warp.inputs["Detail"].default_value = 3
    sh.link(sh.scaled_pos(4.1), warp.inputs["Vector"])
    level = sh.math("ADD", sh.comp(2), sh.math("MULTIPLY", sh.math("SUBTRACT", warp.outputs["Fac"], 0.5), 1.36))
    moss = sh.math("MULTIPLY", sh.ramp(level, 1.224, 1.264), stone)
    sh.colour = sh.mix(sh.colour, (0.021, 0.055, 0.001), moss)
    sh.spots(stone, 0.155, 0.161, (0.017, 0.024, 0.009), amount=0.63, seed_scale=(1, 1, 1.27))
    nk.moss(sh, moss, size=0.085, light=MOSS_LIGHT, dark=MOSS_DARK, depth=0.001)


def shell_colour(co, n):
    return tuple(Vector((0.016, 0.014, 0.026)).lerp(Vector((0.086, 0.092, 0.061)), k.smoothstep(0.68, 1.46, co.z)))


def build_shell():
    # Keep the boulder out of the metaballs of the arms. A broad, uneven bevel flattens its sides.
    shell = k.soft_body("Boulder", k.labelled("Shell", [(tuple(BOULDER), tuple(BOULDER_HALF))]),
                        0.013, 2700, sole=False, relax=8)
    for v in shell.data.vertices:
        d = v.co - BOULDER
        x, y, z = (a / b for a, b in zip(d, BOULDER_HALF))
        bevel = (abs(x)**2.55 + abs(y)**2.55 + abs(z)**2.55)**(-1 / 2.55)
        v.co = BOULDER + d * (bevel + 0.023 * math.sin(7*x + 3*y) * math.sin(6*z - 2*x))
        v.co.y += 0.12 * z
    shell.data.update()
    k.paint_fields(shell, shell_colour, lambda co, n: (1, 0, 0))
    return shell


# ---- 3. hard parts ---------------------------------------------------------------------------
def grin(bvh, mat):
    """A single sweep of ivory, bent around the snout. Raise one corner into a smirk."""
    bm = bmesh.new()
    colours = {}
    ink = (0.004, 0.0006, 0.001)
    strips = []
    for i in range(41):
        u = math.sin(math.radians(-85 + 170 * i / 40))
        x = 0.191 * u
        upper = 1.108 + 0.053 * u**2 - 0.014 * u - 0.008 * math.exp(-22 * u**2)
        height = 0.056 * (1 - 0.89 * u**4)
        rim = min(0.437, 0.009 / height)
        light = k.smoothstep(0.98, 0.78, abs(u))
        tooth = tuple(Vector(ink).lerp(Vector((0.97, 0.764, 0.36)), light))
        shade = tuple(Vector(ink).lerp(Vector((0.395, 0.221, 0.075)), light))
        rows = [(0, ink), (rim, ink), (rim + 0.026, tooth), (0.48, tooth), (0.515, shade),
                (0.565, tooth), (1 - rim - 0.026, tooth), (1 - rim, ink), (1, ink)]
        strip = []
        for t, c in rows + [(1, ink), (0, ink)]:
            p, _ = k.surface(bvh, (x, -0.85, upper - height * (1 - t)), (0, 1, 0))
            p.y += -0.006 if len(strip) < len(rows) else 0.012
            v = bm.verts.new(p)
            colours[v] = c
            strip.append(v)
        strips.append(strip)
    for a, b in zip(strips, strips[1:]):
        for j in range(len(a)):
            bm.faces.new((a[j - 1], a[j], b[j], b[j - 1]))
    for end in (strips[0], strips[-1]):
        centre = bm.verts.new((end[4].co + end[-1].co.lerp(end[-2].co, 0.5)) / 2)
        colours[centre] = ink
        for j in range(len(end)):
            bm.faces.new((end[j - 1], end[j], centre))
    return k.part("Grin", bm, mat, smooth=True, colours=colours, label="Mouth", facing=Vector((0, -1, 0)))


def pad(name, centre, normal, half, turn, mat, label, low, high, square=3.4, segs=(10, 6)):
    """A rounded block with a shaded bevel. Local Z is away from the skin."""
    rot = k.frame_to(normal, Vector()).to_3x3() @ Matrix.Rotation(math.radians(turn), 3, 'Z')
    bm = k.ellipsoid(Vector(), Vector((1, 1, 1)), segs)
    colours = {}
    for v in bm.verts:
        v.co /= sum(abs(a)**square for a in v.co)**(1 / square)
        tone = k.smoothstep(-0.08, 0.78, v.co.z) * (0.88 + 0.12 * v.co.y)
        colours[v] = tuple(Vector(low).lerp(Vector(high), tone))
        if v.co.z > 0.65 and v.co.y > 0.19:
            colours[v] = tuple(Vector(colours[v]).lerp(Vector((0.82, 0.52, 0.194)), 0.51))
        v.co = centre + rot @ Vector(tuple(a * b for a, b in zip(v.co, half)))
    bm.normal_update()
    return k.part(name, bm, mat, smooth=label != "Rock plates", colours=colours, label=label)


def build_face(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = [grin(bvh, mats["M_Mouth"])]
    for s in (1, -1):
        p, _ = k.surface(bvh, (0.132 * s, -0.85, 1.219), (0, 1, 0))
        parts += k.cartoon_eye(bvh, HEAD, p - HEAD, mats, s, size=(0.076, 0.033), lid_width=0.011,
                               slant=12, white=(0.78, 0.49, 0.173), iris_share=(0.52, 0.88),
                               look=(-0.15, -0.035), segs=28)
        brow, _ = k.surface(bvh, (0.124 * s, -0.85, 1.283), (0, 1, 0))
        parts.append(pad(f"Brow{s}", brow + Vector((0, -0.02, 0)), (s * 0.64, -1, 0.28), (0.116, 0.041, 0.065), s * 21,
                         mats["M_Rock"], "Brow ridge", (0.022, 0.004, 0.001), (0.405, 0.21, 0.056), segs=(14, 8)))
        at, n = k.surface(bvh, (s * 0.044, -0.85, 1.174), (0, 1, 0))
        rot = k.frame_to(n, Vector()).to_3x3() @ Matrix.Rotation(math.radians(34 * s), 3, 'Z')
        nostril = k.ellipsoid(at, Vector((0.009, 0.021, 0.006)), (10, 5), rot)
        parts.append(k.part(f"Nostril{s}", nostril, mats["M_Dark"], smooth=True, label="Nostrils"))
    return parts


def build_limbs(body, mats):
    bvh = k.body_bvh(body)
    out = {}
    for s, side in ((1, "L"), (-1, "R")):
        fingers, nails = [], []
        for i, dx in enumerate((-0.082, 0, 0.082)):
            p = sx((0.56 + dx, -0.147, 0.422 + 0.017 * abs(i-1)), s)
            fingers.append(pad(f"Knuckle{side}{i}", p, (0, 0.45, -1), (0.05, 0.106, 0.067), s * dx * 66,
                               mats["M_Rock"], "Knuckles", (0.093, 0.04, 0.017), (0.33, 0.14, 0.042)))
            nail = k.ellipsoid(sx((0.33 + 1.18 * dx, -0.235 + abs(dx) * 0.29, 0.042), s),
                               Vector((0.046, 0.068, 0.061)), (9, 6))
            for v in nail.verts:
                v.co.x += s * (0.33 + 1.18 * dx - v.co.x * s) * 0.33 * k.smoothstep(0.045, 0.102, v.co.z)
                if v.co.z < 0.015:
                    v.co.z = 0.015 + (v.co.z - 0.015) * 0.16
            nails.append(k.part(f"Nail{side}{i}", nail, mats["M_Nail"], smooth=True, label="Nails"))
        fingers.append(pad(f"Thumb{side}", sx((0.442, -0.143, 0.5), s), (-s * 0.5, -1, -0.2),
                           (0.061, 0.077, 0.068), -32 * s, mats["M_Rock"], "Thumbs",
                           (0.066, 0.022, 0.012), (0.204, 0.089, 0.03)))
        out[f"hand.{side}"] = fingers
        out[f"foot.{side}"] = nails
        for bone, root, plates in [
            ("forearm", (0.54, -0.073, 0.702), [((1, 0, 0.12), 0.105), ((0.37, -1, -0.15), 0.095),
                                                 ((0.15, 1, -0.29), 0.095)]),
            ("shin", (0.334, -0.037, 0.259), [((0.1, -1, 0.18), 0.095), ((1, -0.24, -0.33), 0.08)]),
        ]:
            pieces = []
            for i, (d, r) in enumerate(plates):
                normal = sx(d, s).normalized()
                p, _ = k.surface(bvh, sx(root, s), normal)
                pieces.append(pad(f"Plate{bone}{side}{i}", p, normal, (r, r * 0.93, r * 0.49), 13 * (i - 1) + 6 * s,
                                  mats["M_Rock"], "Rock plates", (0.021, 0.008, 0.006), (0.245, 0.134, 0.068),
                                  square=4, segs=(7, 6)))
            out[f"{bone}.{side}"] = pieces
    return out


def shell_relief(shell, mats):
    """Drape the cap and the overlapping rim segments directly over the boulder."""
    bvh = k.body_bvh(shell)
    parts = []
    bm = bmesh.new()
    colours = {}

    def point(direction, rise, c):
        p, n = k.surface(bvh, BOULDER, direction)
        v = bm.verts.new(p + n * rise)
        colours[v] = c
        return v

    def join(row, prev):
        for i in range(len(row)):
            bm.faces.new((prev[i-1], prev[i], row[i], row[i-1]))

    # Big tongues trail over the sides. Small scallops break up their ends.
    high = (0.298, 0.354, 0.004)
    mid = (0.055, 0.133, 0.002)
    rings = []
    for t, lift in [(0.14, 0.044), (0.39, 0.053), (0.66, 0.049), (0.855, 0.045),
                    (0.955, 0.038), (1, 0.017), (0.99, -0.021)]:
        row = []
        for i in range(96):
            a = 2 * math.pi * i / 96
            waves = 0.16 * math.sin(5*a) + 0.092 * math.sin(9*a+1) + 0.046 * math.cos(23*a)
            angle = t * (0.94 + 0.14*math.cos(a) + waves + 0.21 * math.sin(3*a-1)**6)
            d = Vector((math.sin(a)*math.sin(angle), 0.79*math.cos(a)*math.sin(angle), math.cos(angle)))
            d.y += 0.2 * d.z
            sun = k.smoothstep(1.49, 0.49, angle) * (0.8 + 0.2*math.sin(9*a + angle*5)*t)
            colour = Vector(mid).lerp(Vector(high), sun)
            colour = colour.lerp(Vector(MOSS_DARK), k.smoothstep(0.91, 1, t))
            ripple = math.sin(a * 13 + 2*t) * math.cos(a * 4 - 6*t)
            row.append(point(d, lift + 0.012 * ripple * t, colour))
        rings.append(row)
    for row, prev in zip(rings[1:], rings):
        join(row, prev)
    top = point((0, 0.2, 1), 0.046, high)
    base = bm.verts.new(BOULDER)
    colours[base] = MOSS_DARK
    for i in range(len(rings[0])):
        bm.faces.new((top, rings[0][i-1], rings[0][i]))
        bm.faces.new((base, rings[-1][i], rings[-1][i-1]))
    parts.append(k.part("Cap", bm, mats["M_Moss"], smooth=True, colours=colours, label="Moss"))

    # Pairs of fresh highlights on the cap and patches of lichen below it.
    cap = k.body_bvh(parts[0])
    for i, (a, slope) in enumerate([(0.4, 1.08), (1.23, 1.36), (2.54, 1.2), (3.51, 1.3), (4.47, 1.16),
                                    (5.4, 1.1), (0.88, 0.18), (1.74, 0.28), (4.69, 0.14), (5.09, 0.34)]):
        for j in range(2):
            angle = a + j * 0.118
            d = (math.sin(angle), 0.72 * math.cos(angle) + 0.16 * slope, slope + j * 0.05)
            p, n = k.surface(cap if slope > 1 else bvh, BOULDER + Vector(d), -Vector(d))
            size = 0.045 - 0.023 * j
            parts.append(pad(f"Lichen{i}_{j}", p, n, (size, size * 0.59, 0.016), 23 * math.sin(i * 6.8),
                             mats["M_Moss"], "Lichen", mid if slope > 1 else MOSS_DARK,
                             (0.59, 0.63, 0.008) if slope > 1 else mid, square=2, segs=(8, 5)))

    # The rim tilts forward over the shoulders. A dark chamfer separates each scute.
    for i in range(16):
        bm, colours = bmesh.new(), {}
        rows = []
        for u in (-1, -0.81, 0, 0.81, 1):
            a = (i + u * 0.495) * math.pi / 8
            row = []
            for y, lift, col in [(-0.77, -0.031, 0), (-0.76, 0.027, 0.13), (-0.68, 0.056, 0.53),
                                 (-0.42, 0.067, 1), (-0.32, 0.048, 0.47), (-0.3, -0.024, 0)]:
                edge = k.smoothstep(1, 0.78, abs(u))
                d = (math.sin(a), y - 0.165 * math.cos(a), math.cos(a) + y * 0.34)
                colour = Vector((0.019, 0.008, 0.012)).lerp(Vector((0.209, 0.202, 0.14)), col * edge)
                row.append(point(d, lift - 0.021 * (1 - edge), colour))
            rows.append(row)
        for row, prev in zip(rows[1:], rows):
            join(row, prev)
        bm.faces.new(rows[0])
        bm.faces.new(rows[-1])
        parts.append(k.part(f"Rim{i}", bm, mats["M_Rock"], smooth=True, colours=colours, label="Shell rim"))
    return parts


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.04, 0.5), (0, 0.02, 0.72), (0, 0.02, 0.94), (0, -0.08, 1.08), (0, -0.2, 1.16), (0, -0.33, 1.32)]
SPECS, LEGS = k.biped_bones(SPINE, ARM, LEG, TAIL)
GROUND = 0.05
FLOOR = 0.02
STANCE = {"upperarm.L": (-24, -25, -3), "forearm.L": (-101, -4, 8), "hand.L": (-4, 0, -51),
          "chest": (0, 0, -4), "upperarm.R": (-21, 0, 0), "forearm.R": (-40, 0, 49)}


def stanced(rot: dict, weight: float = 1.0) -> dict:
    out = dict(rot)
    for bone, angles in STANCE.items():
        base = out.get(bone, (0, 0, 0))
        out[bone] = tuple(b + a * weight for a, b in zip(angles, base))
    return out


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90


def idle_pose(t: float) -> tuple:
    """Slow, heavy breathing, the raised fist flexing twice, a smug nod."""
    w = 2 * math.pi * t
    b = math.sin(w)
    flex = math.sin(2 * w)
    rot = {
        "hips": (0, 1.2 * math.sin(w + 0.5), 0),
        "spine": (1.2 * b, 0, 1.2 * math.sin(w - 0.4)),
        "chest": (-2.0 * b, 0, 0),
        "neck": (3.0 * math.sin(2 * w + 0.7), 0, 2.0 * math.sin(w - 0.2)),
        "head": (-3.0 * math.sin(2 * w + 1.2), 3.0 * math.sin(w + 0.4), 3.5 * math.sin(w)),
        "upperarm.L": (0, -5 * flex, 0), "forearm.L": (0, -9 * math.sin(2 * w - 0.5), 0), "hand.L": (0, -5 * math.sin(2 * w - 1.0), 0),
        "upperarm.R": (3 * math.sin(w - 0.8), 2 * math.sin(w - 0.6), 0),
        "tail.1": (0, 0, 5 * math.sin(w - 0.8)), "tail.2": (0, 0, 7 * math.sin(w - 1.4)),
    }
    loc = {"hips": (0, 0, -0.008 * (1 - math.cos(w)) / 2)}
    return stanced(rot), loc, {"chest": 1.0 + 0.012 * b}


ATTACK_FRAMES = 48
ATTACK_KEYS = [  # rear back under the boulder, smash the raised fist down in front, follow through, heave back
    (0, {}, {}, {}),
    (12, {"hips": (-4, 0, 0), "spine": (-7, 0, 6), "chest": (-9, 0, 8), "neck": (6, 0, 0), "head": (6, 0, 0),
          "upperarm.L": (-10, -15, 0), "forearm.L": (0, -10, 0), "upperarm.R": (8, 15, 0)},
     {"hips": (0, 0.03, -0.02)}, {}),
    (19, {"hips": (10, 0, 0), "spine": (12, 0, -6), "chest": (16, 0, -12), "neck": (-10, 0, 0), "head": (-10, 0, 0),
          "upperarm.L": (-58, 23, 3), "forearm.L": (91, 4, -8), "hand.L": (4, 0, 51), "upperarm.R": (-10, 10, 0)},
     {"hips": (0, -0.04, -0.06)}, {}),
    (23, {"hips": (11, 0, 0), "spine": (14, 0, -5), "chest": (18, 0, -10), "neck": (-12, 0, 0), "head": (-7, 0, 0),
          "upperarm.L": (-50, 25, 3), "forearm.L": (95, 4, -8), "hand.L": (4, 0, 51), "upperarm.R": (-6, 12, 0)},
     {"hips": (0, -0.045, -0.07)}, {"chest": 1.03}),
    (31, {"hips": (5, 0, 0), "spine": (5, 0, -2), "chest": (7, 0, -4), "neck": (-4, 0, 0), "head": (-2, 0, 0),
          "upperarm.L": (-18, 10, 2), "forearm.L": (49, 3, -2), "hand.L": (0, 0, 22)},
     {"hips": (0, -0.02, -0.03)}, {}),
    (39, {"hips": (-1, 0, 0), "chest": (-2, 0, 0), "head": (2, 0, 0), "upperarm.L": (2, -4, 0)}, {"hips": (0, 0, 0.004)}, {}),
    (48, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    rot, loc, scale = k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)
    return stanced(rot), loc, scale


HIT_FRAMES = 27
HIT_KEYS = [
    (0, {}, {}, {}),
    (4, {"hips": (-5, 0, 0), "spine": (-6, 0, 4), "chest": (-8, 0, 5), "neck": (-8, 0, 6), "head": (-10, 0, -8),
         "upperarm.R": (0, 12, 0), "upperarm.L": (6, -10, 0)},
     {"hips": (0, 0.035, -0.03)}, {}),
    (10, {"hips": (-3, 0, 0), "spine": (-4, 0, 2), "chest": (-4, 0, 3), "neck": (-3, 0, 2), "head": (-3, 0, -3)},
     {"hips": (0, 0.03, -0.022)}, {}),
    (18, {"chest": (2, 0, 0), "head": (2, 0, 0)}, {"hips": (0, 0.004, 0)}, {}),
    (27, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    rot, loc, scale = k.keyed(HIT_KEYS, t * HIT_FRAMES)
    return stanced(rot), loc, scale


WALK_FRAMES = 33


def walk_pose(t: float) -> tuple:
    """A slow, heavy stomp, rolling over each planted foot under the boulder's weight."""
    rot, loc, scale = k.biped_walk(t, swing=14, fold=30, bob=0.014, sink=0.03, arm_swing=10, sway=0.04,
                                   tail=["tail.1", "tail.2"], tail_swing=6)
    w = 2 * math.pi * t
    rot["spine"] = (rot["spine"][0] + 3, 4 * math.sin(w), rot["spine"][2])
    rot["neck"] = (2 * math.cos(2 * w - 1.0), 0, 0)
    rot.pop("upperarm.L", None)  # the raised arm only flexes a little
    rot["forearm.L"] = (0, -5 * math.sin(2 * w), 0)
    return stanced(rot), loc, scale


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
    body = k.soft_body("Boulderback", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    # Give the beak a flat bridge and a tip dipping toward the grin.
    for v in body.data.vertices:
        x, y, z = v.co
        bridge = k.smoothstep(-0.555, -0.638, y) * k.smoothstep(0.092, 0.054, abs(x))
        v.co.y -= 0.031 * bridge * k.smoothstep(1.095, 1.136, z)
    body.data.update()
    k.paint_fields(body, base_colour, masks)
    face = build_face(body, mats)
    limbs = build_limbs(body, mats)
    rig = k.build_rig("Boulderback", SPECS)
    k.skin_body(body, rig)
    nk.pin_region(body, lambda p: k.smoothstep(-0.19, -0.31, p.y) * k.smoothstep(0.91, 0.99, p.z), "head")
    shell = build_shell()
    relief = shell_relief(shell, mats)
    k.ride(shell, {"chest": 1.0})
    k.join_all(body, [shell])
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.82,
                ao=0.46, top=0.07, rich=0.42, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.32)
    groups = {"head": face, "chest": relief, **limbs}
    # The normal recalculation can choose the inward side on a small bevel.
    for group in groups.values():
        for part in group:
            bm = bmesh.new()
            bm.from_mesh(part.data)
            if bm.calc_volume(signed=True) < 0:
                part.data.flip_normals()
            bm.free()
    k.attach_parts(body, groups)
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, [p for parts in groups.values() for p in parts])


main()
