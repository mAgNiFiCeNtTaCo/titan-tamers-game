"""Builds Obsidraan (the obsidian Champion at the top of the ladder) in headless Blender and exports it as
a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_obsidraan.py -- \
      --out assets/titans/obsidraan.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the ladder titans' extra parts in ladder_kit.py; the recipe is
docs/titan-bar.md.

From the card: a massive beast of black volcanic glass, hunched forward on huge knuckled forelimbs and
thick hind legs (it stands on all four). Its body is armoured in faceted black blocks with molten
violet light spilling through the gaps; jagged black crystal shards bristle down its back and
from its shoulders, forearms and haunches; a jagged jaw and narrow violet eyes under a V-shaped brow and
four horns of pale violet crystal, the outer two great curved ones sweeping up and in. About 3.1 m to
its horn tips (the Champion: a stage 3 titan that evolves from nothing); front faces -Y.
The cracks use baked glow. The eyes have a bright core and a violet rim.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (3 s: slow, heavy
breathing, the head swinging low), `attack` (1.8 s: "atomic roar": it rears its head and chest up,
roars, and lunges forward with its whole weight), `hit` (0.9 s) and `walk` (1.4 s: a slow, heavy
four-legged prowl).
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

TITAN_ID = "obsidraan"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Eye": ((0.26, 0.001, 0.43), 0.85, 0.0, 0.48),
    "M_Core": ((0.88, 0.15, 0.78), 0.85, 0.0, 0.68),
    "M_Ink": ((0.002, 0.0006, 0.004), 0.84, 0.0, 0.0),
    "M_Glass": ((0.17, 0.101, 0.33), 0.78, 0.0, 0.0),
    "M_Horn": ((0.68, 0.54, 1.0), 0.73, 0.0, 0.0),
}
GLASS = Vector((0.009, 0.003, 0.023))
GLASS_TOP = Vector((0.022, 0.011, 0.056))
CRACK = (0.25, 0.001, 0.37)
CRACK_HOT = (0.37, 0.001, 0.52)
CRACK_GLOW = (0.46, 0.004, 0.65)

HEAD = Vector((0.0, -0.83, 2.02))
SPINE = [(0, 0.45, 1.05), (0, 0.15, 1.3), (0, -0.2, 1.72), (0, -0.42, 1.84), (0, -0.55, 1.94), (0, -0.98, 1.9)]
FRONT = [(0.6, -0.25, 1.66), (0.76, -0.08, 1.05), (0.7, -0.45, 0.25), (0.7, -0.7, 0.04)]  # shoulder, elbow, wrist, knuckles
HIND = [(0.42, 0.5, 0.98), (0.5, 0.32, 0.58), (0.48, 0.6, 0.22), (0.48, 0.34, 0.04)]  # hip, knee, hock, toe
FIST = (0.7, -0.52, 0.18)
HFOOT = (0.48, 0.44, 0.1)
TRI_BUDGET_BODY = 10500
VOXEL = 0.011
RELAX = 14


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs: list = k.labelled("Shoulders", [((0, -0.18, 1.58), (0.69, 0.48, 0.5))])
    blobs += k.labelled("Chest", [((0, -0.4, 1.35), (0.53, 0.385, 0.46))])
    blobs += k.labelled("Belly", [((0, 0.08, 1.15), (0.46, 0.42, 0.38))])
    blobs += k.labelled("Rump", [((0, 0.5, 1.02), (0.44, 0.38, 0.34))])
    blobs += k.labelled("Neck", k.chain((0, -0.38, 1.78), tuple(HEAD), 0.3, 0.27, 2))
    blobs += k.labelled("Head", [(tuple(HEAD), (0.397, 0.346, 0.327))])  # a big blocky head, as on the card
    blobs += k.labelled("Head", [((0, -1.026, 1.876), (0.31, 0.225, 0.224))])  # the blunt muzzle
    blobs += k.labelled("Tail", k.path_chain([((0, 0.8, 0.98), 0.2), ((0, 1.08, 0.8), 0.13), ((0, 1.25, 0.62), 0.07)], 2))
    for s in (1, -1):
        fl, hl = f"{k.side(s)} foreleg", f"{k.side(s)} hind leg"
        blobs += k.labelled(fl, [(tuple(sx(FRONT[0], s)), (0.355, 0.335, 0.363))], "Legs")
        blobs += k.labelled(fl, k.chain(sx(FRONT[0], s), sx(FRONT[1], s), 0.273, 0.235, 3), "Legs")
        blobs += k.labelled(fl, k.chain(sx(FRONT[1], s), sx(FRONT[2], s), 0.253, 0.245, 3), "Legs")
        blobs += k.labelled(f"{k.side(s)} fist", [(tuple(sx(FIST, s)), (0.32, 0.307, 0.199))], "Feet")
        blobs += k.labelled(hl, [(tuple(sx(HIND[0], s)), (0.27, 0.28, 0.27))], "Legs")
        blobs += k.labelled(hl, k.chain(sx(HIND[0], s), sx(HIND[1], s), 0.25, 0.2, 2), "Legs")
        blobs += k.labelled(hl, k.chain(sx(HIND[1], s), sx(HIND[2], s), 0.19, 0.16, 2), "Legs")
        blobs += k.labelled(f"{k.side(s)} hind foot", [(tuple(sx(HFOOT, s)), (0.24, 0.281, 0.131))], "Feet")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    return tuple(GLASS.lerp(GLASS_TOP, k.smoothstep(0.0, 0.9, n.z) * 0.6))


def masks(co: Vector, n: Vector) -> tuple:
    """Keep the mask dark. Violet light wells up under the chest plates and along the bracers."""
    x, y, z = abs(co.x), co.y, co.z
    front = k.smoothstep(-0.24, -0.57, y)
    face = k.smoothstep(-0.45, -0.75, y) * k.smoothstep(1.55, 1.82, z)
    limb = k.smoothstep(0.43, 0.58, x) * k.smoothstep(0.23, -0.1, y)
    # The centre seam forks below the throat and meets again below the breastplates.
    chest = front * k.smoothstep(0.6, 0.41, x)
    distance = min(x, abs(z - 1.34 - 0.68 * x), abs(z - 1.06 + 0.20 * x))
    breast = chest * k.smoothstep(0.104, 0.01, distance) * k.smoothstep(0.75, 1.04, z)
    wrist = abs(z - 0.375 - 0.036 * math.cos(x * 23))
    elbow = abs(z - 0.806 - 0.044 * math.sin(x * 20 + y * 8))
    band = limb * k.smoothstep(0.079, 0.002, min(wrist, elbow))
    heat = k.smoothstep(0.22, 0.48, z) * (1 - face)
    return heat, max(breast, band) * (1 - face), max(chest, limb)


def shade(sh: k.Shader) -> None:
    heat, seams, armour = sh.masks
    sh.noise(1.0, size=0.24, amount=0.18)
    veins = sh.node("ShaderNodeTexNoise", noise_dimensions="3D")
    veins.inputs["Detail"].default_value = 1.5
    sh.link(sh.scaled_pos(1.4), veins.inputs["Vector"])
    weight = sh.math("MULTIPLY", heat, sh.ramp(veins.outputs["Fac"], 0.39, 0.56))
    weight = sh.math("MULTIPLY", weight, sh.ramp(armour, 0.0, 1.0, 1.0, 0.43))
    sh.cracks(heat, size=0.41, width=0.05, colour=(0.002, 0.001, 0.004), depth=0.004)
    sh.cracks(weight, size=0.41, width=0.16, colour=(0.09, 0.001, 0.13))
    sh.cracks(weight, size=0.41, width=0.075, colour=CRACK, glow=CRACK_GLOW, hot=CRACK_HOT)
    sh.tint(seams, CRACK, 0.8)
    line = sh.ramp(seams, 0.33, 0.93)
    sh.tint(line, CRACK_HOT)
    sh.add_glow(line, CRACK_GLOW)
    chest = sh.math("MULTIPLY", seams, sh.ramp(sh.comp(2), 0.94, 1.29))
    sh.add_glow(chest, (0.91, 0.021, 0.85))
    sh.add_height(line, -0.003)


# ---- 3. hard parts ---------------------------------------------------------------------------
def bridge(bm, a, b):
    for i in range(len(a)):
        bm.faces.new((a[i - 1], a[i], b[i], b[i - 1]))


def plate(name, outline, normal, depth, mat, label, light=1.0):
    """Cut a solid from a silhouette. A black bevel surrounds the raised triangular facets.
    The upper edges catch lavender light, the lower bevel picks up violet from the seams."""
    bm = bmesh.new()
    paint = {}
    points = [Vector(p) for p in outline]
    mid = sum(points, Vector()) / len(points)
    axis = Vector(normal).normalized()
    height = max(p.z for p in points) - mid.z
    rings = []
    for scale, lift in ((0.78, -1.12), (1.0, 0), (0.925, 0.09), (0.78, 0.57)):
        row = []
        for p in points:
            v = bm.verts.new(mid.lerp(p, scale) + axis * depth * lift)
            row.append(v)
            up = k.smoothstep(-0.35, 1.0, (p.z - mid.z) / height)
            if lift <= 0.09:
                paint[v] = (0.062, 0.031, 0.08)
            else:
                tone = light * (0.191 + 0.388 * up)
                paint[v] = (tone, tone * 0.92, tone * 1.12)
        if rings:
            bridge(bm, rings[-1], row)
        rings.append(row)
    bm.faces.new(rings[0])
    peak = bm.verts.new(mid + axis * depth)
    paint[peak] = (0.27 * light, 0.235 * light, 0.335 * light)
    # A tapered glint inside one upward-facing facet. Split the facet so the
    # reflection shares its surface and cannot flicker or drift in a pose.
    bright = max(range(len(row)), key=lambda i: row[i - 1].co.z + row[i].co.z)
    for i, v in enumerate(row):
        face = [row[i - 1], v, peak]
        if i != bright or light < 0.8:
            bm.faces.new(face)
            continue
        inner = []
        for a, b in ((0.12, 0.07), (0.76, 0.09), (0.29, 0.21)):
            point = bm.verts.new((1 - a - b) * face[0].co + a * v.co + b * peak.co)
            paint[point] = (0.96, 0.99, 1.0)
            inner.append(point)
        bridge(bm, face, inner)
        bm.faces.new(inner)
    return k.part(name, bm, mat, colours=paint, label=label, group="Glass")


def horn(s, small, mat):
    """Two different crescents. Each section turns across the bend, from amethyst to ice blue."""
    path = ([(0.115, -0.78, 2.19, 0.108), (0.198, -0.77, 2.39, 0.100),
             (0.242, -0.76, 2.56, 0.083), (0.237, -0.77, 2.69, 0.057), (0.151, -0.735, 2.776, 0)]
            if small else
            [(0.255, -0.81, 2.19, 0.17), (0.494, -0.81, 2.295, 0.161),
             (0.639, -0.82, 2.478, 0.143), (0.662, -0.83, 2.692, 0.115),
             (0.612, -0.73, 2.824, 0.082), (0.447, -0.634, 3.045, 0)])
    centres = [sx(p, s) for p in path]
    bm = bmesh.new()
    paint = {}
    rings = []
    for j, centre in enumerate(centres[:-1]):
        d = (centres[j + 1] - centres[max(j - 1, 0)]).normalized()
        cross = Vector((s * d.z, 0, -s * d.x)).normalized()
        row = []
        t = j / (len(path) - 1)
        dye = Vector((0.36, 0.046, 0.49)).lerp(Vector((0.61, 0.94, 1)), t ** 1.45)
        for i, value in enumerate((0.25, 0.66, 1.62, 0.51, 0.25, 0.64, 1.42, 0.61)):
            angle = i * math.pi / 4 + 0.15 * j
            v = bm.verts.new(centre + (cross * math.cos(angle) + Vector((0, -math.sin(angle), 0))) * path[j][3])
            row.append(v)
            paint[v] = dye * value
        if rings:
            bridge(bm, rings[-1], row)
        rings.append(row)
    bm.faces.new(rings[0])
    tip = bm.verts.new(centres[-1])
    paint[tip] = (0.84, 0.93, 1.0)
    for i, v in enumerate(row):
        bm.faces.new((row[i - 1], v, tip))
    return k.part(f"Horn{s}_{small}", bm, mat, colours=paint, label="Horns", group="Horns")


def build_head(mats):
    parts = []
    glass = mats["M_Glass"]
    offset = Vector((0, 0.055, 0.04))

    def mask(name, points, y, slope, depth, s=1, light=1.0):
        outline = [offset + Vector((s * x, y + abs(x) * slope, z)) for x, z in points]
        parts.append(plate(name, outline, (0, -1, 0), depth, glass, "Face plates", light))

    # One dark plate behind the jagged cutting edges of the upper and lower jaw.
    mask("Maw", [(-0.34, 1.88), (-0.22, 2.02), (0.22, 2.02), (0.34, 1.88),
                 (0.25, 1.63), (0, 1.58), (-0.25, 1.63)], -1.29, 0.48, 0.13, light=0.08)
    for s in (-1, 1):
        for small in (False, True):
            parts.append(horn(s, small, mats["M_Horn"]))
        # Recessed, upswept eyes. The luminous core sits inside a violet border.
        for name, size, y, depth, material in (("Socket", 1.33, -1.34, 0.105, "M_Ink"),
                                               ("Eye", 1.0, -1.378, 0.046, "M_Eye"),
                                               ("Spark", 0.57, -1.398, 0.033, "M_Core")):
            points = [offset + Vector((s * (0.204 + u * size), y + 0.69 * (0.204 + u * size), 2.04 + v * size))
                      for u, v in [(-0.11, -0.04), (0.11, 0.075), (0.073, -0.009),
                                   (0.024, -0.044), (-0.044, -0.056)]]
            bm = k.slab(points, Vector((0, -1, 0)), depth)
            parts.append(k.part(f"{name}{s}", bm, mats[material], label=f"{k.side(s)} eye", group="Eyes"))
        mask("Brow", [(0.014, 2.006), (0.06, 2.176), (0.253, 2.319), (0.425, 2.29),
                      (0.351, 2.139), (0.09, 2.005)], -1.403, 0.69, 0.141, s)
        mask("Cheek", [(0.21, 1.955), (0.353, 2.101), (0.444, 2.023), (0.419, 1.827),
                       (0.285, 1.701)], -1.369, 0.83, 0.143, s, 0.72)
        mask("Tusk", [(0.071, 1.748), (0.177, 1.998), (0.286, 1.866), (0.294, 1.621),
                      (0.153, 1.662)], -1.452, 0.64, 0.137, s, 1.12)
        mask("Temple", [(0.312, 2.16), (0.45, 2.221), (0.482, 2.028), (0.395, 1.913)],
             -1.225, 0.68, 0.15, s, 0.8)
    mask("Crest", [(0, 2.469), (0.143, 2.288), (0.11, 2.139), (0, 2.018),
                   (-0.11, 2.139), (-0.143, 2.288)], -1.392, 0.46, 0.17, light=1.15)
    mask("Snout", [(0, 2.069), (0.103, 1.996), (0.142, 1.914), (0.084, 1.852),
                   (0, 1.892), (-0.084, 1.852), (-0.158, 1.914), (-0.118, 1.996)], -1.437, 0.42, 0.093)
    mask("Chin", [(0, 1.807), (0.127, 1.868), (0.187, 1.679), (0, 1.563),
                  (-0.187, 1.679), (-0.127, 1.868)], -1.492, 0.57, 0.155)
    # Keep the crest rooted in the cranium even in profile.
    mask("Crown", [(0, 2.44), (0.25, 2.33), (0.211, 2.183), (0, 2.104),
                   (-0.211, 2.183), (-0.25, 2.33)], -1.204, 0.48, 0.222, light=0.67)
    return parts


def build_shards(body, mats):
    """Stepped dorsal crest, overlapping shoulder and chest plates, crystal gauntlets and toes."""
    bvh = k.body_bvh(body)
    glass = mats["M_Glass"]
    out = {}

    def add(bone, ob):
        out.setdefault(bone, []).append(ob)

    def crystal(bone, label, base, end, radius, twist=0.0):
        d = Vector(end) - Vector(base)
        bm = lk.crystal(base, d, d.length, radius, sides=6, twist=twist)
        paint = {}
        for v in bm.verts:
            offset = v.co - Vector(base)
            t = offset.dot(d) / d.length_squared
            across = (offset - t * d) / radius
            reflection = max(0, across.dot(Vector((-0.48, -0.76, 0.42)))) ** 2
            tone = 0.138 + 0.19 * t ** 2 + reflection * t * 1.48
            paint[v] = (tone, tone * 0.94, tone * 1.08)
        add(bone, k.part(label, bm, glass, colours=paint, label=label, group="Glass"))

    add("chest", plate("Gorget", [(0, -0.915, 1.427), (-0.24, -0.866, 1.589),
                                   (-0.315, -0.8, 1.843), (0, -0.963, 1.703),
                                   (0.315, -0.8, 1.843), (0.24, -0.866, 1.589)],
                       (0, -1, 0), 0.136, glass, "Throat plates", 0.81))
    add("spine", plate("Keel", [(0, -0.678, 0.81), (-0.137, -0.682, 0.939),
                                 (-0.093, -0.746, 1.008), (0.093, -0.746, 1.008),
                                 (0.137, -0.682, 0.939)],
                       (0, -1, 0), 0.091, glass, "Belly plate", 0.89))
    for i, (bone, y, z, tip_y, tip_z, width) in enumerate([
            ("chest", -0.22, 1.84, 0.19, 2.76, 0.213), ("spine", 0.04, 1.61, 0.55, 2.45, 0.19),
            ("spine", 0.27, 1.35, 0.81, 2.04, 0.157), ("hips", 0.56, 1.19, 1.04, 1.74, 0.139),
            ("hips", 0.74, 1.04, 1.18, 1.39, 0.118)]):
        crystal(bone, "Spine crystals", (0, y, z), (0, tip_y, tip_z), width, 0.15 * i)
        for s in (-1, 1):
            crystal(bone, "Back crystals", (0.27 * s, y, z - 0.065),
                    ((0.65 - 0.04 * i) * s, tip_y, tip_z - 0.09), width * 0.86, i * 0.4)

    for s, side in ((1, "L"), (-1, "R")):
        arm, fore, fist = [f"{name}.{side}" for name in ("upperarm", "forearm", "frontpaw")]
        thigh, shin, foot = [f"{name}.{side}" for name in ("thigh", "shin", "hindpaw")]

        def shield(bone, label, points, depth, light=1.0):
            add(bone, plate(label, [sx(p, s) for p in points], (0, -1, 0), depth, glass, label, light))

        shield("chest", "Breastplate", [(0.055, -0.794, 1.287), (0.294, -0.785, 1.48),
                                         (0.569, -0.619, 1.615), (0.512, -0.641, 1.254),
                                         (0.267, -0.734, 1.065), (0.061, -0.775, 1.106)], 0.108, 1.13)
        shield("spine", "Ribs", [(0.037, -0.737, 0.985), (0.262, -0.68, 0.959), (0.47, -0.52, 1.141),
                                  (0.373, -0.493, 0.903), (0.128, -0.522, 0.792)], 0.13, 0.74)
        shield(arm, "Shoulder cap", [(0.498, -0.53, 1.822), (0.748, -0.533, 2.004),
                                     (0.956, -0.396, 1.901), (1.047, -0.238, 1.656),
                                     (0.907, -0.389, 1.463), (0.659, -0.562, 1.528)], 0.196)
        shield(arm, "Upper arm", [(0.558, -0.421, 1.402), (0.721, -0.488, 1.559), (0.91, -0.393, 1.418),
                                  (0.954, -0.298, 1.204), (0.79, -0.374, 1.07), (0.627, -0.41, 1.163)], 0.123, 0.75)
        for i, (base, end, radius) in enumerate([
                ((0.53, -0.21, 1.81), (0.861, 0.29, 2.681), 0.205),
                ((0.704, -0.105, 1.657), (1.125, 0.374, 2.274), 0.167),
                ((0.798, -0.138, 1.545), (1.24, 0.223, 1.899), 0.139)]):
            crystal(arm, "Shoulder crystals", sx(base, s), sx(end, s), radius, 0.2 * i)
        for i, (base, end, radius) in enumerate([
                ((0.872, -0.329, 0.87), (1.224, -0.336, 1.531), 0.189),
                ((0.935, -0.131, 0.767), (1.253, 0.086, 1.226), 0.136),
                ((0.905, -0.27, 0.56), (1.261, -0.099, 0.895), 0.119)]):
            crystal(fore, "Arm crystals", sx(base, s), sx(end, s), radius, 0.31 * i)
        crystal(thigh, "Haunches", sx((0.55, 0.54, 1.067), s), sx((0.919, 0.871, 1.45), s), 0.139)
        crystal("tail.2", "Tail fan", sx((0.031, 1.087, 0.796), s), sx((0.159, 1.596, 0.921), s), 0.114)
        # The gauntlet wraps the forearm in two rows. Cast each centre out from the arm bone.
        for bone, start, end, rows in [
                (fore, FRONT[1], FRONT[2], [(0.022, 0.14, 0.214), (0.572, 0.141, 0.206)]),
                (shin, HIND[1], HIND[2], [(0.31, 0.137, 0.207)]),
                (thigh, HIND[0], HIND[1], [(0.48, 0.182, 0.232)]),
                (arm, FRONT[0], FRONT[1], [(0.23, 0.228, 0.271)])]:
            for r, (t, w, h) in enumerate(rows):
                centre = sx(start, s).lerp(sx(end, s), t)
                angles = [-51, 1, 57, 112, 167] if bone == fore else [20, 86, 153]
                if bone == arm:
                    angles = [84, 142]
                for j, angle in enumerate(angles):
                    a = math.radians(angle + 10 * r)
                    normal = Vector((s * math.sin(a), -math.cos(a), 0))
                    loc, _ = k.surface(bvh, centre, normal)
                    # Where elbow and torso merge, an inward ray can reach the belly.
                    # That patch belongs to the ribs, never to a swinging forearm.
                    if bone == fore and (loc - centre).length > 0.39:
                        continue
                    right = Vector((s * math.cos(a), math.sin(a), 0))
                    up = Vector((0, 0.37 if bone == fore else 0, 1))
                    high = 1.24 if (j + r) % 2 else 0.94
                    outline = [(-0.91, -0.58), (-0.89, 0.42), (0.15, high), (0.93, 0.58),
                               (0.88, -0.61), (-0.15, -1)]
                    points = [loc + right * (u * w) + up * (v * h) for u, v in outline]
                    add(bone, plate("Scale", points, normal, w * 0.86, glass, "Leg plates", high * 0.88))
        # Three broad stone digits planted across the front of each paw.
        for bone, x, y, w, h in [(fist, 0.704, -0.824, 0.116, 0.373), (foot, 0.48, 0.183, 0.084, 0.233)]:
            for j in (-1, 0, 1):
                points = [(x + w * (1.68 * j + u), y + abs(j) * 0.042 + v * 0.054, 0.023 + h * v)
                          for u, v in [(-0.76, 0.0), (-1, 0.48), (-0.68, 0.78), (0.13, 1.0 - 0.09 * abs(j)),
                                       (0.87, 0.65), (0.83, 0.13), (0.46, 0.008)]]
                shield(bone, "Knuckles" if bone == fist else "Toes", points, w * 1.24, 0.84)
        for bone, inside, length, height in ((fist, FIST, 0.183, 0.176), (foot, HFOOT, 0.134, 0.104)):
            for angle in (67, 129, 185):
                a = math.radians(angle)
                normal = Vector((s * math.sin(a), -math.cos(a), 0))
                loc, _ = k.surface(bvh, sx(inside, s), normal)
                right = Vector((s * math.cos(a), math.sin(a), 0))
                points = [loc + u * length * right + Vector((0, 0, v * height))
                          for u, v in [(-0.76, -0.81), (-0.87, 0.42), (0.14, 1.09),
                                       (0.88, 0.38), (0.69, -0.68), (0.17, -0.79)]]
                add(bone, plate("Heel", points, normal, length * 0.69, glass, "Heel plates", 0.8))
    return out


# ---- 4. skeleton -----------------------------------------------------------------------------
SPECS, LEGS = k.quadruped_bones(SPINE, FRONT, HIND, tail=[(0, 0.75, 1.0), (0, 1.05, 0.8), (0, 1.28, 0.6)])
GROUND = 0.06
FLOOR = 0.03


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90


def idle_pose(t: float) -> tuple:
    """Slow, heavy breathing (the shoulders swelling), the head swinging low and side to side."""
    w = 2 * math.pi * t
    b = math.sin(w)
    rot = {
        "spine": (1.0 * b, 0, 0), "chest": (-1.5 * b, 0, 1.0 * math.sin(w - 0.3)),
        "neck": (2.0 * math.sin(w + 0.6), 0, 3.0 * math.sin(w - 0.5)),
        "head": (-2.0 * math.sin(w + 1.1), 2.0 * math.sin(w + 0.3), 4.0 * math.sin(w - 0.9)),
        "tail.1": (2 * math.sin(w - 1.0), 0, 4 * math.sin(w - 0.6)), "tail.2": (2 * math.sin(w - 1.4), 0, 5 * math.sin(w - 1.0)),
    }
    # Share the weight shift between the hips, shoulders and neck as the breath goes out.
    sink = (1 - math.cos(w)) / 2
    rot["head"] = (rot["head"][0] + 2 * sink, *rot["head"][1:])
    loc = {"hips": (0, 0, -0.031 * sink), "neck": (0, 0.024 * sink, -0.077 * sink)}
    return rot, loc, {"chest": 1.0 + 0.012 * b - 0.035 * sink}


ATTACK_FRAMES = 54
ATTACK_KEYS = [  # rear the head and chest up, roar, lunge forward with the whole weight, settle
    (0, {}, {}, {}),
    (16, {"spine": (-5, 0, 0), "chest": (-8, 0, 0), "neck": (-14, 0, 0), "head": (8, 0, 0), "tail.1": (-8, 0, 0)},
     {"hips": (0, 0.06, -0.03)}, {}),
    (24, {"spine": (-6, 0, 0), "chest": (-9, 0, 0), "neck": (-16, 0, 0), "head": (5, 0, 0), "tail.1": (-10, 0, 0)},
     {"hips": (0, 0.07, -0.03)}, {"chest": 1.03}),
    (32, {"spine": (6, 0, 0), "chest": (8, 0, 0), "neck": (10, 0, 0), "head": (14, 0, 0), "tail.1": (6, 0, 0)},
     {"hips": (0, -0.07, -0.06)}, {}),
    (42, {"spine": (2, 0, 0), "chest": (3, 0, 0), "neck": (3, 0, 0), "head": (4, 0, 0)}, {"hips": (0, -0.02, -0.02)}, {}),
    (48, {"head": (-1, 0, 0)}, {"hips": (0, 0, -0.004)}, {}),
    (54, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 27
HIT_KEYS = [
    (0, {}, {}, {}),
    (4, {"spine": (-3, 0, 2), "chest": (-5, 0, 4), "neck": (-6, 0, 4), "head": (-10, 0, -6)}, {"hips": (0, 0.05, -0.03)}, {}),
    (11, {"chest": (-3, 0, 2), "head": (-4, 0, -2)}, {"hips": (0, 0.03, -0.02)}, {}),
    (18, {"chest": (2, 0, 0), "head": (2, 0, 0)}, {"hips": (0, 0.005, 0)}, {}),
    (27, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 42


def walk_pose(t: float) -> tuple:
    """A slow, heavy prowl: short strides, the shoulders rolling, the head held low."""
    return k.quad_walk(t, swing=12, fold=26, bob=0.02, sink=0.035, tail=["tail.1", "tail.2"], tail_swing=8, roll=3)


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
    body = k.soft_body("Obsidraan", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.79, ao=0.45, top=0.06, rich=0.36, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.47)
    head = build_head(mats)
    shards = build_shards(body, mats)
    rig = k.build_rig("Obsidraan", SPECS)
    k.skin_body(body, rig)
    # The mask, its sockets and the sculpt underneath nod together.
    for v in body.data.vertices:
        blend = k.smoothstep(-0.60, -0.91, v.co.y) * k.smoothstep(1.48, 1.77, v.co.z)
        if blend:
            for g in v.groups:
                g.weight *= 1 - blend
            body.vertex_groups["head"].add([v.index], blend, "ADD")
    k.attach_parts(body, {"head": head, **shards})
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, head + [p for ps in shards.values() for p in ps])


main()
