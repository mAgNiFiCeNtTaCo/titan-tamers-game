"""Builds Dark Lord (the shaggy faceless dark one with the pink-flamed Dark Hand, from a drawing) in
headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_darklord.py -- \
      --out assets/titans/darklord.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the parts it shares with six others in titans6_kit.py; the recipe
is docs/titan-bar.md.

From a drawing and the card: a big, shaggy, two-legged beast of black-purple fur with hot pink streaks at
the tips of its locks. It has NO face: no eyes, no mouth, only a mound of fur for a head with spiky tufts standing up
like horns. A lighter grey-purple chest. Its right arm hangs low, long feathery fur swinging off it,
pink claws at the end; its left arm is raised, the hand holding a pink flame: the Dark Hand. Thick
furry legs on big feet with pink claws. About 2.26 m to the crown and 2.17 m to the flame,
front faces -Y.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (3 s: slow heavy
breathing, the fur swaying, the flame hand turning slowly), `attack` (1.5 s: the Dark Hand: it rears
back with the flame high, then thrusts the flaming hand forward and down, the body leaning in, and
settles), `hit` (0.8 s: knocked back, the tufts and fur flying) and `walk` (1.1 s: a heavy, rolling
stomp, the hanging arm swinging).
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

TITAN_ID = "darklord"
PALETTE = {name: ((1, 1, 1), 0.78, 0.0, 0.0) for name in ("M_Fur", "M_Claw", k.FLAME_MATERIAL)}
FUR = Vector((0.009, 0.003, 0.011))
PLUM = Vector((0.138, 0.071, 0.134))
CHEST = Vector((0.328, 0.207, 0.275))
PINK = Vector((0.81, 0.0, 0.39))

HEAD = Vector((0.0, -0.03, 1.58))
ARM_R = [(-0.36, 0.0, 1.36), (-0.5, 0.03, 0.98), (-0.56, 0.0, 0.66), (-0.59, -0.06, 0.48)]  # its right arm, hanging
ARM_L = [(0.36, 0.0, 1.36), (0.62, 0.02, 1.3), (0.68, -0.02, 1.62), (0.68, -0.04, 1.78)]  # its left arm, raised: the Dark Hand
LEG = [(0.2, 0.0, 0.62), (0.22, -0.06, 0.34), (0.22, 0.0, 0.1), (0.22, -0.24, 0.02)]  # hip, knee, ankle, toe (+X)
TRI_BUDGET_BODY = 5200
VOXEL = 0.011
RELAX = 14


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Body", [((0, 0, 1.14), (0.29, 0.232, 0.37)),
                                ((0, 0.01, 0.83), (0.217, 0.192, 0.21))])
    blobs += k.labelled("Head", [(tuple(HEAD), (0.211, 0.183, 0.194)),
                                  ((0, -0.02, 1.42), (0.244, 0.2, 0.14))])
    for name, arm in (("Right", ARM_R), ("Left", ARM_L)):
        blobs += k.labelled(name + " arm", [(arm[0], (0.117, 0.124, 0.118))], "Arms")
        blobs += k.labelled(name + " arm", k.chain(arm[0], arm[1], 0.092, 0.072, 4), "Arms")
        blobs += k.labelled(name + " arm", k.chain(arm[1], arm[2], 0.072, 0.069, 4), "Arms")
        palm = Vector(arm[2]).lerp(Vector(arm[3]), 0.45)
        blobs += k.labelled(name + " hand", [(tuple(palm), (0.097, 0.079, 0.106))], "Hands")
    for s in (1, -1):
        leg = f"{k.side(s)} leg"
        blobs += k.labelled(leg, k.chain(sx(LEG[0], s), sx(LEG[1], s), 0.115, 0.093, 3), "Legs")
        blobs += k.labelled(leg, k.chain(sx(LEG[1], s), sx(LEG[2], s), 0.093, 0.109, 3), "Legs")
        blobs += k.labelled(f"{k.side(s)} foot", [(tuple(sx((0.276, -0.061, 0.076), s)),
                                                    (0.183, 0.179, 0.091))], "Feet")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    light = k.smoothstep(-0.25, 0.94, n.z)
    return tuple(FUR.lerp(Vector((0.024, 0.009, 0.023)), light * 0.74))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    bib = math.hypot(x / 0.21, (z - 1.02) / 0.36)
    chest = k.smoothstep(1.12, 0.62, bib) * k.smoothstep(-0.05, -0.17, y)
    fire = k.smoothstep(0.53, 0.69, x) * k.smoothstep(1.48, 1.81, z)
    return chest, fire, k.smoothstep(0.08, 0.24, z)


def shade(sh: k.Shader) -> None:
    sh.tint(sh.masks[0], (0.076, 0.032, 0.05))
    sh.tint(sh.masks[1], (0.042, 0.001, 0.012), 0.72)
    sh.fur(sh.masks[2], length=0.112, width=0.024, dark=0.24, light=0.18, depth=0.0012)
    sh.noise(1.0, size=0.065, amount=0.14, stretch=(1, 1, 0.38))


# ---- 3. hard parts ---------------------------------------------------------------------------
class Coat:
    """Closed, curved locks. The broad face of each follows the coat, with a dark edge
    and a tapered pink streak on selected locks. The flame shares their sweeping outline."""

    def __init__(self):
        self.groups = {}

    def lock(self, bone, root, first, second, tip, width, *, normal=(0, -1, 0), depth=0.38,
             streak=0, colour=PLUM, steps=7, material="M_Fur"):
        """Cubic spine and maximum diameter in cm. The sign of streak picks an edge."""
        key = (bone, material)
        if key not in self.groups:
            self.groups[key] = bmesh.new(), {}, {}
        bm, paint, uv = self.groups[key]
        a, b, c, d = (Vector(p) * 0.01 for p in (root, first, second, tip))
        fire = material == k.FLAME_MATERIAL
        toe = bone.startswith("foot.")
        # Bias the cross sections towards the chord to keep the inside of a curl open.
        aim = (d - a).normalized()
        last = []
        # Two closely spaced pairs along a streak keep its edge crisp. Narrow
        # the stripe at both ends, so the dark flank grows into a pink point.
        for i in range(steps):
            t = i / steps
            u = 1 - t
            p = a * u**3 + b * (3*u*u*t) + c * (3*u*t*t) + d * t**3
            tangent = ((b-a)*u*u + (c-b)*(2*t*u) + (d-c)*t*t).normalized()
            axis = tangent.lerp(aim, 0.32).normalized()
            across = axis.cross(Vector(normal)).normalized()
            face = across.cross(axis)
            wave = math.sin(math.pi * t)
            r = width * 0.005 * (0.56 + 0.66 * wave) * (1 - t*t)**1.24
            if toe:
                r = width * 0.005 * (0.88 + 0.21 * wave) * (1 - t**4)**0.55
            if streak:
                mid = streak * (0.47 - 0.3 * t)
                half = 0.024 + (0.18 if toe else 0.328) * wave
                row = [-1, -0.91, mid-half-0.087, mid-half, mid+half, mid+half+0.087, 0.91, 1]
            else:
                row = [-1, -0.71, 0, 0.71, 1]
            ring = []
            for j in [*range(len(row)), *range(len(row)-2, 0, -1)]:
                x = row[j]
                y = math.sqrt(1 - x*x) * (1 if len(ring) < len(row) else -1)
                vert = bm.verts.new(p + (across * x + face * (y * depth)) * r)
                if fire:
                    heat = k.smoothstep(0.04, 0.96, t + 0.87 * (abs(y) - 0.68))
                    col = Vector((0.82, 0, 0.392)).lerp(Vector((1.0, 0.01, 0.54)), heat)
                    col = col.lerp(Vector((1, 0.77, 0.93)), heat**2.6)
                    # The game uses V for the flame's glow and flicker.
                    uv[vert] = (len(ring) / (2 * len(row) - 2), t)
                else:
                    col = colour * ((0.62 + 0.38 * wave) * (0.51 + 0.49 * y*y))
                    if streak and j in (3, 4):
                        col = col.lerp(PINK, k.smoothstep(0.245, 0.635, t) * (1 if j == 3 else 0.78))
                paint[vert] = tuple(col)
                ring.append(vert)
            if last:
                for j in range(len(ring)):
                    bm.faces.new((last[j-1], last[j], ring[j], ring[j-1]))
            else:
                bm.faces.new(ring[::-1])
            last = ring
        end = bm.verts.new(d)
        paint[end] = (1, 0.76, 0.91) if fire else tuple(PINK * 0.55 if streak else FUR)
        if fire:
            uv[end] = (0.5, 1)
        for j in range(len(last)):
            bm.faces.new((last[j-1], last[j], end))

    def parts(self, mats):
        parts = {}
        for (bone, mat), (bm, paint, uv) in self.groups.items():
            label = {"M_Fur": "Fur", "M_Claw": "Claws", k.FLAME_MATERIAL: "Dark flame"}[mat]
            piece = k.part(label + "_" + bone.replace(".", ""), bm, mats[mat], smooth=True,
                           colours=paint, uvs=uv, label=label)
            if bone in ("head", "chest", "spine"):
                # Comb the light over the roots. Keep the sharp edges of the free tips.
                mesh = piece.data
                normals = []
                for v in mesh.vertices:
                    x, y, z = v.co
                    outward = Vector((x, y, (z - 1.57) * 0.6 if bone == "head" else 0)).normalized()
                    blend = 0.7 * k.smoothstep(0.37, 0.22, math.hypot(x, y))
                    if bone == "head":
                        blend *= k.smoothstep(1.85, 1.68, z)
                    normals.append(v.normal.lerp(outward, blend).normalized())
                mesh.normals_split_custom_set_from_vertices(normals)
            parts.setdefault(bone, []).append(piece)
        return parts


def mane(lock):
    # A twisting, staggered crown with two low side tufts and a swept fringe over the blank face.
    for root, first, second, tip, width, stripe in [
        ((-6, 0, 166), (-13, 2, 179), (-31, 3, 193), (-16, 1, 212), 12, -1),
        ((-3, -3, 167), (-15, -4, 187), (-8, -1, 204), (4, -2, 215), 11, 0),
        ((3, 4, 167), (-2, 8, 186), (-4, 9, 192), (9, 6, 207), 12, 1),
        ((9, 0, 164), (18, 1, 189), (28, 4, 192), (20, 2, 216), 13, 1),
        ((3, -9, 162), (26, -15, 195), (-8, -6, 199), (10, -4, 225.6), 13, 0),
        ((-8, -5, 170), (-19, -7, 184), (-24, -4, 176), (-31, -3, 191), 12, 0),
        ((11, -3, 170), (21, -4, 187), (25, -6, 183), (35, -4, 195), 12, -1),
        ((-7, -7, 171), (-19, -23, 158), (-12, -30, 144), (0, -28, 138), 19, 0),
        ((-6, -7, 171), (-3, -26, 156), (13, -30, 155), (23, -24, 139), 23, 0),
        ((-6, -5, 169), (1, -19, 169), (12, -22, 163), (12, -23, 152), 16, 0),
        ((6, -11, 171), (20, -16, 165), (15, -20, 149), (30, -18, 140), 14, 0),
        ((-11, -6, 169), (-20, -13, 160), (-26, -14, 156), (-24, -15, 142), 12, 1),
    ]:
        lock("head", root, first, second, tip, width, streak=stripe, steps=9)
    for s in (-1, 1):
        lock("head", (9*s, -6, 166), (26*s, -14, 158), (20*s, -13, 148), (42*s, -10, 134), 14)
        lock("head", (12*s, 0, 168), (21*s, 0, 167), (31*s, 2, 161), (36*s, 3, 151), 11)
        lock("head", (13*s, 4, 160), (22*s, 10, 149), (32*s, 12, 150), (40*s, 9, 134), 15)
        lock("chest", (10*s, -8, 152), (26*s, -20, 144), (30*s, -22, 129), (38*s, -17, 121), 18)
        lock("chest", (15*s, -7, 146), (30*s, -19, 130), (22*s, -23, 121), (28*s, -22, 110), 16)
        lock("chest", (4*s, -14, 150), (16*s, -28, 141), (13*s, -32, 123), (17*s+6, -31, 114+s*4), 19)
    lock("chest", (-11, -13, 159), (-6, -29, 135), (9, -32, 138), (3, -34, 112), 20)


def mantle(lock):
    # Lay the grey bib in overlapping tiers with dark guard hairs over the hips.
    for i, x in enumerate((-15, -6, 4, 14)):
        lock("chest", (x, -12, 130), (x-9, -25-i, 119), (x+14, -34, 108),
             (x+3, -31, (92, 95, 82, 98)[i]), 22, colour=CHEST, depth=0.26)
    for i, x in enumerate((-13, 0, 12)):
        lock("spine", (x, -16, 116), (x-9, -32, 99), (x+15, -26, 84),
             (x-3, -22, 60+7*abs(i-1)), 22, colour=CHEST*0.88, depth=0.28)
    for s in (-1, 1):
        lock("chest", (18*s, -4, 144), (33*s, -13, 146), (38*s, -16, 128), (52*s, -15, 123), 18)
        lock("chest", (19*s, 1, 144), (37*s, 12, 148), (40*s, 13, 126), (51*s, 9, 122), 18)
        lock("spine", (18*s, -3, 112), (35*s, -15, 105), (22*s, -20, 85), (29*s, -16, 73), 17)
        lock("spine", (15*s, 2, 105), (34*s, 7, 87), (20*s, 12, 75), (20*s, 9, 60), 21)
    # Stagger the rows round the back, following the narrowing waist.
    for bone, z, radius, count, length in [("head", 167, 13, 5, 32), ("chest", 146, 17, 7, 41),
                                           ("spine", 124, 21, 7, 43), ("spine", 99, 18, 6, 36)]:
        for i in range(count):
            theta = 2.74 * (i / (count-1) - 0.5)
            x, y = math.sin(theta), math.cos(theta)

            def at(r, h, sweep):
                return (r*x + sweep*y, r*y - sweep*x, z-h)

            lock(bone, at(radius-6, 0, 0), at(radius+13, 9, -6), at(radius+16, length-12, 7),
                 at(radius+13, length-6*abs(x)+3*(i%2), 0), 17, normal=(x, y, 0),
                 streak=1 if i == 1 and z in (146, 99) else 0, steps=6)


def arms(lock):
    # Long, scythe-shaped fingers. Their roots follow the swinging wrist.
    for bone, strokes in [
        ("upperarm.R", [
            ((-28, 0, 140), (-38, 2, 132), (-41, 5, 120), (-66, 4, 121), 14, 0),
            ((-34, -3, 139), (-47, -11, 124), (-70, -12, 130), (-79, -9, 104), 13, 0),
            ((-33, 0, 137), (-45, 6, 122), (-78, 5, 123), (-87, 3, 91), 16, 0),
            ((-33, -4, 136), (-57, -12, 113), (-51, -14, 94), (-34, -14, 79), 17, 1),
            ((-29, -4, 138), (-49, -17, 124), (-49, -12, 114), (-45, -16, 95), 18, 0),
            ((-37, 2, 131), (-51, 20, 113), (-54, 13, 94), (-46, 14, 83), 19, 0)]),
        ("forearm.R", [
            ((-51, -1, 101), (-81, -6, 79), (-67, -16, 58), (-38, -15, 45), 19, 0),
            ((-48, 0, 104), (-75, 1, 93), (-95, 4, 74), (-89, 3, 50), 19, 0),
            ((-51, 3, 98), (-65, 19, 75), (-75, 11, 58), (-61, 15, 42), 20, 0),
            ((-50, -2, 103), (-64, -12, 83), (-27, -14, 86), (-32, -13, 58), 19, 0),
            ((-52, -4, 99), (-65, -14, 80), (-56, -18, 66), (-40, -16, 54), 17, 1),
            ((-50, 0, 105), (-71, -10, 93), (-85, -8, 79), (-86, -8, 57), 16, -1)]),
        ("hand.R", [
            ((-61, 0, 65), (-87, 0, 61), (-74, 0, 39), (-55, 2, 32), 15, 0),
            ((-61, -2, 63), (-83, -9, 64), (-85, -10, 40), (-66, -11, 31), 14, -1),
            ((-59, -5, 63), (-65, -16, 49), (-57, -18, 39), (-46, -16, 39), 16, 1),
            ((-56, -6, 65), (-51, -14, 56), (-40, -9, 56), (-40, -10, 49), 13, 0)]),
        ("upperarm.L", [
            ((31, -2, 139), (42, -9, 125), (53, -7, 134), (63, -8, 137), 14, 0),
            ((32, 0, 139), (47, 14, 135), (61, 12, 121), (71, 9, 138), 17, 0),
            ((31, 1, 137), (42, -3, 112), (78, -6, 112), (82, -5, 88), 17, 1),
            ((30, -3, 137), (38, -13, 112), (48, -14, 101), (60, -12, 94), 18, 0),
            ((36, -3, 137), (42, -11, 121), (61, -15, 105), (74, -10, 96), 15, 0),
            ((34, 4, 137), (51, 16, 109), (63, 16, 122), (77, 11, 105), 21, -1),
            ((33, -4, 138), (47, -14, 116), (58, -13, 121), (67, -11, 142), 19, 0)]),
        ("forearm.L", [
            ((58, 1, 131), (75, 9, 105), (89, 6, 139), (79, 5, 156), 20, 1),
            ((56, 0, 128), (71, 1, 106), (92, -2, 132), (80, -4, 162), 17, 0),
            ((70, -4, 164), (93, -14, 127), (64, -17, 113), (45, -14, 123), 18, 1),
            ((69, -4, 167), (68, -16, 154), (77, -18, 148), (78, -14, 138), 14, 1),
            ((65, 0, 156), (65, 14, 143), (79, 13, 142), (83, 6, 162), 15, 0),
            ((66, -3, 161), (63, -16, 135), (55, -18, 126), (42, -17, 132), 16, 0)]),
        ("hand.L", [
            ((68, 1, 163), (81, 8, 163), (81, 5, 174), (84, 3, 182), 10, 0),
            ((69, -4, 161), (69, -14, 175), (58, -16, 181), (53, -14, 177), 9, 0),
            ((68, -6, 158), (75, -18, 176), (72, -18, 187), (64, -16, 194), 12, 0),
            ((69, -3, 161), (81, -8, 163), (82, -13, 173), (87, -11, 176), 10, 0),
            ((70, -5, 168), (75, -13, 155), (87, -13, 155), (86, -12, 141), 11, -1)])
    ]:
        for a, b, c, d, width, stripe in strokes:
            lock(bone, a, b, c, d, width, streak=stripe, steps=9,
                 material="M_Claw" if bone == "hand.R" else "M_Fur")


def legs(lock):
    for s in (-1, 1):
        thigh, shin, foot = (name + "." + ("L" if s > 0 else "R") for name in ("thigh", "shin", "foot"))

        def leg(bone, a, b, c, d, width, stripe=0):
            lock(bone, sx(a, s), sx(b, s), sx(c, s), sx(d, s), width, streak=stripe*s)

        leg(thigh, (19, -3, 67), (10, -16, 55), (20, -18, 54), (12, -16, 39), 16)
        leg(thigh, (21, 1, 66), (37, -1, 57), (29, -4, 47), (44, -4, 36), 15)
        leg(thigh, (18, 0, 68), (32, 3, 58), (39, 4, 49), (33, 1, 33), 15)
        leg(thigh, (20, -3, 66), (35, -18, 55), (19, -18, 43), (15, -17, 32), 17, 1)
        leg(thigh, (19, 5, 66), (27, 19, 58), (11, 19, 50), (17, 15, 34), 19)
        leg(shin, (24, 1, 36), (44, -2, 29), (34, 2, 18), (46, -3, 9), 16)
        leg(shin, (22, 2, 38), (28, 8, 29), (42, 7, 29), (44, 4, 14), 15)
        leg(shin, (23, 0, 37), (18, 18, 25), (35, 18, 20), (34, 13, 9), 19, -1)
        leg(shin, (20, -4, 38), (12, -8, 28), (20, -11, 20), (12, -12, 10), 14)
        leg(shin, (23, -7, 42), (20, -21, 23), (37, -21, 27), (38, -17, 12), 19, -1)
        # Broad splayed toes with a curved streak running down to each claw.
        for j in range(3):
            x = 16 + 11*j
            lock(foot, sx((x, -12, 8), s), sx((x, -21, 14), s), sx((x+14, -30, 10), s),
                 sx((x+11+2*j, -35+3*j, 2.1), s), 15, normal=(0, 0, 1), depth=0.82,
                 streak=s, material="M_Claw", steps=8)


def build_parts(mats: dict) -> dict:
    coat = Coat()
    mane(coat.lock)
    mantle(coat.lock)
    arms(coat.lock)
    legs(coat.lock)
    # One tall pink flame and five curling licks cupped behind the dark fingers.
    for a, b, c, d, width in [
        ((69, -4, 171), (49, -4, 194), (87, -2, 206), (68, -3, 217), 18),
        ((68, -2, 169), (62, -1, 188), (42, -3, 188), (54, -4, 204), 12),
        ((69, -6, 171), (81, -7, 189), (96, -5, 192), (82, -7, 207), 14),
        ((67, 0, 173), (68, 18, 193), (56, 6, 204), (61, 3, 211), 14),
        ((69, -6, 171), (63, -16, 186), (76, -15, 193), (70, -10, 204), 11),
        ((71, 0, 170), (74, 4, 186), (96, 0, 182), (95, -2, 199), 12),
    ]:
        coat.lock("hand.L", a, b, c, d, width, depth=0.8, steps=12, material=k.FLAME_MATERIAL)
    return coat.parts(mats)


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0, 0.64), (0, 0, 0.9), (0, 0, 1.18), (0, 0, 1.36), (0, -0.02, 1.44), (0, -0.03, 1.8)]


def bone_specs() -> tuple:
    specs, legs = k.biped_bones(SPINE, [tuple(sx(p, -1)) for p in ARM_R], LEG)
    left = {f"upperarm.L": (ARM_L[0], ARM_L[1]), f"forearm.L": (ARM_L[1], ARM_L[2]), f"hand.L": (ARM_L[2], ARM_L[3])}
    out = []
    for name, head, tail, parent in specs:
        if name in left:
            head, tail = left[name]
        out.append((name, tuple(head), tuple(tail), parent))
    return out, legs


SPECS, LEGS = bone_specs()
GROUND = 0.05
FLOOR = 0.02  # the toe tip's height at rest: a higher floor bends the planted leg on frame 0


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90


def idle_pose(t: float) -> tuple:
    w = 2 * math.pi * t
    b = math.sin(w)
    rot = {
        "spine": (1.5 * b, 0, 1.5 * math.sin(w + 0.4)),
        "chest": (-1.5 * b, 0, -1.0 * math.sin(w + 0.4)),
        "head": (2.5 * math.sin(w + 1.0), 0, 4 * math.sin(w - 0.3)),
        "upperarm.R": (3 * math.sin(w - 0.9), 0, 2 * math.sin(w)),
        "forearm.R": (4 * math.sin(w - 1.4), 0, 0),
        "upperarm.L": (2 * math.sin(w - 0.6), 0, 3 * math.sin(w)),
        "forearm.L": (0, 0, 4 * math.sin(w - 0.8)),
        "hand.L": (0, 12 * math.sin(w - 1.0), 0),  # the flame hand turning slowly
    }
    loc = {"hips": (0.004 * math.sin(w + 0.4), 0, -0.008 * (1 - math.cos(w)) / 2)}
    return rot, loc, {"chest": 1.0 + 0.012 * b}


ATTACK_FRAMES = 45
ATTACK_KEYS = [  # the Dark Hand: rear back with the flame high, thrust it forward and down, lean in, settle
    (0, {}, {}, {}),
    (13, {"spine": (-8, 0, 6), "chest": (-8, 0, 6), "head": (-6, 0, 3), "upperarm.L": (25, 0, 15), "forearm.L": (0, 0, -15),
          "upperarm.R": (12, 0, -10)},
     {"hips": (0, 0.03, -0.02)}, {}),
    (20, {"spine": (12, 0, -8), "chest": (12, 0, -10), "head": (8, 0, -4), "upperarm.L": (-70, 0, -20), "forearm.L": (0, 0, 40),
          "hand.L": (30, 0, 0), "upperarm.R": (-12, 0, 6)},
     {"hips": (0, -0.04, -0.035)}, {}),
    (24, {"spine": (14, 0, -9), "chest": (13, 0, -11), "head": (10, 0, -4), "upperarm.L": (-78, 0, -22), "forearm.L": (0, 0, 46),
          "hand.L": (34, 0, 0), "upperarm.R": (-14, 0, 6)},
     {"hips": (0, -0.045, -0.04)}, {}),
    (32, {"spine": (-2, 0, 2), "chest": (-2, 0, 2), "upperarm.L": (8, 0, 4), "upperarm.R": (4, 0, -2)}, {"hips": (0, -0.01, -0.01)}, {}),
    (39, {"spine": (1, 0, 0)}, {}, {}),
    (45, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"spine": (-8, 0, 4), "chest": (-8, 0, 3), "head": (-14, 0, -6), "upperarm.R": (18, 0, -12), "upperarm.L": (15, 0, 10)},
     {"hips": (0, 0.035, -0.025)}, {}),
    (9, {"spine": (3, 0, -1), "head": (5, 0, 3), "upperarm.R": (-5, 0, 3)}, {"hips": (0, 0.012, -0.008)}, {}),
    (15, {"head": (-2, 0, -1)}, {}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 33


def walk_pose(t: float) -> tuple:
    rot, loc, scale = k.biped_walk(t, swing=17, fold=32, bob=0.016, sink=0.022, arm_swing=0, sway=0.035)
    w = 2 * math.pi * t
    rot["upperarm.R"] = (16 * math.sin(w), 0, 0)
    rot["forearm.R"] = (-6 + 6 * math.sin(w - 0.6), 0, 0)
    rot["upperarm.L"] = (-4 * math.sin(w), 0, 0)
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
    body = k.soft_body("DarkLord", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.8, ao=0.5, top=0.06)
    parts = build_parts(mats)
    rig = k.build_rig("DarkLord", SPECS)
    k.skin_body(body, rig)
    k.attach_parts(body, parts)
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, [p for ps in parts.values() for p in ps])


main()
