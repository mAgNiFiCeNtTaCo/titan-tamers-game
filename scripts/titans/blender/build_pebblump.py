"""Builds Pebblump (the little mossy rock, Boulderback's first stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_pebblump.py -- \
      --out assets/titans/pebblump.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py. The recipe is docs/titan-bar.md.

From the card: a round, wide dome of smooth olive-green stone, wider than tall, with a cap of bright
moss on top that hangs down its sides in drips, a little leafy tuft on the cap, brown earth low down
with orange patches, and a few lighter pebble spots; two big eyes with whites and warm brown irises
low on its front and a small smile; four short stumpy legs ending in square stone feet with moss on
top. About 0.73 m tall and 0.85 m wide (Boulderback, its next stage, is taller by 1.3 or more);
front faces -Y.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (3 s: slow breathing,
a rock from side to side, a look around), `attack` (1.4 s: it rocks back, then throws its whole
weight forward in a head-butt, overshoots and rocks home), `hit` (0.8 s: knocked back, a wobble)
and `walk` (0.9 s: a short-legged trot, the dome rolling over each step).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Euler, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)

TITAN_ID = "pebblump"
INK = (0.002, 0.001, 0.0006)
PALETTE = {  # name: (linear colour, roughness, metallic, emission)
    "M_Iris": ((0.27, 0.045, 0.002), 0.7, 0.0, 0.0),
    "M_Pupil": (INK, 0.8, 0.0, 0.0),
    "M_Dark": (INK, 0.9, 0.0, 0.0),
    k.EYE_MATERIAL: ((1, 1, 1), 0.88, 0.0, 0.0),
    "M_Stone": ((1, 1, 1), 0.92, 0.0, 0.0),
    "M_Moss": ((1, 1, 1), 0.94, 0.0, 0.0),
}
OLIVE = Vector((0.057, 0.063, 0.001))
OLIVE_TOP = Vector((0.086, 0.156, 0.012))
EARTH = (0.075, 0.022, 0.016)
RUST = (0.282, 0.041, 0.0006)
MOSS = Vector((0.224, 0.355, 0.002))
SUN = Vector((0.421, 0.533, 0.004))
FERN = Vector((0.09, 0.301, 0.013))
HEM = Vector((0.013, 0.047, 0.002))

HEAD = Vector((0.0, -0.1, 0.35))
FRONT = [(0.2, -0.15, 0.25), (0.2, -0.155, 0.16), (0.2, -0.16, 0.06), (0.2, -0.24, 0.03)]  # shoulder, elbow, wrist, toe
HIND = [(0.2, 0.15, 0.25), (0.2, 0.155, 0.16), (0.2, 0.16, 0.06), (0.2, 0.08, 0.03)]  # hip, knee, hock, toe
TRI_BUDGET_BODY = 9900
VOXEL = 0.006
RELAX = 14


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Body", [((0, 0, 0.405), (0.386, 0.34, 0.293))])
    for s in (1, -1):
        for y, name in ((FRONT[1][1], "front"), (HIND[1][1], "back")):
            leg = k.chain((0.188 * s, y * 0.9, 0.184), (0.209 * s, y, 0.109), 0.045, 0.046, 2)
            blobs += k.labelled(f"{k.side(s)} {name} leg", leg, "Legs")
    return blobs


def round_dome(body) -> None:
    """Carry the widest part low on the stone without a ridge where two blobs meet."""
    for v in body.data.vertices:
        p = v.co
        # Ease off above the cuffs so the four ankles stay inside the stone feet.
        fullness = k.smoothstep(0.51, 0.215, p.z) * k.smoothstep(0.123, 0.209, p.z)
        p.x *= 1 + 0.203 * fullness
        p.y *= 1 + 0.174 * fullness
        p.z -= 0.049 * k.smoothstep(0.072, 0.204, p.z) * k.smoothstep(0.351, 0.20, p.z)
    body.data.update()


# ---- 2. paint --------------------------------------------------------------------------------
def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    a = math.atan2(x, -y)
    flank = math.sin(a) ** 2
    # The bank rises round the flanks, leaving a broad olive chin.
    bank = 0.228 + 0.082 * flank + 0.011 * math.sin(8 * a) + 0.006 * math.cos(15 * a)
    earth = k.smoothstep(bank + 0.036, bank - 0.036, z)
    rust = k.smoothstep(0.105, 0.94, flank + 0.14 * math.sin(6 * a + 1.1)) * k.smoothstep(0.13, 0.245, z)
    face = k.smoothstep(-0.07, -0.3, y) * k.smoothstep(0.24, 0.43, z)
    return earth, rust, face


def base_colour(co: Vector, n: Vector) -> tuple:
    sun = k.smoothstep(0.21, 0.55, co.z) * (0.26 + 0.74 * k.smoothstep(0.05, -0.31, co.y))
    return tuple(OLIVE.lerp(OLIVE_TOP, sun))


def shade(sh: k.Shader) -> None:
    sh.tint(sh.masks[2], (0.109, 0.171, 0.018), 0.48)
    earth = sh.edge(0, 0.26)
    sh.tint(earth, EARTH)
    sh.tint(sh.math("MULTIPLY", earth, sh.masks[1]), RUST)
    sh.noise(1.0, size=0.145, amount=0.12, stretch=(1, 1, 1.4))
    sh.noise(1.0, size=0.028, amount=0.05, depth=0.00034)

    # Three polished stones set into each flank. The light catches their upper edges.
    for s in (-1, 1):
        for angle, z, w, h, colour, light in [
            (53, 0.261, 0.064, 0.04, (0.37, 0.062, 0.001), (0.69, 0.202, 0.006)),
            (67, 0.396, 0.048, 0.034, (0.03, 0.079, 0.002), (0.142, 0.224, 0.002)),
            (125, 0.306, 0.056, 0.031, (0.26, 0.039, 0.002), (0.73, 0.18, 0.002)),
        ]:
            a = math.radians(angle)
            out = (s * math.sin(a), -math.cos(a), 0)
            x, y = 0.417 * out[0], 0.363 * out[1]
            rim = sh.oval((x, y, z), out, (w, h), turn=s * 26, soft=0.14)
            stone = sh.oval((x, y, z), out, (w - 0.009, h - 0.008), turn=s * 26, soft=0.14)
            shine = sh.oval((x, y, z + 0.011), out, (w * 0.59, h * 0.37), turn=s * 30)
            sh.tint(rim, (0.01, 0.004, 0.001))
            sh.tint(stone, colour)
            sh.tint(shine, light)
            sh.add_height(stone, 0.0012)
            sh.add_glow(shine, light)
        # A crooked seam through the earth and a pair of short nicks above it.
        for y, z, w, h, turn in [(-0.123, 0.211, 0.051, 0.006, 48), (-0.073, 0.254, 0.025, 0.005, 19),
                                 (-0.04, 0.278, 0.025, 0.005, 44), (-0.042, 0.372, 0.019, 0.007, 53),
                                 (-0.062, 0.342, 0.011, 0.005, 49)]:
            seam = sh.oval((0, y, z), (s, 0, 0), (w, h), turn=s * turn)
            sh.tint(seam, (0.018, 0.006, 0.002))
            sh.add_height(seam, -0.0006)
    # A small scatter on the back breaks up the expanse below the moss.
    for x, z, w, h, turn in [(-0.181, 0.407, 0.034, 0.016, 31), (-0.224, 0.37, 0.013, 0.009, 38),
                              (0.252, 0.338, 0.02, 0.012, -48)]:
        sh.tint(sh.oval((x, 0, z), (0, 1, 0), (w, h), turn=turn), (0.129, 0.137, 0.012))
    for x, z, w, h, turn, c in [(-0.21, 0.513, 0.034, 0.021, 29, (0.026, 0.019, 0.004)),
                                (-0.21, 0.513, 0.025, 0.013, 29, (0.305, 0.239, 0.096)),
                                (-0.259, 0.472, 0.011, 0.016, -34, (0.56, 0.52, 0.156)),
                                (0.273, 0.413, 0.011, 0.017, -25, (0.193, 0.22, 0.037)),
                                (-0.246, 0.286, 0.012, 0.023, 34, (0.071, 0.044, 0.002)),
                                (-0.285, 0.312, 0.012, 0.016, 34, (0.19, 0.052, 0.002))]:
        sh.tint(sh.oval((x, 0, z), (0, -1, 0), (w, h), turn=turn), c)


# ---- 3. hard parts ---------------------------------------------------------------------------
def build_face(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = []
    for s in (1, -1):
        direction = (0.613 * s, -1, 0.115)
        eyes = k.cartoon_eye(bvh, HEAD, direction, mats, s, size=(0.087, 0.092),
                             white=(0.92, 0.98, 1), iris_share=(0.576, 0.691), look=(-0.264, -0.015),
                             lid_width=0.007)
        # Pool the amber under a near-black pupil, keeping the kit's white, glints and blink.
        centre, _ = k.surface(bvh, HEAD, direction)
        eye = eyes[0].data
        paint = eye.color_attributes[k.PART_PAINT].data
        for v in eye.vertices:
            c = paint[v.index].color
            if c[0] > 0.019 and c[2] < 0.1:
                low = k.smoothstep(-0.007, -0.033, v.co.z - centre.z)
                amber = Vector((0.5, 0.178, 0.003)) * min(1, c[0] * 3.05)
                paint[v.index].color = (*Vector(INK).lerp(amber, low), 1)
        parts += eyes
    points = []
    for i in range(17):
        t = i / 8 - 1
        p, n = k.surface(bvh, (0.043 * t, 0, 0.305 + 0.021 * t * t), (0, -1, 0))
        points.append(p + n * 0.002)
    radii = [0.004, 0.007] + [0.008] * 13 + [0.007, 0.004]
    parts.append(k.part("Smile", k.tube(points, radii, 9), mats["M_Dark"], smooth=True, label="Mouth"))
    return parts


def skin_dome(body) -> None:
    """Blend the turn over the dome. Only the short legs bend with the knees."""
    for v in body.data.vertices:
        x, y, z = v.co
        near_leg = math.hypot(abs(x) - 0.21, abs(y) - 0.16)
        leg = k.smoothstep(0.19, 0.112, z) * k.smoothstep(0.143, 0.065, near_leg)
        # At full reach the belly swings past the planted feet. Keep each ankle inside
        # its cuff, fading back to the knee weights where it grows into the dome.
        cuff = leg * k.smoothstep(0.168, 0.116, z)
        for g in v.groups:
            g.weight *= leg - cuff
        if cuff:
            paw = ("frontpaw" if y < 0 else "hindpaw") + (".L" if x > 0 else ".R")
            body.vertex_groups[paw].add([v.index], cuff, "ADD")
        front = k.smoothstep(0.11, -0.236, y) * k.smoothstep(0.105, 0.26, z)
        back = k.smoothstep(-0.105, 0.27, y)
        weights = {"head": front, "spine": (1 - front) * (1 - back), "hips": (1 - front) * back}
        for bone, weight in weights.items():
            if weight:
                body.vertex_groups[bone].add([v.index], weight * (1 - leg), "ADD")


def join_rings(bm, rings) -> None:
    for a, b in zip(rings, rings[1:]):
        for i in range(len(a)):
            bm.faces.new((a[i - 1], a[i], b[i], b[i - 1]))


def cap_edge(a: float) -> float:
    """Polar angle from the crown. Broad hanging lobes alternate with small rounded notches."""
    edge = 0.0
    for centre, span, length in [(-9, 24, 0.343), (16, 13, 0.178), (36, 15, 0.355),
                                 (57, 18, 0.49), (85, 20, 0.438), (121, 14, 0.23),
                                 (150, 23, 0.33), (183, 18, 0.19), (212, 22, 0.32),
                                 (246, 23, 0.25), (278, 20, 0.4), (318, 21, 0.2)]:
        u = math.remainder(a - math.radians(centre), math.tau) / math.radians(span)
        edge = max(edge, length * math.sqrt(max(0, 1 - u * u)))
    return 0.84 + 0.147 * (1 - math.cos(a)) + edge


def build_cap(body, mats: dict):
    """A moss blanket laid on the dome, turning under at a dark rolled edge."""
    bvh = k.body_bvh(body)
    bm = bmesh.new()
    colours = {}
    origin = Vector((0, 0, 0.405))
    rings = []
    # Distance to the edge controls the sunlit top, shaded skirt and narrow contact line.
    rows = [(i / 18, 0.022, 0) for i in range(1, 18)]
    rows += [(0.971, 0.022, 0.18), (0.988, 0.019, 0.34), (1, 0.011, 0.93), (1, -0.013, 1)]
    count = 144
    for t, lift, shade in rows:
        ring = []
        for i in range(count):
            a = math.tau * i / count
            b = t * (1.115 + (cap_edge(a) - 1.115) * t ** 2)
            out = Vector((math.sin(a) * math.sin(b), -math.cos(a) * math.sin(b), math.cos(b)))
            p, _ = k.surface(bvh, origin, out)
            v = bm.verts.new(p + out * lift)
            ring.append(v)
            sun = k.smoothstep(0.15, -0.26, p.x + 0.65 * p.y)
            c = MOSS.lerp(SUN, sun * 0.48)
            # A broken streak of sunlight along the high side of the moss.
            for x, y, w, h in [(-0.165, -0.112, 0.084, 0.032), (-0.065, -0.196, 0.029, 0.024),
                               (-0.127, -0.197, 0.019, 0.014), (0.204, -0.17, 0.016, 0.026)]:
                d = math.hypot((p.x - x) / w, (p.y - y) / h)
                c = c.lerp(Vector((0.579, 0.709, 0.013)), k.smoothstep(1.42, 0.44, d))
            fringe = k.smoothstep(0.794, 0.863, t + 0.052 * math.sin(9 * a + 1))
            colours[v] = tuple(c.lerp(FERN, fringe).lerp(HEM, shade))
        rings.append(ring)
    join_rings(bm, rings)
    for z, ring, c in [(0.72, rings[0], MOSS), (0.44, rings[-1], HEM)]:
        pole = bm.verts.new((0, 0, z))
        colours[pole] = tuple(c)
        for i in range(count):
            bm.faces.new((pole, ring[i], ring[i - 1]))
    return k.part("Moss", bm, mats["M_Moss"], smooth=True, colours=colours, label="Moss cap")


def build_tuft(mats: dict) -> list:
    """Two soft shoots, one flopping out to the side."""
    shoots = []
    for i, (centre, half, lean) in enumerate([((0.137, -0.032, 0.697), (0.025, 0.026, 0.048), -7),
                                             ((0.187, -0.019, 0.688), (0.036, 0.037, 0.08), 57)]):
        bm = k.ellipsoid(Vector(), Vector(half), (16, 10))
        colours = {}
        for v in bm.verts:
            t = v.co.z / half[2]
            v.co.rotate(Euler((0, math.radians(lean), 0)))
            v.co += Vector(centre)
            colours[v] = tuple(FERN.lerp(SUN, k.smoothstep(-0.3, 1, t)))
        shoots.append(k.part(f"Shoot{i}", bm, mats["M_Moss"], smooth=True, colours=colours, label="Tuft"))
    return shoots


def build_feet(mats: dict) -> dict:
    """Short bevelled stone blocks. A scalloped moss cuff overlaps the top of each block."""
    feet = {}
    for s, side in ((1, "L"), (-1, "R")):
        for y, bone in ((FRONT[2][1], "frontpaw"), (HIND[2][1], "hindpaw")):
            bm = bmesh.new()
            rings, colours = [], {}
            # Height, radius, amount of scallop, paint (None for stone).
            for z, r, wave, moss in [(0.007, 0.81, 0, None), (0.019, 0.99, 0, None),
                                    (0.082, 0.975, 1, None), (0.084, 1.02, 1, HEM),
                                    (0.092, 1.06, 1, FERN), (0.113, 1, 0.6, MOSS),
                                    (0.136, 0.77, 0, SUN), (0.154, 0.46, 0, FERN)]:
                ring = []
                for i in range(28):
                    a = math.tau * i / 28
                    x, dy = math.sin(a), -math.cos(a)
                    radius = 0.096 * r / (x ** 6 + dy ** 6) ** (1 / 6)
                    height = z + wave * 0.011 * math.cos(7 * a + s * 0.45)
                    v = bm.verts.new((0.218 * s + radius * x, y - 0.01 + radius * dy, height))
                    ring.append(v)
                    lit = k.smoothstep(0.2, -0.7, dy + 0.42 * x)
                    rock = Vector((0.195, 0.111, 0.087)).lerp(Vector((0.544, 0.373, 0.191)), lit)
                    if moss is not None:
                        colours[v] = tuple(moss.lerp(FERN, 0.64 * (1 - lit)) if z > 0.1 else moss)
                    else:
                        colours[v] = tuple(rock * (0.34 if z < 0.01 else 1))
                rings.append(ring)
            join_rings(bm, rings)
            bm.faces.new(rings[0])
            bm.faces.new(rings[-1])
            foot = k.part(f"Foot{bone}{side}", bm, mats["M_Stone"], colours=colours, label="Feet")
            feet[f"{bone}.{side}"] = [foot]
    return feet


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.17, 0.35), (0, 0.03, 0.35), (0, -0.1, 0.36), (0, -0.15, 0.38), (0, -0.19, 0.39), (0, -0.33, 0.4)]
SPECS, LEGS = k.quadruped_bones(SPINE, FRONT, HIND)
GROUND = 0.06
FLOOR = 0.025  # at or below the toe tips at rest (a higher floor bends the legs at the first frame)


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90


def idle_pose(t: float) -> tuple:
    """Slow breathing (the dome swells), a rock from side to side, a look round."""
    w = 2 * math.pi * t
    b = math.sin(w)
    look = math.sin(w - 0.5)
    rot = {
        "hips": (0, 2.5 * math.sin(w + 0.3), 0),
        "spine": (1.2 * b, 0, 0),
        "chest": (-1.5 * b, -2.0 * math.sin(w + 0.3), 2.0 * look),
        "neck": (0, 0, 3.0 * look),
        "head": (1.5 * math.sin(2 * w), 1.5 * math.sin(w), 4.0 * look),
    }
    loc = {"hips": (0.004 * math.sin(w + 0.3), 0, -0.004 * (1 - math.cos(2 * w)) / 2)}
    return rot, loc, {"spine": 1.0 + 0.018 * b}


ATTACK_FRAMES = 42
ATTACK_KEYS = [  # rock back, a head-butt forward, overshoot, rock home
    (0, {}, {}, {}),
    (10, {"hips": (6, 0, 0), "spine": (-5, 0, 0), "chest": (-6, 0, 0), "head": (-6, 0, 0)}, {"hips": (0, 0.03, -0.012)}, {"spine": 0.95}),
    (15, {"hips": (-6, 0, 0), "spine": (6, 0, 0), "chest": (10, 0, 0), "neck": (6, 0, 0), "head": (10, 0, 0)},
     {"hips": (0, -0.05, -0.02)}, {"spine": 1.06}),
    (18, {"hips": (-8, 0, 0), "spine": (8, 0, 0), "chest": (12, 0, 0), "neck": (8, 0, 0), "head": (12, 0, 0)},
     {"hips": (0, -0.06, -0.026)}, {"spine": 1.04}),
    (25, {"hips": (3, 0, 0), "spine": (-3, 0, 0), "chest": (-4, 0, 0), "head": (-5, 0, 0)}, {"hips": (0, 0.008, -0.006)}, {"spine": 0.98}),
    (33, {"hips": (-1, 0, 0), "chest": (1.5, 0, 0), "head": (2, 0, 0)}, {"hips": (0, -0.002, 0)}, {}),
    (42, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"hips": (6, 0, 4), "chest": (-8, 0, 3), "head": (-8, 0, -6)}, {"hips": (0, 0.035, -0.016)}, {"spine": 0.93}),
    (9, {"hips": (-2, 0, -2), "chest": (3, 0, -1), "head": (3, 0, 2)}, {"hips": (0, 0.012, -0.004)}, {"spine": 1.03}),
    (15, {"hips": (1, 0, 1), "chest": (-1, 0, 0)}, {"hips": (0, 0.004, -0.002)}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 27


def walk_pose(t: float) -> tuple:
    """A short-legged trot, the dome rolling over each step."""
    rot, loc, scale = k.quad_walk(t, swing=18, fold=26, bob=0.008, sink=0.01, roll=5)
    rot["head"] = (rot["head"][0], 2 * math.sin(2 * math.pi * t), rot["head"][2])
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
    body = k.soft_body("Pebblump", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    round_dome(body)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.9, ao=0.42, top=0.06, rich=0.45, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.12)
    face = build_face(body, mats)
    cap = build_cap(body, mats)
    tuft = build_tuft(mats)
    feet = build_feet(mats)
    rig = k.build_rig("Pebblump", SPECS)
    k.skin_body(body, rig)
    skin_dome(body)
    k.attach_parts(body, {"head": face, "skin": [cap], "body": tuft, **feet})
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, face + [cap] + tuft + [p for ps in feet.values() for p in ps])


main()
