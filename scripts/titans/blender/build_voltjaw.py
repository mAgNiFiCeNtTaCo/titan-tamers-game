"""Builds Voltjaw (the armoured storm wolf, Sparkit's next stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_voltjaw.py -- \
      --out assets/titans/voltjaw.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the storm parts in storm_kit.py; the recipe is docs/titan-bar.md.

From the card: a hulking, low, snarling wolf in armour: huge shoulders and chest, the head thrust
low and forward with its jaws flung wide, a mouth full of sharp teeth with lightning crackling
inside; angry glowing eyes under a heavy brow; pointed ears with orange insets. Electric blue
armour with lime-yellow edges and dark seams, orange on the underside and joints,
lightning-bolt marks on the brow, shoulder and thigh plates; thick legs, big paws with thick yellow
claws; a big bushy tail that blazes up like a blue flame streaked yellow and orange, crackling.
About 1.61 m at rest to the tail plume's tip (Sparkit 0.88 m, Stormzilla next); front faces -Y.

Moves with weight, sampled on every frame, paws held where they stand: `idle` (3 s: a growling
breath, the head low and swaying, the tail flickering), `attack` (1.6 s: it sinks back on its
haunches, lunges with a snapping bite, overshoots and backs off), `hit` (0.8 s) and `walk` (0.9 s:
a heavy prowling trot on the spot).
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

TITAN_ID = "voltjaw"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Enamel": ((1, 1, 1), 0.79, 0, 0),
    "M_Tooth": ((0.42, 0.78, 1), 0.66, 0, 0.14),
    "M_Claw": ((0.76, 0.56, 0.002), 0.68, 0, 0),
    "M_ClawRoot": ((0.58, 0.065, 0.001), 0.76, 0, 0),
    "M_Arc": ((0.0, 0.33, 0.7), 0.75, 0, 0.64),
    "M_Core": ((0.95, 0.91, 0.085), 0.75, 0, 1.15),
}
INK = (0.0002, 0.0005, 0.012)
NAVY = (0.002, 0.006, 0.073)
BLUE = (0.0, 0.038, 0.31)
SKY = (0.0, 0.196, 0.55)
CYAN = (0.0, 0.52, 0.69)
LIME = (0.50, 0.565, 0.0)
GOLD = (0.68, 0.31, 0.0)
ORANGE = (0.56, 0.107, 0.001)
HEAD = Vector((0.0, -0.805, 0.805))
FRONT = [(0.3, -0.48, 0.6), (0.33, -0.42, 0.35), (0.32, -0.56, 0.1), (0.32, -0.71, 0.03)]  # shoulder, elbow, wrist, toe (+X)
HIND = [(0.25, 0.3, 0.58), (0.28, 0.2, 0.34), (0.27, 0.36, 0.12), (0.27, 0.24, 0.03)]  # hip, knee, hock, toe
TAIL = [(0.0, 0.46, 0.72), (0.0, 0.64, 0.86), (0.0, 0.78, 1.04), (0.0, 0.8, 1.26)]
EAR_BASE = Vector((0.15, -0.66, 0.96))
EAR_TIP = Vector((0.22, -0.56, 1.13))
TRI_BUDGET_BODY = 8100
VOXEL = 0.009
RELAX = 12


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs: list = k.labelled("Chest", [((0, -0.42, 0.7), (0.411, 0.336, 0.404))])  # hulking
    blobs += k.labelled("Back", [((0, -0.08, 0.68), (0.323, 0.308, 0.32))])
    blobs += k.labelled("Rump", [((0, 0.3, 0.62), (0.27, 0.22, 0.26))])
    blobs += k.labelled("Neck", k.chain((0, -0.52, 0.76), (0, -0.66, 0.78), 0.26, 0.23, 2))
    blobs += k.labelled("Head", [(tuple(HEAD), (0.303, 0.232, 0.258))])
    blobs += k.labelled("Jaw hinge", [((0, -0.80, 0.646), (0.238, 0.163, 0.206))])
    for s in (1, -1):
        front, back = f"{k.side(s)} front leg", f"{k.side(s)} back leg"
        blobs += k.labelled(front, [(tuple(sx((0.3, -0.46, 0.64), s)), (0.2, 0.22, 0.25))], "Legs")  # the huge shoulder
        blobs += k.labelled(front, k.chain(sx(FRONT[0], s), sx(FRONT[1], s), 0.15, 0.12, 2), "Legs")
        blobs += k.labelled(front, k.chain(sx(FRONT[1], s), sx(FRONT[2], s), 0.12, 0.1, 2), "Legs")
        blobs += k.labelled(f"{k.side(s)} front paw", [(tuple(sx((0.32, -0.62, 0.06), s)), (0.145, 0.152, 0.074))], "Paws")
        blobs += k.labelled(back, [(tuple(sx(HIND[0], s) + Vector((0, -0.02, -0.04))), (0.16, 0.2, 0.22))], "Legs")  # thigh
        blobs += k.labelled(back, k.chain(sx(HIND[1], s), sx(HIND[2], s), 0.11, 0.085, 2), "Legs")
        blobs += k.labelled(f"{k.side(s)} back paw", [(tuple(sx((0.27, 0.3, 0.055), s)), (0.118, 0.14, 0.065))], "Paws")
    blobs += k.labelled("Tail", k.path_chain([(TAIL[0], 0.096), (TAIL[1], 0.107),
                                              (TAIL[2], 0.151), (TAIL[3], 0.11)], steps=3))
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def mix(a, b, t):
    return tuple(Vector(a).lerp(Vector(b), t))


def base_colour(co: Vector, n: Vector) -> tuple:
    light = k.smoothstep(-0.62, 0.74, n.z)
    c = mix(NAVY, BLUE, light)
    return mix(c, SKY, k.smoothstep(0.34, 0.98, n.z) * 0.39)


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = abs(co.x), co.y, co.z
    chest = k.smoothstep(0.65, 0.39, z + 0.55 * x) * k.smoothstep(-0.82, -0.67, y)
    joint = k.smoothstep(0.18, 0.26, x) * k.smoothstep(0.20, 0.30, z) * k.smoothstep(0.47, 0.33, z)
    throat = k.smoothstep(-0.864, -0.982, y) * k.smoothstep(0.88, 0.755, z)
    spark = math.exp(-((z - 0.65) / 0.072) ** 2 - (x / 0.117) ** 2) * throat
    return max(chest * k.smoothstep(0.14, 0.316, z), joint), throat, spark


def shade(sh: k.Shader) -> None:
    sh.region(0, ORANGE, line_dark=0.72, line_width=0.082, width=0.16)
    panel = sh.oval((0, -0.41, 0), (0, 0, -1), (0.247, 0.29), soft=0.12)
    sh.tint(sh.math("MULTIPLY", panel, sh.edge(0)), GOLD)
    sh.region(1, INK, width=0.24)
    sh.tint(sh.masks[2], SKY)
    sh.add_glow(sh.masks[2], CYAN)
    # The little spark between the brows wraps over the forehead. Project onto a
    # tilted plane so the tip stays sharp as the face curves away from the camera.
    x, y, z = (sh.comp(i) for i in range(3))
    along = sh.math("ADD", z, sh.math("MULTIPLY", y, 0.72))
    mask = sh.value(0)
    for x0, a0, w0, x1, a1, w1 in [(-0.041, 0.17, 0.001, 0.024, 0.279, 0.022),
                                    (0.024, 0.279, 0.022, -0.026, 0.257, 0.022),
                                    (-0.026, 0.257, 0.022, 0.028, 0.381, 0.002)]:
        t = sh.math("DIVIDE", sh.math("SUBTRACT", along, a0), a1 - a0)
        mid = sh.math("ADD", x0, sh.math("MULTIPLY", t, x1 - x0))
        width = sh.math("ADD", w0, sh.math("MULTIPLY", t, w1 - w0))
        dist = sh.math("ABSOLUTE", sh.math("SUBTRACT", x, mid))
        edge = sh.ramp(sh.math("SUBTRACT", width, dist), -0.003, 0.003)
        fade = sh.math("MULTIPLY", sh.ramp(t, -0.02, 0.02), sh.ramp(t, 0.98, 1.02, 1, 0))
        mask = sh.math("MAXIMUM", mask, sh.math("MULTIPLY", fade, edge))
    mask = sh.math("MULTIPLY", mask, sh.ramp(y, -0.93, -0.87, 1, 0))
    sh.tint(mask, LIME)
    sh.add_glow(mask, (0.42, 0.53, 0.002))
    sh.add_height(mask, 0.0012)
    for s in (-1, 1):
        shine = sh.oval((s * 0.093, 0, 1.02), (0, -1, 0), (0.012, 0.039), turn=-s * 58, soft=0.4)
        sh.tint(sh.math("MULTIPLY", shine, sh.ramp(y, -0.93, -0.86, 1, 0)), CYAN)
    sh.noise(1.0, size=0.19, amount=0.09)
    sh.noise(1.0, size=0.046, amount=0.045, stretch=(1, 1, 0.6), depth=0.00045)


# ---- 3. hard parts ---------------------------------------------------------------------------
def shell(name, mat, rows, label, fan_caps=False):
    """Join successive closed cross sections. Each point carries its own enamel colour."""
    bm = bmesh.new()
    paint = {}
    rings = []
    for row in rows:
        ring = []
        for p, colour in row:
            v = bm.verts.new(p)
            paint[v] = colour
            ring.append(v)
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for j in range(len(a)):
            bm.faces.new((a[j - 1], a[j], b[j], b[j - 1]))
    for ring in (rings[0], rings[-1][::-1]):
        if fan_caps:
            centre = bm.verts.new(sum((v.co for v in ring), Vector()) / len(ring))
            paint[centre] = LIME
            for j in range(len(ring)):
                bm.faces.new((ring[j - 1], ring[j], centre))
        else:
            bm.faces.new(ring)
    return k.part(name, bm, mat, smooth=True, colours=paint, label=label)


def eye(bvh, mat, s):
    """A scowling crescent under the brow. Wrap the gold socket and bright centre together."""
    rows = []
    for i in range(17):
        t = math.radians(-86 + i * 172 / 16)
        u, h = math.sin(t), math.cos(t)
        x = 0.149 + 0.084 * u
        lid = 0.938 + 0.047 * u + 0.006 * h
        row = []
        for z, depth, col in [
                (-0.095, 0.006, INK), (-0.077, 0.014, INK), (-0.073, 0.016, ORANGE),
                (-0.059, 0.018, GOLD), (-0.055, 0.019, INK), (-0.047, 0.021, INK),
                (-0.043, 0.022, (0, 0.4, 0.53)), (-0.028, 0.024, (0.82, 1, 1) if -0.58 < u < 0 else (0.045, 0.98, 1)), (-0.009, 0.024, (0, 0.29, 0.36)),
                (-0.005, 0.026, INK), (0.012, 0.033, INK), (0.016, 0.034, GOLD),
                (0.04, 0.035, LIME), (0.063, 0.018, LIME), (0.076, -0.012, SKY),
                (0.06, -0.03, NAVY), (-0.07, -0.026, INK)]:
            p, _ = k.surface(bvh, HEAD, (s * x, -0.207 + 0.074 * u, lid + h * z * (1.62 - 0.79 * u*u) - HEAD.z))
            row.append((p + Vector((s * 0.55, -1, 0.15)) * depth, col))
        rows.append(row)
    return shell("Brow", mat, rows, "Eyes")


def ear(mat, s):
    rows = []
    for x, y, z, w, d in [(0.177, -0.82, 0.918, 0.087, 0.067), (0.21, -0.80, 1.0, 0.096, 0.06),
                           (0.258, -0.763, 1.094, 0.069, 0.049), (0.294, -0.718, 1.138, 0.034, 0.027),
                           (0.323, -0.675, 1.186, 0.004, 0.005)]:
        row = []
        for u, v, col in [(-1, 0, NAVY), (-0.86, -0.75, SKY), (-0.61, -1, CYAN), (-0.54, -1, INK),
                          (-0.40, -0.92, INK), (-0.34, -0.91, ORANGE), (0, -0.8, GOLD),
                          (0.46, -0.91, ORANGE), (0.51, -0.94, INK), (0.65, -1, INK),
                          (0.72, -1, SKY), (1, 0, BLUE), (0.6, 0.86, NAVY), (-0.5, 1, BLUE)]:
            row.append(((s * (x + w * u - 0.48 * d * v), y + 0.48 * w * u + d * v, z), col))
        rows.append(row)
    return shell("Ear", mat, rows, "Ears")


def jaws(mats):
    """The inner edge of each section is also the seat of the teeth. The dark lip stays
    continuous around each corner, from the hinge to the front incisors."""
    parts = []
    mat = mats["M_Enamel"]
    for upper in (True, False):
        sign = 1 if upper else -1
        sections = [  # distance forward, width, biting edge, thickness
            (0.834, 0.216, 0.728, 0.12), (0.986, 0.222, 0.753, 0.106),
            (1.102, 0.208, 0.763, 0.113), (1.20, 0.185, 0.748, 0.131),
            (1.255, 0.148, 0.744, 0.128), (1.282, 0.108, 0.748, 0.095),
            (1.289, 0.091, 0.76, 0.063)] if upper else [
            (0.797, 0.191, 0.633, 0.127), (0.934, 0.208, 0.585, 0.142),
            (1.045, 0.187, 0.529, 0.112), (1.135, 0.166, 0.486, 0.099),
            (1.194, 0.134, 0.476, 0.096), (1.219, 0.094, 0.473, 0.083),
            (1.228, 0.078, 0.461, 0.054)]
        rows = []
        for y, w, z, d in sections:
            side = LIME if not upper or y > 1.1 else BLUE
            profile = [(0.48, 0.014, (0.001, 0.006, 0.038)), (0.86, 0, INK), (0.96, 0.064, INK),
                       (0.982, 0.145, INK), (0.993, 0.18, GOLD if side == LIME else NAVY),
                       (1, 0.4, side), (0.951, 0.68, side), (0.80, 0.87, side if upper else GOLD),
                       (0.46, 0.98, BLUE if upper else ORANGE)]
            if y == sections[-1][0]:
                profile = [(x, h, LIME if h > 0.16 else INK) for x, h, col in profile]
            rows.append([((s * x * w, -y, z + sign * h * d), col)
                         for s in (1, -1) for x, h, col in (profile if s == 1 else reversed(profile))])
        parts.append(shell("Snout" if upper else "Chin", mat, rows, "Jaws", fan_caps=True))
        # Use the same section interpolation for both jaws, including the sloped lower lip.
        for s in (1, -1):
            for i, (y, length) in enumerate([(1.061, 0.08), (1.13, 0.094), (1.20, 0.132),
                                             (1.24, 0.072), (1.247, 0.065)]):
                if not upper:
                    y -= 0.058
                    length *= 0.81
                a, b = next((a, b) for a, b in zip(sections, sections[1:]) if a[0] <= y <= b[0])
                t = (y - a[0]) / (b[0] - a[0])
                w, z = [a[j] + (b[j] - a[j]) * t for j in (1, 2)]
                x = w * (0.84 if i < 3 else 0.54 if i == 3 else 0.17)
                across = Vector((s * 0.26, 1, 0)) if i < 3 else Vector((1, 0, 0))
                tooth = k.fang(Vector((s * x, -y, z + sign * 0.014)), Vector((-0.09 * s, 0.07, -sign)),
                               across, length, 0.039 if i == 2 else 0.033, flat=0.78)
                parts.append(k.part("Fang", tooth, mats["M_Tooth"], label="Teeth"))
    nose = k.ellipsoid(Vector((0, -1.264, 0.843)), Vector((0.082, 0.046, 0.049)), (16, 8))
    paint = {}
    for v in nose.verts:
        v.co.x *= 1 + (v.co.z - 0.843) * 7
        paint[v] = mix(INK, SKY, k.smoothstep(0.848, 0.889, v.co.z))
    parts.append(k.part("Nose", nose, mat, smooth=True, label="Nose", colours=paint))
    # A continuous zigzag from cheek to cheek, bowed forward so the bite reads in profile too.
    pts = [Vector(p) for p in [(-0.20, -0.925, 0.7), (-0.128, -1.054, 0.613),
                               (-0.096, -1.131, 0.684), (-0.054, -1.164, 0.566),
                               (0.004, -1.19, 0.664), (0.051, -1.172, 0.59),
                               (0.092, -1.124, 0.687), (0.134, -1.043, 0.62), (0.20, -0.925, 0.707)]]
    parts.append(st.arc(pts, 0.021, mats["M_Arc"], "Bite", "Lightning", sides=7))
    # Bring the yellow filament to the surface of the cyan arc.
    core = [p + Vector((0, -0.021 * math.sin(math.pi * i / 8) ** 0.5, 0)) for i, p in enumerate(pts)]
    parts.append(st.arc(core, 0.009, mats["M_Core"], "Filament", "Lightning", sides=7))
    return parts


def greave(mat, a, b):
    """Cuffed blue top over a gold and orange boot, tilted along the leg."""
    axis = (a - b).normalized()
    across = Vector((1, 0, 0))
    forward = across.cross(axis).normalized()
    rows = []
    for t, r, colour in [(0.105, 0.086, INK), (0.145, 0.124, INK), (0.18, 0.132, INK),
                         (0.195, 0.136, ORANGE), (0.29, 0.139, LIME), (0.57, 0.143, LIME),
                         (0.585, 0.145, INK), (0.62, 0.15, INK), (0.64, 0.153, BLUE),
                         (0.83, 0.152, SKY), (0.89, 0.14, BLUE), (0.94, 0.115, NAVY)]:
        row = []
        for j in range(16):
            angle = j * math.tau / 16
            x, y = math.sin(angle), math.cos(angle)
            p = b.lerp(a, t) + (across * x + forward * y) * r
            p.z += (0.011 - 0.032 * abs(x)) * math.sin(math.pi * t)
            col = mix(ORANGE, colour, k.smoothstep(-0.51, 0.3, y)) if colour in (LIME, GOLD) else colour
            row.append((p, col))
        rows.append(row)
    return shell("Greave", mat, rows, "Boots")


def shield(mats, s, front):
    """Domed shoulder and thigh guards. The outer rim runs from gold to dark cobalt."""
    centre = sx((0.408, -0.538, 0.647) if front else (0.346, 0.276, 0.562), s)
    n = sx((1, -0.61 if front else -0.18, 0.075), s).normalized()
    u = Vector((0, 0, 1)).cross(n).normalized() * s
    v = n.cross(u) * s
    w, h = (0.231, 0.243) if front else (0.173, 0.232)
    rows = []
    for r, d, edge in [(0.77, -0.087, NAVY), (0.99, -0.01, INK), (1, 0.026, INK),
                       (0.985, 0.044, GOLD), (0.933, 0.066, LIME), (0.914, 0.073, INK),
                       (0.876, 0.082, INK), (0.855, 0.087, None), (0.74, 0.116, None),
                       (0.54, 0.141, None), (0.29, 0.156, None), (0.075, 0.161, None)]:
        row = []
        for j in range(20):
            a = j * math.tau / 20
            x, z = r * math.cos(a), r * math.sin(a)
            p = centre + u * (x * w) + v * (z * h) + n * d
            light = z - x * 0.39
            colour = mix(NAVY, BLUE, k.smoothstep(-0.81, -0.36, light))
            colour = mix(colour, SKY, k.smoothstep(-0.28, 0.4, light))
            colour = mix(colour, CYAN, k.smoothstep(0.12, 0.85, light))
            if j in (7, 8, 9) and r == 0.74:
                colour = (0.078, 0.77, 0.86)
            if j in (11, 12) and r == 0.855:
                colour = SKY
            row.append((p, edge or colour))
        rows.append(row)
    guard = shell("Guard", mats["M_Enamel"], rows, "Armour")
    # Follow the dome with a tapered fork of lightning. Subdivide the long strokes
    # so their chords stay above the enamel all the way from top to tip.
    bolt = []
    for x0, z0, x1, z1 in [(0.095, 0.767, 0.111, 0.784), (-0.016, 0.533, 0.064, 0.602),
                           (-0.128, 0.298, 0.018, 0.415), (-0.239, 0.064, -0.03, 0.232),
                           (-0.35, -0.17, -0.075, 0.046), (-0.14, -0.09, 0.136, 0.129),
                           (0.073, -0.009, 0.35, 0.21), (0.025, -0.20, 0.226, -0.03),
                           (-0.024, -0.39, 0.10, -0.27), (-0.073, -0.58, -0.012, -0.51),
                           (-0.122, -0.77, -0.109, -0.756)]:
        row = []
        for t, lift, col in [(0, -0.018, SKY), (0, 0.009, CYAN), (0.08, 0.011, CYAN),
                             (0.115, 0.012, LIME), (0.885, 0.012, LIME),
                             (0.92, 0.011, CYAN), (1, 0.009, CYAN), (1, -0.018, SKY)]:
            xx, zz = x0 + (x1 - x0) * t, z0 + (z1 - z0) * t
            d = 0.162 - 0.072 * (xx**2 + zz**2) - 0.041 * (xx**2 + zz**2)**2
            row.append((centre + u * (xx * w) + v * (zz * h) + n * (d + lift), col))
        bolt.append(row)
    return [guard, shell("Flash", mats["M_Enamel"], bolt, "Plate bolts")]


def back_plate(mat, y, length, width, height, drop):
    """A saddle-shaped plate, swept back at the sides with a rolled yellow trailing edge."""
    rows = []
    for i in range(25):
        a = 1.48 * (i / 12 - 1)
        x, z = math.sin(a), math.cos(a)
        row = []
        for t, lift, col in [(-0.55, -0.135, BLUE), (-0.55, -0.085, SKY), (-0.544, -0.052, CYAN),
                             (-0.53, -0.016, BLUE), (-0.50, 0, SKY),
                             (-0.38, 0.014, SKY), (0.15, 0.018, CYAN), (0.235, 0.016, BLUE),
                             (0.25, 0.015, LIME), (0.48, 0.008, LIME), (0.51, 0.003, GOLD),
                             (0.54, -0.004, INK), (0.55, -0.015, INK), (0.52, -0.149, NAVY)]:
            p = (x * (width + lift), y + length * t + 0.079 * x*x,
                 height - drop * (1 - z) + lift * z - t * 0.055)
            if col in (SKY, CYAN, BLUE):
                col = mix(NAVY, col, k.smoothstep(0.07, 0.89, z))
            elif col == LIME:
                col = mix(GOLD, col, k.smoothstep(0.16, 0.65, z))
            row.append((p, col))
        rows.append(row)
    return shell("Saddle", mat, rows, "Back armour")


def cheek(mat, s):
    """A gold jaw rail turning upwards into the cheek below each ear."""
    rows = []
    for x, y, z, w, h, angle in [(0.084, -1.196, 0.431, 0.028, 0.027, 0),
                                  (0.157, -1.143, 0.439, 0.036, 0.047, 12),
                                  (0.198, -1.037, 0.49, 0.042, 0.062, 24),
                                  (0.241, -0.93, 0.566, 0.058, 0.088, 45),
                                  (0.255, -0.905, 0.661, 0.068, 0.11, 75),
                                  (0.255, -0.89, 0.741, 0.058, 0.101, 86),
                                  (0.237, -0.87, 0.802, 0.049, 0.085, 88),
                                  (0.218, -0.852, 0.84, 0.028, 0.052, 90)]:
        a = math.radians(angle)
        rows.append([((s * (x + w*u), y - h*v*math.sin(a), z + h*v*math.cos(a)), col)
                     for u, v, col in [(-0.85, 0.67, INK), (-0.32, 1.08, INK), (0.34, 1.06, NAVY),
                                       (0.47, 0.94, (0.82, 0.86, 0.008)), (0.73, 0.76, LIME), (0.97, 0.32, (0.72, 0.8, 0.0)),
                                       (1, -0.2, LIME), (0.9, -0.38, GOLD), (0.78, -0.48, ORANGE),
                                       (0.49, -0.9, ORANGE), (0.24, -1, INK), (-0.64, -0.95, NAVY)]])
    return shell("Jaw rail", mat, rows, "Cheeks", fan_caps=True)


def build_armour_and_face(body, mats: dict) -> dict:
    bvh = k.body_bvh(body)
    mat = mats["M_Enamel"]
    out = {"head": jaws(mats)}
    for bone, y, length, width, height, drop in [
            ("chest", -0.453, 0.333, 0.438, 1.178, 0.463),
            ("spine", -0.176, 0.258, 0.381, 1.111, 0.408),
            ("hips", 0.058, 0.223, 0.329, 1.005, 0.369),
            ("hips", 0.256, 0.185, 0.302, 0.923, 0.297)]:
        out.setdefault(bone, []).append(back_plate(mat, y, length, width, height, drop))
    for s, side in ((1, "L"), (-1, "R")):
        out[f"ear.{side}"] = [ear(mat, s)]
        out["head"].extend([eye(bvh, mat, s), cheek(mat, s)])
        # The upper arm rolls under the pauldron at full reach during the bite.
        out["chest"].extend(shield(mats, s, True))
        out[f"thigh.{side}"] = shield(mats, s, False)
        out[f"forearm.{side}"] = [greave(mat, sx(FRONT[1], s), sx(FRONT[2], s))]
        out[f"shin.{side}"] = [greave(mat, sx(HIND[1], s), sx(HIND[2], s))]
        for leg, centre, bone in (("front", sx((0.32, -0.62, 0.06), s), f"frontpaw.{side}"), ("back", sx((0.27, 0.3, 0.055), s), f"hindpaw.{side}")):
            for j, dx in enumerate((-0.07, 0.0, 0.07)):
                d = Vector((dx * s * 0.6, -1.0, 0.18))  # tipped up: the curl brings the tips down, and lower they cut the ground
                loc, _ = k.surface(bvh, centre + Vector((dx * s, 0, 0.04)), d)
                root, tip = k.two_tone_claw(loc - d.normalized() * 0.029, d, 0.115, 0.045, 0.69, Vector((0, 0, -1)), root=0.35)
                m = {"smooth": True, "label": f"{k.side(s)} {leg} claws", "group": "Claws"}
                out.setdefault(bone, []).extend([k.part(f"Claw{leg}{side}{j}", root, mats["M_ClawRoot"], **m),
                                                 k.part(f"ClawTip{leg}{side}{j}", tip, mats["M_Claw"], **m)])
    return out


def build_tail(mats):
    """Broad hooked tongues, each with the bright streak turning with its tip."""
    mat = mats["M_Enamel"]
    parts = []

    def lock(path, colours, stripe=False):
        rows = []
        for i, (x, y, z, r, depth) in enumerate(path):
            f = i / (len(path) - 1)
            row = []
            for j in range(24):
                a = j * math.tau / 24
                u, v = math.sin(a), math.cos(a)
                c = mix(colours[0], colours[1], k.smoothstep(0.04, 0.85, f))
                c = mix(c, colours[2], k.smoothstep(0.55, 0.79, v) * k.smoothstep(0.1, 0.65, f))
                if stripe and v < 0:
                    if j in (8, 9, 15, 16) and 0.28 < f < 0.93:
                        c = LIME
                    elif j == 12 and f > 0.45:
                        c = CYAN
                    else:
                        c = mix(SKY, CYAN, k.smoothstep(0.18, 0.87, f))
                row.append(((x + u * r, y + depth * v, z), c))
            rows.append(row)
        parts.append(shell("Plume", mat, rows, "Tail flame"))

    lock([(0, 0.655, 0.868, 0.08, 0.088), (0, 0.789, 1.006, 0.176, 0.18),
          (0, 0.777, 1.172, 0.19, 0.196), (0.005, 0.701, 1.297, 0.201, 0.194),
          (0.049, 0.735, 1.428, 0.183, 0.196), (0.116, 0.81, 1.522, 0.137, 0.163),
          (0.209, 0.961, 1.584, 0.089, 0.122), (0.334, 1.172, 1.61, 0.004, 0.006)], (BLUE, CYAN, LIME), stripe=True)
    lock([(0, 0.698, 0.848, 0.055, 0.058), (0, 0.88, 0.91, 0.117, 0.124),
          (0, 0.978, 1.00, 0.162, 0.145), (0, 1.037, 1.125, 0.129, 0.133),
          (0, 1.069, 1.239, 0.082, 0.089), (0, 1.049, 1.389, 0.005, 0.006)], (ORANGE, GOLD, ORANGE))
    for s in (1, -1):
        lock([(0.083*s, 0.776, 0.99, 0.051, 0.082), (0.121*s, 0.825, 1.083, 0.079, 0.103),
              (0.195*s, 0.879, 1.178, 0.097, 0.106), (0.21*s, 0.89, 1.301, 0.092, 0.109),
              (0.243*s, 0.941, 1.409, 0.065, 0.077), (0.343*s, 1.117, 1.481, 0.004, 0.006)],
             (BLUE, SKY, LIME), stripe=True)
        lock([(0.108*s, 0.796, 1.034, 0.044, 0.062), (0.141*s, 0.685, 1.152, 0.074, 0.088),
              (0.172*s, 0.608, 1.25, 0.091, 0.071), (0.221*s, 0.558, 1.329, 0.056, 0.058),
              (0.296*s, 0.46, 1.446, 0.004, 0.005)], (BLUE, CYAN, LIME), stripe=True)
        lock([(0.067*s, 0.65, 0.805, 0.031, 0.045), (0.128*s, 0.79, 0.924, 0.059, 0.11),
              (0.158*s, 0.877, 1.014, 0.089, 0.13), (0.206*s, 0.964, 1.097, 0.105, 0.137),
              (0.256*s, 1.025, 1.213, 0.076, 0.098), (0.318*s, 1.041, 1.356, 0.004, 0.006)],
             (ORANGE, GOLD, ORANGE))
        arc = [sx(p, s) for p in [(0.138, 0.783, 1.191), (0.282, 0.732, 1.23),
                                     (0.251, 0.75, 1.291), (0.376, 0.78, 1.32),
                                     (0.343, 0.811, 1.39), (0.414, 0.865, 1.452)]]
        parts.append(st.arc(arc, 0.012, mats["M_Arc"], "Spark", "Crackle"))
    return {"tail.3": parts}


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.34, 0.64), (0, 0.0, 0.68), (0, -0.4, 0.74), (0, -0.58, 0.78), (0, -0.7, 0.8), (0, -1.12, 0.74)]
EARS = [(f"ear.{side}", tuple(sx(EAR_BASE, s)), tuple(sx(EAR_TIP, s)), "head") for s, side in ((1, "L"), (-1, "R"))]
SPECS, LEGS = k.quadruped_bones(SPINE, FRONT, HIND, TAIL, EARS)
TAIL_BONES = k.tail_bones(SPECS)
GROUND = 0.06
FLOOR = 0.03


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90  # 3 s


def idle_pose(t: float) -> tuple:
    """A slow growling breath, the head low and swaying as it watches, the tail flickering."""
    w = 2 * math.pi * t
    b = math.sin(w)
    rot = {
        "hips": (0, 1.2 * math.sin(w + 0.4), 0),
        "spine": (1.2 * b, 0, 0),
        "chest": (-1.8 * b, -1.0 * math.sin(w + 0.4), 0),
        "neck": (2.0 * math.sin(w + 0.8), 0, 4.0 * math.sin(w - 0.3)),
        "head": (-2.5 * math.sin(2 * w + 1.0), 2.0 * math.sin(w), 5.0 * math.sin(w - 0.6)),
        "ear.L": (0, 0, 4 * math.sin(2 * w)), "ear.R": (0, 0, -4 * math.sin(2 * w + 0.4)),
    }
    for i, bone in enumerate(TAIL_BONES, start=1):
        rot[bone] = (5.0 * math.sin(2 * w - 0.6 * i), 0, 9 * math.sin(w - 0.7 * i))
    loc = {"hips": (0, 0, -0.006 * (1 - math.cos(2 * w)) / 2)}
    scale = {}
    return rot, loc, scale


ATTACK_FRAMES = 48
ATTACK_KEYS = [
    (0, {}, {}, {}),
    # anticipation: it sinks back onto its haunches, head drawn in, ears flat
    (12, {"hips": (-4, 0, 0), "chest": (-2, 0, 0), "neck": (10, 0, 0), "head": (-8, 0, 0),
          "ear.L": (-15, 0, 0), "ear.R": (-15, 0, 0)},
     {"hips": (0, 0.02, -0.035)}, {}),
    # the lunge: head and chest thrust forward, a snapping bite
    (17, {"hips": (6, 0, 0), "chest": (-8, 0, 0), "neck": (-18, 0, 0), "head": (10, 0, 0),
          "upperarm.L": (-18, 0, 0), "forearm.L": (10, 0, 0)},
     {"hips": (0, -0.07, 0.02)}, {"head": 1.04}),
    # overshoot
    (20, {"hips": (7, 0, 0), "chest": (-6, 0, 0), "neck": (-22, 0, 0), "head": (14, 0, 0),
          "upperarm.L": (-14, 0, 0), "forearm.L": (8, 0, 0)},
     {"hips": (0, -0.085, 0.0)}, {}),
    (25, {"hips": (3, 0, 0), "neck": (-10, 0, 3), "head": (4, 0, -6)}, {"hips": (0, -0.07, -0.012)}, {}),
    # backs off, settling past rest
    (34, {"hips": (-1, 0, 0), "neck": (3, 0, 0), "head": (-2, 0, 0)}, {"hips": (0, -0.02, -0.01)}, {}),
    (41, {"neck": (-1, 0, 0)}, {"hips": (0, 0.005, 0.003)}, {}),
    (48, {}, {}, {}),
]
TAIL_FOLLOW = {"tail.1": (2.0, -1.0, 0.0), "tail.2": (4.0, -1.1, 0.0), "tail.3": (6.0, -1.0, 0.0)}


def attack_pose(t: float) -> tuple:
    frame = t * ATTACK_FRAMES
    rot, loc, scale = k.keyed(ATTACK_KEYS, frame)
    return k.follow(rot, ATTACK_KEYS, frame, "hips", TAIL_FOLLOW), loc, scale


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"hips": (-3, 0, 2), "chest": (-6, 0, 5), "neck": (-12, 0, 6), "head": (-12, 0, -8), "ear.L": (-20, 0, 0), "ear.R": (-20, 0, 0)},
     {"hips": (0, 0.05, -0.03)}, {}),
    (9, {"hips": (-2, 0, 0), "chest": (-3, 0, 2), "neck": (-4, 0, 2), "head": (-3, 0, -2)}, {"hips": (0, 0.04, -0.02)}, {}),
    (15, {"chest": (2, 0, 0), "neck": (2, 0, 0), "head": (1, 0, 0)}, {"hips": (0, 0.006, 0)}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    frame = t * HIT_FRAMES
    rot, loc, scale = k.keyed(HIT_KEYS, frame)
    return k.follow(rot, HIT_KEYS, frame, "hips", TAIL_FOLLOW), loc, scale


WALK_FRAMES = 27


def walk_pose(t: float) -> tuple:
    """A heavy prowling trot on the spot: big shoulders rolling, the head low."""
    rot, loc, scale = k.quad_walk(t, swing=18, fold=30, bob=0.014, sink=0.016, tail=TAIL_BONES, tail_swing=10, roll=3)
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
    body = k.soft_body("Voltjaw", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.82, ao=0.48, top=0.08, rich=0.36, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.44)
    parts = {**build_armour_and_face(body, mats), **build_tail(mats)}
    rig = k.build_rig("Voltjaw", SPECS)
    k.skin_body(body, rig)
    # Keep the painted throat and sockets on the same bone as the jaw and brows.
    for v in body.data.vertices:
        blend = k.smoothstep(-0.62, -0.805, v.co.y) * k.smoothstep(0.34, 0.49, v.co.z)
        if blend:
            for g in v.groups:
                g.weight *= 1 - blend
            body.vertex_groups["head"].add([v.index], blend, "ADD")
    k.attach_parts(body, parts)
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, [part for group in parts.values() for part in group])


main()
