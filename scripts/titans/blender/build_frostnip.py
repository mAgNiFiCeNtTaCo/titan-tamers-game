"""Builds Frostnip (the little ice seal, Frostfang's first stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_frostnip.py -- \
      --out assets/titans/frostnip.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py; the recipe is docs/titan-bar.md.

From the card: a chubby baby seal of pale icy blue (lilac in the shade), a big round head flowing
into a plump body that tapers to a tail ending in a fan of ice crystals; big shiny dark blue eyes,
round red cheeks, a small white puffy muzzle with a little nose; long icicle whiskers hanging down
from the muzzle and out to each side, thick at the root and dripping to a point; white snowflakes
on its skin; short stubby flippers for legs. About 0.66 m tall (Frostfang, its next stage, is more
than 1.3 times taller); front faces -Y. Blue-rimmed flakes and glints shine through the lilac ice.

Moves with weight, sampled on every frame, flippers held where they stand: `idle` (2 s: breathing,
a head tilt with the whiskers swinging after it, the tail fan flicking), `attack` (1.4 s: it rears
up, then flops forward belly first with the head thrust out, overshoots and rocks back), `hit` (0.7
s: the head snaps back, the body squashes) and `walk` (0.8 s: a waddling scoot on its short flippers).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)

TITAN_ID = "frostnip"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((0.014, 0.034, 0.18), 0.3, 0.0, 0.0),
    "M_Pupil": ((0.017, 0.001, 0.046), 0.3, 0.0, 0.0),
    "M_Dark": ((0.012, 0.002, 0.044), 0.75, 0.0, 0.0),
    "M_Cheek": ((0.62, 0.0005, 0.055), 0.48, 0.0, 0.0),
    "M_Ice": ((1.0, 1.0, 1.0), 0.41, 0.0, 0.0),
    "M_Snow": ((0.8, 0.96, 1.0), 0.65, 0.0, 0.18),
}
HEAD = Vector((0.0, -0.088, 0.434))
FRONT = [(0.14, -0.10, 0.20), (0.17, -0.14, 0.12), (0.18, -0.16, 0.05), (0.19, -0.24, 0.02)]
HIND = [(0.12, 0.15, 0.17), (0.14, 0.19, 0.11), (0.14, 0.21, 0.05), (0.15, 0.14, 0.02)]
TAIL = [((0.0, 0.24, 0.17), 0.105), ((0.0, 0.32, 0.19), 0.084), ((0.0, 0.37, 0.25), 0.063), ((0.0, 0.39, 0.31), 0.052)]
TRI_BUDGET_BODY = 12500
VOXEL = 0.005
RELAX = 20


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Head", [(tuple(HEAD), (0.264, 0.227, 0.222))])
    blobs += k.labelled("Body", [((0, -0.076, 0.235), (0.229, 0.212, 0.182)),
                                 ((0, 0.122, 0.211), (0.213, 0.205, 0.164))])
    blobs += k.labelled("Tail", k.path_chain(TAIL, steps=3))
    for s in (1, -1):
        blobs += k.labelled(f"{k.side(s)} muzzle", [((0.043 * s, -0.296, 0.393), (0.067, 0.054, 0.054))], "Muzzle")
        # Short oval paddles taper into the belly well above the toes.
        blobs += k.labelled(f"{k.side(s)} front flipper", [
            ((0.173 * s, -0.136, 0.074), (0.062, 0.077, 0.086), (-15, 4 * s, 0))], "Flippers")
        blobs += k.labelled(f"{k.side(s)} back flipper", [
            ((0.15 * s, 0.204, 0.087), (0.064, 0.076, 0.104), (-13, -9 * s, 0))], "Flippers")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    low = Vector((0.133, 0.019, 0.39))
    blue = Vector((0.001, 0.19, 0.76))
    frost = Vector((0.052, 0.71, 1.0))
    light = k.smoothstep(0.025, 0.37, z + 0.105 * n.z + 0.05 * math.sin(16 * y))
    colour = low.lerp(blue, light)
    face = k.smoothstep(-0.11, -0.31, y) * k.smoothstep(0.32, 0.42, z)
    colour = colour.lerp(frost, 0.84 * max(face, k.smoothstep(0.48, 0.69, z)))
    # Cool rim on one side, violet bounce on the other, as the ice turns away from the face.
    rim = k.smoothstep(0.56, 0.98, abs(n.x)) * k.smoothstep(0.03, 0.25, z)
    tint = (0.34, 0.062, 0.65) if x < 0 else (0.002, 0.138, 0.65)
    return tuple(colour.lerp(Vector(tint), 0.64 * rim))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    d = Vector(((abs(x) - 0.05) / 0.091, (z - 0.394) / 0.059))
    muzzle = k.smoothstep(1.22, 0.66, d.length) * k.smoothstep(-0.19, -0.3, y)
    specks = max(k.smoothstep(0.32, 0.20, z), k.smoothstep(0.14, 0.24, abs(x)), k.smoothstep(0.53, 0.59, z))
    chest = k.smoothstep(-0.08, -0.23, y) * k.smoothstep(0.0, 0.23, z) * k.smoothstep(0.22, 0.07, abs(x))
    return muzzle, specks, chest


def ice_mark(sh: k.Shader, centre, facing, size, spin, star=False):
    """Project a flake or a four-point glint onto the skin, in units of the mark's radius."""
    m = sh.math
    axis = Vector(facing).normalized()
    across = Vector((0, 0, 1)).cross(axis).normalized()
    up = axis.cross(across)
    offset = sh.node("ShaderNodeVectorMath", operation="SUBTRACT")
    sh.link(sh.pos, offset.inputs[0])
    offset.inputs[1].default_value = centre

    def dot(direction):
        node = sh.node("ShaderNodeVectorMath", operation="DOT_PRODUCT")
        sh.link(offset.outputs[0], node.inputs[0])
        node.inputs[1].default_value = direction / size
        return node.outputs["Value"]

    c, s = math.cos(spin), math.sin(spin)
    x = m("ABSOLUTE", dot(across * c + up * s))
    y = m("ABSOLUTE", dot(up * c - across * s))
    # Stop the projection before it reaches the other side.
    depth = m("ABSOLUTE", dot(axis))
    if star:
        diamond = m("ADD", m("SQRT", m("MULTIPLY", 1.6, x)), m("SQRT", y))
        return sh.ramp(m("MAXIMUM", diamond, m("SUBTRACT", depth, 0.7)), 1.16, 0.89)
    # Fold the quadrant at 30 degrees. u runs along the arm, v across it.
    u = m("MAXIMUM", x, m("ADD", m("MULTIPLY", x, 0.5), m("MULTIPLY", y, 0.866)))
    v = m("MINIMUM", y, m("ABSOLUTE", m("SUBTRACT", m("MULTIPLY", x, 0.866), m("MULTIPLY", y, 0.5))))
    stem = m("MAXIMUM", v, m("SUBTRACT", u, 0.88))
    fork = m("ABSOLUTE", m("SUBTRACT", m("SUBTRACT", u, v), 0.43))
    branch = m("MAXIMUM", m("MULTIPLY", fork, 0.82), m("SUBTRACT", m("ADD", u, v), 0.86))
    distance = m("MINIMUM", stem, branch)
    return m("MAXIMUM", distance, m("SUBTRACT", depth, 0.6))


def shade(sh: k.Shader) -> None:
    sh.tint(sh.masks[2], (0.01, 0.47, 0.95), 0.85)
    sh.tint(sh.masks[0], (0.32, 0.94, 1.0))
    sh.spots(sh.masks[1], 0.118, 0.34, (0.024, 0.54, 1), amount=0.31, seed_scale=(1.0, 1.25, 0.78))
    sh.noise(1.0, size=0.085, amount=0.17)
    sh.noise(1.0, size=0.027, amount=0.052, depth=0.00025)
    sh.glow_spots(sh.masks[1], 0.049, 0.182, (0.46, 0.82, 1.0), (0.22, 0.62, 1.0))
    # Little reflected stars between the flakes, with a cool pool around each one.
    for s in (1, -1):
        for centre, facing, size in [
                ((0.245 * s, -0.136, 0.378), (s, -0.48, 0), 0.026),
                ((0.121 * s, -0.234, 0.212), (0.55 * s, -1, 0), 0.03),
                ((0.138 * s, 0.278, 0.222), (0.76 * s, 1, 0), 0.036),
                ((0.09 * s, -0.274, 0.554), (0.3 * s, -1, 0.58), 0.015)]:
            mark = ice_mark(sh, centre, facing, size, -0.28 * s, star=True)
            sh.tint(sh.oval(centre, facing, (size, size), soft=0.93), (0.16, 0.65, 1), 0.45)
            sh.tint(mark, (0.78, 0.98, 1))
            sh.add_glow(mark, (0.66, 0.88, 1))
    flakes = [
        ((0.045, -0.22, 0.6), (0.2, -0.76, 0.78), 0.083, 0.47),
        ((0, -0.275, 0.174), (0, -1, -0.28), 0.095, 0.52),
        ((-0.081, 0.122, 0.495), (-0.3, 1, 0.39), 0.083, 0.21),
    ]
    for s in (1, -1):
        flakes += [
            ((0.227 * s, -0.135, 0.52), (s, -0.34, 0.48), 0.073, 0.12 * s),
            ((0.215 * s, 0.079, 0.248), (s, 0.12, 0.1), 0.081, 0.42 * s),
            ((0.177 * s, -0.214, 0.064), (0.46 * s, -1, 0), 0.038, 0.48),
        ]
    d = sh.value(1)
    for flake in flakes:
        d = sh.math("MINIMUM", d, ice_mark(sh, *flake))
    sh.tint(sh.ramp(d, 0.153, 0.115), (0.001, 0.159, 0.54))
    white = sh.ramp(d, 0.088, 0.042)
    sh.tint(white, (0.72, 0.98, 1.0))
    sh.add_height(white, 0.0006)
    sh.add_glow(white, (0.34, 0.81, 1.0))


# ---- 3. hard parts ---------------------------------------------------------------------------
def eyes(bvh, mats, s):
    """Lift the lower lid into a smile, keeping the kit's blink and both reflections."""
    direction = (0.574 * s, -1, 0.207)
    centre, n = k.surface(bvh, HEAD, direction)
    parts = k.cartoon_eye(bvh, HEAD, direction, mats, s, size=(0.047, 0.054), lid_width=0.004)
    up = (Vector((0, 0, 1)) - n * n.z).normalized()
    across = up.cross(n)
    for ob in parts:
        mesh = ob.data
        paint = mesh.color_attributes[k.PART_PAINT].data
        glint = ob.name.startswith("Glint")
        if glint:
            middle = sum((v.co for v in mesh.vertices), Vector()) / len(mesh.vertices)
        for v in mesh.vertices:
            u = (v.co - centre).dot(across) / 0.047
            h = (v.co - centre).dot(up) / 0.054
            if ob == parts[0] and paint[v.index].color[2] > 0.05:
                low = k.smoothstep(0.29, -0.8, h)
                colour = Vector((0.033, 0.001, 0.088)).lerp(Vector((0, 0.49, 1)), low ** 2)
                paint[v.index].color = (*colour, 1)
            # Preserve the depth over the rounded cheek as the bottom of the eye rises.
            lift = 0.027 * (1 - 1.42 * u * u) * k.smoothstep(0.3, -1, h)
            delta = up * lift
            if glint:
                delta += (v.co - middle) * 0.31 + n * 0.001
            old, _ = k.surface(bvh, v.co + n * 0.12, -n)
            new, _ = k.surface(bvh, v.co + delta + n * 0.12, -n)
            v.co += new - old + n * delta.dot(n)
        for loop in mesh.loops:
            v = mesh.vertices[loop.vertex_index]
            uv = mesh.uv_layers.active.data[loop.index].uv
            uv.y = 0.5 + (v.co - centre).dot(up)
            uv.x = 0.5 + s * (v.co - centre).dot(across)
    return parts


def build_face(bvh, mats: dict) -> list:
    parts = []

    def front(x, z):
        return k.surface(bvh, (x, -0.15, z), (0, -1, 0))[0]

    for s in (1, -1):
        parts += eyes(bvh, mats, s)
        loc, n = k.surface(bvh, HEAD, (1.053 * s, -1, -0.174))
        rot = k.frame_to(n, Vector()).to_3x3()
        cheek = k.ellipsoid(loc + n * 0.0015, Vector((0.053, 0.043, 0.018)), (24, 12), rot)
        parts.append(k.part(f"Cheek{s}", cheek, mats["M_Cheek"], smooth=True, label=f"{k.side(s)} cheek"))
        shine = loc + rot @ Vector((-0.014, 0.021, 0.017))
        dot = k.ellipsoid(shine, Vector((0.012, 0.007, 0.004)), (12, 6), rot)
        parts.append(k.part(f"Shine{s}", dot, mats["M_Snow"], smooth=True, label="Cheek highlights"))

        lip, widths = [], []
        for i in range(19):
            t = i / 18
            z = 0.389 - 0.03 * math.sin(t * math.pi * 0.92) - 0.002 * t
            lip.append(front(s * 0.093 * t, z) + Vector((0, -0.002, 0)))
            widths.append(0.0085 - 0.006 * t ** 3)
        parts.append(k.part(f"Smile{s}", k.tube(lip, widths, sides=9), mats["M_Dark"], smooth=True, label="Smile"))

    # An ice-blue button, broader at the top, with a dark tapered nostril at each corner.
    nose = front(0, 0.425) - Vector((0, 0.007, 0))
    bm = k.ellipsoid(nose, Vector((0.041, 0.024, 0.026)), (22, 12))
    paint = {}
    for v in bm.verts:
        t = (v.co.z - nose.z) / 0.026
        v.co.x *= 1 + 0.38 * t
        paint[v] = Vector((0.003, 0.24, 0.65)).lerp(Vector((0.57, 0.95, 1)), k.smoothstep(-0.55, 0.91, t))
    parts.append(k.part("Nose", bm, mats["M_Ice"], smooth=True, colours=paint, label="Nose"))
    for s in (1, -1):
        path = [nose + Vector((s * x, -y, z)) for x, y, z in
                [(0.011, 0.021, -0.014), (0.017, 0.021, -0.007), (0.025, 0.018, -0.003), (0.034, 0.013, 0.001)]]
        parts.append(k.part(f"Nostril{s}", k.tube(path, [0.002, 0.005, 0.006, 0.002], 7),
                            mats["M_Dark"], smooth=True, label="Nose"))
    return parts


def crystal(name, mat, path, facing, label):
    """Swept diamond sections. A narrow white seam splits a cyan facet from a violet one."""
    bm = bmesh.new()
    paint = {}
    rings = []
    for i, (p, r) in enumerate(path):
        d = (path[min(len(path) - 1, i + 1)][0] - path[max(i - 1, 0)][0]).normalized()
        side = d.cross(Vector(facing)).normalized()
        front = side.cross(d)
        ring = []
        for x, y, colour in [
            (-1, 0, (0.014, 0.041, 0.28)), (-0.83, 0.24, (0.077, 0.34, 0.98)),
            (-0.19, 0.75, (0.012, 0.64, 0.96)), (0, 0.79, (0.8, 1, 1)),
            (0.22, 0.72, (0.52, 0.96, 1)), (0.32, 0.66, (0.026, 0.53, 0.93)),
            (1, 0, (0.035, 0.24, 0.74)), (0.25, -0.75, (0.36, 0.82, 1)), (-0.46, -0.6, (0.35, 0.76, 0.98))]:
            v = bm.verts.new(p + (side * x + front * y) * r)
            c = Vector(colour)
            if label == "Tail fan":
                light = k.smoothstep(0.2, 0.97, i / (len(path) - 1))
                c = c.lerp(Vector((0.09, 0.78, 1)), light * 0.56)
                if abs(x) < 0.3 and i >= len(path) // 2:
                    c = Vector((0.78, 1, 1))
            paint[v] = c
            ring.append(v)
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for i in range(len(a)):
            bm.faces.new((a[i - 1], a[i], b[i], b[i - 1]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1][::-1])
    return k.part(name, bm, mat, colours=paint, label=label)


def build_ice(bvh, mat):
    whiskers, tail = [], []
    for s in (1, -1):
        for i, (x, z, dx, dy, drop, arch, width) in enumerate([
                (0.067, 0.374, 0.056, -0.094, 0.199, 0.019, 0.014),
                (0.091, 0.392, 0.196, -0.10, 0.226, 0.046, 0.020),
                (0.177, 0.394, 0.148, -0.06, 0.083, 0.021, 0.016)]):
            root, _ = k.surface(bvh, (x * s, -0.13, z), (0, -1, 0))
            root.y += 0.012
            path = []
            for j, w in enumerate([0.7, 0.88, 1, 1.02, 0.95, 0.81, 0.63, 0.38, 0.055]):
                t = j / 8
                p = root + Vector((s * dx * t, dy * t * (2 - t), -drop * t + 4 * arch * t * (1 - t)))
                path.append((p, w * width))
            label = f"{k.side(s)} whiskers"
            whiskers.append(crystal(f"Whisker{s}_{i}", mat, path, (0, -1, 0), label))
            p = path[5][0]
            # Let the hanging point diverge from the main curve, even on the steep middle pair.
            spread = -0.012 if i == 1 else 0.019
            drip = [(p, 0.83 * width), (p + Vector((0.35 * spread * s, 0, -0.025)), width * 0.75),
                    (p + Vector((spread * s, 0.002, -width * 4.7)), 0.001)]
            whiskers.append(crystal(f"Drip{s}_{i}", mat, drip, (0, -1, 0.1), label))

    for i, (x, y, z, r) in enumerate([(0.037, 0.52, 0.56, 0.066), (0.164, 0.562, 0.444, 0.06),
                                       (-0.137, 0.514, 0.458, 0.052)]):
        start = Vector((x * 0.08, 0.377, 0.271))
        path = [(start.lerp(Vector((x, y, z)), t), r * w)
                for t, w in [(0, 0.45), (0.24, 0.72), (0.51, 1), (0.78, 0.69), (1, 0.038)]]
        tail.append(crystal(f"Fan{i}", mat, path, (0.98, 0.35, -0.05), "Tail fan"))
        if i:
            p = path[2][0]
            drip = [(p, 0.038), (p + Vector((x * 0.18, 0.026, -0.028)), 0.027),
                    (p + Vector((x * 0.32, 0.044, -0.093)), 0.002)]
            tail.append(crystal(f"TailDrip{i}", mat, drip, (0.83, 0.66, 0), "Tail fan"))
    return whiskers, tail


def skin_seal(body, rig):
    """A soft belly spanning four short flippers. Spread the bend over the whole
    shoulder so the skin doesn't double back at the elbow when the seal flops."""
    body.parent = rig
    body.modifiers.new("Armature", "ARMATURE").object = rig
    groups = {bone.name: body.vertex_groups.new(name=bone.name) for bone in rig.data.bones if bone.use_deform}
    for v in body.data.vertices:
        x, y, z = v.co
        side = "L" if x > 0 else "R"
        upper, lower, paw = ("upperarm", "forearm", "frontpaw") if y < 0 else ("thigh", "shin", "hindpaw")
        x = abs(x)
        front = k.smoothstep(0.09, -0.2, y)
        head = k.smoothstep(0.16, 0.51 - 0.2 * front, z) * k.smoothstep(0.32, 0.13, y)
        tail = k.smoothstep(0.26, 0.407, y + 0.10 * (z - 0.22))
        tail *= k.smoothstep(0.18, 0.042, x)
        foot = k.smoothstep(0.186, 0.009, z) * k.smoothstep(0.038, 0.145, x)
        foot *= k.smoothstep(0.012, 0.11, abs(y))
        torso = (1 - tail) * (1 - foot)
        # Most of the paddle tracks the planted paw. Only its root needs the elbow bend.
        bend = foot * (1 - foot) * (1 - tail)
        shoulder = front + (k.smoothstep(0.055, -0.06, y) - front) * k.smoothstep(0.22, 0.13, z)
        turn = head * (1 - head) * torso * k.smoothstep(0.23, 0.08, y)
        curl = tail * (1 - tail)
        weights = {
            "head": torso * head - 0.5 * turn,
            "neck": 0.5 * turn,
            "chest": 0.5 * turn,
            "hips": (torso * (1 - head) - 0.5 * turn) * (1 - shoulder),
            "spine": (torso * (1 - head) - 0.5 * turn) * shoulder,
            "tail.1": curl * (1 - tail),
            "tail.2": 2 * curl * tail,
            "tail.3": tail ** 3,
            f"{upper}.{side}": bend * 0.14,
            f"{lower}.{side}": bend * 0.12,
            f"{paw}.{side}": foot * (1 - tail) - 0.26 * bend,
        }
        for bone, value in weights.items():
            if value:
                groups[bone].add([v.index], value, "REPLACE")


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.2, 0.2), (0, 0.05, 0.24), (0, -0.03, 0.27), (0, -0.05, 0.32), (0, -0.07, 0.38), (0, -0.32, 0.34)]
SPECS, LEGS = k.quadruped_bones(SPINE, FRONT, HIND, [p for p, _ in TAIL])
TAIL_BONES = k.tail_bones(SPECS)
GROUND = 0.04
FLOOR = 0.02


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 60


def idle_pose(t: float) -> tuple:
    """Breathing, a head tilt, the tail fan flicking a beat late."""
    wv = 2 * math.pi * t
    b = math.sin(wv)
    rot = {
        "spine": (1.5 * b, 0, 0),
        "chest": (-2.0 * b, -1.5 * math.sin(wv + 0.4), 0),
        "neck": (2.0 * math.sin(wv + 0.8), 0, 3.0 * math.sin(wv - 0.3)),
        "head": (-3.0 * math.sin(2 * wv + 1.2), 7.0 * math.sin(wv + 0.3), 4.0 * math.sin(wv)),
    }
    for i, bone in enumerate(TAIL_BONES, start=1):
        rot[bone] = (8.0 * math.sin(2 * wv - 0.7 * i), 0, 6 * math.sin(wv - 0.6 * i))
    loc = {"hips": (0, 0, -0.004 * (1 - math.cos(2 * wv)) / 2)}
    return rot, loc, {"spine": 1.0 + 0.015 * b}


ATTACK_FRAMES = 42
ATTACK_KEYS = [  # rear up, flop forward belly first with the head thrust out, rock back
    (0, {}, {}, {}),
    (10, {"hips": (-6, 0, 0), "spine": (-8, 0, 0), "chest": (-10, 0, 0), "neck": (-8, 0, 0), "head": (-10, 0, 0),
          "upperarm.L": (-25, 0, 0), "upperarm.R": (-25, 0, 0), "tail.1": (15, 0, 0)},
     {"hips": (0, 0.03, 0.01)}, {}),
    (15, {"hips": (4, 0, 0), "spine": (6, 0, 0), "chest": (10, 0, 0), "neck": (-12, 0, 0), "head": (-6, 0, 0),
          "upperarm.L": (30, 0, 0), "upperarm.R": (30, 0, 0), "tail.1": (-25, 0, 0)},
     {"hips": (0, -0.03, -0.015)}, {"spine": 0.95}),
    (19, {"hips": (3, 0, 0), "spine": (5, 0, 0), "chest": (8, 0, 0), "neck": (-16, 0, 0), "head": (-2, 0, 0),
          "upperarm.L": (25, 0, 0), "upperarm.R": (25, 0, 0), "tail.1": (-30, 0, 0)},
     {"hips": (0, -0.035, -0.025)}, {"spine": 0.93}),
    (25, {"chest": (-3, 0, 0), "neck": (3, 0, 0), "head": (4, 0, 0), "tail.1": (10, 0, 0)}, {"hips": (0, -0.012, -0.008)}, {"spine": 1.03}),
    (33, {"chest": (1, 0, 0), "head": (-1, 0, 0), "tail.1": (-4, 0, 0)}, {"hips": (0, 0.0, -0.002)}, {}),
    (42, {}, {}, {}),
]
TAIL_FOLLOW = {"tail.2": (2.0, -1.0, 0.0), "tail.3": (4.0, -1.2, 0.0)}


def attack_pose(t: float) -> tuple:
    frame = t * ATTACK_FRAMES
    rot, loc, scale = k.keyed(ATTACK_KEYS, frame)
    return k.follow(rot, ATTACK_KEYS, frame, "hips", TAIL_FOLLOW), loc, scale


HIT_FRAMES = 21
HIT_KEYS = [
    (0, {}, {}, {}),
    (4, {"chest": (2, 0, 2), "neck": (-16, 0, 6), "head": (-18, 0, -8)}, {"hips": (0, 0.006, -0.02)}, {"spine": 0.94}),
    (8, {"chest": (1, 0, 1), "neck": (-6, 0, 2), "head": (-4, 0, -3)}, {"hips": (0, 0.005, -0.015)}, {}),
    (13, {"chest": (2, 0, 0), "neck": (3, 0, 0), "head": (2, 0, 0)}, {"hips": (0, 0.005, 0)}, {"spine": 1.02}),
    (21, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    frame = t * HIT_FRAMES
    rot, loc, scale = k.keyed(HIT_KEYS, frame)
    return k.follow(rot, HIT_KEYS, frame, "hips", TAIL_FOLLOW), loc, scale


WALK_FRAMES = 24


def walk_pose(t: float) -> tuple:
    """A waddling scoot on short flippers: little steps, a big roll from side to side."""
    rot, loc, scale = k.quad_walk(t, swing=16, fold=24, bob=0.008, sink=0.004, tail=TAIL_BONES, tail_swing=14, roll=4)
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
    body = k.soft_body("Frostnip", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.46, ao=0.32, top=0.08, rich=0.48, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.24)
    bvh = k.body_bvh(body)
    face = build_face(bvh, mats)
    whiskers, fan = build_ice(bvh, mats["M_Ice"])
    rig = k.build_rig("Frostnip", SPECS)
    skin_seal(body, rig)
    k.clean_weights(body)
    k.attach_parts(body, {"head": face + whiskers, "tail.3": fan})
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, face + whiskers + fan)


main()
