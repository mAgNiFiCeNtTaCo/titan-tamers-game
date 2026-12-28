"""Builds Rooktan (the mossy stone guardian of the ladder's first rung) in headless Blender and exports it
as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_rooktan.py -- \
      --out assets/titans/rooktan.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py. The cut stones and moss are made here. See docs/titan-bar.md.

From the card: a huge, hunched gorilla of stone. A warm orange-brown body under grey-tan stone plates
with dark seams (big pec plates, plates down the belly, on the thighs and shins); great round boulders
on each shoulder and the forearms, capped with green moss and orange lichen; huge stone fists hanging
at its knees; a small grey stone head thrust forward under a heavy brow, with small, deep, angry eyes,
a broad flat nose, a grim down-turned mouth and a moss cap; short thick legs on wide stone feet. About
2.5 m tall to the top of the head (a stage 3 titan; it evolves from nothing); front faces -Y.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (3 s: slow heavy
breathing, the arms swaying, the fists clenching), `attack` (1.8 s: "smash": both fists rise over the
head and come down together in front, the body following through, then it heaves back up), `hit`
(0.9 s: a heavy stagger) and `walk` (1.3 s: a slow knuckle-swinging stomp).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)

TITAN_ID = "rooktan"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((0.44, 0.135, 0.009), 0.45, 0.0, 0.0),
    "M_Pupil": ((0.004, 0.001, 0.002), 0.6, 0.0, 0.0),
    "M_Dark": ((0.006, 0.002, 0.004), 0.96, 0.0, 0.0),
    "M_Stone": ((1, 1, 1), 0.88, 0.0, 0.0),
    "M_Moss": ((1, 1, 1), 0.97, 0.0, 0.0),
    "M_Lichen": ((1, 1, 1), 0.9, 0.0, 0.0),
}
# The cut stones run from a cool, dark foot to a sunlit ochre edge.
INK = Vector((0.006, 0.002, 0.005))
SAND = ((0.042, 0.029, 0.034), (0.336, 0.224, 0.094))
FLINT = ((0.022, 0.018, 0.025), (0.149, 0.119, 0.077))
RUST = ((0.039, 0.014, 0.011), (0.335, 0.091, 0.007))
MOSS = ((0.004, 0.021, 0.006), (0.07, 0.116, 0.002))

HEAD = Vector((0, -0.62, 2.035))
ARM = [(0.7, 0.02, 1.72), (0.84, 0.1, 1.22), (0.88, -0.08, 0.8), (0.9, -0.22, 0.42)]  # shoulder, elbow, wrist, knuckles
LEG = [(0.32, 0.08, 0.8), (0.4, -0.06, 0.46), (0.4, 0.04, 0.14), (0.4, -0.3, 0.04)]  # hip, knee, ankle, toe
FIST = (1.035, -0.26, 0.60)
FOOT = (0.4, -0.09, 0.1)
TRI_BUDGET_BODY = 9000
VOXEL = 0.011
RELAX = 14


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Hips", [((0, 0.08, 0.87), (0.46, 0.33, 0.24))])
    blobs += k.labelled("Belly", [((0, -0.01, 1.17), (0.46, 0.365, 0.365))])
    blobs += k.labelled("Chest", [((0, -0.06, 1.54), (0.645, 0.41, 0.36))])
    blobs += k.labelled("Back", [((0, 0.14, 1.855), (0.585, 0.45, 0.433))])
    blobs += k.labelled("Neck", k.chain((0, -0.15, 1.94), tuple(HEAD), 0.32, 0.235, 2))
    blobs += k.labelled("Head", [(tuple(HEAD), (0.305, 0.265, 0.273)),
                                  ((0, -0.68, 1.91), (0.269, 0.181, 0.157))])
    for s in (1, -1):
        arm, leg = f"{k.side(s)} arm", f"{k.side(s)} leg"
        blobs += k.labelled("Chest", [((0.255 * s, -0.29, 1.52), (0.277, 0.156, 0.21))])
        blobs += k.labelled(f"{k.side(s)} shoulder", [(tuple(sx(ARM[0], s)), (0.31, 0.32, 0.315))], "Shoulders")
        # Leave space between the hanging arms and the hips, even after the metaballs spread.
        elbow = sx((0.925, 0.07, 1.26), s)
        blobs += k.labelled(arm, k.chain(sx(ARM[0], s), elbow, 0.222, 0.159, 3), "Arms")
        blobs += k.labelled(arm, k.chain(elbow, sx((1, -0.105, 0.84), s), 0.17, 0.184, 3), "Arms")
        blobs += k.labelled(f"{k.side(s)} fist", [(tuple(sx(FIST, s)), (0.244, 0.277, 0.241))], "Fists")
        blobs += k.labelled(leg, k.chain(sx(LEG[0], s), sx(LEG[1], s), 0.245, 0.218, 2), "Legs")
        blobs += k.labelled(leg, k.chain(sx(LEG[1], s), sx(LEG[2], s), 0.21, 0.214, 2), "Legs")
        blobs += k.labelled(f"{k.side(s)} foot", [(tuple(sx(FOOT, s)), (0.287, 0.312, 0.132))], "Feet")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def gradient(pair, t):
    return Vector(pair[0]).lerp(Vector(pair[1]), min(1, max(0, t)))


def base_colour(co: Vector, n: Vector) -> tuple:
    rise = k.smoothstep(-0.54, 0.92, n.z)
    sun = 0.68 * rise + 0.32 * k.smoothstep(0.65, 1.8, co.z)
    ochre = gradient(RUST, sun ** 1.6)
    basalt = gradient(FLINT, 0.57 * sun)
    hand = k.smoothstep(0.68, 0.79, abs(co.x)) * k.smoothstep(1.36, 0.92, co.z)
    foot = k.smoothstep(0.46, 0.16, co.z)
    face = k.smoothstep(-0.38, -0.6, co.y) * k.smoothstep(1.66, 1.83, co.z)
    return tuple(ochre.lerp(basalt, max(hand, foot, face)))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    head = k.smoothstep(-0.42, -0.63, y) * k.smoothstep(1.65, 1.85, z)
    crown = k.smoothstep(2.155, 2.29, z + 0.025 * math.sin(31 * x + 16 * y))
    back = k.smoothstep(0.09, 0.32, y) * k.smoothstep(1.71, 2.18, z)
    return 1 - head, max(crown, back), k.smoothstep(1.54, 2.15, z) * (1 - head)


def shade(sh: k.Shader) -> None:
    sh.cracks(sh.masks[0], size=0.37, width=0.046, colour=(0.021, 0.006, 0.004),
              hot=tuple(INK), depth=0.006, stretch=(1, 1, 1.25))
    sh.region(1, MOSS[1], width=0.18, line_dark=0.6)
    sh.spots(sh.edge(1, 0.21), size=0.156, radius=0.31, colour=(0.63, 0.149, 0.002), bump=0.002)
    sh.spots(sh.masks[2], size=0.14, radius=0.18, colour=(0.26, 0.131, 0.035), amount=0.68)
    sh.noise(1.0, size=0.24, amount=0.28)
    sh.noise(1.0, size=0.064, amount=0.12, depth=0.0008)


# ---- 3. hard parts ---------------------------------------------------------------------------
# Closed stones with a bevel and a dark reveal around the edge. Outlines are drawn in
# the front plane, relative to the centre. The back half sinks into the sculpt.
OCTAGON = [(-0.96, 0.47), (-0.57, 0.97), (0.39, 1), (0.93, 0.55),
           (1, -0.32), (0.56, -0.91), (-0.41, -1), (-1, -0.47)]


def bridge(bm, a, b):
    for i in range(len(a)):
        bm.faces.new((a[i - 1], a[i], b[i], b[i - 1]))


def painted(colour):
    # Compensate for the deep midtones of vertex colours under the game light.
    return tuple(c ** 0.51 for c in colour)


def stone(mat, name, s, centre, half, tones=SAND, outline=OCTAGON, slope=0, tilt=0, lean=0):
    """Slope turns the stone round the body, tilt tips its top back, lean rakes the top sideways."""
    x, y, z = centre
    w, d, h = half
    bm, paint = bmesh.new(), {}
    rings = []
    for scale, depth, light in [(0.67, -1, 0.38), (0.93, -0.34, 0.52), (1, 0.28, 0.04),
                                (0.955, 0.53, 0.52),
                                (0.77, 0.93, 1.0), (0.62, 1, 0.82)]:
        ring = []
        for u, v in outline:
            dx, dz = scale * w * u, scale * h * v
            co = ((x + dx + lean * dz) * s, y + slope * dx + tilt * dz - depth * d, z + dz)
            p = bm.verts.new(co)
            tone = gradient(tones, 0.41 + 0.52 * v + 0.12 * s * u)
            paint[p] = painted(INK.lerp(tone, light))
            ring.append(p)
        if rings:
            bridge(bm, rings[-1], ring)
        rings.append(ring)
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1][::-1])
    return k.part(f"{name}{s}", bm, mat, label=f"{name} stone", group="Rocks", colours=paint)


def build_face(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    rock = mats["M_Stone"]
    parts = []
    for s in (1, -1):
        parts += k.cartoon_eye(bvh, HEAD, (0.48 * s, -1, 0.045), mats, s, size=(0.078, 0.034),
                               white=(0.54, 0.353, 0.125), iris_share=(0.53, 0.97), look=(-0.16, 0),
                               slant=17, lid_width=0.013, segs=27)
        brow = [(-1, -0.35), (-0.67, 0.36), (0.29, 1), (0.72, 0.91),
                (1, 0.38), (0.93, 0.04), (-0.46, -0.93), (-0.83, -0.97)]
        parts.append(stone(rock, "Brow", s, (0.135, -0.853, 2.115), (0.13, 0.091, 0.082),
                           outline=brow, slope=0.34, tilt=0.12))
        parts.append(stone(rock, "Cheek", s, (0.207, -0.785, 1.923), (0.091, 0.119, 0.122),
                           slope=0.7, lean=0.29))
    parts.append(stone(rock, "Nose", 1, (0, -0.888, 1.994), (0.095, 0.071, 0.053), FLINT))
    for s in (1, -1):
        nose = k.ellipsoid(Vector((s * 0.046, -0.956, 1.99)), Vector((0.023, 0.011, 0.012)), (10, 5))
        parts.append(k.part(f"Nostril{s}", nose, mats["M_Dark"], smooth=True, label="Nose"))
    jaw = [(-1, 0.4), (-0.77, 0.88), (-0.49, 1), (0.49, 1), (0.77, 0.88), (1, 0.4),
           (0.85, -0.48), (0.45, -0.96), (-0.42, -1), (-0.86, -0.54)]
    parts.append(stone(rock, "Jaw", 1, (0, -0.839, 1.856), (0.225, 0.13, 0.128), outline=jaw, tilt=-0.09))
    frown = [(-0.15, -0.956, 1.886), (-0.127, -0.968, 1.91), (-0.089, -0.975, 1.923),
             (0, -0.975, 1.926), (0.089, -0.975, 1.923), (0.127, -0.968, 1.91), (0.15, -0.956, 1.886)]
    parts.append(k.part("Mouth", k.tube(frown, [0.005, 0.011, 0.011, 0.009, 0.011, 0.011, 0.005], 7),
                        mats["M_Dark"], smooth=True, label="Mouth"))
    return parts


def overgrown(mats, name, s, centre, half, seed, gauntlet=False):
    """Build the rock, the rolled moss edge and its lichen in the same angular coordinates."""
    x, y, z = centre
    w, d, h = half
    phase = seed * 1.73
    ridge = name == "Ridge"

    def point(a, t, lift=0.0):
        radius = max(0, math.cos(t)) ** (0.59 if ridge else 0.79)
        r = radius * (1 + 0.05 * math.sin(5 * a + phase + t) + 0.028 * math.cos(7 * a - 2 * t))
        u, v, height = r * math.sin(a), -r * math.cos(a), math.sin(t)
        normal = Vector((u * s, v, height)).normalized()
        lean = -0.105 if gauntlet else (0.091 if ridge else 0.022)
        sweep = 0.29 if gauntlet else 0
        return sx((x + w * u + lean * height, y + d * v + sweep * height, z + h * height), s) + lift * normal

    def hem(a):
        if ridge:
            return 0.49 + 0.24 * math.cos(5 * a + phase)
        wave = 0.125 * math.cos(6 * a + phase) + 0.093 * math.sin(11 * a - phase) + 0.077 * math.cos(19 * a)
        if gauntlet:
            return min(1.18, 0.61 - 1.13 * math.cos(a - 0.5) + wave)
        return -0.01 + 0.18 * math.sin(3 * a + phase) + wave

    def shell(moss):
        bm, paint = bmesh.new(), {}
        count = (24 if ridge else 52) if moss else 18
        rings = []
        rows = [(0, -0.038), (0, 0.012), (0.055, 0.029), (0.29, 0.035),
                (0.55, 0.034), (0.8, 0.032)] if moss else [(i / 10, 0) for i in range(1, 10)]
        for j, (f, lift) in enumerate(rows):
            ring = []
            for i in range(count):
                a = math.tau * i / count
                base = hem(a) if moss else -math.pi / 2
                t = base + f * (math.pi / 2 - base)
                p = bm.verts.new(point(a, t, lift))
                tint = 0.48 + 0.44 * math.sin(t) + 0.12 * math.cos(a * 4 + t * 5 + phase)
                if moss:
                    tint += 0.14 * math.sin(a * 9 - j * 1.8)
                    paint[p] = painted(gradient(MOSS, tint ** 2)) if j > 1 else INK
                else:
                    paint[p] = painted(gradient(FLINT if ridge else SAND, tint + 0.16))
                ring.append(p)
            if rings:
                bridge(bm, rings[-1], ring)
            rings.append(ring)
        for ring, t in [(rings[0], 0 if moss else -math.pi / 2), (rings[-1], math.pi / 2)]:
            p = bm.verts.new(sx(centre, s) if t == 0 else point(0, t, 0.032 if moss else 0))
            paint[p] = painted(gradient(MOSS if moss else SAND, t))
            for i in range(count):
                bm.faces.new((ring[i - 1], p, ring[i]))
        label = name + (" moss" if moss else " rock")
        return k.part(f"{label}{s}", bm, mats["M_Moss" if moss else "M_Stone"], label=label,
                      group="Moss" if moss else "Rocks", smooth=moss, colours=paint)

    pieces = [shell(False), shell(True)]
    if ridge:
        return pieces
    # Large, lobed rosettes on the front. Scatter smaller islands around their edges.
    spots = [(0.26, 0.19, 0.32), (0.82, -0.04, 0.18), (-0.13, 0.53, 0.12),
             (1.06, 0.56, 0.23)] if gauntlet else [
                 (0.07, 0.62, 0.312), (0.57, 0.43, 0.149), (-0.55, 0.515, 0.111),
                 (1.38, 0.63, 0.22), (2.78, 0.54, 0.265), (3.4, 0.42, 0.133)]
    for j, (a, t, size) in enumerate(spots):
        bm, paint = bmesh.new(), {}
        rings = []
        for scale, lift in [(0.88, 0.002), (1, 0.043), (0.855, 0.051)]:
            ring = []
            for i in range(18):
                angle = math.tau * i / 18
                r = scale * size * (1 + 0.155 * math.sin(7 * angle + phase + j) + 0.09 * math.sin(3 * angle - j))
                u, v = math.cos(angle), math.sin(angle)
                p = bm.verts.new(point(a + u * r, t + v * r * 0.77, lift))
                paint[p] = gradient(((0.46, 0.055, 0), (0.87, 0.46, 0.0)), 0.53 + 0.46 * v) if lift > 0.05 else INK
                ring.append(p)
            if rings:
                bridge(bm, rings[-1], ring)
            rings.append(ring)
        for ring, lift in [(rings[0], 0.005), (rings[-1], 0.054)]:
            p = bm.verts.new(point(a, t, lift))
            paint[p] = (0.74, 0.23, 0)
            for i in range(len(ring)):
                bm.faces.new((ring[i - 1], p, ring[i]))
        pieces.append(k.part(f"{name}Lichen{s}_{j}", bm, mats["M_Lichen"], smooth=True, colours=paint,
                             label="Orange lichen", group="Moss"))
    return pieces


def build_plates(mats: dict) -> dict:
    rock = mats["M_Stone"]
    out = {"chest": [], "spine": []}
    pec = [(-1, 0.25), (-0.54, 0.68), (0.36, 1), (0.82, 0.74), (1, 0.1),
           (0.76, -0.59), (0.29, -1), (-0.74, -0.83), (-0.97, -0.48)]
    for s, side in ((1, "L"), (-1, "R")):
        out["chest"].append(stone(rock, "Chest", s, (0.32, -0.425, 1.53), (0.313, 0.144, 0.213),
                                  outline=pec, slope=0.266, tilt=0.11))
        # A few raised chips break up the broad cut faces, like the flecks on the card.
        for i, (x, z, w) in enumerate([(0.383, 1.594, 0.046), (0.496, 1.542, 0.019), (0.34, 1.533, 0.014)]):
            if s == -1 and i == 0:
                continue
            y = -0.569 + 0.266 * (x - 0.32) + 0.11 * (z - 1.53)
            out["chest"].append(stone(rock, f"Fleck {i}", s, (x, y, z), (w, 0.013, w * 0.63),
                                      FLINT, slope=0.266, tilt=0.11, lean=0.46))
        out["spine"] += [
            stone(rock, "Upper ribs", s, (0.206, -0.285, 1.223), (0.213, 0.132, 0.125), RUST, slope=0.29, lean=-0.22),
            stone(rock, "Lower ribs", s, (0.169, -0.269, 1.056), (0.171, 0.125, 0.114), RUST, slope=0.31, lean=0.28)]
        out["chest"] += overgrown(mats, "Ridge", s, (0.299, 0.234, 2.047 + 0.032 * s), (0.333, 0.348, 0.373), 2 + s)
        out[f"upperarm.{side}"] = overgrown(mats, "Shoulder", s, (0.804, -0.101, 1.917),
                                             (0.395, 0.451, 0.347), 3 + s)
        out[f"upperarm.{side}"].append(stone(rock, "Biceps", s, (0.868, -0.03, 1.509),
                                               (0.205, 0.191, 0.241), RUST, lean=-0.28))
        out[f"forearm.{side}"] = overgrown(mats, "Forearm", s, (1.026, -0.085, 1.022),
                                            (0.263, 0.299, 0.415), 7 + s, gauntlet=True)
        fist = [stone(rock, "Palm", s, (1.05, -0.288, 0.616), (0.302, 0.26, 0.28), FLINT, lean=0.12)]
        for i, (x, y, z) in enumerate([(0.936, -0.468, 0.553), (1.119, -0.46, 0.533), (1.275, -0.399, 0.558)]):
            fist += [stone(rock, f"Finger {i}", s, (x - 0.043, y + 0.068, z - 0.087),
                           (0.112, 0.149, 0.169), FLINT, tilt=-0.39, lean=0.32),
                     stone(rock, f"Knuckle {i}", s, (x, y, z + 0.068),
                           (0.111, 0.126, 0.125), SAND, tilt=0.21, lean=-0.14)]
        fist += [stone(rock, "Thumb", s, (0.826, -0.472, 0.715), (0.115, 0.134, 0.146),
                       SAND, slope=-0.24, lean=0.47),
                 stone(rock, "Thumb tip", s, (0.763, -0.551, 0.594), (0.101, 0.105, 0.119), FLINT, lean=-0.28)]
        out[f"hand.{side}"] = fist
        out[f"thigh.{side}"] = [
            stone(rock, "Thigh", s, (0.407, -0.128, 0.685), (0.211, 0.164, 0.21), RUST, slope=0.22),
            stone(rock, "Kneecap", s, (0.409, -0.273, 0.512), (0.167, 0.116, 0.16), SAND)]
        out[f"shin.{side}"] = [stone(rock, "Shin", s, (0.417, -0.086, 0.324),
                                          (0.27, 0.20, 0.179), FLINT, tilt=0.15)]
        out[f"foot.{side}"] = [
            stone(rock, f"Toe {i}", s, (x, y, 0.113), (0.12, 0.161, 0.096), RUST, tilt=0.36, lean=-0.19)
            for i, (x, y) in enumerate([(0.211, -0.285), (0.41, -0.328), (0.601, -0.268)])]
    return out


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.08, 0.84), (0, 0.0, 1.12), (0, -0.04, 1.52), (0, -0.22, 1.8), (0, -0.45, 1.92), (0, -0.85, 1.98)]
SPECS, LEGS = k.biped_bones(SPINE, ARM, LEG)
GROUND = 0.06
FLOOR = 0.03


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90


def idle_pose(t: float) -> tuple:
    """Slow, heavy breathing (the chest swelling), the head turning slowly, the long arms hanging and
    swaying a beat after the body, the fists clenching."""
    w = 2 * math.pi * t
    b = math.sin(w)
    rot = {
        "hips": (0, 1.0 * math.sin(w + 0.5), 0),
        "spine": (1.0 * b, 0, 1.2 * math.sin(w - 0.3)),
        "chest": (-1.8 * b, 0, -1.2 * math.sin(w - 0.3)),
        "neck": (1.5 * math.sin(w + 0.7), 0, 3.0 * math.sin(w - 0.5)),
        "head": (-1.5 * math.sin(w + 1.2), 2.0 * math.sin(w + 0.3), 4.0 * math.sin(w - 0.9)),
        "upperarm.L": (3 * math.sin(w - 0.9), -2 * math.sin(w - 0.7), 0), "upperarm.R": (3 * math.sin(w - 1.1), 2 * math.sin(w - 0.9), 0),
        "forearm.L": (-4 * math.sin(w - 1.3), 0, 0), "forearm.R": (-4 * math.sin(w - 1.5), 0, 0),
        "hand.L": (6 * math.sin(2 * w - 1.0), 0, 0), "hand.R": (6 * math.sin(2 * w - 1.4), 0, 0),
    }
    loc = {"hips": (0, 0, -0.01 * (1 - math.cos(w)) / 2)}
    return rot, loc, {"chest": 1.0 + 0.012 * b}


ATTACK_FRAMES = 54
ATTACK_KEYS = [  # both fists up over the head, a heavy two-fisted smash down in front, follow through, heave back up
    (0, {}, {}, {}),
    (16, {"spine": (-6, 0, 0), "chest": (-10, 0, 0), "neck": (8, 0, 0), "head": (6, 0, 0),
          "upperarm.L": (-150, 0, -12), "upperarm.R": (-150, 0, 12), "forearm.L": (-40, 0, 0), "forearm.R": (-40, 0, 0),
          "hand.L": (-10, 0, 0), "hand.R": (-10, 0, 0)},
     {"hips": (0, 0.04, -0.02)}, {}),
    (24, {"spine": (12, 0, 0), "chest": (18, 0, 0), "neck": (-8, 0, 0), "head": (-6, 0, 0),
          "upperarm.L": (-40, 0, -10), "upperarm.R": (-40, 0, 10), "forearm.L": (-20, 0, 0), "forearm.R": (-20, 0, 0),
          "hand.L": (10, 0, 0), "hand.R": (10, 0, 0)},
     {"hips": (0, -0.05, -0.08)}, {}),
    (29, {"spine": (14, 0, 0), "chest": (20, 0, 0), "neck": (-10, 0, 0), "head": (-8, 0, 0),
          "upperarm.L": (-30, 0, -10), "upperarm.R": (-30, 0, 10), "forearm.L": (-14, 0, 0), "forearm.R": (-14, 0, 0),
          "hand.L": (14, 0, 0), "hand.R": (14, 0, 0)},
     {"hips": (0, -0.06, -0.09)}, {}),
    (40, {"spine": (5, 0, 0), "chest": (7, 0, 0), "neck": (-3, 0, 0), "head": (-3, 0, 0),
          "upperarm.L": (-10, 0, -4), "upperarm.R": (-10, 0, 4), "forearm.L": (-5, 0, 0), "forearm.R": (-5, 0, 0)},
     {"hips": (0, -0.02, -0.03)}, {}),
    (47, {"chest": (-1, 0, 0), "head": (1, 0, 0)}, {"hips": (0, 0, 0.004)}, {}),
    (54, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 27
HIT_KEYS = [
    (0, {}, {}, {}),
    (4, {"hips": (-3, 0, 0), "spine": (-5, 0, 3), "chest": (-7, 0, 5), "neck": (-6, 0, 5), "head": (-8, 0, -6),
         "upperarm.L": (0, -10, 0), "upperarm.R": (0, 10, 0)},
     {"hips": (0, 0.04, -0.035)}, {}),
    (11, {"hips": (-2, 0, 0), "spine": (-3, 0, 2), "chest": (-4, 0, 3), "neck": (-3, 0, 2), "head": (-3, 0, -2)},
     {"hips": (0, 0.03, -0.025)}, {}),
    (18, {"chest": (2, 0, 0), "head": (2, 0, 0)}, {"hips": (0, 0.005, 0)}, {}),
    (27, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 39


def walk_pose(t: float) -> tuple:
    """A slow, ground-shaking stomp: short strides, the body rolling over each planted foot, the long
    arms swinging heavily and the head lagging."""
    rot, loc, scale = k.biped_walk(t, swing=13, fold=30, bob=0.022, sink=0.04, arm_swing=14, sway=0.05)
    w = 2 * math.pi * t
    rot["spine"] = (rot["spine"][0] + 3, 3 * math.sin(w), rot["spine"][2])
    rot["neck"] = (2.5 * math.cos(2 * w - 1.0), 0, -2 * math.sin(w))
    rot["forearm.L"] = (-6 * max(0.0, math.sin(w)), 0, 0)
    rot["forearm.R"] = (-6 * max(0.0, -math.sin(w)), 0, 0)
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
    body = k.soft_body("Rooktan", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.88, ao=0.6, top=0.06)
    face = build_face(body, mats)
    plates = build_plates(mats)
    rig = k.build_rig("Rooktan", SPECS)
    k.skin_body(body, rig)
    k.attach_parts(body, {"head": face, **plates})
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, face + [p for ps in plates.values() for p in ps])


main()
