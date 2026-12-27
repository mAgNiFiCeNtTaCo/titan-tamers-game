"""Builds Magmite (the little lava blob, Magmaw's first stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_magmite.py -- \
      --out assets/titans/magmite.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py; the recipe is docs/titan-bar.md.

From the card: a warm, glossy, egg-shaped blob of orange lava on two stubby feet, its arms melting
into drips that hang off them, big shiny amber eyes and a wide happy open smile, little bright
bubbles of hotter lava in its skin. About 0.76 m tall (Magmaw, its next stage, is 1.53 m, 1.76 m with its fist raised);
front faces -Y. Painted gold reflections on the dome and arms, with hotter bubbles and glowing drip ends.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (2 s: a wobbly
breathing squash, the arms and drips swaying a beat late), `attack` (1.4 s: it squashes back, then
lunges up and forward in a stretch, overshoots and wobbles back), `hit` (0.8 s: a big squash and
jiggle) and `walk` (0.8 s: a waddle, swaying from foot to foot).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)

TITAN_ID = "magmite"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((0.55, 0.19, 0.001), 0.3, 0.0, 0.0),
    "M_Pupil": ((0.14, 0.016, 0.002), 0.3, 0.0, 0.0),
    k.EYE_MATERIAL: ((1.0, 1.0, 1.0), 0.85, 0.0, 0.0),
    "M_Dark": ((0.014, 0.001, 0.004), 0.8, 0.0, 0.0),
    "M_Mouth": ((1.0, 1.0, 1.0), 0.92, 0.0, 0.0),
}
LAVA_LOW = Vector((0.20, 0.0005, 0.006))
LAVA = Vector((0.34, 0.017, 0.0))
LAVA_TOP = Vector((0.46, 0.118, 0.0))
GOLD = (0.86, 0.49, 0.004)

HEAD = Vector((0, -0.02, 0.54))
ARM = [(0.22, 0.0, 0.42), (0.33, -0.01, 0.47), (0.42, -0.01, 0.5), (0.48, -0.01, 0.46)]  # shoulder, elbow, wrist, tip (+X)
LEG = [(0.11, 0.0, 0.16), (0.115, -0.005, 0.1), (0.115, 0.0, 0.045), (0.115, -0.09, 0.02)]  # hip, knee, ankle, toe
# The span rises from the belly into a rounded wave. Stagger the hanging lobes in depth too.
WAVE = [((0.226, 0, 0.37), 0.081), ((0.341, -0.01, 0.376), 0.065),
        ((0.425, -0.025, 0.427), 0.076), ((0.485, -0.047, 0.51), 0.068)]
DRIPS = [((0.365, -0.022, 0.36), 0.112, 0.022),
         ((0.438, -0.069, 0.419), 0.231, 0.029),
         ((0.522, -0.017, 0.486), 0.217, 0.024)]
TRI_BUDGET_BODY = 13500
VOXEL = 0.005
RELAX = 14


def drip_path(top, length: float, r: float, s: int) -> list:
    """A wide web curving in to a waist, then swelling gently into a heavy drop."""
    root = k.mirror(top, s)
    return [(tuple(root + Vector((s * dx, 0, -t * length))), r * width)
            for t, dx, width in [(0, 0, 1.52), (0.48, 0.003, 0.94), (0.8, 0.006, 0.8), (1, 0.006, 1.02)]]


def body_blobs() -> list:
    blobs = k.labelled("Body", [((0, 0, 0.36), (0.293, 0.245, 0.309)),
                                ((0, 0, 0.252), (0.274, 0.221, 0.175))])
    blobs += k.labelled("Head", [((0, -0.018, 0.548), (0.249, 0.217, 0.199))])
    for s in (1, -1):
        wave = [(tuple(k.mirror(p, s)), r) for p, r in WAVE]
        blobs += k.labelled(f"{k.side(s)} arm", k.path_chain(wave), "Arms")
        for top, length, r in DRIPS:
            blobs += k.labelled(f"{k.side(s)} drips", k.path_chain(drip_path(top, length, r, s), steps=3), "Drips")
        blobs += k.labelled(f"{k.side(s)} foot", [((0.145 * s, -0.047, 0.055), (0.087, 0.099, 0.069))], "Feet")
        blobs += k.labelled(f"{k.side(s)} leg", k.chain((0.145 * s, 0, 0.15), (0.145 * s, 0, 0.06), 0.075, 0.065, 2), "Legs")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    # The gold pools round the face and on top of the raised arms.
    arm = k.smoothstep(0.27, 0.36, abs(co.x))
    face = k.smoothstep(-0.08, -0.22, co.y) * k.smoothstep(0.275, 0.06, abs(co.x))
    warmth = k.smoothstep(0.58, 0.76, co.z) * (0.18 + 0.82 * max(0, n.z))
    warmth += face * k.smoothstep(0.19, 0.44, co.z)
    warmth += arm * 0.8 * k.smoothstep(0.1, 0.86, n.z)
    return tuple(LAVA.lerp(LAVA_TOP, min(warmth, 1.0)))


def masks(co: Vector, n: Vector) -> tuple:
    """Cooling edge, space for bubbles and drop tips. Let the red rise up the flanks."""
    x, y, z = co
    angle = math.atan2(x, -y)
    wave = 0.017 * math.sin(7 * angle) + 0.012 * math.sin(13 * angle + 1.5)
    level = 0.17 + 0.13 * math.sin(angle) ** 2 + wave
    level += 0.12 * k.smoothstep(0.28, 0.48, abs(x))
    cool = k.smoothstep(level + 0.08, level - 0.08, z)
    bubbles = k.smoothstep(0.05, 0.13, z) * k.smoothstep(0.48, 0.32, z)
    if y < 0:
        bubbles *= max(k.smoothstep(0.28, 0.17, z), k.smoothstep(0.20, 0.29, abs(x)))
    drop = 0.0
    for top, length, r in DRIPS:
        end = Vector((top[0] + 0.006, top[1], top[2] - length))
        drop = max(drop, k.smoothstep(2.6 * r, 0.65 * r, (Vector((abs(x), y, z)) - end).length))
    return cool, bubbles, drop


def shade(sh: k.Shader) -> None:
    sh.tint(sh.masks[0], LAVA_LOW, 0.55)
    sh.tint(sh.edge(0, 0.15), LAVA_LOW, 0.75)
    sh.noise(1.0, size=0.16, amount=0.1, stretch=(1, 1, 0.6))
    sh.noise(1.0, size=0.046, amount=0.04, depth=0.00035)
    # A hotter layer just below the crown, visible even from behind.
    crown = sh.ramp(sh.comp(2), 0.692, 0.757)
    sh.tint(crown, (0.66, 0.255, 0.0))
    sh.add_glow(crown, (0.83, 0.25, 0.0))
    heart = sh.oval((0, 0, 0.43), (0, -1, 0), (0.256, 0.232), soft=0.88)
    sh.tint(heart, (0.62, 0.147, 0.0), 0.68)
    sh.add_glow(heart, (0.55, 0.079, 0.0))
    # Soft, elongated bubbles under the surface. Only the hot cores add light.
    sh.spots(sh.masks[1], 0.105, 0.238, (0.56, 0.077, 0.001), amount=0.82,
             seed_scale=(1.22, 1.22, 0.88), bump=0.00045)
    sh.tint(sh.masks[2], (0.45, 0.05, 0.0))
    sh.add_glow(sh.masks[2], (0.66, 0.027, 0.0))
    for x, z, w, h, turn in [(-0.194, 0.30, 0.016, 0.031, 22), (-0.15, 0.34, 0.011, 0.017, 24),
                             (0.18, 0.298, 0.019, 0.03, -35), (0.123, 0.265, 0.01, 0.014, -32)]:
        spot = sh.oval((x, 0, z), (0, -1, 0), (w, h), turn=turn, soft=0.3)
        sh.tint(spot, (0.56, 0.126, 0.0))
        sh.add_glow(spot, (0.55, 0.062, 0.001))
    # A broad reflection and a smaller fleck on the dome and each crest.
    for x, z, w, h, turn in [(-0.091, 0.695, 0.063, 0.026, 23), (-0.011, 0.712, 0.016, 0.012, 0),
                             (-0.47, 0.537, 0.033, 0.012, -36), (-0.401, 0.46, 0.013, 0.008, -33),
                             (0.48, 0.54, 0.034, 0.014, 36), (0.41, 0.46, 0.014, 0.008, 35)]:
        shine = sh.oval((x, 0, z), (0, -1, 0), (w, h), turn=turn, soft=0.24)
        sh.tint(shine, GOLD)
        sh.add_glow(shine, GOLD)
    for s in (-1, 1):
        # A curved reflection follows the upswept arm.
        arc = sh.oval((0.46 * s, 0, 0.484), (0, -1, 0), (0.023, 0.086), turn=-39 * s, soft=0.4, bend=-0.52 * s)
        sh.tint(arc, (0.72, 0.112, 0.0), 0.52)
        # A small glint inside the round end of the long drip and a streak on each foot.
        sh.tint(sh.oval((0.444 * s - 0.009, 0, 0.188), (0, -1, 0), (0.008, 0.014)), GOLD)
        sh.tint(sh.oval((0.163 * s, 0, 0.054), (0, -1, 0), (0.012, 0.023), turn=-39 * s), (0.6, 0.039, 0.0))


# ---- 3. hard parts ---------------------------------------------------------------------------
def smile(bvh, mat):
    """One curved, closed patch. Its rows follow the lip and the upper edge of the tongue."""
    bm = bmesh.new()
    colours = {}
    ink = (0.006, 0.0005, 0.002)
    throat = (0.105, 0.004, 0.022)
    coral = (0.62, 0.044, 0.024)

    def point(x, z, lift, colour):
        p, _ = k.surface(bvh, (x, 0, z), (0, -1, 0))
        v = bm.verts.new(p - Vector((0, lift, 0)))
        colours[v] = colour
        return v

    # The upper lip dips in the middle. Round both corners back into a deep lower arc.
    strips = []
    for i in range(41):
        t = math.radians(-87 + 174 * i / 40)
        u, h = math.sin(t), math.cos(t)
        x = 0.089 * u
        lower = 0.455 - 0.073 * h
        upper = 0.455 + 0.008 * h + 0.048 * h * u * u
        rim = min(0.28, 0.011 / (upper - lower))
        tongue = 0.58 - 1.01 * (u - 0.24) ** 2
        edge = max(rim + 0.05, tongue)
        inside = ink if abs(u) > 0.91 else throat
        pink = coral if tongue > rim else inside
        rows = [(0, ink), (rim, ink), (rim + 0.025, pink), (edge, pink),
                (edge + 0.032, inside), (0.98 - rim, inside), (1 - rim, ink), (1, ink)]
        front = [point(x, lower + a * (upper - lower), 0.003 + 0.003 * h, c) for a, c in rows]
        strips.append(front + [point(x, upper, -0.009, ink), point(x, lower, -0.009, ink)])
    for a, b in zip(strips, strips[1:]):
        for i in range(len(a)):
            bm.faces.new((a[i - 1], a[i], b[i], b[i - 1]))
    bm.faces.new(strips[0])
    bm.faces.new(strips[-1][::-1])
    return k.part("Smile", bm, mat, smooth=True, colours=colours, label="Mouth", facing=Vector((0, -1, 0)))


def build_face(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = [smile(bvh, mats["M_Mouth"])]
    for s in (1, -1):
        direction = (0.65 * s, -1, 0.106)
        eyes = k.cartoon_eye(bvh, HEAD, direction, mats, s, size=(0.077, 0.077), lid_width=0.008)
        # Reflected lava lights up the lower half of the iris and pupil together.
        centre, _ = k.surface(bvh, HEAD, direction)
        eye = eyes[0].data
        paint = eye.color_attributes[k.PART_PAINT].data
        for v in eye.vertices:
            c = Vector(paint[v.index].color[:3])
            if c.x > 0.02:
                light = k.smoothstep(0.033, -0.056, v.co.z - centre.z)
                amber = Vector((1.0, 0.65 * light, 0.002))
                paint[v.index].color = (*c.lerp(amber, light * 0.86), 1)
        parts += eyes
    return parts


def skin_lava(body) -> None:
    """Blend the bend over the whole belly. Heat weights alone pull the face under the
    skin, and tie the hanging drops to nearby legs. Keep the kit's foot weights at the soles."""
    for v in body.data.vertices:
        x, y, z = v.co
        side = "L" if x > 0 else "R"
        x = abs(x)
        blend = k.smoothstep(0.005, 0.18, z)
        if blend == 0:
            continue
        # The front reaches the head bone just below the lip. The back bends more gradually.
        f = k.smoothstep(0.0, -0.20, y)
        h = min(1.0, max(0.0, (z - 0.09) / (0.48 - 0.21 * f)))
        arm = k.smoothstep(0.24, 0.355, x)
        # The whole bulb swings together. Across its narrow neck the normal arm
        # weights would pull one side in more than the other, pinching it flat.
        reach = x
        if x > 0.4:
            top, length, _ = DRIPS[1 if x < 0.485 else 2]
            hang = k.smoothstep(top[2] - length + 0.115, top[2] - length + 0.014, z)
            reach += (top[0] + 0.006 - x) * hang
        shoulder = arm * k.smoothstep(0.315, 0.54, reach) * 0.68
        fore = k.smoothstep(0.375, 0.47, reach)
        hand = k.smoothstep(0.47, 0.55, reach)
        weights = {
            "hips": (1 - arm) * (1 - h) ** 2,
            "spine": (1 - arm) * 2 * h * (1 - h),
            "head": (1 - arm) * h ** 2,
            "chest": arm - shoulder,
            "upperarm." + side: shoulder * (1 - fore),
            "forearm." + side: shoulder * fore * (1 - hand),
            "hand." + side: shoulder * hand,
        }
        for g in v.groups:
            g.weight *= 1.0 - blend
        for bone, value in weights.items():
            if value:
                body.vertex_groups[bone].add([v.index], value * blend, "ADD")


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0, 0.16), (0, 0, 0.28), (0, 0, 0.40), (0, 0, 0.50), (0, 0, 0.52), (0, 0, 0.70)]
SPECS, LEGS = k.biped_bones(SPINE, ARM, LEG)
GROUND = 0.04
FLOOR = 0.02


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 60


def idle_pose(t: float) -> tuple:
    """A wobbly breathing squash (fuller as it sinks), the top swaying, the arms and drips lagging."""
    w = 2 * math.pi * t
    b = math.sin(w)
    rot = {
        "spine": (1.5 * math.sin(w + 0.5), 2.5 * math.sin(w), 0),
        "chest": (-2.0 * math.sin(w + 1.0), -3.0 * math.sin(w - 0.6), 2.0 * math.sin(w)),
        "head": (2.0 * math.sin(2 * w + 1.4), 3.0 * math.sin(w - 1.2), 3.0 * math.sin(w + 0.3)),
        "upperarm.L": (4 * math.sin(w - 0.8), 6 * math.sin(2 * w - 1.0), 0), "upperarm.R": (4 * math.sin(w - 0.9), -6 * math.sin(2 * w - 1.2), 0),
        "forearm.L": (0, 8 * math.sin(2 * w - 1.6), 0), "forearm.R": (0, -8 * math.sin(2 * w - 1.8), 0),
        "hand.L": (0, 10 * math.sin(2 * w - 2.3), 0), "hand.R": (0, -10 * math.sin(2 * w - 2.5), 0),
    }
    loc = {"hips": (0, 0, -0.006 * (1 - math.cos(w)) / 2)}
    return rot, loc, {"spine": 1.0 + 0.02 * b, "chest": 1.0 - 0.012 * b}


ATTACK_FRAMES = 42
ATTACK_KEYS = [  # squash back, stretch up and forward, overshoot, wobble home
    (0, {}, {}, {}),
    (10, {"spine": (-8, 0, 0), "chest": (-6, 0, 0), "head": (-4, 0, 0), "upperarm.L": (0, 18, 25), "upperarm.R": (0, -18, -25)},
     {"hips": (0, 0.012, -0.03)}, {"spine": 0.92, "chest": 0.95}),
    (15, {"spine": (16, 0, 0), "chest": (12, 0, 0), "head": (8, 0, 0), "upperarm.L": (-40, -10, -20), "upperarm.R": (-40, 10, 20),
          "forearm.L": (-10, 0, 0), "forearm.R": (-10, 0, 0)},
     {"hips": (0, -0.018, -0.008)}, {"spine": 1.1, "chest": 1.06}),
    (19, {"spine": (20, 0, 0), "chest": (14, 0, 0), "head": (6, 0, 0), "upperarm.L": (-50, -12, -24), "upperarm.R": (-50, 12, 24),
          "hand.L": (-20, 0, 0), "hand.R": (-20, 0, 0)},
     {"hips": (0, -0.02, -0.01)}, {"spine": 1.08, "chest": 1.04}),
    (26, {"spine": (-4, 0, 0), "chest": (-3, 0, 0), "head": (-3, 0, 0), "upperarm.L": (6, 4, 6), "upperarm.R": (6, -4, -6),
          "hand.L": (12, 0, 0), "hand.R": (12, 0, 0)},
     {"hips": (0, -0.005, -0.012)}, {"spine": 0.96}),
    (33, {"spine": (2, 0, 0), "chest": (1, 0, 0), "hand.L": (-5, 0, 0), "hand.R": (-5, 0, 0)}, {"hips": (0, 0, 0.004)}, {"spine": 1.02}),
    (42, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"spine": (-10, 0, 4), "chest": (-8, 0, 0), "head": (-8, 0, -6), "upperarm.L": (0, 25, 0), "upperarm.R": (0, -25, 0)},
     {"hips": (0, 0.02, -0.025)}, {"spine": 0.9, "chest": 0.94}),
    (8, {"spine": (4, 0, -2), "chest": (3, 0, 0), "head": (3, 0, 2)}, {"hips": (0, 0.01, -0.004)}, {"spine": 1.06}),
    (14, {"spine": (-2, 0, 1), "chest": (-1, 0, 0)}, {"hips": (0, 0.003, -0.006)}, {"spine": 0.98}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 24


def walk_pose(t: float) -> tuple:
    """A waddle: short steps, the whole blob swaying over the standing foot and wobbling."""
    rot, loc, scale = k.biped_walk(t, swing=14, fold=30, bob=0.008, sink=0.012, arm_swing=10, sway=0.022)
    w = 2 * math.pi * t
    rot["spine"] = (rot["spine"][0], 6 * math.sin(w), rot["spine"][2])
    rot["chest"] = (rot["chest"][0], -3 * math.sin(w - 0.6), rot["chest"][2])
    scale["spine"] = 1.0 + 0.015 * math.cos(2 * w)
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
    body = k.soft_body("Magmite", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.84, ao=0.42, top=0.06, rich=0.32, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.18)
    face = build_face(body, mats)
    rig = k.build_rig("Magmite", SPECS)
    k.skin_body(body, rig)
    skin_lava(body)
    k.attach_parts(body, {"head": face})
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, face)


main()
