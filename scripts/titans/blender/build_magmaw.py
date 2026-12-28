"""Builds Magmaw (the lava brute, Magmite's second stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_magmaw.py -- \
      --out assets/titans/magmaw.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py; the recipe is docs/titan-bar.md.

From the card: a bow-legged lava brute with a barrel chest and a gold-hot belly. Narrow amber
eyes under two heavy brows, a roaring mouth with two rows of triangular gold teeth and a fire
inside. Rounded basalt shoulders and cuffs leave orange knuckles showing on both clenched fists.
Red in the hollows, bright streaks on the hot skin. About 1.54 m at rest, front faces -Y.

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
    "M_Tooth": ((1, 0.46, 0), 0.78, 0, 0.038),
    "M_Rock": ((1, 1, 1), 0.85, 0, 0),
    "M_Ember": ((0.49, 0.039, 0), 0.8, 0, 0.28),
}
RED = Vector((0.182, 0.004, 0.001))
LAVA = Vector((0.368, 0.027, 0))
ORANGE = Vector((0.48, 0.078, 0))
GOLD = (0.76, 0.235, 0)

HEAD = (0, -0.295, 1.237)
MOUTH_Z = 1.14
MOUTH_W = 0.239
MOUTH_H = 0.136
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
    u = x / MOUTH_W
    return (abs(u) ** 3 + abs((z - MOUTH_Z - 0.032 * u * u) / MOUTH_H) ** 3) ** (1 / 3)


def lip(x, row):
    u = x / MOUTH_W
    return MOUTH_Z + 0.032 * u * u + row * MOUTH_H * (1 - abs(u) ** 3) ** (1 / 3)


def sculpt():
    # Press the hollow into the dense skin before decimation. A raised rim frames the fire.
    blobs = body_blobs()
    body = k.metaball_mesh("Magmaw", blobs)
    k.remesh_and_sole(body, VOXEL, relax=RELAX)
    for v in body.data.vertices:
        x, y, z = v.co
        if y < -0.38 and abs(x) < 0.32 and z > 0.92:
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
        return tuple(RED.lerp(LAVA, 0.51 + 0.49 * k.smoothstep(0.59, 0.346, z)))
    return tuple(RED.lerp(LAVA, warm).lerp(ORANGE, 0.68 * k.smoothstep(0.26, 0.93, n.z)))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    belly = math.hypot(x / 0.33, (z - 0.637) / 0.234)
    pec = math.hypot((abs(x) - 0.202) / 0.199, (z - 0.898) / 0.137)
    chest = k.smoothstep(1.12, 0.27, min(belly, pec)) * k.smoothstep(-0.12, -0.315, y)
    arm = k.smoothstep(0.399, 0.512, abs(x)) * k.smoothstep(0.28, 0.45, z)
    skin = k.smoothstep(0.045, 0.19, z) * max(k.smoothstep(-0.06, 0.07, y), k.smoothstep(0.26, 0.43, abs(x)))
    mouth = k.smoothstep(-0.35, -0.431, y) * k.smoothstep(1.14, 0.77, gape(x, z))
    return max(chest, arm * (0.28 + 0.18 * n.z)), skin, mouth


def shade(sh: k.Shader) -> None:
    sh.tint(sh.masks[0], (0.375, 0.059, 0))
    sh.add_glow(sh.ramp(sh.masks[2], 0.0, 0.25, 1, 0), (0.075, 0.006, 0))
    sh.add_glow(sh.masks[0], (0.46, 0.105, 0))
    # The projecting chin shades the chest even in full sun. Give both muscles a hotter core.
    chest = sh.math("MULTIPLY", sh.masks[0], sh.ramp(sh.comp(2), 0.755, 0.85))
    chest = sh.math("MULTIPLY", chest, sh.ramp(sh.math("ABSOLUTE", sh.comp(0)), 0.35, 0.46, 1, 0))
    sh.add_glow(sh.ramp(chest, 0.04, 0.93), (1, 0.162, 0))
    sh.noise(1.0, size=0.21, amount=0.12)
    sh.noise(1.0, size=0.06, amount=0.05, depth=0.00055)
    # Break up the seams so only short stretches of the cooling skin glow.
    noise = sh.node("ShaderNodeTexNoise")
    sh.link(sh.scaled_pos(3.7), noise.inputs["Vector"])
    seams = sh.math("MULTIPLY", sh.masks[1], sh.ramp(noise.outputs["Fac"], 0.47, 0.62))
    sh.cracks(seams, size=0.24, width=0.023, colour=(0.69, 0.095, 0), hot=GOLD,
              stretch=(1, 1, 0.81), glow=(0.74, 0.153, 0))
    sh.glow_spots(sh.masks[1], size=0.113, radius=0.208, colour=(0.62, 0.094, 0), glow=(0.62, 0.09, 0),
                  hot=GOLD, seed_scale=(1.2, 1.2, 0.77))
    for s in (-1, 1):
        for x, z, w, h, a in [(0.123, 1.469, 0.037, 0.012, 21), (0.262, 1.148, 0.012, 0.031, 12),
                              (0.25, 0.89, 0.044, 0.014, 22), (0.162, 0.618, 0.012, 0.026, -31),
                              (0.306, 0.347, 0.033, 0.016, -35), (0.532, 0.96, 0.024, 0.057, 28),
                              (0.668, 0.409, 0.015, 0.037, 26), (0.724, 0.369, 0.024, 0.012, 34),
                              (0.598, 0.383, 0.013, 0.024, -18), (0.493, 1.016, 0.015, 0.03, 35)]:
            shine = sh.oval((s * x, 0, z), (0, -1, 0), (w, h), turn=s * a, soft=0.28)
            sh.tint(shine, GOLD)
            sh.add_glow(shine, GOLD)
    # Scattered, smaller reflected flecks run down the chin and either side of the belly.
    for x, z, w, h, angle in [(-0.124, 0.984, 0.012, 0.021, 30), (0.094, 0.985, 0.024, 0.011, 20),
                              (-0.275, 1.213, 0.011, 0.019, 9), (0.239, 1.078, 0.008, 0.014, -12),
                              (-0.237, 0.568, 0.018, 0.032, 32), (0.226, 0.672, 0.012, 0.026, -36),
                              (-0.104, 0.732, 0.028, 0.011, 24), (0.082, 0.537, 0.03, 0.009, 14)]:
        fleck = sh.oval((x, 0, z), (0, -1, 0), (w, h), turn=angle, soft=0.32)
        sh.tint(fleck, (0.75, 0.24, 0))
        sh.add_glow(fleck, (0.63, 0.195, 0))
    # Keep the upper throat dark. A low tongue of flame lights the floor of the hollow.
    inside = sh.ramp(sh.masks[2], 0.18, 0.44)
    sh.tint(inside, (0.048, 0.001, 0))
    warmth = sh.math("MULTIPLY", sh.ramp(sh.masks[2], 0.46, 0.89), sh.ramp(sh.comp(2), 1.08, 1.26, 1, 0))
    sh.tint(warmth, (0.135, 0.006, 0))
    sh.add_glow(warmth, (0.085, 0.002, 0))
    flame = sh.oval((0, 0, 1.05), (0, -1, 0), (0.118, 0.122), turn=-12, soft=0.88, bend=0.59)
    flame = sh.math("MULTIPLY", flame, warmth)
    sh.tint(flame, (0.31, 0.026, 0))
    sh.add_glow(flame, (0.19, 0.015, 0))


def shade_throat(body):
    """Soften the sky's rim light on the steep floor of the mouth, behind the lower teeth."""
    normals = []
    for v in body.data.vertices:
        x, y, z = v.co
        floor = k.smoothstep(-0.36, -0.44, y) * k.smoothstep(1.05, 0.88, gape(x, z))
        floor *= k.smoothstep(1.16, 1.07, z) * k.smoothstep(0.25, 0.87, v.normal.z)
        normals.append(v.normal.lerp(Vector((0, -1, 0)), 0.6 * floor).normalized() if floor else Vector())
    body.data.normals_split_custom_set_from_vertices(normals)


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
    """Seat each base along the curved lip and taper to a point just inside the opening."""
    bm = bmesh.new()
    colours, rings = {}, []
    for t, r, depth in [(-0.18, 0.84, 0.046), (0, 1, 0.014), (0.17, 0.86, 0.004),
                        (0.64, 0.39, 0.004), (0.95, 0.09, 0.001), (1, 0.035, 0)]:
        ring = []
        for j in range(10):
            a = math.tau * j / 10
            xx = x + width * r * math.cos(a) + lean * t * t
            p = front(bvh, xx, lip(xx, row))
            p.y += depth + 0.022 * r * math.sin(a)
            p.z -= row * length * t
            v = bm.verts.new(p)
            heat = k.smoothstep(0, 0.81, t) * (0.77 - 0.23 * math.sin(a))
            colours[v] = tuple(Vector((0.61, 0.107, 0)).lerp(Vector((0.96, 0.84, 0)), heat))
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
        for x, row, w, length, lean in [(0.052, 1, 0.048, 0.079, -0.002), (0.156, 1, 0.048, 0.088, -0.01),
                                        (0.055, -1, 0.05, 0.082, 0.001), (0.163, -1, 0.049, 0.102, 0.003)]:
            parts.append(fang(bvh, s * x, row, w, length, s * lean, mats["M_Tooth"]))
    return parts


def rock(at, half, seed, mat, frame=None):
    """Rounded, uneven basalt with cool grey crowns and a warm reflected light underneath."""
    bm = k.ellipsoid(Vector(), Vector((1, 1, 1)), (12, 7))
    colours = {}
    for v in bm.verts:
        x, y, z = v.co
        bulge = 1 + 0.065 * math.sin(4 * x + 3 * y + seed) * math.cos(5 * z - seed)
        local = Vector(math.copysign(abs(a) ** 0.78, a) * h * bulge for a, h in zip(v.co, half))
        local.z += half[2] * (0.16 * x * math.sin(seed) - 0.11 * abs(x) + 0.09 * y)
        if frame is not None:
            # Bend the edges of a wrist stone around the molten centre.
            local.z -= 0.039 * x * x
            local = frame @ local
        v.co = at + local
        tone = k.smoothstep(-0.84, 0.94, z + 0.12 * y)
        colours[v] = tuple(Vector((0.056, 0.037, 0.041)).lerp(Vector((0.19, 0.16, 0.154)), tone))
    stone = k.part("Basalt", bm, mat, smooth=True, colours=colours, label="Rock armour")
    # The concave underside can fool Blender's normal recalculation. Check the signed volume.
    if sum(f.area * f.normal.dot(f.center - at) for f in stone.data.polygons) < 0:
        stone.data.flip_normals()
        stone.data.update()
    return stone


def ember(stone, at, direction, radius, mat):
    """Set a glowing oval into a stone, flush with the face hit by the ray."""
    p, normal = k.surface(k.body_bvh(stone), at, direction)
    rot = k.frame_to(normal, Vector()).to_3x3()
    bm = k.ellipsoid(p, Vector((radius, 0.59 * radius, 0.009)), (8, 4), rot)
    return k.part("Coal", bm, mat, smooth=True, label="Embers")


def gauntlet(s, mats):
    """A ring of boulders with molten gaps and a few sparks in the outer crust."""
    axis = (sx(ARM[2], s) - sx(ARM[1], s)).normalized()
    centre = sx(ARM[1], s).lerp(sx(ARM[2], s), 0.6)
    across = axis.cross(Vector((0, 1, 0))).normalized()
    around = axis.cross(across)
    core = k.ellipsoid(centre, Vector((0.178, 0.178, 0.145)), (18, 10),
                       k.frame_to(axis, Vector()).to_3x3())
    pieces = [k.part("Melt", core, mats["M_Ember"], smooth=True, label="Gauntlet")]
    for i in range(5):
        angle = i * math.tau / 5 + 0.18 * s
        out = across * math.cos(angle) + around * math.sin(angle)
        frame = k.frame_to(out, Vector(), axis).to_3x3()
        at = centre + 0.139 * out
        length = 0.137 + 0.015 * math.sin(i * 7 + s)
        stone = rock(at, (0.096, length, 0.087), 3 + i * s, mats["M_Rock"], frame)
        pieces.append(stone)
        pieces.append(ember(stone, at, out + axis * (0.49 * math.cos(i)), 0.025, mats["M_Ember"]))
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
        for i, (p, half) in enumerate([((0.493, -0.05, 1.268), (0.222, 0.241, 0.167)),
                                       ((0.589, -0.066, 1.115), (0.166, 0.214, 0.124)),
                                       ((0.448, 0.16, 1.177), (0.165, 0.155, 0.137))]):
            at = sx(p, s)
            stone = rock(at, half, 6 + i * s, mats["M_Rock"])
            out["chest"].append(stone)
            spots = [[((0.31, -1, 0.12), 0.029), ((-0.19, -1, 0.28), 0.014), ((1, 0.16, 0.26), 0.023)],
                     [((0.39, -1, -0.1), 0.023), ((1, -0.39, 0.12), 0.013)],
                     [((0.22, 1, 0.19), 0.024)]]
            for direction, radius in spots[i]:
                out["chest"].append(ember(stone, at, sx(direction, s), radius, mats["M_Ember"]))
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
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.82)
    shade_throat(body)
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
