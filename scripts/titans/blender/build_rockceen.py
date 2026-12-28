"""Builds Rock Ceen (the big three-headed stone golem overgrown with vines, from a drawing) in headless
Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_rockceen.py -- \
      --out assets/titans/rockceen.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the parts it shares with six others in titans6_kit.py; the recipe
is docs/titan-bar.md.

From a drawing and the card: a big grey stone golem, broad in the chest, with long heavy arms ending in
huge fists that hang by its feet, and short thick legs. No head of its own: three round stone heads
sit along its shoulders, each with moss on top. The middle one smiles with big black eyes and pink
cheeks; the one on its right (our left) has an "x" for one eye, a red cheek and a laughing open
mouth; the one on its left (our right) wears a brown cap with a blue gem over one eye and looks
worried. Green vines wind all over it with moss clumps along them; a red flower with a yellow heart
on the chest; curved red slashes down each leg; three long red leaves hanging off each
upper arm; blue crystal shards sticking out of its shoulders, arms and hip. Both fists have stone knuckles
as on the card, with a blue crystal set in the left for Diamond Fist.
About 2.0 m tall to the middle head's moss; front faces -Y.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (3 s: slow heavy
breathing, the three heads bobbing and looking about on their own beats, the fists swaying),
`attack` (1.7 s: Diamond fist: it heaves the left fist up and back, then brings it round and down in a
smash in front of it, the body following through, and settles), `hit` (0.9 s: rocked back, the heads
jolting) and `walk` (1.1 s: heavy stomps, the long arms swinging, the fists clearing the ground).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import titans6_kit as t6  # noqa: E402

TITAN_ID = "rockceen"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_EyeBlack": ((0.006, 0.003, 0.001), 0.48, 0.0, 0.0),
    "M_Pupil": ((0.001, 0.0005, 0.001), 0.49, 0.0, 0.0),
    "M_Glint": ((1.0, 0.93, 0.72), 0.2, 0.0, 0.85),
    "M_Dark": ((0.005, 0.001, 0.001), 0.9, 0.0, 0.0),
    "M_Paint": ((1.0, 1.0, 1.0), 0.84, 0.0, 0.0),
    "M_Vine": ((0.06, 0.136, 0.0001), 0.78, 0.0, 0.0),
    "M_FlowerHeart": ((0.98, 0.32, 0.001), 0.55, 0.0, 0.12),
    "M_Shard": ((0.0004, 0.087, 0.59), 0.24, 0.08, 0.09),
    "M_Cap": ((0.135, 0.018, 0.002), 0.7, 0.0, 0.0),
}
STONE_LOW = Vector((0.059, 0.047, 0.037))
STONE_TOP = Vector((0.369, 0.302, 0.222))
MOSS = (0.047, 0.146, 0.0002)
MOSS_LIGHT = (0.241, 0.45, 0.0004)
MOSS_DARK = (0.03, 0.09, 0.0005)
SLASH = (0.426, 0.0001, 0.004)

# The jaws project in front of the shoulders, with a little space between the heads.
HEADS = [
    ("Middle head", Vector((0.0, -0.135, 1.743)), 0.218, "head"),
    ("Left head", Vector((0.397, -0.124, 1.679)), 0.18, "head.L"),
    ("Right head", Vector((-0.406, -0.123, 1.63)), 0.173, "head.R"),
]
ARM = [(0.47, 0.0, 1.38), (0.66, 0.03, 0.9), (0.79, 0.0, 0.48), (0.83, -0.06, 0.18)]  # shoulder, elbow, wrist, fist tip
LEG = [(0.22, 0.0, 0.64), (0.23, -0.04, 0.36), (0.23, 0.0, 0.1), (0.23, -0.2, 0.02)]  # hip, knee, ankle, toe
FIST = (0.81, -0.075, 0.294)
FIST_HALF = (0.225, 0.211, 0.205)
TRI_BUDGET_BODY = 12200
VOXEL = 0.009
RELAX = 14


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Chest", [((0, 0, 1.17), (0.354, 0.263, 0.332)),
                                 ((0, 0, 1.322), (0.427, 0.228, 0.165))])
    blobs += k.labelled("Belly", [((0, 0, 0.91), (0.309, 0.23, 0.27))])
    blobs += k.labelled("Hips", [((0, 0, 0.715), (0.351, 0.246, 0.186))])
    for s in (-1, 1):
        blobs += k.labelled("Chest", [((0.205 * s, 0.006, 1.493), (0.145, 0.111, 0.088))])
    for name, c, r, _ in HEADS:
        blobs += k.labelled(name, [(tuple(c), (r, r * 0.96, r * 0.95)),
                                   (tuple(c.lerp(Vector((c.x * 0.78, 0, 1.38)), 0.65)), (0.098, 0.1, 0.105))], "Heads")
        # Stagger the moss in height around each crown. A taller tuft grows in the middle.
        for i in range(8):
            a = math.tau * i / 8
            p = c + r * Vector((math.cos(a) * 0.56, math.sin(a) * 0.54, 0.694 + 0.128 * math.sin(3 * a + c.x * 9)))
            blobs += k.labelled(f"{name} moss", [(tuple(p), (r * 0.32, r * 0.3, r * 0.305))], "Head moss")
        top = c + Vector((0.018, 0, r * 0.92))
        blobs += k.labelled(f"{name} moss", [(tuple(top), (r * 0.43, r * 0.45, r * 0.33))], "Head moss")
    for s in (1, -1):
        arm, leg = f"{k.side(s)} arm", f"{k.side(s)} leg"
        blobs += k.labelled("Chest", [((s * 0.213, -0.118, 1.288), (0.21, 0.16, 0.207))])
        blobs += k.labelled(arm, [(tuple(sx((0.478, 0.0, 1.35), s)), (0.161, 0.164, 0.163))], "Arms")
        blobs += k.labelled(arm, k.chain(sx(ARM[0], s), sx(ARM[1], s), 0.13, 0.103, 4), "Arms")
        blobs += k.labelled(arm, k.chain(sx(ARM[1], s), sx(ARM[2], s), 0.107, 0.149, 4), "Arms")
        fist = [(tuple(sx(FIST, s)), FIST_HALF)]
        for j in range(3):
            p = (0.708 + 0.127 * j, -0.214, 0.227 + 0.021 * j)
            fist.append((tuple(sx(p, s)), (0.086, 0.114, 0.144), (12, -19 * s, 0)))
        fist.append((tuple(sx((0.642, -0.183, 0.343), s)), (0.097, 0.099, 0.135), (0, 29 * s, 0)))
        blobs += k.labelled(f"{k.side(s)} fist", fist, "Fists")
        blobs += k.labelled(leg, k.chain(sx(LEG[0], s), sx((0.25, -0.04, 0.36), s), 0.171, 0.154, 3), "Legs")
        blobs += k.labelled(leg, k.chain(sx((0.25, -0.04, 0.36), s), sx((0.268, 0, 0.1), s), 0.154, 0.159, 3), "Legs")
        blobs += k.labelled(f"{k.side(s)} foot", [(tuple(sx((0.294, -0.055, 0.079), s)), (0.199, 0.223, 0.1))], "Feet")
    return blobs


# ---- 2. vines --------------------------------------------------------------------------------
def vine_paths(bvh):
    """Grow from the chest flower, spiral round the calves and drape down to the wrists."""
    for y, branches in [(-1, [
        [(-0.33, 1.38), (-0.19, 1.468), (-0.077, 1.43), (-0.06, 1.29), (-0.022, 1.17),
         (0.142, 1.116), (0.265, 0.96), (0.21, 0.83), (0.03, 0.77), (-0.061, 0.635)],
        [(-0.279, 0.715), (-0.203, 0.845), (-0.025, 0.992), (0.162, 1.096), (0.335, 1.198)],
        [(0.138, 1.473), (0.253, 1.405), (0.303, 1.282), (0.367, 1.21)],
    ]), (1, [
        [(-0.33, 1.36), (-0.12, 1.31), (0.02, 1.16), (0.227, 0.956), (0.23, 0.76)],
        [(0.33, 1.37), (0.203, 1.27), (0.157, 1.17), (-0.046, 1.04), (-0.23, 0.88), (-0.26, 0.68)],
    ])]:
        for branch in branches:
            pts = []
            nodes = [Vector(p) for p in [branch[0], *branch, branch[-1]]]
            for a, b, c in zip(nodes, nodes[1:], nodes[2:]):
                for i in range(4):
                    t = i / 4
                    x, z = a.lerp(b, (1 + t) / 2).lerp(b.lerp(c, t / 2), t)
                    sample = k.surface(bvh, (x, 0, z), (0, y, 0))
                    if not pts or (pts[-1][0] - sample[0]).length > 0.021:
                        pts.append(sample)
            yield pts, 0.016
    for s in (-1, 1):
        for offset in (-0.48, 0.49, 2.79):
            pts = []
            # The red leaves cover the front roots. Start below the shoulder crease.
            for i in range(7 if offset < 1 else 0, 26):
                t = i / 25
                a = offset + 0.91 * math.sin(6.03 * t + 0.42 * offset - 0.5)
                axis = sx((0.484 + 0.325 * t, -0.042 * t, 1.405 - t), s)
                pts.append(k.surface(bvh, axis, (s * math.sin(a), -math.cos(a), 0)))
            yield pts, 0.009 if offset < 0 else 0.014
        pts = []
        for i in range(39):
            t = i / 38
            a = 0.23 + math.tau * 1.92 * t
            axis = sx((0.235 + 0.038 * t, -0.026, 0.566 - 0.462 * t - 0.047 * math.sin(a)), s)
            pts.append(k.surface(bvh, axis, (s * math.sin(a), -math.cos(a), 0)))
        yield pts, 0.013


def stem(points, radius):
    """Transport the same cross-section around tight bends without twisting the vine."""
    bm = bmesh.new()
    rings = []
    side = Vector((0, 1, 0))
    for i, p in enumerate(points):
        tangent = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        up = tangent.cross(side).normalized()
        side = up.cross(tangent)
        r = radius * (0.65 if i in (0, len(points) - 1) else 1.0)
        row = [bm.verts.new(p + r * (side * math.cos(j * math.tau / 6) + up * math.sin(j * math.tau / 6))) for j in range(6)]
        if rings:
            prev = rings[-1]
            for j in range(6):
                bm.faces.new((prev[j - 1], prev[j], row[j], row[j - 1]))
        rings.append(row)
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    return bm


def build_vines(body, mats):
    bvh = k.body_bvh(body)
    tubes, knots, stems = [], [], []
    moss = bmesh.new()
    colours = {}
    for j, (path, radius) in enumerate(vine_paths(bvh)):
        points = [p + n * (0.004 if i not in (0, len(path) - 1) else -0.009) for i, (p, n) in enumerate(path)]
        tubes.append(stem(points, radius))
        stems.extend(points)
        for i in range(1 + (j * 5) % 9, len(path), 11):
            p, n = path[i]
            if p.z > 1.18 and abs(p.x) > 0.45 and p.y < -0.05:
                continue
            knots.append(p)
            along = (points[i] - points[i - 1]).normalized()
            for step, r in [(-0.03, 0.023), (0, 0.034), (0.027, 0.021)]:
                centre = p + along * step + n.cross(along) * (0.013 * math.cos(i + step * 64))
                verts = bmesh.ops.create_icosphere(moss, subdivisions=1, radius=r)["verts"]
                for v in verts:
                    colours[v] = Vector(MOSS_DARK).lerp(Vector(MOSS_LIGHT), k.smoothstep(-r, r, v.co.z) ** 1.5)
                    v.co += centre
    # Break the smooth edge of the caps with small, overlapping cushions of moss.
    for _, c, r, bone in HEADS:
        for i in range(16):
            a = i * math.tau / 16
            direction = Vector((math.cos(a), math.sin(a), 1.16 + 0.31 * math.sin(5 * a)))
            if direction.y < -0.48 or (bone == "head.L" and direction.x < -0.28):
                continue
            p, n = k.surface(bvh, c, direction)
            if (p - c).length > 1.17 * r:
                continue
            size = r * (0.177 + 0.042 * math.cos(7 * a))
            for v in bmesh.ops.create_icosphere(moss, subdivisions=1, radius=size)["verts"]:
                light = k.smoothstep(-size, size, v.co.z)
                colours[v] = Vector(MOSS).lerp(Vector(MOSS_LIGHT), light ** 1.3)
                v.co += p - n * size * 0.28
    return [k.part("Vines", t6.join_bms(tubes), mats["M_Vine"], smooth=True, label="Vines"),
            k.part("Moss", moss, mats["M_Paint"], smooth=True, colours=colours, label="Moss")], knots, stems


# ---- 3. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    light = 0.14 + 0.56 * k.smoothstep(-0.66, 0.72, n.z) + 0.18 * k.smoothstep(0.08, 1.52, co.z)
    light += 0.15 * k.smoothstep(1.52, 1.73, co.z)
    return tuple(STONE_LOW.lerp(STONE_TOP, light))


def masks(co, knots, stems):
    x, y, z = co
    wave = 0.014 * (math.sin(x * 55 + z * 32) + math.sin(y * 65 - z * 38))
    tufts = k.smoothstep(0.116, 0.043, knots.find(co)[2] + wave)
    trail = k.smoothstep(0.086, 0.016, stems.find(co)[2] + wave * 0.7)
    moss = max(tufts, trail * 0.89)
    for _, c, r, _ in HEADS:
        rel = co - c
        if rel.length < 1.4 * r and z > 1.5:
            moss = k.smoothstep(0.315 * r, 0.54 * r, rel.z + wave)
    if z < 1.55:
        shoulder = k.smoothstep(1.343, 1.45, z + wave) * k.smoothstep(0.23, 0.39, abs(x))
        wrist = k.smoothstep(0.09, 0.021, abs(z - 0.46 + 1.9 * wave)) * k.smoothstep(0.51, 0.635, abs(x))
        moss = max(moss, shoulder, wrist)
    return k.smoothstep(1.65, 1.47, z), moss, trail


def shade(sh: k.Shader) -> None:
    # Sloping planes of sandstone, with smaller chips and a few bright flecks.
    stone = sh.math("SUBTRACT", 1.0, sh.edge(1, 0.12))
    position = sh.pos
    tilt = sh.node("ShaderNodeVectorRotate", rotation_type="Y_AXIS")
    sh.link(position, tilt.inputs["Vector"])
    tilt.inputs["Angle"].default_value = 0.74
    sh.pos = tilt.outputs[0]
    sh.scales(sh.masks[0], size=0.213, dark=0.17, depth=0.0024, jitter=0.48, groove=0.083, stretch=(0.81, 1.0, 1.63))
    sh.noise(stone, size=0.089, amount=0.2, stretch=(0.57, 1, 1.9))
    sh.pos = position
    sh.noise(1.0, size=0.152, amount=0.245)
    sh.noise(1.0, size=0.033, amount=0.16, depth=0.00065)
    sh.spots(stone, 0.046, 0.17, (0.49, 0.4, 0.3), amount=0.38)
    sh.tint(sh.masks[2], MOSS_DARK, 0.55)
    t6.moss(sh, 1, MOSS, MOSS_LIGHT, MOSS_DARK, size=0.049, depth=0.004)
    # Paint at texture resolution so three thin marks stay separate even on the moving knees.
    for s in (-1, 1):
        for i in range(3):
            centre = (s * (0.189 + i * 0.056), 0, 0.327 + 0.022 * i)
            stroke = sh.oval(centre, (0, -1, 0), (0.024, 0.285 - 0.041 * i), turn=s * 5, soft=0.12, bend=-s * 2.1)
            sh.tint(stroke, SLASH)
        for x in (0.771, 0.897):
            crease = sh.oval((s * x, 0, 0.189), (0, -1, 0), (0.009, 0.127), turn=s * 18, soft=0.4)
            sh.tint(crease, (0.029, 0.016, 0.009))
            sh.add_height(crease, -0.002)
        thumb = sh.oval((s * 0.675, 0, 0.323), (0, -1, 0), (0.01, 0.094), turn=s * 42, soft=0.4, bend=-2 * s)
        sh.tint(thumb, (0.031, 0.019, 0.011))
    for x, z, r in [(-0.119, 1.667, 0.024), (0.119, 1.667, 0.024), (0.476, 1.612, 0.022), (-0.494, 1.651, 0.046)]:
        cheek = sh.oval((x, 0, z), (0, -1, 0), (r, r * 0.92), soft=0.25)
        sh.tint(cheek, (0.415, 0.0005, 0.004) if r > 0.04 else (0.74, 0.079, 0.073))


# ---- 4. faces and hard parts -----------------------------------------------------------------
def smile(bvh, c, mat, laugh=False):
    """A narrow V smile and a wider tilted laugh, each with its own tongue inside the ink."""
    bm = bmesh.new()
    paint = {}
    ink = (0.004, 0.0006, 0.001)
    strips = []
    for i in range(25):
        u = math.sin(math.radians(86 * (i / 12 - 1)))
        x = c.x + (0.014 + 0.078 * u if laugh else 0.052 * u)
        if laugh:
            top = c.z - 0.028 + 0.025 * u + 0.025 * u ** 2
            depth = 0.077 * (1 - u ** 2) ** 0.38
        else:
            top = c.z - 0.019 + 0.029 * abs(u)
            depth = 0.078 * (1 - abs(u) ** 1.65) ** 0.53
        low = top - depth
        rim = min(0.22, 0.012 / depth)
        tongue = 0.675 - 1.62 * (u - (0.12 if laugh else 0)) ** 2
        pink = (0.87, 0.114, 0.106) if tongue > rim else ink
        edge = max(rim + 0.04, tongue)
        strip = []
        for f, colour, lift in [(0, ink, -0.01), (0, ink, 0.006), (rim, ink, 0.006), (rim + 0.025, pink, 0.006),
                                (edge, pink, 0.006), (edge + 0.03, ink, 0.006), (1, ink, 0.006), (1, ink, -0.01)]:
            p, _ = k.surface(bvh, (x, c.y, low + depth * f), (0, -1, 0))
            v = bm.verts.new(p - Vector((0, lift, 0)))
            paint[v] = colour
            strip.append(v)
        strips.append(strip)
    for a, b in zip(strips, strips[1:]):
        for j in range(len(a)):
            bm.faces.new((a[j - 1], a[j], b[j], b[j - 1]))
    # Fan the thin caps from behind the skin, avoiding a folded polygon at the corners.
    for row in (strips[0], strips[-1]):
        for j in range(1, len(row) - 1):
            bm.faces.new((row[0], row[j], row[j + 1]))
    return k.part("Laugh" if laugh else "Smile", bm, mat, smooth=True, colours=paint,
                  label="Laugh" if laugh else "Smile", facing=Vector((0, -1, 0)))


def build_heads(body, mats):
    bvh = k.body_bvh(body)
    out = {}
    for name, c, _, bone in HEADS:
        parts = []
        if bone == "head":
            for s in (1, -1):
                parts += t6.eye(bvh, c, (0.61 * s, -1, 0.112 + 0.045 * s), mats, s, size=(0.053, 0.073),
                                iris="M_EyeBlack", sink=0.009, sides=18, lid_line=False, tag=bone, label=f"{name} {k.side(s)} eye")
            parts.append(smile(bvh, c, mats["M_Paint"]))
        elif bone == "head.R":
            parts += t6.cross_eye(bvh, c, (0.319, -1, 0.364), mats["M_Dark"], 0.032, 0.011, "Cross", "X eye")
            parts.append(smile(bvh, c, mats["M_Paint"], laugh=True))
        else:
            parts += t6.eye(bvh, c, (0.45, -1, 0.045), mats, 1, size=(0.049, 0.061), iris="M_EyeBlack",
                            sink=0.008, sides=16, lid_line=False, tag=bone, label=f"{name} eye")
            dirs = [(x, -1, -0.282 - 0.9 * abs(x + 0.068)) for x in (-0.34, -0.21, -0.068, 0.06, 0.19)]
            parts.append(t6.line_on(bvh, c, dirs, 0.0105, mats["M_Dark"], "Worry", "Frown", sides=7))
            # The cap rides low, tipped down toward the gem over the inner eye.
            tilt = k.frame_to(Vector((-0.6, -0.56, 0.72)), Vector()).to_3x3()
            top = c + Vector((-0.092, -0.097, 0.139))
            cap = k.ellipsoid(top, Vector((0.104, 0.092, 0.081)), (14, 7), tilt)
            brim = k.ellipsoid(top + Vector((-0.006, -0.069, -0.028)), Vector((0.101, 0.089, 0.025)), (14, 5), tilt)
            parts.append(k.part("Cap", t6.join_bms([cap, brim]), mats["M_Cap"], smooth=True, label="Cap"))
            loc, nrm = k.surface(bvh, c, (-0.52, -1, 0.267))
            gem = k.ellipsoid(loc + nrm * 0.02, Vector((0.046, 0.069, 0.044)), (10, 6), k.frame_to(nrm, Vector()).to_3x3())
            parts.append(k.part("Gem", gem, mats["M_Shard"], label="Cap gem"))
        out[bone] = parts
    return out


def build_body_parts(body, mats, heads):
    bvh = k.body_bvh(body)
    out = {"chest": [], "hips": [], "hand.L": []}
    loc, nrm = k.surface(bvh, (-0.04, 0, 1.17), (0, -1, 0))
    rot = k.frame_to(nrm, Vector()).to_3x3()
    for i in range(5):
        a = math.tau * i / 5 + 1.73
        d = rot @ Vector((math.cos(a), math.sin(a), 0))
        cup = (nrm - d * 0.29).normalized()
        petal = k.ellipsoid(loc + nrm * (0.018 + 0.002 * i) + d * 0.058, Vector((0.043, 0.064, 0.019)), (12, 5),
                            k.frame_to(cup, Vector(), d).to_3x3())
        colours = {}
        for v in petal.verts:
            t = (v.co - loc).dot(d) / 0.12
            v.co += (v.co - loc).dot(nrm.cross(d)) * (t - 0.5) * 0.59 * nrm.cross(d)
            colours[v] = (0.33 + 0.42 * t, 0.0004, 0.016 + 0.022 * t)
        out["chest"].append(k.part(f"Petal{i}", petal, mats["M_Paint"], smooth=True, colours=colours, label="Flower"))
    heart = k.ellipsoid(loc + nrm * 0.043, Vector((0.034, 0.034, 0.031)), (12, 6), rot)
    out["chest"].append(k.part("Heart", heart, mats["M_FlowerHeart"], smooth=True, label="Flower"))
    for s in (1, -1):
        upper, fore = ("upperarm.L", "forearm.L") if s > 0 else ("upperarm.R", "forearm.R")
        out[upper], out[fore] = [], []
        for j in range(3):
            hit, n = k.surface(bvh, sx(ARM[0], s), ((0.2 + 0.3 * j) * s, -1, 0.15))
            d = (s * (0.075 + j * 0.294), -0.315 + j * 0.059, -1)
            leaf = k.leaf(hit - n * 0.022, d, (s * 0.27, -1, 0), 0.402 - 0.049 * j, 0.093, curl=0.11,
                          fold=0.39, steps=7, thickness=0.017)
            colours = {}
            across = Vector(d).cross(Vector((s * 0.27, -1, 0))).normalized()
            for v in leaf.verts:
                t = (v.co - hit).dot(Vector(d).normalized()) / 0.36
                rib = k.smoothstep(0.018, 0.0, abs((v.co - hit).dot(across)))
                colours[v] = (0.15 + (0.38 + rib * 0.25) * math.sin(t * 3.05), 0.0004 + 0.018 * rib, 0.009)
            out[upper].append(k.part(f"Leaf{s}_{j}", leaf, mats["M_Paint"], smooth=True, colours=colours, label="Red leaves"))
        shards = [("chest", (0.476, 0, 1.38), (0.86, -0.19, 0.77), 0.232),
                  (fore, (0.705, 0, 0.79), (0.64, -0.51, 0.81), 0.181)]
        if s < 0:
            shards.append(("head.R", (0.372, -0.09, 1.709), (0.62, -0.04, 0.82), 0.158))
        else:
            shards.append(("hips", (0.277, 0, 0.695), (0.86, -0.73, -0.48), 0.154))
            shards.append(("hand.L", FIST, (0.48, -1, 0.48), 0.134))
        for bone, axis, direction, length in shards:
            d = sx(direction, s).normalized()
            hit, _ = k.surface(bvh, sx(axis, s), d)
            half = (0.06, 0.057, 0.038) if bone == "hand.L" else (length * 0.23, length * 0.207, length * 0.57)
            centre = hit + d * (0.006 if bone == "hand.L" else length * 0.35)
            bm = k.ellipsoid(centre, Vector(half), (10, 6), k.frame_to(d, Vector()).to_3x3())
            parts = heads[bone] if bone in heads else out[bone]
            parts.append(k.part(f"Shard{bone}{s}", bm, mats["M_Shard"], smooth=bone != "hand.L", label="Shards"))
    return out


def skin_heads(body):
    """Hold the whole face to its head bone, fading back to the kit weights at the neck."""
    for v in body.data.vertices:
        if v.co.z < 1.4:
            continue
        x, y, z = v.co
        _, c, r, side = HEADS[1 if x > 0 else 2]
        _, middle, radius, _ = HEADS[0]
        # Let the two heads share the narrow saddle where their moss meets.
        gap = (v.co - middle).length / radius - (v.co - c).length / r
        share = k.smoothstep(-0.48, 0.48, gap)
        level = (z - middle.z) / radius * (1 - share) + (z - c.z) / r * share
        front = k.smoothstep(-0.12, -0.22, y)
        w = k.smoothstep(-1.07, -0.4 - 0.34 * front, level)
        if w:
            for g in v.groups:
                g.weight *= 1 - w
            body.vertex_groups["head"].add([v.index], w * (1 - share), "ADD")
            body.vertex_groups[side].add([v.index], w * share, "ADD")


def skin_shoulders(body):
    """Let the arm roll under the shoulder cap, keeping the side heads clear of the swing."""
    for v in body.data.vertices:
        x, y, z = v.co
        side = "L" if x > 0 else "R"
        x = abs(x)
        zone = k.smoothstep(0.25, 0.41, x) * k.smoothstep(0.88, 1.12, z) * k.smoothstep(1.57, 1.4, z)
        if zone:
            zone *= max(k.smoothstep(0.32, 0.45, x), k.smoothstep(1.03, 1.17, z))
            arm = k.smoothstep(0.29, 0.69, x + (1.385 - z) * 0.48 + y * 0.32)
            for g in v.groups:
                g.weight *= 1 - zone
            body.vertex_groups["upperarm." + side].add([v.index], zone * arm, "ADD")
            body.vertex_groups["chest"].add([v.index], zone * (1 - arm), "ADD")


def point_index(points):
    tree = KDTree(len(points))
    for i, p in enumerate(points):
        tree.insert(p, i)
    tree.balance()
    return tree


def skin_vines(body, plants):
    """Each ring of a stem or whole moss cushion bends with the skin at its centre."""
    tree = point_index([v.co for v in body.data.vertices])
    for plant, count in zip(plants, (6, 12)):  # six-sided stems and twelve-point icosahedra
        vertices = plant.data.vertices
        for start in range(0, len(vertices), count):
            indices = list(range(start, start + count))
            centre = sum((vertices[i].co for i in indices), Vector()) / count
            weights = {}
            for _, i, distance in tree.find_n(centre, 6):
                for g in body.data.vertices[i].groups:
                    name = body.vertex_groups[g.group].name
                    weights[name] = weights.get(name, 0.0) + g.weight / (0.0005 + distance ** 2)
            total = sum(weights.values())
            for name, w in weights.items():
                if w > total * 0.005:
                    group = plant.vertex_groups.get(name) or plant.vertex_groups.new(name=name)
                    group.add(indices, w / total, "REPLACE")


def soften_right_side(body):
    """Ease the compression at the right elbow and flank during the left-handed smash."""
    neighbours = {}
    for edge in body.data.edges:
        a, b = edge.vertices
        neighbours.setdefault(a, []).append(b)
        neighbours.setdefault(b, []).append(a)
    for _ in range(15):
        updates = {}
        for v in body.data.vertices:
            x, _, z = v.co
            amount = k.smoothstep(0.16, 0.05, abs(z - 1.0)) * k.smoothstep(-0.15, -0.27, x) * 0.68
            if not amount:
                continue
            values = {g.group: g.weight * (1 - amount) for g in v.groups}
            for i in neighbours[v.index]:
                for g in body.data.vertices[i].groups:
                    values[g.group] = values.get(g.group, 0) + amount * g.weight / len(neighbours[v.index])
            updates[v.index] = values
        for i, values in updates.items():
            for group, weight in values.items():
                body.vertex_groups[group].add([i], weight, "REPLACE")


# ---- 5. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0, 0.62), (0, 0, 0.86), (0, 0, 1.12), (0, 0, 1.46), (0, 0.0, 1.56), (0, 0.0, 1.96)]
HEAD_BONES = [("head.L", (0.32, -0.02, 1.46), (0.36, -0.03, 1.87), "chest"),
              ("head.R", (-0.35, -0.02, 1.43), (-0.38, -0.03, 1.83), "chest")]
SPECS, LEGS = k.biped_bones(SPINE, ARM, LEG, None, HEAD_BONES)
GROUND = 0.05
FLOOR = 0.02  # the toe tip's height at rest: a higher floor bends the planted leg on frame 0


# ---- 6. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90


def idle_pose(t: float) -> tuple:
    w = 2 * math.pi * t
    b = math.sin(w)
    rot = {
        "spine": (1.0 * b, 0, 1.0 * math.sin(w + 0.5)),
        "chest": (-1.5 * b, 0, -1.5 * math.sin(w + 0.5)),
        "head": (3 * math.sin(2 * w + 0.4), 0, 6 * math.sin(w + 1.0)),
        "head.L": (4 * math.sin(2 * w + 1.8), 0, 9 * math.sin(w - 0.6)),
        "head.R": (4 * math.sin(2 * w + 2.9), 5 * math.sin(w + 1.4), -8 * math.sin(w + 2.2)),
        "upperarm.L": (2 * math.sin(w - 0.9), 0, 1.5 * math.sin(w)), "upperarm.R": (2 * math.sin(w - 1.1), 0, -1.5 * math.sin(w)),
        "forearm.L": (2 * math.sin(w - 1.4), 0, 0), "forearm.R": (2 * math.sin(w - 1.6), 0, 0),
    }
    loc = {"hips": (0.004 * math.sin(w + 0.5), 0, -0.006 * (1 - math.cos(w)) / 2)}
    return rot, loc, {"chest": 1.0 + 0.01 * b}


ATTACK_FRAMES = 51
ATTACK_KEYS = [  # Diamond fist: heave the left fist up and back, round and down in a smash, follow through, settle
    (0, {}, {}, {}),
    (14, {"spine": (-6, 6, 8), "chest": (-6, 4, 10), "head": (-4, 0, 6), "head.L": (-10, 0, 10), "head.R": (-6, 0, 4),
          "upperarm.L": (-110, 0, 30), "forearm.L": (-40, 0, 0), "upperarm.R": (10, 0, -8)},
     {"hips": (0, 0.02, -0.02)}, {}),
    (22, {"spine": (12, -6, -10), "chest": (10, -4, -12), "head": (8, 0, -4), "head.L": (14, 0, -6), "head.R": (10, 0, -6),
          "upperarm.L": (-40, 0, 10), "forearm.L": (-30, 0, 0), "upperarm.R": (-24, 0, 12), "forearm.R": (-34, 0, 0), "hand.R": (-25, 0, 0)},
     {"hips": (0, -0.03, -0.03)}, {}),
    (26, {"spine": (13, -6, -12), "chest": (10, -4, -12), "head": (10, 0, -4), "head.L": (20, 0, -8), "head.R": (16, 0, -8),
          "upperarm.L": (-28, 0, 8), "forearm.L": (-34, 0, 0), "upperarm.R": (-26, 0, 12), "forearm.R": (-36, 0, 0), "hand.R": (-25, 0, 0)},
     {"hips": (0, -0.035, -0.036)}, {}),
    (34, {"spine": (4, -2, -3), "chest": (3, 0, -3), "head.L": (-8, 0, 3), "head.R": (-8, 0, 3), "upperarm.L": (-10, 0, 3),
          "upperarm.R": (-6, 0, 3), "forearm.R": (-8, 0, 0)},
     {"hips": (0, -0.01, -0.02)}, {}),
    (42, {"spine": (-1, 0, 0), "head.L": (3, 0, 0), "head.R": (3, 0, 0)}, {"hips": (0, 0, 0)}, {}),
    (51, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 27
HIT_KEYS = [
    (0, {}, {}, {}),
    (4, {"spine": (-6, 0, 3), "chest": (-6, 0, 2), "head": (-12, 0, -6), "head.L": (-14, 0, 10), "head.R": (-14, 0, -10),
         "upperarm.L": (-12, 0, 8), "upperarm.R": (-12, 0, -8)},
     {"hips": (0, 0.03, -0.02)}, {}),
    (10, {"spine": (2, 0, -1), "head": (5, 0, 3), "head.L": (6, 0, -4), "head.R": (6, 0, 4)}, {"hips": (0, 0.01, -0.006)}, {}),
    (17, {"head": (-2, 0, -1), "head.L": (-2, 0, 1), "head.R": (-2, 0, -1)}, {}, {}),
    (27, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 33


def walk_pose(t: float) -> tuple:
    """Heavy stomps, the long arms swinging (the fists swing up, clear of the ground)."""
    rot, loc, scale = k.biped_walk(t, swing=16, fold=30, bob=0.016, sink=0.02, arm_swing=0, sway=0.035)
    w = 2 * math.pi * t
    rot["upperarm.L"] = (-14 * math.sin(w), 0, 0)
    rot["upperarm.R"] = (14 * math.sin(w), 0, 0)
    rot["forearm.L"] = (-6 - 4 * math.sin(w), 0, 0)
    rot["forearm.R"] = (-6 + 4 * math.sin(w), 0, 0)
    rot["head.L"] = (4 * math.cos(2 * w - 1.2), 0, 4 * math.sin(w))
    rot["head.R"] = (4 * math.cos(2 * w - 0.9), 0, 4 * math.sin(w))
    rot["head"] = (3 * math.cos(2 * w - 1.0), 0, 3 * math.sin(w))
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
    body = k.soft_body("RockCeen", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.iron_folds(body)
    vines, knots, stems = build_vines(body, mats)  # first: the moss paint follows the vines
    knots, stems = point_index(knots), point_index(stems)
    k.paint_fields(body, base_colour, lambda co, n: masks(co, knots, stems))
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.8, ao=0.5, top=0.08)
    heads = build_heads(body, mats)
    extra = build_body_parts(body, mats, heads)
    rig = k.build_rig("RockCeen", SPECS)
    k.skin_body(body, rig)
    skin_heads(body)
    skin_shoulders(body)
    skin_vines(body, vines)
    soften_right_side(body)
    soften_right_side(vines[0])
    k.attach_parts(body, {**heads, **extra})
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, vines + [p for ps in heads.values() for p in ps] + [p for ps in extra.values() for p in ps])


main()
