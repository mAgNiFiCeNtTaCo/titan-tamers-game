"""Builds Diamond Head (the little fuzzy runner with a diamond for a head, from a drawing) in headless
Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_diamondhead.py -- \
      --out assets/titans/diamondhead.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the parts it shares with six others in titans6_kit.py; the recipe
is docs/titan-bar.md.

From a drawing and the card: the head IS a big blue diamond, a square standing on its corner, as wide as the body,
cut in flat facets (lighter on top, deeper below); a small teal knob on its left and right corners and
a teal crystal spike on its top corner, standing in a tuft of dark teal fur. On the diamond's front a
simple face: wide-set navy eyes and an open triangular smile with a coral tongue. Under it a
round, mint-to-teal body with swept dark shoulder ruffs and two short locks on each side. Arms held
out (one brown, one red, both with charcoal mitts) and two short red-orange legs on dark grey feet
with three round toes. About 1.14 m tall to the spike; front faces -Y.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (2 s: a bouncy bob,
the diamond rocking side to side, the arms swaying a beat late), `attack` (1.3 s: Rush into a headbutt:
it leans back and winds up, then pitches forward and butts with the diamond, overshoots and bounces
back), `hit` (0.8 s: knocked back, the diamond wobbling) and `walk` (0.7 s: quick little steps, the arms
pumping).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import titans6_kit as t6  # noqa: E402

TITAN_ID = "diamondhead"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Gem": ((0.009, 0.39, 0.88), 0.53, 0, 0.043),
    "M_Sky": ((0.018, 0.375, 1), 0.42, 0, 0.035),
    "M_Blue": ((0.024, 0.28, 1), 0.4, 0, 0.038),
    "M_Deep": ((0.012, 0.16, 0.97), 0.42, 0, 0.084),
    "M_Ice": ((0.74, 0.96, 1), 0.32, 0, 0.10),
    "M_Teal": ((0.001, 0.28, 0.26), 0.36, 0, 0),
    "M_Sea": ((0.002, 0.124, 0.16), 0.38, 0, 0),
    "M_Mint": ((0.025, 0.52, 0.48), 0.33, 0, 0.05),
    "M_Fur": ((0.003, 0.027, 0.045), 0.88, 0, 0),
    "M_Iris": ((0.001, 0.036, 0.17), 0.35, 0, 0),
    "M_Pupil": ((0.001, 0.006, 0.044), 0.35, 0, 0),
    "M_Dark": ((0.0003, 0.0005, 0.006), 0.8, 0, 0),
    "M_Mouth": ((1, 1, 1), 0.9, 0, 0),
    "M_Toe": ((0.01, 0.011, 0.016), 0.7, 0, 0),
}
TEAL_LOW = Vector((0.001, 0.034, 0.046))
TEAL = Vector((0.0003, 0.079, 0.076))
MINT = Vector((0.001, 0.36, 0.199))
RUSSET = (0.073, 0.016, 0.006)
RED = (0.217, 0.009, 0.004)
MITT = (0.012, 0.013, 0.02)

BODY_C = Vector((0, 0, 0.358))
HEAD_C = Vector((0, -0.028, 0.747))
HEAD_D = 0.142
ARM = [(0.18, 0.0, 0.45), (0.27, 0.0, 0.43), (0.34, 0.0, 0.41), (0.4, 0.0, 0.395)]  # shoulder, elbow, wrist, tip (+X)
LEG = [(0.075, 0.0, 0.19), (0.08, -0.025, 0.11), (0.08, 0.0, 0.05), (0.08, -0.1, 0.02)]  # hip, knee, ankle, toe
TRI_BUDGET_BODY = 11200
VOXEL = 0.005
RELAX = 14


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Body", [(tuple(BODY_C), (0.238, 0.202, 0.212))])
    blobs += k.labelled("Neck", [((0, 0, 0.538), (0.104, 0.09, 0.068))])
    for s in (1, -1):
        arm = [((s * x, 0, z), r) for x, z, r in
               [(0.187, 0.46, 0.046), (0.292, 0.435, 0.049), (0.379, 0.39, 0.051)]]
        blobs += k.labelled(f"{k.side(s)} arm", k.path_chain(arm, steps=4), "Arms")
        leg = k.chain((0.091 * s, 0, 0.185), (0.119 * s, 0, 0.05), 0.043, 0.053, 5)
        blobs += k.labelled(f"{k.side(s)} leg", leg, "Legs")
        blobs += k.labelled(f"{k.side(s)} foot", [((0.123 * s, -0.03, 0.038), (0.069, 0.084, 0.044))], "Feet")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    lit = k.smoothstep(0.242, 0.441, co.z) * (1 - 0.64 * abs(n.x))
    c = TEAL_LOW.lerp(TEAL, k.smoothstep(0.16, 0.36, co.z))
    return tuple(c.lerp(MINT, lit ** 2 * k.smoothstep(0.59, 0.443, co.z)))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    ax = abs(x)
    # Follow the shoulder into the body without colouring the round flank underneath.
    start = 0.223 + 0.022 * k.smoothstep(0.418, 0.354, z)
    arm = k.smoothstep(start - 0.012, start + 0.012, ax) * k.smoothstep(0.29, 0.335, z)
    leg = k.smoothstep(0.207, 0.142, z) * k.smoothstep(0.008, 0.044, ax)
    # Broken fur edges where the dark paws meet the red legs and mismatched sleeves.
    cuff = 0.356 + 0.013 * math.cos(7 * math.atan2(y, z - 0.41))
    sock = 0.073 + 0.017 * math.cos(8 * math.atan2(ax - 0.119, -y))
    paw = max(k.smoothstep(cuff - 0.012, cuff + 0.012, ax), k.smoothstep(sock + 0.012, sock - 0.012, z))
    return max(arm, leg), paw, arm if x < 0 else 0


def shade(sh: k.Shader) -> None:
    sh.fur(1.0, length=0.069, width=0.028, dark=0.18, light=0.125, depth=0.0004, patchy=0.55)
    sh.colour = sh.hue_sat(sh.colour, sat=1.19)
    sh.region(0, RED, width=0.15)
    sh.region(2, RUSSET, width=0.15)
    sh.region(1, MITT, width=0.15)
    sh.noise(1.0, size=0.045, amount=0.16, stretch=(1.3, 1.3, 0.72), depth=0.0004)
    sh.noise(1.0, size=0.12, amount=0.16)
    for x, z, w, h in [(0.069, 0.458, 0.014, 0.026), (0.098, 0.443, 0.006, 0.013)]:
        sh.tint(sh.oval((x, 0, z), (0, -1, 0), (w, h), turn=32, soft=0.6), (0.056, 0.61, 0.285), 0.67)


# ---- 3. hard parts ---------------------------------------------------------------------------
def cut_stone(name, bm, faces, colours, mats, label):
    """Shared vertices keep the stone sealed. Each face tints the gradient beneath it."""
    tones = list(dict.fromkeys(tone for _, tone in faces))
    for verts, tone in faces:
        bm.faces.new(verts).material_index = tones.index(tone)
    stone = k.part(name, bm, mats[tones[0]], colours=colours, label=label)
    for tone in tones[1:]:
        stone.data.materials.append(mats[tone])
    return stone


def diamond(mats: dict) -> tuple:
    """Two broad tables, a fine reflective rim and triangular cuts out to the girdle."""
    bm = bmesh.new()
    faces, colours = [], {}

    def point(x, y, z, colour):
        v = bm.verts.new(HEAD_C + Vector((x, y, z)))
        colours[v] = colour
        return v

    tables = [(0, 0.151), (0.159, 0.036), (0.193, 0), (0.145, -0.05),
              (0, -0.169), (-0.145, -0.05), (-0.193, 0), (-0.159, 0.036)]
    outline = [(0, 0.234), (0.157, 0.127), (0.269, 0), (0.154, -0.143),
               (0, -0.267), (-0.154, -0.143), (-0.269, 0), (-0.157, 0.127)]
    girdles = []
    for side in (-1, 1):
        hub = point(0, side * HEAD_D, -0.036, (0.31, 0.835, 0.985))
        table = [point(x, side * HEAD_D, z, (0.19, 0.48, 0.94) if z > 0 else (0.64, 0.98, 1))
                 for x, z in tables]
        rim = [point(x * 1.026, side * (HEAD_D - 0.002), z * 1.026, (0.36, 0.82, 1)) for x, z in tables]
        girdle = [point(x, side * 0.032, z, (0.021, 0.29, 1) if z > 0 else (0.062, 0.53, 1))
                  for x, z in outline]
        girdles.append(girdle)
        for i in range(8):
            j = (i + 1) % 8
            faces.append(([hub, table[i], table[j]], "M_Gem"))
            faces.append(([table[i], table[j], rim[j], rim[i]], "M_Ice"))
            a, b = (i, j) if i % 2 == 0 else (j, i)
            upper = i in (0, 1, 6, 7)
            inner = "M_Sky" if upper else "M_Blue"
            outer = ("M_Sky" if a == 0 else "M_Blue") if upper else "M_Deep"
            if a == 0:
                # A slim piece of sky reflected along the sloping upper cut.
                mid = rim[b].co.lerp(girdle[b].co, 0.38).lerp(rim[a].co, 0.14) - HEAD_C
                flash = point(*mid, (0.98, 1, 1))
                faces.append(([rim[a], rim[b], flash], "M_Ice"))
                faces.append(([rim[a], flash, girdle[b]], "M_Sky"))
                faces.append(([flash, rim[b], girdle[b]], "M_Sky"))
            else:
                faces.append(([rim[a], rim[b], girdle[b]], inner))
            faces.append(([rim[a], girdle[b], girdle[a]], outer))
    front, back = girdles
    for i in range(8):
        j = (i + 1) % 8
        faces.append(([front[i], front[j], back[j], back[i]], "M_Blue" if i in (0, 1, 6, 7) else "M_Sky"))
    stone = cut_stone("Diamond", bm, faces, colours, mats, "Diamond head")
    return stone, k.body_bvh(stone)


def crystal(mats, centre, size, label):
    """A pointed crown and two shorter, rounder stones with a bright upper cut."""
    bm = bmesh.new()
    faces, colours = [], {}

    def point(x, y, z):
        v = bm.verts.new(centre + Vector((x * size[0], y * size[1], z * size[2])))
        colours[v] = (1, 1, 1) if z >= -0.1 else (0.12, 0.25, 0.4)
        return v

    top, base = point(0, 0, 1), point(0, 0, -1)
    rings = []
    levels = [(-0.08, 1)] if size[2] > 0.08 else [(0.68, 0.72), (0, 1), (-0.68, 0.72)]
    for z, radius in levels:
        rings.append([point(radius * math.sin(i * math.pi / 4), -radius * math.cos(i * math.pi / 4), z)
                      for i in range(8)])
    for i in range(8):
        j = (i + 1) % 8
        shine = ("M_Mint", "M_Teal", "M_Sea", "M_Teal")[i % 4]
        shade = "M_Teal" if i % 4 in (0, 1) else "M_Sea"
        faces.append(([top, rings[0][i], rings[0][j]], shine))
        for row, lower in zip(rings, rings[1:]):
            faces.append(([row[i], row[j], lower[j]], shine))
            faces.append(([row[i], lower[i], lower[j]], shade))
        faces.append(([base, rings[-1][i], rings[-1][j]], shade))
    return cut_stone(label, bm, faces, colours, mats, label)


def smile(mats):
    """A single inset of ink, burgundy and coral, wide at the corners, round at the chin."""
    bm = bmesh.new()
    paint, strips = {}, []
    ink = (0.004, 0.0004, 0.001)
    throat = (0.131, 0.011, 0.005)
    tongue = (0.76, 0.096, 0.058)

    def point(x, z, lift, colour):
        v = bm.verts.new(HEAD_C + Vector((x, -HEAD_D - lift, z)))
        paint[v] = colour
        return v

    for i in range(33):
        u = (i - 16) / 16
        x = 0.048 * u
        high = -0.043 + 0.003 * u ** 2
        low = -0.105 + 0.061 * abs(u) ** 1.55
        border = min(0.29, 0.0047 / (high - low))
        arc = max(border + 0.05, 0.64 - u ** 2)
        inside = throat if abs(u) < 0.94 else ink
        coral = tongue if abs(u) < 0.65 else inside
        rows = [(0, ink), (border, ink), (border + 0.025, coral),
                (arc, coral), (arc + 0.025, inside),
                (0.97 - border, inside), (1 - border, ink), (1, ink)]
        line = [point(x, low + a * (high - low), 0.004, c) for a, c in rows]
        strips.append(line + [point(x, high, -0.006, ink), point(x, low, -0.006, ink)])
    for a, b in zip(strips, strips[1:]):
        for i in range(len(a)):
            bm.faces.new((a[i - 1], a[i], b[i], b[i - 1]))
    # Fan each end from the back so no triangle has all three points on the lip.
    for end in (strips[0], strips[-1]):
        for a, b in zip(end[:8], end[1:9]):
            bm.faces.new((end[-1], a, b))
    return k.part("Smile", bm, mats["M_Mouth"], colours=paint, label="Mouth", facing=Vector((0, -1, 0)))


def tuft(root, tip, width, flat, mats, label, fullness=0.69):
    """Broad swept locks with a cool highlight along the ridge."""
    span = Vector(tip) - Vector(root)
    bm = t6.hair_lock(root, span, span.length, width, thin=0.71, droop=0.11, flat=flat,
                      fullness=fullness, steps=6, sides=8)
    paint = {}
    # Tuck the root into the coat, lifting the middle away in a soft arc.
    for i, v in enumerate(bm.verts):
        t = (i // 8) / 6
        axis = Vector(root) + span * t - Vector((0, 0, 0.11 * span.length * t ** 2))
        v.co = axis.lerp(v.co, 0.23 + 0.77 * k.smoothstep(0, 0.39, t))
        arc = math.sin(t * math.pi)
        v.co += Vector(flat) * arc * (0.029 if label == "Collar" else 0.006)
        light = arc * (0.82 + 0.18 * math.cos(i * math.pi / 2))
        paint[v] = (0.22 + 0.59 * light, 0.24 + 0.72 * light, 0.26 + 0.71 * light)
    lock = k.part(label, bm, mats["M_Fur"], smooth=True, colours=paint, label=label)
    if label == "Collar":
        # Light the ruff as one soft mass. A rim on every lock reads as stacked plates.
        mesh = lock.data
        normals = []
        for v in mesh.vertices:
            facing = Vector(flat) * (1 if v.normal.dot(flat) >= 0 else -1)
            normals.append(v.normal.lerp(facing, 0.43).normalized())
        mesh.normals_split_custom_set_from_vertices(normals)
    return lock


def build_parts(mats: dict) -> tuple:
    head, hbvh = diamond(mats)
    head_parts = [head, smile(mats), crystal(mats, Vector((0, -0.028, 1.035)), (0.063, 0.055, 0.105), "Crest")]
    fur, toes = [], []
    for s in (1, -1):
        eyes = k.cartoon_eye(hbvh, HEAD_C, (s * 0.103, -HEAD_D, -0.016), mats, s,
                             size=(0.027, 0.032), lid_width=0.0022, segs=28)
        # Enlarge the upper reflection, keeping its UVs aligned with the blink.
        lens = eyes[1].data
        centre = lens.vertices[0].co.copy()
        offsets = []
        for v in lens.vertices:
            shift = (v.co - centre) * 0.48
            shift.y = 0
            v.co += shift
            offsets.append(shift)
        for loop in lens.loops:
            delta = offsets[loop.vertex_index]
            uv = lens.uv_layers.active.data[loop.index].uv
            uv.x += s * delta.x
            uv.y += delta.z
        head_parts += eyes
        head_parts.append(crystal(mats, Vector((s * 0.278, -0.028, HEAD_C.z)),
                                  (0.049, 0.043, 0.046), f"{k.side(s)} knob"))
        for front in (-1, 1):
            for i, (x, z) in enumerate([(0.105, 0.984), (0.094, 1.044), (0.04, 1.029), (0.054, 0.926)]):
                root = (s * (0.021 - 0.006 * i), -0.028 + front * (0.016 + 0.007 * i), 0.954 + i * 0.001)
                tip = (s * x, -0.028 + front * (0.052 + 0.015 * i), z)
                head_parts.append(tuft(root, tip, 0.066, (0, front, 0), mats, "Top fur"))
            # Shoulder ruffs curl down over the arms, leaving the mint chest open.
            for i, (x, y, z, width) in enumerate([(0.206, 0.064, 0.599, 0.068), (0.272, 0.106, 0.55, 0.09),
                                                 (0.252, 0.143, 0.49, 0.073), (0.195, 0.166, 0.456, 0.087)]):
                root = (s * (0.071 + 0.006 * i), front * (0.028 + 0.026 * i), 0.537 - 0.008 * i)
                tip = (s * x, front * y, z)
                fur.append(tuft(root, tip, width, (0, front, 0), mats, "Collar", 0.5))
        for x, z in [(0.183, 0.366), (0.165, 0.293)]:
            fur.append(tuft((s * x, -0.084, z), (s * (x + 0.055), -0.117, z - 0.048),
                            0.072, (0, -1, 0), mats, "Side fur", 0.95))
        for t in (-1, 0, 1):
            centre = Vector((s * (0.125 + 0.037 * t), -0.097 + 0.017 * abs(t), 0.031))
            toes.append(k.ellipsoid(centre, Vector((0.035, 0.05, 0.029)), (14, 7)))
    feet = k.part("Toes", t6.join_bms(toes), mats["M_Toe"], smooth=True, label="Toes")
    return head_parts, fur, [feet]


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0, 0.2), (0, 0, 0.32), (0, 0, 0.46), (0, 0, 0.53), (0, 0, 0.56), (0, 0, 0.92)]
SPECS, LEGS = k.biped_bones(SPINE, ARM, LEG)
GROUND = 0.04
FLOOR = 0.02


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 60


def idle_pose(t: float) -> tuple:
    """A bouncy bob, the diamond rocking side to side, the arms swaying a beat late."""
    w = 2 * math.pi * t
    b = math.sin(2 * w)
    rot = {
        "spine": (1.5 * b, 0, 0),
        "chest": (-1.0 * b, 0, 2.0 * math.sin(w)),
        "head": (2.0 * math.sin(2 * w + 0.8), 3.0 * math.sin(w - 0.3), 7.0 * math.sin(w + 0.4)),
        "upperarm.L": (4 * math.sin(w - 0.8), 0, 6 * math.sin(2 * w - 1.0)),
        "upperarm.R": (-4 * math.sin(w - 0.8), 0, -6 * math.sin(2 * w - 1.3)),
        "forearm.L": (0, 0, 6 * math.sin(2 * w - 1.6)), "forearm.R": (0, 0, -6 * math.sin(2 * w - 1.9)),
    }
    loc = {"hips": (0, 0, -0.008 * (1 - math.cos(2 * w)) / 2)}
    return rot, loc, {"spine": 1.0 + 0.015 * b}


ATTACK_FRAMES = 39
ATTACK_KEYS = [  # Rush into a headbutt: lean back, wind up, pitch forward and butt, overshoot, bounce back
    (0, {}, {}, {}),
    (9, {"spine": (-8, 0, 0), "chest": (-6, 0, 0), "head": (-14, 0, 0), "upperarm.L": (0, 0, 25), "upperarm.R": (0, 0, -25),
         "forearm.L": (0, 0, 20), "forearm.R": (0, 0, -20)},
     {"hips": (0, 0.025, -0.025)}, {"spine": 0.94}),
    (14, {"spine": (14, 0, 0), "chest": (10, 0, 0), "head": (28, 0, 0), "upperarm.L": (25, 0, -30), "upperarm.R": (25, 0, 30)},
     {"hips": (0, -0.04, -0.012)}, {"spine": 1.06}),
    (17, {"spine": (17, 0, 0), "chest": (12, 0, 0), "head": (34, 0, 0), "upperarm.L": (30, 0, -36), "upperarm.R": (30, 0, 36)},
     {"hips": (0, -0.045, -0.018)}, {"spine": 1.02}),
    (23, {"spine": (-4, 0, 0), "chest": (-3, 0, 0), "head": (-8, 0, 0), "upperarm.L": (-6, 0, 8), "upperarm.R": (-6, 0, -8)},
     {"hips": (0, -0.01, -0.006)}, {"spine": 0.98}),
    (30, {"spine": (1.5, 0, 0), "head": (3, 0, 0)}, {"hips": (0, 0, 0.0)}, {}),
    (39, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"spine": (-10, 0, 4), "chest": (-6, 0, 0), "head": (-16, 0, -10), "upperarm.L": (0, 0, 30), "upperarm.R": (0, 0, -30)},
     {"hips": (0, 0.03, -0.02)}, {"spine": 0.94}),
    (8, {"spine": (3, 0, -2), "head": (6, 0, 6)}, {"hips": (0, 0.012, -0.006)}, {}),
    (14, {"spine": (-1, 0, 1), "head": (-2, 0, -3)}, {"hips": (0, 0.003, 0)}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 21


def walk_pose(t: float) -> tuple:
    """Quick little steps, the arms pumping, the diamond bobbing a beat after each step."""
    rot, loc, scale = k.biped_walk(t, swing=24, fold=40, bob=0.012, sink=0.014, arm_swing=0, sway=0.015)
    w = 2 * math.pi * t
    rot["upperarm.L"] = (22 * math.sin(w), 0, 0)
    rot["upperarm.R"] = (-22 * math.sin(w), 0, 0)
    rot["head"] = (3 * math.cos(2 * w - 1.0), 0, 4 * math.sin(w - 0.5))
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
    body = k.soft_body("DiamondHead", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.84, ao=0.48, top=0.06, rich=0.54)
    head_parts, fur, toes = build_parts(mats)
    rig = k.build_rig("DiamondHead", SPECS)
    k.skin_body(body, rig)
    # Each lock follows its own root, so a swinging arm cannot pinch the tips.
    k.attach_parts(body, {"head": head_parts, "body": fur, "skin": toes})
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, head_parts + fur + toes)


main()
