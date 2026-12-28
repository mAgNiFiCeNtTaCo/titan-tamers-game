"""Builds Hackeen (the silver one-eyed sky serpent with green arms and a green crest, from a drawing)
in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_hackeen.py -- \
      --out assets/titans/hackeen.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the parts it shares with six others in titans6_kit.py; the recipe
is docs/titan-bar.md.

From a drawing and the card: a slim, silver-grey creature that flies. A round bean of a head with ONE big green eye
and a green smile; two forked, curling green fans and a swept crown. A short neck and a
pearl chest with a single lime-centred diamond. Two green arms, a green ring at each wrist, and
small grey three-fingered hands: its left one raised high, its right one low and out. No legs: below
the waist its body runs on into a long serpent tail curving down and round in an S, green ovals with
light green middles along it, ending in a green fin of spikes pointing up. Its crest tops out at 1.46 m,
its lowest curve 0.17 m off the ground; front faces -Y.

Moves with weight, sampled on every frame: `idle` (3 s: hovering, bobbing slowly, the tail rippling
down its length, the hands paddling), `attack` (1.5 s: Hack: it pulls back, both hands drawn in, then
darts forward thrusting both hands out at the foe, the tail lashing, and floats back), `hit` (0.8 s:
knocked back and up, the tail flung) and `walk` (1.2 s: it swims through the air, leaning into it, the
tail swinging side to side in an S).
"""

import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import titans6_kit as t6  # noqa: E402

TITAN_ID = "hackeen"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((0.001, 0.37, 0.225), 0.4, 0.0, 0.0),
    "M_Pupil": ((0.001, 0.063, 0.065), 0.5, 0.0, 0.0),
    "M_Dark": ((0.001, 0.004, 0.008), 0.8, 0.0, 0.0),
    "M_Green": ((0.0001, 0.135, 0.03), 0.64, 0.0, 0.02),
    "M_Painted": ((1.0, 1.0, 1.0), 0.65, 0.0, 0.0),
    "M_Jade": ((0.001, 0.28, 0.046), 0.44, 0.0, 0.18),
    "M_Grey": ((0.32, 0.28, 0.26), 0.6, 0.0, 0.0),
}
PEARL = Vector((0.38, 0.327, 0.287))
SILVER = Vector((0.165, 0.146, 0.14))
SHADOW = Vector((0.065, 0.054, 0.061))
GREEN = (0.0001, 0.145, 0.031)
LIME = (0.11, 0.56, 0.048)

HEAD = Vector((0, -0.065, 1.10))
ARM_L = [(0.061, 0, 0.866), (0.237, -0.035, 0.705), (0.392, -0.092, 0.867), (0.455, -0.11, 0.965)]
ARM_R = [(-0.145, 0, 0.82), (-0.333, -0.036, 0.546), (-0.429, -0.103, 0.661), (-0.481, -0.12, 0.77)]
# Two bends in the picture plane. The return also dives behind the first bend,
# so the two runs can pass close together in front view without fusing.
TAIL = [((-0.062, 0, 0.70), 0.09), ((0.002, 0.03, 0.535), 0.091),
        ((0.198, 0.067, 0.458), 0.087), ((0.413, 0.04, 0.543), 0.088),
        ((0.628, -0.014, 0.62), 0.099), ((0.65, 0.05, 0.441), 0.094),
        ((0.559, 0.186, 0.275), 0.083), ((0.802, 0.251, 0.411), 0.064),
        ((0.867, 0.238, 0.699), 0.046)]
TRI_BUDGET_BODY = 14200
VOXEL = 0.005
RELAX = 14


# ---- 1. the soft body ------------------------------------------------------------------------
def tail_curve() -> list:
    """Round the turns through the eight tail bones, keeping the twists even in profile."""
    points = [Vector(p) for p, _ in TAIL]
    tangents = [(points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]) * 0.5 for i in range(len(points))]
    tangents[4] = Vector((0.165, -0.012, -0.084))
    tangents[6] = Vector((-0.01, 0.18, -0.003))
    tangents[8] = Vector((-0.01, -0.075, 0.225))
    curve = []
    for i, (a, b) in enumerate(zip(points, points[1:])):
        for j in range(6):
            t = j / 6
            p = a.lerp(b, t * t * (3 - 2 * t)) + tangents[i] * (t * (1 - t)**2) - tangents[i + 1] * (t * t * (1 - t))
            curve.append((tuple(p), (1 - t) * TAIL[i][1] + t * TAIL[i + 1][1]))
    return curve + [TAIL[-1]]


def body_blobs() -> list:
    blobs = k.labelled("Head", [(tuple(HEAD), (0.182, 0.135, 0.146))])
    blobs += k.labelled("Neck", k.chain((-0.015, -0.04, 0.995), (-0.04, 0, 0.898), 0.068, 0.073, 3))
    blobs += k.labelled("Chest", [((-0.045, 0, 0.837), (0.134, 0.101, 0.138)),
                                  ((-0.06, 0, 0.753), (0.102, 0.092, 0.113))])
    blobs += k.labelled("Tail", [(p, (r, r, r)) for p, r in tail_curve()])
    for name, arm in (("Left", ARM_L), ("Right", ARM_R)):
        a, b, wrist, end = map(Vector, arm)
        blobs += k.labelled(name + " shoulder", [(tuple(a), (0.056, 0.068, 0.102), (0, 25, 0))], "Shoulders")
        blobs += k.labelled(name + " arm", k.chain(a, b, 0.033, 0.034, 10), "Arms")
        blobs += k.labelled(name + " arm", k.chain(b, wrist, 0.033, 0.026, 7)[1:], "Arms")
        blobs += k.labelled(name + " hand", k.chain(wrist, wrist.lerp(end, 0.61), 0.028, 0.035, 3)[1:], "Hands")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    # A pearl reflection across the face and the upper arc of each coil.
    light = -0.39 * n.x - 0.60 * n.y + 0.68 * n.z
    silver = SHADOW.lerp(SILVER, k.smoothstep(-0.65, 0.42, light))
    return tuple(silver.lerp(PEARL, k.smoothstep(0.46, 0.99, light)))


def masks(co: Vector, n: Vector) -> tuple:
    # Measure along the arms so the silver stops at the wrist on either side.
    a, b, wrist, end = map(Vector, ARM_L if co.x > 0 else ARM_R)
    ab = b - a
    nearest = a.lerp(b, max(0, min(1, (co - a).dot(ab) / ab.length_squared)))
    fore = wrist - b
    lower = b.lerp(wrist, max(0, min(1, (co - b).dot(fore) / fore.length_squared)))
    arm = k.smoothstep(0.082, 0.043, min((co - nearest).length, (co - lower).length))
    arm *= k.smoothstep(0.046, 0.10, (co - a).dot(ab.normalized()))
    if (co - lower).length < (co - nearest).length:
        arm *= k.smoothstep(0.027, -0.022, (co - wrist).dot((end - wrist).normalized()))
    return arm, k.smoothstep(0.1, 0.95, -0.79 * n.y + 0.6 * n.z), k.smoothstep(-0.02, -0.08, co.y)


# Centre, half-width, half-length and tilt of each lime window, in the front plane.
SPOTS = [(-0.108, 0.704, 0.035, 0.084, 5), (0.012, 0.66, 0.031, 0.071, 6),
         (0.015, 0.51, 0.041, 0.075, 36), (0.219, 0.473, 0.046, 0.08, -47),
         (0.521, 0.632, 0.052, 0.104, -42), (0.659, 0.499, 0.042, 0.09, -26),
         (0.578, 0.329, 0.04, 0.084, -40), (0.86, 0.58, 0.028, 0.078, -4)]


def shade(sh: k.Shader) -> None:
    arm = sh.edge(0)
    sh.tint(arm, (0.0001, 0.067, 0.017))
    sh.tint(sh.math("MULTIPLY", arm, sh.masks[1]), (0.0001, 0.194, 0.037))
    # Evaluate the diamond and ovals at bake resolution. A vertex mask loses
    # their thin bright centres as the tail tapers.
    x = sh.math("ABSOLUTE", sh.math("ADD", sh.comp(0), 0.045))
    z = sh.math("ABSOLUTE", sh.math("SUBTRACT", sh.comp(2), 0.863))
    d = sh.math("ADD", sh.math("DIVIDE", x, 0.056), sh.math("DIVIDE", z, 0.096))
    rim = sh.math("MULTIPLY", sh.masks[2], sh.ramp(d, 1.06, 0.97))
    centre = sh.math("MULTIPLY", sh.masks[2], sh.ramp(d, 0.61, 0.54))
    for cx, cz, w, h, angle in SPOTS:
        for side in (-1, 1):
            outer = sh.oval((cx, 0, cz), (0, side, 0), (w, h), turn=-angle * side, soft=0.14)
            inner = sh.oval((cx, 0, cz), (0, side, 0), (w * 0.58, h * 0.58), turn=-angle * side, soft=0.11)
            rim = sh.math("MAXIMUM", rim, outer)
            centre = sh.math("MAXIMUM", centre, inner)
    sh.tint(rim, GREEN)
    sh.tint(centre, LIME)
    sh.add_height(rim, 0.00035)
    sh.add_height(centre, 0.00048)
    sh.add_glow(centre, (0.14, 0.58, 0.047))
    sh.noise(1.0, size=0.105, amount=0.10)
    sh.noise(1.0, size=0.027, amount=0.15, stretch=(1.0, 1.0, 0.41), depth=0.00039)


# ---- 3. hard parts ---------------------------------------------------------------------------
def plume(root, control, tip, width, mat, label):
    """A quadratic sweep, with a dark edge and a stripe of reflected lime along the curve."""
    root, control, tip = map(Vector, (root, control, tip))
    start = 2 * (control - root)
    steps, sides = 13, 14
    bm = t6.hair_lock(root, start, start.length, width, thin=0.56, curl=tip - root - start,
                      steps=steps, sides=sides, flat=Vector((0, 1, 0)), fullness=0.64)
    colours = {}
    base, flare = (0.34, 0.47) if label == "Tail fin" else (0.75, 0.34)
    for i, v in enumerate(bm.verts):
        t = (i // sides) / steps
        across = math.cos(math.tau * (i % sides) / sides)
        # Hide the cut end inside its socket and let the fin widen above the stalk.
        axis = root + start * t + (tip - root - start) * t**2
        v.co = axis.lerp(v.co, base + (1 - base) * k.smoothstep(0, flare, t))
        lit = k.smoothstep(1, 0.37, abs(across)) * k.smoothstep(-0.08, 0.38, t)
        c = Vector((0.001, 0.208, 0.116)).lerp(Vector((0.001, 0.434, 0.21)), lit)
        shine = k.smoothstep(0.32, 0, abs(across + 0.24)) * math.sin(math.pi * t)**2
        colours[v] = tuple(c.lerp(Vector((0.146, 0.905, 0.101)), shine))
    return k.part(label, bm, mat, smooth=True, colours=colours, label=label)


def face(bvh, mats):
    eye = k.cartoon_eye(bvh, HEAD, (0.36, -1, 0.25), mats, 1, size=(0.061, 0.063), lid_width=0.004)
    # Deep jade under the lid, a pool of turquoise below the pupil.
    iris = eye[0].data
    pigment = iris.color_attributes[k.PART_PAINT].data
    for v in iris.vertices:
        c = Vector(pigment[v.index].color[:3])
        if c.y > 0.05:
            lift = k.smoothstep(1.164, 1.096, v.co.z)
            pigment[v.index].color = (0.001, c.y * (0.34 + 0.60 * lift), c.y * (0.22 + 0.30 * lift), 1)
    # An asymmetric arc wrapping the cheek, with both corners rounded.
    line, radii = [], []
    for j in range(25):
        t = (j - 12) / 12
        x = 0.019 + 0.105 * t
        z = 1.033 + 0.047 * t * t - 0.009 * t
        p, _ = k.surface(bvh, (x, HEAD.y, z), (0, -1, 0))
        line.append(p)
        radii.append(0.0105 if abs(t) < 1 else 0.005)
    return eye + [k.part("Smile", k.tube(line, radii, 9), mats["M_Green"], smooth=True, label="Smile",
                         facing=Vector((0, -1, 0)))]


def hand(arm, mats):
    wrist, tip = map(Vector, arm[2:])
    d = (tip - wrist).normalized()
    across = d.cross(Vector((0, -1, 0))).normalized()
    front = (across.cross(d).normalized() + d * 0.39).normalized()
    palm = wrist.lerp(tip, 0.54)
    fingers = []
    for j in (-1, 0, 1):
        finger = (d + across * (0.32 * j)).normalized()
        base = palm + across * (0.02 * j)
        length = 0.127 - 0.018 * abs(j)
        pts = [base + finger * (length * t) + front * (0.009 * t * t) for t in (0, 0.36, 0.87, 0.95, 1)]
        fingers.append(k.tube(pts, [0.018, 0.015, 0.013, 0.011, 0.005], 10))
    parts = [k.part("Fingers", t6.join_bms(fingers), mats["M_Grey"], smooth=True, label="Fingers")]
    # Round bracelet with a recessed dark bezel and a green centre facing out.
    rot = k.frame_to(front, Vector()).to_3x3()
    for offset, half, material in [(0, (0.05, 0.054, 0.046), "M_Green"),
                                   (0.042, (0.025, 0.031, 0.012), "M_Dark"),
                                   (0.052, (0.016, 0.022, 0.009), "M_Jade")]:
        bm = k.ellipsoid(wrist + front * offset, Vector(half), (18, 10), rot)
        parts.append(k.part("Cuff", bm, mats[material], smooth=True, label="Wrist rings"))
    return parts


def build_parts(body, mats: dict) -> dict:
    head = face(k.body_bvh(body), mats)
    for s in (-1, 1):
        # The two long side plumes each curl back on themselves, with a shorter
        # fork in front. Offset their roots in depth so they overlap cleanly.
        tip = (0.362, 0.087, 1.35) if s > 0 else (-0.311, 0.087, 1.463)
        fork = (0.419 * s, 0, 1.264 if s > 0 else 1.382)
        head.append(plume((0.122 * s, -0.018, 1.096), (0.343 * s, 0.04, 1.038), tip, 0.158, mats["M_Painted"], "Crest"))
        head.append(plume((0.137 * s, -0.052, 1.086), (0.335 * s, -0.04, 1.074), fork, 0.112, mats["M_Painted"], "Crest"))
    for root, control, tip, width in [
        ((-0.071, -0.021, 1.173), (-0.13, -0.022, 1.28), (-0.142, 0.07, 1.392), 0.122),
        ((-0.027, -0.052, 1.202), (-0.025, -0.03, 1.341), (0.058, 0.037, 1.466), 0.135),
        ((0.024, 0.016, 1.19), (0.038, 0.06, 1.315), (0.111, 0.103, 1.393), 0.116),
        ((0.082, -0.019, 1.177), (0.123, -0.03, 1.361), (0.234, 0.036, 1.455), 0.144)]:
        head.append(plume(root, control, tip, width, mats["M_Painted"], "Crest"))
    fin = []
    for root, control, tip, width in [
        ((0.866, 0.241, 0.66), (0.869, 0.196, 0.93), (0.836, 0.282, 1.24), 0.129),
        ((0.853, 0.226, 0.691), (0.824, 0.148, 0.97), (0.696, 0.206, 1.12), 0.119),
        ((0.88, 0.246, 0.686), (0.93, 0.225, 0.91), (0.908, 0.315, 1.15), 0.108)]:
        fin.append(plume(root, control, tip, width, mats["M_Painted"], "Tail fin"))
    # Raised silver shoulders frame the single diamond.
    shoulders = []
    for x, z in [(0.065, 0.858), (-0.157, 0.84)]:
        axis = Vector((0.42, 0, 1))
        shell = k.ellipsoid(Vector((x, -0.026, z)), Vector((0.059, 0.079, 0.115)), (20, 12),
                            k.frame_to(axis, Vector()).to_3x3())
        low, high = Vector((0.24, 0.22, 0.244)), Vector((0.64, 0.607, 0.57))
        paint = {v: tuple(low.lerp(high, k.smoothstep(z - 0.12, z + 0.085, v.co.z))) for v in shell.verts}
        shoulders.append(k.part("Mantle", shell, mats["M_Painted"], smooth=True, colours=paint, label="Mantle"))
    return {"chest": shoulders, "head": head, "hand.L": hand(ARM_L, mats), "hand.R": hand(ARM_R, mats), "tail.8": fin}


# ---- 4. skeleton -----------------------------------------------------------------------------
def anchor_torso(body) -> None:
    """Keep the chest diamond clear of the arm swing and the smile on the moving cheek."""
    groups = body.vertex_groups
    for v in body.data.vertices:
        x, _, z = v.co
        if z < 0.67 or abs(x) > 0.21:
            continue
        neck = k.smoothstep(0.937, 1.005, z)
        shoulder = k.smoothstep(0.093, 0.185, abs(x + 0.045))
        hold = k.smoothstep(0.67, 0.793, z) * (1 - shoulder * (1 - neck))
        for g in v.groups:
            g.weight *= 1 - hold
        groups["chest"].add([v.index], hold * (1 - neck), "ADD")
        groups["head"].add([v.index], hold * neck, "ADD")


def bone_specs() -> list:
    specs = [("root", (0, 0, 0), (0, 0.25, 0), None),
             ("body", (0, 0.0, 0.7), (0, 0.0, 0.84), "root"),  # the float bone: the whole figure rides it
             ("chest", (0, 0.0, 0.84), (0, 0.0, 0.98), "body"),
             ("head", (0, 0.0, 0.98), (0, -0.01, 1.26), "chest")]
    for side_, arm in (("L", ARM_L), ("R", ARM_R)):
        a = [tuple(p) for p in arm]
        specs += [(f"upperarm.{side_}", a[0], a[1], "chest"), (f"forearm.{side_}", a[1], a[2], f"upperarm.{side_}"),
                  (f"hand.{side_}", a[2], a[3], f"forearm.{side_}")]
    parent = "body"
    for i in range(len(TAIL) - 1):
        specs.append((f"tail.{i + 1}", TAIL[i][0], TAIL[i + 1][0], parent))
        parent = f"tail.{i + 1}"
    return specs


TAIL_BONES = [f"tail.{i + 1}" for i in range(len(TAIL) - 1)]


def ripple(t: float, amount: float, side: float, phase: float = 0.0) -> dict:
    w = 2 * math.pi * t
    return {b: (amount * math.sin(w - 0.7 * i + phase), 0, side * math.sin(w - 0.7 * i + phase + 1.2))
            for i, b in enumerate(TAIL_BONES)}


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90


def idle_pose(t: float) -> tuple:
    w = 2 * math.pi * t
    z, _ = k.float_bob(t, 0.0, bob=0.03, squash=0.0)
    rot = ripple(t, 4.0, 4.0)
    rot.update({
        "body": (2 * math.sin(w - 0.4), 0, 2 * math.sin(w)),
        "chest": (-1.5 * math.sin(w - 0.8), 0, -1.5 * math.sin(w)),
        "head": (3 * math.sin(w - 1.2), 4 * math.sin(w + 0.5), 4 * math.sin(w - 0.6)),
        "upperarm.L": (6 * math.sin(w - 1.0), 0, 5 * math.sin(w - 0.6)), "upperarm.R": (6 * math.sin(w - 1.3), 0, -5 * math.sin(w - 0.9)),
        "forearm.L": (8 * math.sin(w - 1.6), 0, 0), "forearm.R": (8 * math.sin(w - 1.9), 0, 0),
        "hand.L": (12 * math.sin(w - 2.2), 0, 0), "hand.R": (12 * math.sin(w - 2.5), 0, 0),
    })
    return rot, {"body": (0, 0, z)}, {"chest": 1.0 + 0.012 * math.sin(w)}


ATTACK_FRAMES = 45
ATTACK_KEYS = [  # Hack: pull back, hands drawn in; dart forward thrusting both hands out at the foe; tail lashing; float back
    (0, {}, {}, {}),
    (13, {"body": (-10, 0, 0), "chest": (-6, 0, 0), "head": (4, 0, 0), "upperarm.L": (30, 0, 20), "upperarm.R": (30, 0, -20),
          "forearm.L": (0, 0, 30), "forearm.R": (0, 0, -30), "tail.3": (-10, 0, 0), "tail.5": (-12, 0, 0)},
     {"body": (0, 0.06, 0.04)}, {}),
    (20, {"body": (14, 0, 0), "chest": (8, 0, 0), "head": (-6, 0, 0), "upperarm.L": (-60, 0, -10), "upperarm.R": (-75, 0, 10),
          "forearm.L": (-30, 0, -15), "forearm.R": (20, 0, 15), "hand.L": (-15, 0, 0), "hand.R": (-15, 0, 0),
          "tail.3": (14, 0, 0), "tail.5": (16, 0, 0), "tail.7": (14, 0, 0)},
     {"body": (0, -0.1, 0.0)}, {}),
    (24, {"body": (16, 0, 0), "chest": (9, 0, 0), "head": (-7, 0, 0), "upperarm.L": (-64, 0, -10), "upperarm.R": (-80, 0, 10),
          "forearm.L": (-32, 0, -15), "forearm.R": (22, 0, 15), "hand.L": (-18, 0, 0), "hand.R": (-18, 0, 0),
          "tail.3": (16, 0, 0), "tail.5": (18, 0, 0), "tail.7": (16, 0, 0)},
     {"body": (0, -0.11, 0.0)}, {}),
    (32, {"body": (-3, 0, 0), "upperarm.L": (6, 0, 0), "upperarm.R": (6, 0, 0), "tail.5": (-5, 0, 0)}, {"body": (0, -0.02, 0.01)}, {}),
    (39, {"body": (1, 0, 0)}, {"body": (0, 0, 0.003)}, {}),
    (45, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"body": (-14, 0, 6), "chest": (-6, 0, 0), "head": (-16, 0, -8), "upperarm.L": (25, 0, 20), "upperarm.R": (25, 0, -20),
         "tail.3": (14, 0, 8), "tail.5": (16, 0, 10), "tail.7": (14, 0, 8)},
     {"body": (0, 0.08, 0.05)}, {}),
    (9, {"body": (4, 0, -2), "head": (5, 0, 4), "tail.5": (-6, 0, -4)}, {"body": (0, 0.03, 0.01)}, {}),
    (15, {"body": (-1, 0, 1), "head": (-2, 0, -1)}, {"body": (0, 0.005, 0)}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 36


def walk_pose(t: float) -> tuple:
    """Swimming through the air: leaning in, the tail swinging side to side in an S, the arms stroking."""
    w = 2 * math.pi * t
    rot = ripple(t, 3.0, 12.0)
    rot.update({
        "body": (10 + 2 * math.sin(2 * w), 0, 5 * math.sin(w)),
        "chest": (2 * math.sin(2 * w - 0.6), 0, -4 * math.sin(w)),
        "head": (-8 - 2 * math.sin(2 * w - 1.0), 0, 2 * math.sin(w)),
        "upperarm.L": (20 * math.sin(w) + 10, 0, 4), "upperarm.R": (-20 * math.sin(w) + 10, 0, -4),
        "forearm.L": (12 * math.sin(w - 0.6), 0, 0), "forearm.R": (-12 * math.sin(w - 0.6), 0, 0),
    })
    return rot, {"body": (0, 0, 0.03 + 0.02 * math.sin(2 * w))}, {}


def main() -> None:
    a = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = k.soft_body("Hackeen", body_blobs(), VOXEL, TRI_BUDGET_BODY, sole=False, relax=RELAX)
    k.iron_folds(body)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.63, ao=0.46, top=0.08, rich=0.55, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.13)
    parts = build_parts(body, mats)
    rig = k.build_rig("Hackeen", bone_specs())
    k.skin_body(body, rig)
    anchor_torso(body)
    k.attach_parts(body, parts)
    k.build_clips(rig, idle_pose, k.sampled(attack_pose, ATTACK_FRAMES), idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(hit_pose, HIT_FRAMES), "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    k.finish(TITAN_ID, a, body, rig, [p for ps in parts.values() for p in ps])


main()
