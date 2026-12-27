"""Builds Magmaw (the lava brute, Magmite's second stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_magmaw.py -- \
      --out assets/titans/magmaw.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py; the recipe is docs/titan-bar.md.

From the card: a bow-legged lava brute with a barrel chest and a gold-hot belly. Narrow amber
eyes under two heavy brows, a big laughing jaw with dripping gold fangs and a fire inside.
Dark basalt shoulders and cuffs leave orange knuckles showing on both clenched fists. Red in
the hollows, bright streaks on the hot skin. About 1.53 m at rest, front faces -Y.

Its right fist starts raised and the left curls in towards the belly, as on the card. Moves with
weight, sampled on every frame, feet held where they stand: `idle` (2.5 s: heavy breathing, the
raised fist pumping, the head rolling), `attack` (1.6 s: it rears back and slams the raised fist down
in front, the body following through, then heaves back up), `hit` (0.8 s) and `walk` (1 s: a heavy,
rolling stomp).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)

TITAN_ID = "magmaw"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((1, 1, 1), 0.85, 0, 0),
    "M_Glint": ((1, 0.77, 0.2), 0.6, 0, 0.45),
    "M_Dark": ((0.009, 0.0006, 0.002), 0.9, 0, 0),
    "M_Tooth": ((1, 0.52, 0.001), 0.78, 0, 0.19),
    "M_Rock": ((1, 1, 1), 0.92, 0, 0),
    "M_Ember": ((0.64, 0.052, 0.001), 0.8, 0, 0.3),
}
RED = Vector((0.116, 0.0001, 0.002))
LAVA = Vector((0.301, 0.005, 0))
ORANGE = Vector((0.39, 0.022, 0))
GOLD = (0.74, 0.165, 0.001)

HEAD = (0, -0.295, 1.237)
MOUTH_Z = 1.153
ARM = [(0.42, 0.0, 1.12), (0.6, 0.02, 0.86), (0.64, -0.06, 0.62), (0.65, -0.1, 0.47)]  # shoulder, elbow, wrist, knuckles
LEG = [(0.19, 0.05, 0.52), (0.27, -0.03, 0.3), (0.25, 0.04, 0.09), (0.26, -0.15, 0.03)]  # hip, knee (bowed), ankle, toe
FIST = (0.65, -0.092, 0.483)
TRI_BUDGET_BODY = 14600
VOXEL = 0.008
RELAX = 14


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Belly", [((0, -0.08, 0.665), (0.35, 0.31, 0.288))])
    blobs += k.labelled("Chest", [((0, 0, 0.973), (0.447, 0.286, 0.28))])
    blobs += k.labelled("Back", [((0, 0.114, 1.116), (0.38, 0.254, 0.255))])
    blobs += k.labelled("Hips", [((0, 0.04, 0.55), (0.29, 0.24, 0.17))])
    blobs += k.labelled("Head", [(HEAD, (0.322, 0.278, 0.282))])
    blobs += k.labelled("Jaw", [((0, -0.438, 1.036), (0.302, 0.263, 0.167))])
    blobs += k.labelled("Muzzle", [((0, -0.464, 1.282), (0.264, 0.165, 0.086))])
    for s in (1, -1):
        blobs += k.labelled("Chest", [((s * 0.207, -0.275, 0.909), (0.184, 0.146, 0.122), (0, -14 * s, 0))])
        blobs += k.labelled("Cheeks", [((s * 0.217, -0.354, 1.178), (0.115, 0.177, 0.2))])
        blobs += k.labelled("Brow", [((s * 0.126, -0.468, 1.434), (0.142, 0.123, 0.07), (0, -22 * s, 16 * s)),
                                     ((s * 0.189, -0.406, 1.426), (0.079, 0.124, 0.088))])
        arm, leg = f"{k.side(s)} arm", f"{k.side(s)} leg"
        blobs += k.labelled(arm, [(tuple(sx(ARM[0], s)), (0.177, 0.17, 0.16))], "Arms")
        blobs += k.labelled(arm, k.chain(sx(ARM[0], s), sx(ARM[1], s), 0.134, 0.115, 3), "Arms")
        blobs += k.labelled(arm, k.chain(sx(ARM[1], s), sx(ARM[2], s), 0.135, 0.121, 3), "Arms")
        hand = [(tuple(sx(FIST, s)), (0.149, 0.118, 0.115)),
                ((0.55 * s, -0.204, 0.502), (0.072, 0.066, 0.067))]
        for i in (-1, 0, 1):
            hand.append(((s * (0.65 + i * 0.102), -0.179, 0.411 + abs(i) * 0.018), (0.055, 0.093, 0.087)))
        blobs += k.labelled(f"{k.side(s)} fist", hand, "Fists")
        blobs += k.labelled(leg, k.chain(sx(LEG[0], s), sx((0.307, -0.035, 0.299), s), 0.146, 0.124, 2), "Legs")
        blobs += k.labelled(leg, k.chain(sx((0.307, -0.035, 0.299), s), sx((0.307, 0.035, 0.099), s), 0.114, 0.119, 2), "Legs")
        foot = [((0.316 * s, -0.054, 0.072), (0.147, 0.158, 0.084))]
        for i in (-1, 0, 1):
            foot.append(((s * (0.341 + i * 0.104), -0.216 + i * 0.017, 0.043), (0.058, 0.101, 0.066)))
        blobs += k.labelled(f"{k.side(s)} foot", foot, "Feet")
    return blobs


def gape(x, z):
    """Broad at the top corners, rounded under the tusks."""
    u = x / 0.236
    return (abs(u) ** 3 + abs((z - MOUTH_Z - 0.041 * u * u) / 0.123) ** 3) ** (1 / 3)


def sculpt():
    # Press the hollow into the dense skin before decimation. A raised rim frames the fire.
    blobs = body_blobs()
    body = k.metaball_mesh("Magmaw", blobs)
    k.remesh_and_sole(body, VOXEL, relax=RELAX)
    for v in body.data.vertices:
        x, y, z = v.co
        if y < -0.38 and abs(x) < 0.32 and z > 0.96:
            d = gape(x, z)
            rim = 0.02 * math.exp(-((d - 1.06) / 0.115) ** 2)
            v.co.y += k.smoothstep(-0.38, -0.49, y) * (0.136 * k.smoothstep(1.01, 0.54, d) - rim)
    body.data.update()
    k.decimate(body, TRI_BUDGET_BODY)
    for p in body.data.polygons:
        p.use_smooth = True
    k.label_soft(body, blobs)
    return body


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    warm = 0.07 + 0.8 * k.smoothstep(-0.65, 0.55, n.z) + 0.13 * k.smoothstep(0.15, -0.32, y)
    # Red below the ankles, with hot gold on the knuckles.
    if z < 0.16:
        return tuple(RED.lerp(LAVA, 0.61 * warm))
    if abs(x) > 0.465 and z < 0.627:
        return tuple(LAVA.lerp(Vector((0.49, 0.042, 0)), k.smoothstep(0.59, 0.346, z)))
    return tuple(RED.lerp(LAVA, warm).lerp(ORANGE, 0.6 * k.smoothstep(0.26, 0.93, n.z)))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    belly = math.hypot(x / 0.303, (z - 0.637) / 0.202)
    pec = math.hypot((abs(x) - 0.202) / 0.178, (z - 0.898) / 0.114)
    chest = k.smoothstep(1.12, 0.31, min(belly, pec)) * k.smoothstep(-0.14, -0.33, y)
    skin = k.smoothstep(0.045, 0.19, z) * max(k.smoothstep(-0.06, 0.07, y), k.smoothstep(0.26, 0.43, abs(x)))
    mouth = k.smoothstep(-0.385, -0.46, y) * k.smoothstep(1.12, 0.76, gape(x, z))
    # A curling central flame and two smaller tongues on the wall inside the hollow.
    tongue = 1.124 + 0.08 * math.exp(-((x - 0.026 * math.sin(46 * z)) / 0.048) ** 2)
    tongue += 0.041 * math.sin(30 * x) ** 6
    burn = k.smoothstep(tongue + 0.012, tongue - 0.04, z)
    return chest, skin, mouth * (0.53 + 0.47 * burn)


def shade(sh: k.Shader) -> None:
    sh.tint(sh.masks[0], (0.413, 0.053, 0))
    sh.add_glow(sh.masks[0], (0.49, 0.042, 0))
    sh.noise(1.0, size=0.21, amount=0.12)
    sh.noise(1.0, size=0.06, amount=0.05, depth=0.00055)
    sh.glow_spots(sh.masks[1], size=0.113, radius=0.208, colour=(0.64, 0.08, 0), glow=(0.55, 0.065, 0),
                  hot=(0.89, 0.23, 0), seed_scale=(1.2, 1.2, 0.77))
    for s in (-1, 1):
        for x, z, w, h, a in [(0.123, 1.469, 0.037, 0.012, 21), (0.262, 1.148, 0.012, 0.031, 12),
                              (0.25, 0.89, 0.044, 0.014, 22), (0.162, 0.618, 0.012, 0.026, -31),
                              (0.306, 0.347, 0.033, 0.016, -35), (0.532, 0.96, 0.024, 0.057, 28),
                              (0.668, 0.409, 0.015, 0.037, 26)]:
            shine = sh.oval((s * x, 0, z), (0, -1, 0), (w, h), turn=s * a, soft=0.28)
            sh.tint(shine, GOLD)
            sh.add_glow(shine, GOLD)
    # Scattered, smaller reflected flecks run down the chin and either side of the belly.
    for x, z, w, h, angle in [(-0.124, 0.984, 0.012, 0.021, 30), (0.094, 0.985, 0.024, 0.011, 20),
                              (-0.275, 1.213, 0.011, 0.019, 9), (0.239, 1.078, 0.008, 0.014, -12),
                              (-0.237, 0.568, 0.018, 0.032, 32), (0.226, 0.672, 0.012, 0.026, -36),
                              (-0.104, 0.732, 0.028, 0.011, 24), (0.082, 0.537, 0.03, 0.009, 14)]:
        fleck = sh.oval((x, 0, z), (0, -1, 0), (w, h), turn=angle, soft=0.32)
        sh.tint(fleck, (0.65, 0.114, 0))
    sh.tint(sh.ramp(sh.masks[2], 0.18, 0.46), (0.018, 0.0001, 0.001))
    fire = sh.ramp(sh.masks[2], 0.5, 0.75)
    core = sh.ramp(sh.masks[2], 0.77, 1.0)
    sh.tint(fire, (0.57, 0.009, 0))
    sh.tint(core, (0.8, 0.103, 0))
    sh.add_glow(fire, (1, 0.035, 0))
    sh.add_glow(core, (1, 0.186, 0))


# ---- 3. hard parts ---------------------------------------------------------------------------
def front(bvh, x, z, lift=0):
    p, _ = k.surface(bvh, (x, -1, z), (0, 1, 0))
    return p - Vector((0, lift, 0))


def close_rows(bm, rings):
    for a, b in zip(rings, rings[1:]):
        for j in range(len(a)):
            bm.faces.new([a[j - 1], a[j], b[j], b[j - 1]])
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1][::-1])


def eye(bvh, s, mats):
    """An amber wedge under a heavy lid, painted from burnt orange to lemon."""
    bm = bmesh.new()
    colours, strips = {}, []
    ink = (0.006, 0.0003, 0.001)
    for i in range(25):
        u = i / 24
        x = s * (0.063 + 0.128 * u)
        lo = 1.331 + 0.021 * u - 0.013 * math.sin(math.pi * u)
        hi = 1.348 + 0.075 * math.sin(2.49 * u) - 0.023 * u ** 10
        row = []
        for t, c, lift in [(0, ink, 0.005), (0.109, ink, 0.008), (0.14, (0.96, 0.61, 0.0), 0.011),
                           (0.42, (0.73, 0.356, 0), 0.018), (0.76, (0.41, 0.091, 0), 0.012),
                           (0.79, ink, 0.011), (1, ink, 0.006), (1, ink, -0.016), (0, ink, -0.016)]:
            v = bm.verts.new(front(bvh, x, lo + t * (hi - lo), lift))
            row.append(v)
            colours[v] = ink if i in (0, 1, 23, 24) else c
        strips.append(row)
    close_rows(bm, strips)
    return k.part(f"Eye{s}", bm, mats["M_Iris"], smooth=True, colours=colours, facing=Vector((0, -1, 0)),
                  label=f"{k.side(s)} eye", group="Eyes")


def fang(bvh, x, row, width, length, lean, mat):
    """A thick molten drip, rooted under the lip, with a hot ridge down its middle."""
    u = x / 0.236
    z = MOUTH_Z + 0.041 * u * u + row * 0.123 * (1 - abs(u) ** 3) ** (1 / 3)
    p = front(bvh, x, z)
    bm = bmesh.new()
    colours, rings = {}, []
    for t, r, depth in [(-0.36, 0.6, 0.077), (-0.1, 1.08, 0.025), (0.19, 0.99, -0.003),
                        (0.62, 0.52, -0.02), (0.91, 0.237, -0.029), (1, 0.074, -0.027)]:
        ring = []
        for j in range(12):
            a = math.tau * j / 12
            v = bm.verts.new(p + Vector((width * r * math.cos(a) + lean * t * t,
                                          depth + width * 0.74 * r * math.sin(a), -row * length * t)))
            heat = k.smoothstep(-0.05, 0.75, t) * (0.72 - 0.28 * math.sin(a))
            colours[v] = tuple(Vector((0.39, 0.031, 0)).lerp(Vector((0.86, 0.79, 0)), heat))
            ring.append(v)
        rings.append(ring)
    close_rows(bm, rings)
    return k.part("Fang", bm, mat, smooth=True, colours=colours, label="Mouth", facing=Vector((0, -1, 0)))


def build_face(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = []
    for s in (1, -1):
        parts.append(eye(bvh, s, mats))
        glint = k.ellipsoid(front(bvh, 0.14 * s, 1.372, 0.016), Vector((0.009, 0.007, 0.012)), (10, 6))
        parts.append(k.part("Spark", glint, mats["M_Glint"], smooth=True, label="Glints"))
        nostril = [front(bvh, s * x, z, 0.002) for x, z in [(0.019, 1.295), (0.03, 1.312), (0.044, 1.316)]]
        parts.append(k.part("Nostril", k.tube(nostril, [0.003, 0.008, 0.002], 7), mats["M_Dark"], smooth=True, label="Nose"))
        for x, row, w, length, lean in [(0.057, 1, 0.056, 0.074, 0.0), (0.164, 1, 0.058, 0.094, -0.023),
                                        (0.068, -1, 0.064, 0.083, -0.004), (0.184, -1, 0.055, 0.139, 0.012)]:
            parts.append(fang(bvh, s * x, row, w, length, s * lean, mats["M_Tooth"]))
    return parts


def rock(at, half, seed, mat):
    """Flattened chunks of basalt with warm top planes and a dark lower bevel."""
    bm = k.ellipsoid(Vector(), Vector((1, 1, 1)), (8, 5))
    colours = {}
    for i, v in enumerate(bm.verts):
        x, y, z = v.co
        shade = k.smoothstep(-0.64, 0.96, z)
        colours[v] = tuple(Vector((0.028, 0.009, 0.017)).lerp(Vector((0.177, 0.098, 0.088)), shade))
        for j, a in enumerate((x, y, z)):
            reach = math.copysign(abs(a) ** 0.61, a) * (1 + 0.16 * math.sin(seed * 29 + i * 17 + j))
            v.co[j] = at[j] + half[j] * (reach + (0.34 * x * math.sin(seed) - 0.33 * abs(x) + 0.18 * y if j == 2 else 0))
    return k.part("Basalt", bm, mat, colours=colours, label="Rock armour")


def gauntlet(s, mats):
    """Six bevelled stones around one hot core. The gaps open out towards the elbow."""
    axis = (sx(ARM[2], s) - sx(ARM[1], s)).normalized()
    centre = sx(ARM[1], s).lerp(sx(ARM[2], s), 0.6)
    across = axis.cross(Vector((0, 1, 0))).normalized()
    around = axis.cross(across)
    core = k.ellipsoid(centre, Vector((0.183, 0.183, 0.145)), (18, 10),
                       k.frame_to(axis, Vector()).to_3x3())
    pieces = [k.part("Melt", core, mats["M_Ember"], smooth=True, label="Gauntlet")]
    for i in range(6):
        angle = i * math.pi / 3 + 0.18 * s
        bm = bmesh.new()
        rings, colours = [], {}
        for scale, radius, colour in [(0.94, 0.082, (0.024, 0.01, 0.018)), (1, 0.173, (0.044, 0.018, 0.026)),
                                      (0.78, 0.205, (0.114, 0.063, 0.057)), (0.43, 0.212, (0.14, 0.083, 0.068))]:
            ring = []
            for u, h in [(-0.67, -1), (0.74, -1.07), (1, -0.52), (1, 0.66), (0.52, 1),
                         (-0.65, 0.97), (-1, 0.54), (-1, -0.7)]:
                a = angle + scale * (0.444 * u + 0.14 * h)
                direction = across * math.cos(a) + around * math.sin(a)
                length = 0.137 + 0.019 * math.sin(i * 7 + s)
                v = bm.verts.new(centre + direction * radius + axis * (h * scale * length))
                ring.append(v)
                colours[v] = colour
            rings.append(ring)
        close_rows(bm, rings)
        pieces.append(k.part("Cuff", bm, mats["M_Rock"], colours=colours, label="Gauntlet"))
    return pieces


def creases(body, mats):
    """Tapering finger and toe creases, seated in the skin so they flex with the hand and foot."""
    bvh = k.body_bvh(body)
    out = []
    for s in (-1, 1):
        for i in (-1, 1):
            x = s * (0.65 + i * 0.051)
            fingers = [front(bvh, x, z, 0.001) for z in (0.354, 0.372, 0.395, 0.423, 0.448, 0.468)]
            out.append(k.part("Finger", k.tube(fingers, [0.003, 0.007, 0.007, 0.006, 0.004, 0.001], 7),
                              mats["M_Dark"], smooth=True, label="Knuckles"))
            toe = []
            for j in range(9):
                t = j / 8
                p, normal = k.surface(bvh, (s * (0.341 + i * 0.052), -0.173, 0.041),
                                      (0, -math.cos(1.63 * t), math.sin(1.63 * t)))
                toe.append(p + 0.001 * normal)
            out.append(k.part("Toe", k.tube(toe, [0.002, 0.005, 0.006, 0.006, 0.006, 0.005, 0.004, 0.003, 0.001], 7),
                              mats["M_Dark"], smooth=True, label="Toes"))
    return out


def build_rocks(mats: dict) -> dict:
    # A shoulder cap stays on the torso while the arm turns underneath it.
    out = {"chest": []}
    for s, side in ((1, "L"), (-1, "R")):
        shoulder = []
        for i, (p, half) in enumerate([((0.493, -0.05, 1.268), (0.215, 0.239, 0.168)),
                                       ((0.592, -0.066, 1.13), (0.161, 0.21, 0.119)),
                                       ((0.448, 0.16, 1.177), (0.157, 0.145, 0.12))]):
            shoulder.append(rock(sx(p, s), half, 6 + i * s, mats["M_Rock"]))
        # Glossy embers set into the large shoulder slab.
        out["chest"].extend(shoulder)
        slab = k.body_bvh(shoulder[0])
        for x, z, r in [(0.519, 1.244, 0.024), (0.453, 1.295, 0.011)]:
            p = front(slab, s * x, z)
            bm = k.ellipsoid(p, Vector((r, 0.011, 0.48 * r)), (10, 6))
            for v in bm.verts:
                v.co.z += (v.co.x - p.x) * 0.39 * s
            out["chest"].append(k.part("Coal", bm, mats["M_Ember"], smooth=True, label="Embers"))
        out["forearm." + side] = gauntlet(s, mats)
    return out


def hold_features(body):
    """Keep the hollow and the teeth together through the slam and the knuckles rigid in the flex."""
    for v in body.data.vertices:
        x, y, z = v.co
        head = k.smoothstep(-0.25, -0.394, y) * k.smoothstep(0.894, 1.003, z)
        fist = k.smoothstep(0.465, 0.494, abs(x)) * k.smoothstep(0.679, 0.575, z) * k.smoothstep(0.2, 0.305, z)
        blend = max(head, fist)
        if blend > 0:
            group = "head" if head else ("hand.L" if x > 0 else "hand.R")
            for g in v.groups:
                g.weight *= 1 - blend
            body.vertex_groups[group].add([v.index], blend, "ADD")


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.04, 0.55), (0, 0.0, 0.78), (0, 0.02, 1.0), (0, -0.05, 1.18), (0, -0.15, 1.22), (0, -0.2, 1.5)]
SPECS, LEGS = k.biped_bones(SPINE, ARM, LEG)
GROUND = 0.05
FLOOR = 0.02
STANCE = {"upperarm.R": (-20, 67, 6), "forearm.R": (0, 79, 0), "hand.R": (0, 36, 0),
          "forearm.L": (-43, 75, -11), "hand.L": (19, 10, -8), "chest": (0, 0, 4)}  # the raised fist


def stanced(rot: dict, weight: float = 1.0) -> dict:
    """The pose with the card's raised right fist added (axis by axis)."""
    out = dict(rot)
    for bone, angles in STANCE.items():
        base = out.get(bone, (0, 0, 0))
        out[bone] = tuple(b + a * weight for a, b in zip(angles, base))
    return out


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 75


def idle_pose(t: float) -> tuple:
    """Heavy breathing (the chest heaving, the shoulders rising), the raised fist pumping twice, the
    head rolling, the low fist swaying a beat late."""
    w = 2 * math.pi * t
    b = math.sin(w)
    pump = math.sin(2 * w)
    rot = {
        "hips": (0, 1.5 * math.sin(w + 0.5), 0),
        "spine": (1.5 * b, 0, 1.5 * math.sin(w - 0.4)),
        "chest": (-2.5 * b, 0, 0),
        "neck": (2.0 * math.sin(w + 0.7), 0, 3.0 * math.sin(w - 0.2)),
        "head": (-2.5 * math.sin(w + 1.2), 3.5 * math.sin(w + 0.4), 3.0 * math.sin(w)),
        "upperarm.R": (0, 6 * pump, 0), "forearm.R": (0, 10 * math.sin(2 * w - 0.5), 0),
        "hand.R": (0, 6 * math.sin(2 * w - 1.0), 0),
        "upperarm.L": (4 * math.sin(w - 0.8), -3 * math.sin(w - 0.6), 0), "forearm.L": (-5 * math.sin(w - 1.2), 0, 0),
    }
    loc = {"hips": (0, 0, -0.008 * (1 - math.cos(w)) / 2)}
    return stanced(rot), loc, {"chest": 1.0 + 0.015 * b}


ATTACK_FRAMES = 48
ATTACK_KEYS = [  # rear back, slam the raised fist down in front, follow through, heave back up
    (0, {}, {}, {}),
    (12, {"hips": (-4, 0, 0), "spine": (-8, 0, -6), "chest": (-10, 0, -8), "neck": (6, 0, 0), "head": (6, 0, 0),
          "upperarm.R": (-10, 15, 0), "forearm.R": (0, 10, 0), "upperarm.L": (8, -15, 0)},
     {"hips": (0, 0.03, -0.02)}, {}),
    (19, {"hips": (10, 0, 0), "spine": (14, 0, 6), "chest": (18, 0, 12), "neck": (-10, 0, 0), "head": (-12, 0, 0),
          "upperarm.R": (-62, -65, -6), "forearm.R": (-10, -79, 0), "hand.R": (0, -36, 0), "upperarm.L": (-10, -10, 0)},
     {"hips": (0, -0.04, -0.07)}, {}),
    (23, {"hips": (12, 0, 0), "spine": (16, 0, 5), "chest": (20, 0, 10), "neck": (-12, 0, 0), "head": (-8, 0, 0),
          "upperarm.R": (-54, -67, -6), "forearm.R": (-6, -79, 0), "hand.R": (0, -36, 0), "upperarm.L": (-6, -12, 0)},
     {"hips": (0, -0.045, -0.08)}, {"chest": 1.03}),
    (31, {"hips": (5, 0, 0), "spine": (6, 0, 2), "chest": (8, 0, 4), "neck": (-4, 0, 0), "head": (-2, 0, 0),
          "upperarm.R": (-25, -35, 0), "forearm.R": (0, -45, 0)},
     {"hips": (0, -0.02, -0.035)}, {}),
    (39, {"hips": (-1, 0, 0), "chest": (-2, 0, 0), "head": (2, 0, 0), "upperarm.R": (2, 4, 0)}, {"hips": (0, 0, 0.004)}, {}),
    (48, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    rot, loc, scale = k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)
    return stanced(rot), loc, scale


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"hips": (-4, 0, 0), "spine": (-6, 0, 4), "chest": (-8, 0, 6), "neck": (-8, 0, 6), "head": (-10, 0, -8),
         "upperarm.L": (0, -12, 0), "upperarm.R": (6, 10, 0)},
     {"hips": (0, 0.035, -0.03)}, {}),
    (9, {"hips": (-2, 0, 0), "spine": (-3, 0, 2), "chest": (-4, 0, 3), "neck": (-3, 0, 2), "head": (-3, 0, -3)},
     {"hips": (0, 0.025, -0.02)}, {}),
    (16, {"chest": (2, 0, 0), "head": (2, 0, 0)}, {"hips": (0, 0.004, 0)}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    rot, loc, scale = k.keyed(HIT_KEYS, t * HIT_FRAMES)
    return stanced(rot), loc, scale


WALK_FRAMES = 30


def walk_pose(t: float) -> tuple:
    """A heavy stomp: short strides, the body rolling over each planted foot, the head bobbing late."""
    rot, loc, scale = k.biped_walk(t, swing=15, fold=32, bob=0.016, sink=0.03, arm_swing=12, sway=0.04)
    w = 2 * math.pi * t
    rot["spine"] = (rot["spine"][0] + 3, 4 * math.sin(w), rot["spine"][2])
    rot["neck"] = (2 * math.cos(2 * w - 1.0), 0, 0)
    rot.pop("upperarm.R", None)  # the raised arm only pumps a little
    rot["forearm.R"] = (0, 6 * math.sin(2 * w), 0)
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
    body = sculpt()
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.84, ao=0.48, top=0.05, rich=0.42, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.45)
    face = build_face(body, mats)
    rocks = build_rocks(mats)
    marks = creases(body, mats)
    rig = k.build_rig("Magmaw", SPECS)
    k.skin_body(body, rig)
    hold_features(body)
    k.attach_parts(body, {"head": face, "skin": marks, **rocks})
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, face + marks + [p for ps in rocks.values() for p in ps])


main()
