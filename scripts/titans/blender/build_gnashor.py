"""Builds Gnashor (the grinning river crocodile of the ladder's second rung) in headless Blender and
exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_gnashor.py -- \
      --out assets/titans/gnashor.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the ladder titans' extra parts in ladder_kit.py; the recipe is
docs/titan-bar.md.

From the card: a big crocodile standing up on its hind legs, its long snout tipped up in a huge open
grin: a dark navy mouth lined with big pointed teeth that glow cyan-white, a black eye with a shine
on a bump behind the snout. Bright green scaly skin, a deeper blue-green down the back, a pale
yellow-green throat, belly and lower jaw in wide horizontal plates; strong arms held out in front with big four-clawed hands, short
thick legs; a heavy armoured tail curling up behind, a ridge of dark scutes down the back and along
the tail (the card's "armored tail"). The card's water splash is the river it rises from, not part of
the titan: it is left out (the game stands it on land). About 2.5 m to the snout tip (a stage 3
titan; it evolves from nothing); front faces -Y.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (2.6 s: breathing, the
jaw working, the tail swaying), `attack` (1.5 s: it rears back with the jaws wide, lunges and snaps
them shut, the tail lashing after it), `hit` (0.8 s) and `walk` (1.2 s: a heavy waddle, the tail
swinging).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import ladder_kit as lk  # noqa: E402

TITAN_ID = "gnashor"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((0.003, 0.045, 0.072), 0.75, 0.0, 0.0),
    "M_Pupil": ((0.001, 0.002, 0.007), 0.75, 0.0, 0.0),
    "M_Dark": ((0.001, 0.006, 0.022), 0.8, 0.0, 0.0),
    "M_Tooth": ((0.015, 0.91, 0.98), 0.56, 0.0, 1.38),
    "M_Scute": ((1.0, 1.0, 1.0), 0.82, 0.0, 0.0),
    "M_Claw": ((0.003, 0.043, 0.079), 0.55, 0.0, 0.0),
}
GREEN = Vector((0.002, 0.152, 0.036))
GREEN_BACK = Vector((0.001, 0.019, 0.074))
BELLY = (0.267, 0.526, 0.055)
MOUTH = (0.001, 0.006, 0.025)

# Preserve the original pivots and rest axes even where the sculpt extends beyond them.
HINGE = Vector((0.0, -0.25, 1.9))
UDIR = Vector((0.0, -math.cos(math.radians(30)), math.sin(math.radians(30))))
LDIR = Vector((0.0, -math.cos(math.radians(8)), math.sin(math.radians(8))))
ARM = [(0.32, -0.15, 1.52), (0.47, -0.34, 1.32), (0.4, -0.58, 1.24), (0.38, -0.7, 1.17)]  # shoulder, elbow, wrist, fingertips
LEG = [(0.27, 0.08, 0.76), (0.34, -0.06, 0.46), (0.33, 0.04, 0.13), (0.33, -0.28, 0.03)]  # hip, knee, ankle, toe
HAND = (0.482, -0.705, 1.166)  # held out in front of the belly, as on the card
FOOT = (0.33, -0.1, 0.08)
TAIL = [((0, 0.32, 0.74), 0.3), ((0.04, 0.72, 0.52), 0.25), ((0.16, 1.08, 0.48), 0.2), ((0.32, 1.32, 0.68), 0.16),
        ((0.42, 1.42, 1.0), 0.13), ((0.44, 1.38, 1.34), 0.1), ((0.38, 1.22, 1.62), 0.07), ((0.28, 1.06, 1.74), 0.045)]
# The armoured curl turns out again at its tip, exposing the plated inside of the bend.
CURL = [TAIL[0], ((0.09, 0.72, 0.52), 0.265), ((0.31, 1.11, 0.54), 0.218),
        ((0.52, 1.37, 0.80), 0.18), ((0.59, 1.42, 1.16), 0.152),
        ((0.62, 1.36, 1.51), 0.125), ((0.73, 1.39, 1.80), 0.09),
        ((0.90, 1.59, 1.92), 0.054), ((1.01, 1.74, 1.91), 0.025)]
EYE = (0.236, -0.317, 2.206)
NOSE = (0, -1.168, 2.318)
TRI_BUDGET_BODY = 13100
VOXEL = 0.009
RELAX = 14


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs: list = k.labelled("Hips", [((0, 0.1, 0.78), (0.42, 0.36, 0.28))])
    blobs += k.labelled("Belly", [((0, -0.08, 1.1), (0.47, 0.43, 0.44))])
    blobs += k.labelled("Chest", [((0, -0.08, 1.48), (0.4, 0.35, 0.32))])
    blobs += k.labelled("Neck", k.chain((0, -0.055, 1.6), (0, -0.17, 1.94), 0.29, 0.265, 2))
    blobs += k.labelled("Head", [((0, -0.23, 2.038), (0.343, 0.307, 0.243))])
    for s in (1, -1):
        blobs += k.labelled("Head", [(tuple(sx(EYE, s)), (0.155, 0.168, 0.151))])
        blobs += k.labelled("Snout", [((0.092 * s, -1.19, 2.349), (0.103, 0.117, 0.088))])
    # Broad bridge, a slight waist and a raised double nostril at the end.
    blobs += k.labelled("Snout", [((0, -0.735, 2.197), (0.25, 0.555, 0.127), (-16, 0, 0)),
                                  (NOSE, (0.228, 0.188, 0.108))])
    blobs += k.labelled("Jaw", [((0, -0.753, 1.827), (0.237, 0.516, 0.127), (2, 0, 0)),
                                ((0, -1.132, 1.827), (0.213, 0.173, 0.108)),
                                ((0, -0.368, 1.803), (0.342, 0.269, 0.188))])
    for s in (1, -1):
        arm, leg = f"{k.side(s)} arm", f"{k.side(s)} leg"
        blobs += k.labelled(arm, [(tuple(sx(ARM[0], s)), (0.16, 0.16, 0.16))], "Arms")  # arms and hands as big as the card's
        blobs += k.labelled(arm, k.chain(sx(ARM[0], s), sx(ARM[1], s), 0.15, 0.125, 2), "Arms")
        blobs += k.labelled(arm, k.chain(sx(ARM[1], s), sx(ARM[2], s), 0.144, 0.128, 2), "Arms")
        blobs += k.labelled(f"{k.side(s)} hand", [(tuple(sx(HAND, s)), (0.181, 0.185, 0.118), (18, 0, -8))], "Hands")
        blobs += k.labelled(leg, [(tuple(sx(LEG[0], s)), (0.22, 0.22, 0.22))], "Legs")
        blobs += k.labelled(leg, k.chain(sx(LEG[0], s), sx(LEG[1], s), 0.2, 0.16, 2), "Legs")
        blobs += k.labelled(leg, k.chain(sx(LEG[1], s), sx(LEG[2], s), 0.15, 0.12, 2), "Legs")
        blobs += k.labelled(f"{k.side(s)} foot", [(tuple(sx(FOOT, s)), (0.14, 0.22, 0.08))], "Feet")
    blobs += k.labelled("Tail", k.path_chain(CURL, 3))
    return blobs


def sculpt_lips(body) -> None:
    """Scallop the bridge above the fangs and turn up the smile at the cheek."""
    for v in body.data.vertices:
        x, y, z = v.co
        reach = k.smoothstep(-0.42, -0.68, y) * k.smoothstep(-1.22, -1.04, y)
        if z > 2.04:
            crest = 0.5 + 0.5 * math.cos((y + 0.875) * 29)
            v.co.z += reach * (crest * 0.036 - 0.011)
            v.co.x *= 1 + reach * crest * 0.076
        elif z > 1.66:
            v.co.z += 0.018 * reach * math.cos((y + 0.795) * 15)
    body.data.update()


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    top = k.smoothstep(0.35, 2.25, z)
    sun = k.smoothstep(-0.3, 0.9, n.z)
    back = k.smoothstep(-0.29, 0.34, y) * (1 - 0.23 * top)
    cool = max(back, 0.65 * (1 - top), 0.38 * (1 - sun))
    if y > 0.48:
        cool = 0.93 - 0.50 * k.smoothstep(-0.35, 1.0, n.z - n.y)
    green = GREEN.lerp(Vector((0.014, 0.291, 0.044)), sun * top)
    if abs(x) > 0.315 and y < -0.4:
        cool = max(cool, 0.86 * k.smoothstep(1.45, 1.12, z))
    return tuple(green.lerp(GREEN_BACK, cool))


def curl_distance(co: Vector) -> float:
    """A continuous coordinate around the tail for the bands under the armour.
    Blend neighbouring tangents so the lines fan out around the outside of each turn."""
    reach = total = distance = 0.0
    for (a, _), (b, _) in zip(CURL, CURL[1:]):
        along = Vector(b) - Vector(a)
        length = along.length
        along.normalize()
        offset = co - Vector(a)
        t = offset.dot(along)
        nearest = offset - along * min(length, max(0, t))
        weight = math.exp(-nearest.length_squared / 0.022)
        distance += weight * (reach + t)
        total += weight
        reach += length
    return min(1.0, max(0.0, distance / (reach * total)))


def masks(co: Vector, n: Vector) -> tuple:
    """Continuous bib, inside of the bite, and skin that takes the large scales."""
    x, y, z = co
    oval = math.hypot(x / 0.36, (z - 1.14) / 0.68)
    belly = k.smoothstep(1.15, 0.88, oval) * k.smoothstep(-0.13, -0.32, y)
    belly *= k.smoothstep(-0.581, -0.502, y)
    belly *= k.smoothstep(0.36, 0.26, abs(x))
    chin = k.smoothstep(-0.22, -0.44, y) * k.smoothstep(0.433, 0.345, abs(x))
    chin *= k.smoothstep(1.49, 1.65, z) * k.smoothstep(2.025, 1.9, z)
    # The lips curl up into the cheek. Keep the opening dark right up to the teeth.
    upper = 2.112 + 0.277 * (-y - 0.67)
    lower = 1.883 + 0.068 * k.smoothstep(-0.86, -0.45, y)
    mouth = k.smoothstep(-0.355, -0.552, y) * k.smoothstep(lower - 0.052, lower + 0.044, z)
    mouth *= k.smoothstep(upper + 0.046, upper - 0.045, z)
    scales = (1 - max(belly, chin)) * k.smoothstep(2.02, 1.55, z)
    # Beyond the hips the scale field carries the distance along the tail.
    return max(belly, chin), mouth, curl_distance(co) if y > 0.5 else scales


def shade(sh: k.Shader) -> None:
    sh.noise(1.0, size=0.19, amount=0.105, depth=0.0003)
    sh.scales(sh.masks[2], size=0.153, dark=0.23, depth=0.0013, jitter=0.08)
    # Staggered scallops. Fade the ends of each arc to leave space between scales.
    x, y, z = (sh.comp(i) for i in range(3))
    angle = sh.math("ARCTAN2", x, sh.math("ADD", y, 0.05))
    bands = sh.math("MULTIPLY", z, 9.6)
    region = sh.math("MULTIPLY", sh.masks[2], sh.ramp(z, 0.31, 0.63))
    region = sh.math("MULTIPLY", region, sh.ramp(y, 0.34, 0.60, 1, 0))
    for row in (0, 1):
        phase = sh.math("ADD", sh.math("MULTIPLY", angle, 15), row * math.pi)
        arc = sh.math("COSINE", phase)
        level = sh.math("ADD", bands, sh.math("MULTIPLY", arc, 0.46))
        d = sh.math("PINGPONG", sh.math("ADD", level, row), 1.0)
        weight = sh.math("MULTIPLY", region, sh.ramp(arc, -0.82, -0.14))
        seam = sh.math("MULTIPLY", weight, sh.ramp(d, 0.023, 0.112, 1, 0))
        sh.tint(seam, (0.001, 0.009, 0.04), 0.92)
        sh.add_height(seam, -0.0021)
    # Transverse seams continue the plates around the blue underside of the tail.
    tail = sh.ramp(y, 0.69, 0.92)
    band = sh.math("MULTIPLY", sh.masks[2], 14.2)
    d = sh.math("PINGPONG", band, 0.5)
    join = sh.math("MULTIPLY", tail, sh.ramp(d, 0.012, 0.067, 1, 0))
    sh.tint(join, (0.001, 0.006, 0.022), 0.85)
    sh.add_height(join, -0.002)
    # Two lime flecks below the eye. Paint the marks on the chin after the bib.
    for y0, z0, w, h in [(-0.389, 2.079, 0.032, 0.015), (-0.316, 2.054, 0.019, 0.012)]:
        for s in (-1, 1):
            sh.tint(sh.oval((0, y0, z0), (s, 0, 0), (w, h), turn=-22 * s), BELLY)
    sh.region(0, BELLY, line_dark=0.45, line_width=0.07, width=0.17)
    bib = sh.edge(0, 0.2)
    sh.tint(sh.math("MULTIPLY", bib, sh.ramp(z, 0.66, 1.32, 1, 0)), (0.023, 0.233, 0.24))
    # Curve the seams up on both sides, with a thin lit edge under each one.
    level = sh.math("SUBTRACT", z, sh.math("MULTIPLY", sh.math("MULTIPLY", x, x), 0.53))
    wave = sh.math("PINGPONG", level, 0.085)
    plates = sh.math("MULTIPLY", bib, sh.ramp(z, 1.61, 1.72, 1, 0))
    seam = sh.math("MULTIPLY", plates, sh.ramp(wave, 0.003, 0.014, 1, 0))
    sh.tint(seam, (0.004, 0.033, 0.075), 0.92)
    sh.add_height(seam, -0.002)
    # Reflected light from the grin catches the underside of the chin and throat.
    throat = sh.math("MULTIPLY", bib, sh.ramp(z, 1.04, 1.77))
    sh.add_glow(throat, (0.063, 0.184, 0.125))
    chin = sh.math("MULTIPLY", throat, sh.ramp(y, -0.29, -0.59))
    chin = sh.math("MULTIPLY", chin, sh.ramp(z, 1.797, 1.716))
    sh.tint(chin, (0.049, 0.205, 0.20), 0.68)
    light = sh.math("PINGPONG", sh.math("ADD", level, 0.017), 0.085)
    sh.tint(sh.math("MULTIPLY", plates, sh.ramp(light, 0.002, 0.009, 1, 0)), (0.59, 0.79, 0.34), 0.38)
    for y0, z0, w, h in [(-0.433, 1.814, 0.041, 0.019), (-0.515, 1.793, 0.024, 0.014)]:
        for s in (-1, 1):
            sh.tint(sh.oval((0, y0, z0), (s, 0, 0), (w, h), turn=-22 * s), (0.024, 0.19, 0.13))
    sh.region(1, MOUTH, width=0.12)
    # The narrow inky rim separates the pale scales of the jaw from the cyan teeth.
    border = sh.math("ABSOLUTE", sh.math("SUBTRACT", sh.masks[1], 0.445))
    sh.tint(sh.ramp(border, 0.022, 0.087, 1, 0), (0.001, 0.008, 0.035), 0.91)
    rim = sh.ramp(sh.math("ABSOLUTE", sh.math("SUBTRACT", sh.masks[1], 0.72)), 0.015, 0.185, 1, 0)
    sh.add_glow(rim, (0.0, 0.29, 0.47))


# ---- 3. hard parts ---------------------------------------------------------------------------
def build_face(body, mats: dict) -> dict:
    bvh = k.body_bvh(body)
    head = []
    for s in (1, -1):
        head += k.cartoon_eye(bvh, sx(EYE, s), (s, -0.88, 0.08), mats, s, size=(0.091, 0.067),
                              lid_width=0.015, slant=21, segs=32)
        # Sweep a raised green brow up from the bridge, with ink along its lower edge.
        for ridge in (False, True):
            arc, widths = [], []
            for i in range(13):
                t = i / 12
                h = 0.003 + 0.061 * math.sin(t * 2.52) + 0.039 * t + 0.031 * ridge
                angle = -0.686 + 1.64 * t
                ray = Vector((s * math.cos(angle - 0.74), math.sin(angle - 0.74), h / 0.134))
                p, _ = k.surface(bvh, sx(EYE, s), ray)
                lift = (0.017 if ridge else 0.024) * math.sin(t * math.pi) - 0.003
                arc.append(p + ray.normalized() * lift)
                widths.append(0.005 + (0.031 if ridge else 0.012) * math.sin(t * math.pi) ** 0.72)
            brow = k.tube(arc, widths, sides=7)
            paint = {v: (0.046, 0.37, 0.075) for v in brow.verts} if ridge else None
            mat = mats["M_Scute" if ridge else "M_Dark"]
            head.append(k.part(f"Brow{s}{ridge}", brow, mat, smooth=True, colours=paint, label="Brows"))
        loc, nrm = k.surface(bvh, (0.092 * s, -1.19, 2.349), (0.25 * s, -1, 0.77))
        rot = k.frame_to(nrm, Vector()).to_3x3()
        nostril = k.ellipsoid(loc - nrm * 0.003, Vector((0.045, 0.026, 0.012)), (14, 6), rot)
        head.append(k.part(f"Nostril{s}", nostril, mats["M_Dark"], smooth=True, label="Nostrils"))

    # Locate each root from inside its own jaw, fanning the last teeth round the nose.
    # Stagger both rows so the large canines can pass each other as the jaw closes.
    lower = []
    for top, parts in ((True, head), (False, lower)):
        teeth = []
        row = [(0.659, 0.174, 0.072), (0.763, 0.174, 0.098), (0.881, 0.163, 0.139),
               (0.993, 0.155, 0.081), (1.092, 0.164, 0.099), (1.197, 0.155, 0.135),
               (1.25, 0.057, 0.101)] if top else [
               (0.704, 0.161, 0.083), (0.815, 0.152, 0.095), (0.933, 0.14, 0.116),
               (1.042, 0.139, 0.081), (1.137, 0.138, 0.102), (1.217, 0.066, 0.104)]
        for s in (-1, 1):
            for distance, x, length in row:
                z = 2.197 + 0.275 * (distance - 0.735) if top else 1.827
                d = Vector((0.26 * s, -0.22 if top else -0.05, -1 if top else 1)).normalized()
                root, n = k.surface(bvh, (x * s, -distance, z), d)
                if n.dot(d) < 0.12 or (root - Vector((x * s, -distance, z))).length > 0.17:
                    raise ValueError(f"Missed tooth socket at {distance}, upper={top}")
                teeth.append(k.claw(root - d * 0.025, d, length + 0.025, 0.039 + 0.098 * length,
                                    curl=0.09, rings=3))
        name = "Upper" if top else "Lower"
        parts.append(k.part(name + "Teeth", lk.join(teeth, name), mats["M_Tooth"], smooth=True, label="Teeth"))
    return {"head": head, "jaw": lower}


def build_scutes(body, mats: dict) -> list:
    """Broad overlapping shields. Follow the back of the curl right round the bend."""
    bvh = k.body_bvh(body)
    bm = bmesh.new()
    colours = {}

    def shield(start, out, tangent, width, length, height, tint):
        p, n = k.surface(bvh, start, out)
        across = n.cross(tangent).normalized()
        along = across.cross(n)
        rings = []
        for radius, lift, shift, tone in [(0.72, -0.58, 0, 0.12), (1, 0.10, 0, 0.14),
                                          (0.85, 0.41, 0.06, 0.92), (0.45, 0.82, 0.27, 1.0)]:
            ring = []
            for j in range(8):
                a = j * math.pi / 4
                x, y = math.cos(a), math.sin(a)
                v = bm.verts.new(p + across * (x * width * radius) + along * ((y * radius + shift) * length)
                                 + n * (height * lift - x * x * width * 0.16))
                ring.append(v)
                colours[v] = Vector(tint) * (tone * (1 - 0.32 * y))
            rings.append(ring)
        tip = bm.verts.new(p + along * (length * 0.5) + n * height)
        colours[tip] = Vector(tint) * 0.69
        bm.faces.new(rings[0][::-1])
        for j in range(8):
            for a, b in zip(rings, rings[1:]):
                bm.faces.new((a[j - 1], a[j], b[j], b[j - 1]))
            bm.faces.new((rings[-1][j - 1], rings[-1][j], tip))

    for i in range(8):
        for s in (-1, 1):
            size = 0.083 if i < 2 else 0.109
            shield((0.08 * s, -0.13, 2.146 - i * 0.16), (s * 0.17, 1, 0.18), Vector((0, 0, -1)),
                   size, size, size * 0.89, (0.006, 0.172, 0.18))
    # Short overlapping rows growing out of the knuckles and shoulder.
    for s in (-1, 1):
        for dx, y, z in [(-0.063, -0.708, 1.19), (0.05, -0.717, 1.19), (0, -0.622, 1.23)]:
            shield(((HAND[0] + dx) * s, y, z), (0.23 * s, -0.23, 1), Vector((0, -1, -0.25)),
                   0.067, 0.080, 0.029, (0.022, 0.322, 0.185))
        for angle, z in [(-0.88, 1.443), (-0.31, 1.459), (0.33, 1.457), (-0.57, 1.547), (0, 1.555)]:
            shield((0.408 * s, -0.215, z), (s * math.cos(angle), math.sin(angle), 0.1), Vector((0, -0.35, -1)),
                   0.078, 0.093, 0.035, (0.036, 0.39, 0.122))
    path = k.path_chain(CURL, 2)
    for i in range(2, len(path) - 1):
        c, r = Vector(path[i][0]), path[i][1][0]
        along = (Vector(path[i + 1][0]) - Vector(path[i - 1][0])).normalized()
        up = Vector((1, 0, 0)).cross(along).normalized()
        w = along.cross(up)
        # Broader at the base, still touching near the narrow end.
        size = max(0.041 + 0.42 * r, 0.28 * (Vector(path[i + 1][0]) - Vector(path[i - 1][0])).length)
        shield(c, up, along, r * 0.95, size * 1.06, size * 0.43, (0.049, 0.437, 0.15))
        for s in (-1, 1):
            shield(c, up + w * s * 1.24, along, r * 0.49, size * 0.98, size * 0.76, (0.009, 0.231, 0.206))
    return [k.part("Scutes", bm, mats["M_Scute"], smooth=True, colours=colours, label="Back scutes", group="Scutes")]


def build_claws(body, mats: dict) -> dict:
    bvh = k.body_bvh(body)
    out: dict = {}
    for s, side in ((1, "L"), (-1, "R")):
        hand = []
        for j, dx in enumerate((-0.111, -0.037, 0.037, 0.111)):  # four fingers, as on the card
            d = Vector((dx * s * 2.5, -1.0, -0.55))
            loc, _ = k.surface(bvh, sx(HAND, s) + Vector((dx * s, 0, -0.02)), d)
            hand.append(k.part(f"HandClaw{side}{j}", k.claw(loc - d.normalized() * 0.02, d, 0.146, 0.046, curl=0.52, rings=5), mats["M_Claw"],
                               smooth=True, label=f"{k.side(s)} hand claws", group="Claws"))
        out[f"hand.{side}"] = hand
        toes = []
        for j, dx in enumerate((-0.08, 0.0, 0.08)):
            d = Vector((dx * s * 1.5, -1.0, 0.1))
            loc, _ = k.surface(bvh, sx(FOOT, s) + Vector((dx * s, 0, 0)), d)
            toes.append(k.part(f"ToeClaw{side}{j}", k.claw(loc - d.normalized() * 0.02 + Vector((0, 0, 0.015)), d, 0.098, 0.039, rings=4), mats["M_Claw"],
                               smooth=True, label=f"{k.side(s)} toe claws", group="Claws"))
        out[f"foot.{side}"] = toes
    return out


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.08, 0.72), (0, 0.0, 1.05), (0, -0.06, 1.45), (0, -0.14, 1.76), tuple(HINGE), tuple(HINGE + UDIR * 0.8)]
SPECS, LEGS = k.biped_bones(SPINE, ARM, LEG, tail=[p for p, _ in TAIL],
                            extra=[("jaw", tuple(HINGE + Vector((0, 0, -0.06))), tuple(HINGE + LDIR * 0.66 + Vector((0, 0, -0.08))), "head")])
TAILB = k.tail_bones(SPECS)
GROUND = 0.06
FLOOR = 0.03


def skin_jaws(body) -> None:
    """Keep the nose, eyes and lips rigid with their teeth. Blend only at the hinge."""
    for v in body.data.vertices:
        x, y, z = v.co
        blend = k.smoothstep(1.72, 2.1, z)
        if abs(x) < 0.325:
            blend = max(blend, k.smoothstep(-0.38, -0.61, y) * k.smoothstep(1.56, 1.72, z))
        if blend:
            jaw = k.smoothstep(2.02, 1.944, z) * k.smoothstep(-0.275, -0.57, y)
            for g in v.groups:
                g.weight *= 1 - blend
            for bone, share in (("head", 1 - jaw), ("jaw", jaw)):
                if share:
                    body.vertex_groups[bone].add([v.index], share * blend, "ADD")


def skin_tail(body) -> None:
    """Distribute each bend along the new curve. Automatic weights pull the raised
    tip back towards the shoulder when it is closer to the spine than the last tail bone."""
    path = [Vector(p) for p, _ in CURL]
    for v in body.data.vertices:
        blend = k.smoothstep(0.49, 0.93, v.co.y)
        if not blend:
            continue
        nearest = math.inf
        for i, (a, b) in enumerate(zip(path, path[1:])):
            ab = b - a
            t = min(1, max(0, (v.co - a).dot(ab) / ab.length_squared))
            distance = (v.co - a.lerp(b, t)).length_squared
            if distance < nearest:
                nearest = distance
                station = min(len(TAILB) - 1, i + t - 0.5)
        for g in v.groups:
            g.weight *= 1 - blend
        for i, name in enumerate(TAILB):
            share = max(0, 1 - abs(i - max(0, station)))
            if share:
                body.vertex_groups[name].add([v.index], share * blend, "ADD")


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 78


def idle_pose(t: float) -> tuple:
    """Breathing, the head bobbing proudly with the grin, the jaw working open and a little shut, the
    tail swaying slowly from side to side."""
    w = 2 * math.pi * t
    b = math.sin(w)
    rot = {
        "spine": (1.0 * b, 0, 1.0 * math.sin(w - 0.3)),
        "chest": (-1.5 * b, 0, -1.0 * math.sin(w - 0.3)),
        "neck": (2.0 * math.sin(w + 0.6), 0, 2.0 * math.sin(w - 0.4)),
        "head": (7.8 - 2.5 * math.sin(w + 1.0), 2.0 * math.sin(w + 0.2), 3.0 * math.sin(w - 0.8)),
        "jaw": (4.0 * (0.5 - 0.5 * math.cos(2 * w)), 0, 0),
        "upperarm.L": (4 * math.sin(w - 0.8), 0, 0), "upperarm.R": (4 * math.sin(w - 1.0), 0, 0),
        "forearm.L": (-5 * math.sin(w - 1.2), 0, 0), "forearm.R": (-5 * math.sin(w - 1.4), 0, 0),
    }
    for i, bone in enumerate(TAILB, start=1):
        rot[bone] = (1.5 * math.sin(w - 0.5 * i), 0, 5.0 * math.sin(w - 0.55 * i))
    loc = {"hips": (0, 0, -0.008 * (1 - math.cos(w)) / 2)}
    return rot, loc, {"chest": 1.0 + 0.012 * b}


ATTACK_FRAMES = 45
ATTACK_KEYS = [  # rear back with the jaws wide, lunge and snap them shut, the tail lashing, settle
    (0, {}, {}, {}),
    (12, {"spine": (-6, 0, 0), "chest": (-8, 0, 0), "neck": (6, 0, 0), "head": (17, 0, 0), "jaw": (12, 0, 0),
          "upperarm.L": (-20, 0, -10), "upperarm.R": (-20, 0, 10), "tail.1": (0, 0, -8), "tail.2": (0, 0, -8)},
     {"hips": (0, 0.04, -0.02)}, {}),
    (19, {"spine": (10, 0, 0), "chest": (14, 0, 0), "neck": (12, 0, 0), "head": (14, 0, 0), "jaw": (-8, 0, 0),
          "upperarm.L": (25, 0, 0), "upperarm.R": (25, 0, 0), "tail.1": (0, 0, 10), "tail.2": (0, 0, 12), "tail.3": (0, 0, 10)},
     {"hips": (0, -0.06, -0.05)}, {}),
    (23, {"spine": (12, 0, 0), "chest": (16, 0, 0), "neck": (14, 0, 0), "head": (16, 0, 0), "jaw": (-8, 0, 0),
          "upperarm.L": (28, 0, 0), "upperarm.R": (28, 0, 0), "tail.2": (0, 0, 16), "tail.3": (0, 0, 16), "tail.4": (0, 0, 12)},
     {"hips": (0, -0.07, -0.06)}, {}),
    (33, {"spine": (4, 0, 0), "chest": (5, 0, 0), "neck": (4, 0, 0), "head": (5, 0, 0), "jaw": (2, 0, 0),
          "tail.3": (0, 0, -6), "tail.4": (0, 0, -8)},
     {"hips": (0, -0.02, -0.02)}, {}),
    (40, {"head": (-1, 0, 0), "tail.4": (0, 0, 2)}, {"hips": (0, 0, 0.003)}, {}),
    (45, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (4, {"spine": (-5, 0, 3), "chest": (-7, 0, 5), "neck": (-6, 0, 5), "head": (-10, 0, -8), "jaw": (10, 0, 0),
         "upperarm.L": (0, -12, 0), "upperarm.R": (0, 12, 0), "tail.2": (0, 0, 6)},
     {"hips": (0, 0.04, -0.03)}, {}),
    (10, {"spine": (-3, 0, 2), "chest": (-4, 0, 3), "head": (-4, 0, -3), "jaw": (4, 0, 0)}, {"hips": (0, 0.025, -0.02)}, {}),
    (17, {"chest": (2, 0, 0), "head": (2, 0, 0)}, {"hips": (0, 0.004, 0)}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 36


def walk_pose(t: float) -> tuple:
    """A heavy waddle: short strides, the body rolling side to side over each foot, the tail swinging
    against the hips, the head held high."""
    rot, loc, scale = k.biped_walk(t, swing=15, fold=32, bob=0.018, sink=0.035, arm_swing=10, sway=0.04, tail=TAILB,
                                   tail_swing=8)
    w = 2 * math.pi * t
    rot["hips"] = (rot["hips"][0], rot["hips"][1] * 1.5, rot["hips"][2])
    rot["jaw"] = (2.0 * (0.5 - 0.5 * math.cos(2 * w)), 0, 0)
    hx, hy, hz = loc.get("hips", (0, 0, 0))
    loc["hips"] = (hx, hy, hz + 0.008)  # the game skins with 4 weights a vertex: the soles sit up to 6 mm lower there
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
    body = k.soft_body("Gnashor", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    sculpt_lips(body)
    k.iron_folds(body)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.81, ao=0.46, top=0.055, rich=0.38, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.30)
    face = build_face(body, mats)
    scutes = build_scutes(body, mats)
    claws = build_claws(body, mats)
    rig = k.build_rig("Gnashor", SPECS)
    k.skin_body(body, rig)
    skin_jaws(body)
    skin_tail(body)
    k.attach_parts(body, {**face, "skin": scutes, **claws})  # each scute follows the skin under it (one part for all would ride one bone)
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, [p for ps in face.values() for p in ps] + scutes + [p for ps in claws.values() for p in ps])


main()
