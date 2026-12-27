"""Builds Bubbo (the small, round puffer fish) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_bubbo.py -- \
      --out assets/titans/bubbo.glb --blend-dir <scratch folder> [--overrides knobs.json] [--parts-out bubbo.parts.json]
The shared steps are in titan_kit.py; the recipe is docs/titan-bar.md.

From the card: a golden puffer with peach edges, round bumps, a wavy butter-yellow belly,
ringed bubbles and coral cheeks. Black eyes with white rims and stars, a surprised O with a
pink tongue, round blue paddles and a little fan tail. About 0.91 m tall, front faces -Y.

Moves sampled on every frame: `idle` (a bob with the fins and tail lagging the body),
`attack` (draws back and squashes, puffs up in a lunge, overshoots, lets
the air out past rest and settles), `hit` (knocked back and squashed, wobbles back) and `walk` (swims
forward on the spot: a paddle of the fins every step).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)

TITAN_ID = "bubbo"
## Shape knobs (titan_kit, "Shape knobs"): each default is the number the committed model is built with.
KNOBS = [
    k.knob("belly_fullness", "Belly fullness", "Belly", 1.0, 0.95, 1.15, "x"),
    k.knob("side_fin_size", "Side fin size", "Side fins", 0.25, 0.19, 0.31, "m"),
    k.knob("tail_fin_size", "Tail fin size", "Tail fin", 0.17, 0.12, 0.23, "m"),
    k.knob("eye_size", "Eye size", "Eyes", 1.0, 0.85, 1.15, "x"),
    k.knob("head_bump_size", "Head bump size", "Head bumps", 1.0, 0.6, 1.5, "x"),
]
K = k.knob_values(TITAN_ID, KNOBS)
PALETTE = {  # name: (linear colour, roughness, metallic, emission)
    "M_Fin": ((1, 1, 1), 0.55, 0.0, 0.0),
    "M_Iris": ((0.006, 0.019, 0.042), 0.8, 0.0, 0.0),
    "M_Pupil": ((0.001, 0.001, 0.003), 0.8, 0.0, 0.0),
    "M_Dark": ((0.002, 0.001, 0.004), 0.8, 0.0, 0.0),
    k.EYE_MATERIAL: ((1, 1, 1), 0.12, 0.0, 0.0),
    "M_Mouth": ((1, 1, 1), 0.60, 0.0, 0.0),
}
PEACH = Vector((0.57, 0.049, 0.005))
GOLD = Vector((1.0, 0.35, 0.0))
CREAM = (0.97, 0.60, 0.060)
BLUSH = (0.70, 0.035, 0.012)
BUBBLE_RIM = (0.405, 0.078, 0.005)

CENTRE = Vector((0.0, 0.0, 0.415))
RADII = Vector((0.43, 0.39, 0.40))
TRI_BUDGET_BODY = 9600
VOXEL = 0.006
## Rounds of volume-keeping smoothing on the sculpt (titan_kit.remesh_and_sole), as Diamondknite.
RELAX = 14
## How high it floats at rest (m, the body bone's lift).
FLOAT = 0.10  # high enough that the idle bob and the squashes never touch the ground


def on_body(theta: float, phi: float, scale: float = 1.0) -> Vector:
    """A point on the body's ellipsoid: theta degrees round from the front (+ towards +X), phi up."""
    t, p = math.radians(theta), math.radians(phi)
    return CENTRE + Vector((RADII.x * math.cos(p) * math.sin(t), -RADII.y * math.cos(p) * math.cos(t),
                            RADII.z * math.sin(p))) * scale


def body_blobs() -> list:
    blobs: list = [(tuple(CENTRE), tuple(RADII))]
    blobs += k.labelled("Belly", [(tuple(CENTRE + Vector((0, 0.05, -0.04))),
                                   k.scaled((0.40, 0.36, 0.36), K["belly_fullness"]))])
    blobs += k.labelled("Tail", [(tuple(on_body(180, 0, 0.96)), (0.12, 0.10, 0.11))])
    for s in (1, -1):
        blobs += k.labelled(f"{k.side(s)} head bump", [
            ((s * 0.105, -0.018, 0.795), k.scaled((0.064, 0.062, 0.052), K["head_bump_size"]))],
            "Head bumps")
        # Stagger the small round spines so they break the outline from the side as well.
        blobs += k.labelled(f"{k.side(s)} bumps", [
            ((s * 0.405, 0.005, 0.636), (0.052, 0.060, 0.055)),
            ((s * 0.364, -0.078, 0.132), (0.057, 0.064, 0.055)),
            ((s * 0.205, 0.076, 0.006), (0.059, 0.064, 0.052)),
            ((s * 0.18, 0.354, 0.605), (0.053, 0.051, 0.057))], "Bumps")
    return blobs


# ---- paint -----------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    x, y, z = co - CENTRE
    face = k.smoothstep(0.02, -0.34, y) * k.smoothstep(0.39, 0.11, abs(z))
    back = k.smoothstep(0.01, 0.43, y) * k.smoothstep(0.40, 0.04, abs(z))
    return tuple(PEACH.lerp(GOLD, min(1, face + 0.55 * back)))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co - CENTRE
    angle = math.atan2(x, -y)
    level = -0.167 + 0.052 * math.cos(4 * angle) - 0.072 * k.smoothstep(0, 0.4, y)
    belly = k.smoothstep(level + 0.06, level - 0.06, z)
    return belly, k.smoothstep(-0.47, -0.25, z), k.smoothstep(0.04, -0.40, y)


def bubbles(sh: k.Shader) -> None:
    """Paint on a unit sphere so the rings wrap the puffer even when its belly grows.
    Longitude, latitude and angular radius in degrees. Keep a clear window round the face."""
    spots = [(-12, 42, 4.1), (1, 36, 2.4), (14, 43, 3.5), (27, 39, 2.1),
             (4, 55, 1.8), (39, 51, 2.6), (-42, 31, 2.2), (176, 47, 3.7),
             (178, -32, 2.6), (-163, 24, 2.3), (149, -44, 3.8)]
    for s in (-1, 1):
        for theta, phi, r in [(50, 21, 3.9), (64, 15, 2.5), (47, 11, 1.8), (54, -16, 3.0),
                              (39, -20, 4.0), (22, -24, 3.1), (29, -33, 2.3), (46, -38, 3.5),
                              (76, 45, 3.3), (90, 58, 2.0), (99, 21, 2.6), (111, 29, 4.2),
                              (81, -23, 3.4), (99, -29, 2.3), (123, -14, 3.8), (131, 6, 2.5),
                              (148, 15, 3.9), (157, -12, 3.4), (134, -27, 2.3), (143, 41, 2.5)]:
            spots.append((s * theta, phi + s * 1.5, r))
    offset = sh.node("ShaderNodeVectorMath", operation="SUBTRACT")
    sh.link(sh.pos, offset.inputs[0])
    offset.inputs[1].default_value = tuple(CENTRE)
    unit = sh.node("ShaderNodeVectorMath", operation="NORMALIZE")
    sh.link(offset.outputs[0], unit.inputs[0])

    def nearest(field, centre, size):
        dist = sh.node("ShaderNodeVectorMath", operation="DISTANCE")
        sh.link(unit.outputs[0], dist.inputs[0])
        dist.inputs[1].default_value = tuple(centre)
        return sh.math("MINIMUM", field, sh.math("DIVIDE", dist.outputs["Value"], size))

    distance = glint = sh.value(2.0)
    for theta, phi, radius in spots:
        d = (on_body(theta, phi) - CENTRE).normalized()
        side = Vector((0, 0, 1)).cross(d).normalized()
        r = math.radians(radius)
        distance = nearest(distance, d, r)
        glint = nearest(glint, d + (d.cross(side) - side) * (r * 0.28), r)
    rim = sh.ramp(distance, 0.92, 1.06, 1, 0)
    inside = sh.ramp(distance, 0.61, 0.76, 1, 0)
    shine = sh.ramp(glint, 0.12, 0.33, 1, 0)
    sh.tint(sh.math("SUBTRACT", rim, inside), BUBBLE_RIM, 0.94)
    sh.tint(inside, (1, 0.52, 0.11), 0.34)
    sh.tint(shine, (1, 0.83, 0.46))
    sh.add_glow(shine, (0.84, 0.58, 0.17))
    sh.add_height(sh.ramp(distance, 0.1, 1.0, 1, 0), 0.0012)


def shade(sh: k.Shader) -> None:
    sh.colour = sh.mix(sh.colour, sh.mix((0.72, 0.185, 0.027), CREAM, sh.masks[1]), sh.edge(0, 0.11))
    sh.add_glow(sh.masks[2], (0.65, 0.20, 0.0))
    bubbles(sh)
    for x, z, w, h in [(-0.239, 0.712, 0.074, 0.031), (-0.326, 0.651, 0.021, 0.018)]:
        shine = sh.oval((x, 0, z), (0, -1, 0), (w, h), turn=36, soft=0.21)
        sh.tint(shine, (1, 0.57, 0.21))
        sh.add_glow(shine, (0.98, 0.52, 0.21))
    for s in (-1, 1):
        normal = (0.55 * s, -0.84, 0)
        cheek = sh.oval((0.25 * s, -0.35, 0.406), normal, (0.056, 0.026), soft=0.16)
        sh.tint(cheek, BLUSH)
    sh.noise(1.0, size=0.22, amount=0.08)
    sh.noise(1.0, size=0.047, amount=0.035, depth=0.0002)


# ---- hard parts ------------------------------------------------------------------------------
def close_rings(bm, rings):
    """Join a sequence of closed cross sections and cap both ends."""
    for a, b in zip(rings, rings[1:]):
        for i in range(len(a)):
            bm.faces.new((a[i - 1], a[i], b[i], b[i - 1]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1][::-1])


def paddle(root, axis, length, height, name, mat, label, group=""):
    """A curved fan. Cross sections swell into a round end. The two tapered rays and
    the dark blue hem follow the same surface on both sides of the fin."""
    across = axis.normalized()
    up = Vector((0, 0, 1))
    normal = across.cross(up)
    bm = bmesh.new()
    colours = {}
    rings = []
    navy = Vector((0.002, 0.014, 0.064))
    # distance along the paddle, half-height, half-thickness
    for t, h, w in [(0, 0.21, 0.42), (0.24, 0.41, 0.86), (0.40, 0.64, 1),
                    (0.54, 0.86, 1), (0.67, 0.985, 0.94), (0.75, 1, 0.86),
                    (0.82, 0.96, 0.78), (0.90, 0.84, 0.63), (0.95, 0.68, 0.48),
                    (0.98, 0.45, 0.32), (1, 0.12, 0.09)]:
        row = []
        for side in (1, -1):
            for z in [-1, -0.97, -0.88, -0.78, -0.54, -0.40, -0.33, -0.23, -0.16, 0,
                      0.16, 0.23, 0.33, 0.40, 0.54, 0.78, 0.88, 0.97]:
                z *= side
                depth = side * w * math.sqrt(1 - z * z) * 0.18 + 0.22 * t * (1 - t)
                v = bm.verts.new(root + length * (across * t + up * (height * z * h) + normal * depth))
                row.append(v)
                blue = Vector((0.011, 0.125, 0.40)).lerp(Vector((0.075, 0.48, 0.77)), 0.54 + 0.44 * z)
                ray = k.smoothstep(0.24, 0.54, t) * k.smoothstep(0.90, 0.67, t)
                if 0.22 < abs(z) < 0.34:
                    blue = blue.lerp(navy, ray)
                hem = max(k.smoothstep(0.89, 0.98, t), k.smoothstep(0.87, 0.98, abs(z)))
                colours[v] = tuple(blue.lerp(navy, hem))
        rings.append(row)
    close_rings(bm, rings)
    return k.part(name, bm, mat, smooth=True, colours=colours, label=label, group=group)


def build_fins(mats: dict) -> dict:
    out = {}
    for s, bone in ((1, "fin.L"), (-1, "fin.R")):
        root = Vector((0.399 * s, -0.165, 0.370))
        out[bone] = [paddle(root, Vector((s, 0.48, 0)), K["side_fin_size"], 0.42,
                            f"Fin{s}", mats["M_Fin"], f"{k.side(s)} fin", "Side fins")]
    out["tail.2"] = [paddle(Vector((0, 0.448, 0.395)), Vector((0, 1, 0)), K["tail_fin_size"], 0.74,
                            "TailFin", mats["M_Fin"], "Tail fin")]
    return out


def mouth(bvh, mat):
    """A small O with a dark lip curling into the mouth and a tongue lit from below."""
    bm = bmesh.new()
    colours = {}
    ink = (0.004, 0.0005, 0.002)
    throat = (0.19, 0.009, 0.024)
    tongue = (0.80, 0.076, 0.065)
    rings = []
    for i in range(37):
        a = math.radians(-87 + 174 * i / 36)
        u, h = math.sin(a), math.cos(a)
        rim = min(0.34, 0.112 / (h * h))
        split = max(rim + 0.035, 0.53 - 0.42 * (u + 0.24) ** 2)
        pink = tongue if split > rim + 0.036 else throat
        dark = ink if abs(u) > 0.73 else throat
        rows = [(0, 0.005, ink), (rim, 0.009, ink), (rim + 0.018, 0.008, pink),
                (split, 0.006, pink), (split + 0.022, 0.005, dark),
                (0.98 - rim, 0.008, dark), (1 - rim, 0.009, ink), (1, 0.005, ink),
                (1, -0.014, ink), (0, -0.014, ink)]
        row = []
        for t, lift, colour in rows:
            z = 0.41 + 0.052 * h * (2 * t - 1)
            p, _ = k.surface(bvh, (0.041 * u, 0, z), (0, -1, 0))
            v = bm.verts.new(p - Vector((0, lift, 0)))
            colours[v] = colour
            row.append(v)
        rings.append(row)
    close_rings(bm, rings)
    return k.part("Mouth", bm, mat, smooth=True, colours=colours, label="Mouth", facing=Vector((0, -1, 0)))


def eye_detail(name, bm, colour, eye, centre, n, s):
    """Match the kit's eye UVs so the painted details close with the eye."""
    lateral = (Vector((s, 0, 0)) - n * n.x * s).normalized()
    up = (Vector((0, 0, 1)) - n * n.z).normalized()
    uvs = {v: (0.5 + (v.co - centre).dot(lateral), 0.5 + (v.co - centre).dot(up)) for v in bm.verts}
    return k.part(f"{name}{s}", bm, eye.data.materials[0], smooth=True, facing=n,
                  colours={v: colour for v in bm.verts}, uvs=uvs, label=f"{k.side(s)} eye", group="Eyes")


def lower_lid(bvh, eye, centre, n, s, e):
    """The short, swept line under the outer corner on the card."""
    across = Vector((0, 0, 1)).cross(n).normalized()
    up = n.cross(across)
    points, radii = [], []
    for i in range(13):
        t = i / 12
        offset = across * s * (0.113 * t - 0.021) - up * (0.099 - 0.033 * t + 0.019 * t * t)
        hit, _ = k.surface(bvh, centre + offset * e + n * 0.12, -n)
        points.append(hit + n * 0.0025)
        radii.append((0.0015 + 0.0055 * math.sin(math.pi * t)) * e)
    return eye_detail("LowerLid", k.tube(points, radii, 7), (0.002, 0.001, 0.004), eye, centre, n, s)


def star(eye, centre, n, s, e):
    """A four-point reflection laid on the iris."""
    bvh = k.body_bvh(eye)
    across = Vector((0, 0, 1)).cross(n).normalized()
    up = n.cross(across)
    bm = bmesh.new()

    def point(x, y, lift):
        offset = across * (0.035 - 0.004 * s + x) + up * (-0.009 + y)
        hit, _ = k.surface(bvh, centre + offset * e + n * 0.12, -n)
        return bm.verts.new(hit + n * (lift * e))

    top = point(0, 0, 0.003)
    back = point(0, 0, -0.005)
    outline = []
    for i in range(16):
        a = math.tau * i / 16
        r = (0.021, 0.011, 0.008, 0.011)[i % 4]
        outline.append(point(r * math.cos(a), r * math.sin(a), 0.002))
    for i, v in enumerate(outline):
        bm.faces.new((top, outline[i - 1], v))
        bm.faces.new((back, v, outline[i - 1]))
    return eye_detail("Star", bm, (1, 1, 1), eye, centre, n, s)


def build_face(body, mats: dict) -> dict:
    bvh = k.body_bvh(body)
    out = {"mouth": [mouth(bvh, mats["M_Mouth"])]}
    e = K["eye_size"]
    for s, bone in ((1, "eye.L"), (-1, "eye.R")):
        direction = on_body(23 * s, 15) - CENTRE
        eyes = k.cartoon_eye(bvh, CENTRE, direction, mats, s, size=(0.095 * e, 0.093 * e),
                             white=(0.96, 0.99, 1), iris_share=(0.69, 0.73),
                             look=(-0.045, -0.026), lid_width=0.010 * e)
        loc, n = k.surface(bvh, CENTRE, direction)
        # A cool crescent of reflected light low down in otherwise black glass.
        mesh = eyes[0].data
        paint = mesh.color_attributes[k.PART_PAINT].data
        for v in mesh.vertices:
            c = paint[v.index].color
            if 0.005 < c[2] < 0.25:
                low = k.smoothstep(0.01, -0.046, (v.co.z - loc.z) / e)
                paint[v.index].color = (0.001 + low * 0.024, 0.002 + low * 0.045, 0.006 + low * 0.074, 1)
        eyes.append(star(eyes[0], loc, n, s, e))
        eyes.append(lower_lid(bvh, eyes[0], loc, n, s, e))
        out[bone] = eyes
    return out


# ---- skeleton --------------------------------------------------------------------------------
def bone_specs() -> list:
    c = CENTRE
    return [
        ("root", (0, 0, 0), (0, 0.25, 0), None),
        ("body", (0, 0, 0.05), tuple(c), "root"),
        ("top", tuple(c), (0, 0, 0.8), "body"),
        ("fin.L", tuple(on_body(80, 2, 0.6)), tuple(on_body(90, 2, 1.3)), "body"),
        ("fin.R", tuple(on_body(-80, 2, 0.6)), tuple(on_body(-90, 2, 1.3)), "body"),
        ("tail.1", tuple(on_body(180, 0, 0.6)), tuple(on_body(180, 0, 1.0)), "body"),
        ("tail.2", tuple(on_body(180, 0, 1.0)), tuple(on_body(180, 0, 1.4)), "tail.1"),
        ("eye.L", tuple(on_body(24, 12, 0.7)), tuple(on_body(24, 12, 1.05)), "body"),
        ("eye.R", tuple(on_body(-24, 12, 0.7)), tuple(on_body(-24, 12, 1.05)), "body"),
        ("mouth", tuple(on_body(0, -14, 0.7)), tuple(on_body(0, -14, 1.05)), "body"),
    ]


# ---- clips (docs/art-style.md, Movement) -------------------------------------------------------
# A floater has no feet to plant: its weight shows in the bob (the body leads, the fins and the tail
# follow a beat later), in squash before a push and in overshoot after it.
IDLE_FRAMES = 90  # 3 s


def idle_pose(t: float) -> tuple:
    """Bobbing in the water: up and down once a loop with a slow roll, the body a little fuller at
    the bottom of the bob (it settles into the water), the fins paddling twice a loop a beat after
    the body, the tail swaying after them, the eyes drifting."""
    w = 2 * math.pi * t
    bob = math.sin(w)
    rot = {
        "body": (3.0 * math.sin(w + 0.6), 0, 3.5 * math.sin(w)),
        "fin.L": (0, 17 * math.sin(2 * w - 0.55), 9 * math.sin(2 * w + 0.2)),
        "fin.R": (0, -17 * math.sin(2 * w - 0.60), -9 * math.sin(2 * w - 0.1)),
        "tail.1": (0, 0, 9 * math.sin(w - 0.9)),
        "tail.2": (0, 0, 15 * math.sin(w - 1.6)),
        "eye.L": (0, 0, 3 * math.sin(w + 2.0)),
        "eye.R": (0, 0, 3 * math.sin(w + 2.0)),
    }
    loc = {"body": (0, 0, FLOAT + 0.035 * bob)}
    scale = {"body": 1.0 - 0.018 * bob}  # fullest at the bottom of the bob, at rest size where the loop starts
    return rot, loc, scale


ATTACK_FRAMES = 48
ATTACK_KEYS = [  # frame, rotations, locations, scales
    (0, {}, {"body": (0, 0, FLOAT)}, {}),
    # anticipation: draws back and down, squashes small, fins folded back
    (9, {"body": (-10, 0, 0), "fin.L": (0, -35, -10), "fin.R": (0, 35, 10), "tail.1": (14, 0, 0)},
     {"body": (0, 0.08, FLOAT - 0.02)}, {"body": 0.88, "mouth": 0.7}),
    # the puff: fast, up and forward
    (13, {"body": (8, 0, 0), "fin.L": (0, 24, 10), "fin.R": (0, -24, -10), "tail.2": (0, 0, 20)},
     {"body": (0, -0.20, FLOAT + 0.12)}, {"body": 1.36, "mouth": 1.5}),
    # overshoot: a little too big and too far
    (16, {"body": (10, 0, 0), "fin.L": (0, 28, 12), "fin.R": (0, -28, -12), "tail.2": (0, 0, -18)},
     {"body": (0, -0.24, FLOAT + 0.13)}, {"body": 1.42, "mouth": 1.55}),
    # hold, wobbling
    (22, {"body": (4, 0, 0), "fin.L": (0, 17, 8), "fin.R": (0, -17, -8), "tail.2": (0, 0, 16)},
     {"body": (0, -0.21, FLOAT + 0.11)}, {"body": 1.33, "mouth": 1.45}),
    (27, {"body": (6, 0, 0), "fin.L": (0, 22, 10), "fin.R": (0, -22, -10), "tail.2": (0, 0, -12)},
     {"body": (0, -0.21, FLOAT + 0.12)}, {"body": 1.37, "mouth": 1.45}),
    # lets the air out, shrinking past rest as it drifts back
    (37, {"body": (-4, 0, 0), "fin.L": (0, -12, 0), "fin.R": (0, 12, 0)},
     {"body": (0, 0.02, FLOAT - 0.01)}, {"body": 0.95, "mouth": 0.9}),
    (48, {}, {"body": (0, 0, FLOAT)}, {}),
]

HIT_FRAMES = 24
HIT_KEYS = [  # struck from the front: knocked back and squashed, eyes squeezed, wobbling back
    (0, {}, {"body": (0, 0, FLOAT)}, {}),
    (3, {"body": (-16, 0, 6), "fin.L": (0, -30, 0), "fin.R": (0, 30, 0)},
     {"body": (0, 0.12, FLOAT - 0.015)}, {"body": 0.86, "eye.L": 0.8, "eye.R": 0.8}),
    (8, {"body": (-8, 0, -4), "fin.L": (0, 20, 0), "fin.R": (0, -20, 0)},
     {"body": (0, 0.15, FLOAT + 0.02)}, {"body": 1.06, "eye.L": 0.9, "eye.R": 0.9}),
    (14, {"body": (4, 0, 2)}, {"body": (0, 0.06, FLOAT)}, {"body": 0.97}),
    (19, {"body": (-1.5, 0, 0)}, {"body": (0, 0.01, FLOAT)}, {"body": 1.01}),
    (24, {}, {"body": (0, 0, FLOAT)}, {}),
]


FACE_PIVOTS = {
    "mouth": Vector((0, -0.423, 0.41)) - on_body(0, -14, 0.7),
    **{bone: on_body(s * 23, 15, 1.10) - on_body(s * 24, 12, 0.7)
       for s, bone in ((1, "eye.L"), (-1, "eye.R"))},
}


def lagged(keys: list, frames: int, delays: dict):
    """A pose function over the key poses where the tail bones follow the body's turn and lean a few
    frames later (follow-through), each later than the one before."""
    def pose(t: float) -> tuple:
        frame = t * frames
        rot, loc, scale = k.keyed(keys, frame)
        fade = k.settled(keys, frame)  # at rest by the last frame
        for bone, (delay, share) in delays.items():
            late = frame - delay
            x = k.spline(keys, late, "body", 0, 0) * fade
            z = k.spline(keys, late, "body", 0, 2) * fade
            own = rot.get(bone, (0.0, 0.0, 0.0))
            rot[bone] = (own[0] - x * share, own[1], own[2] - z * share * 1.5)
        # Scale from the face instead of pulling it away from the body during a puff or hit.
        for bone, offset in FACE_PIVOTS.items():
            if bone in scale:
                loc[bone] = tuple(offset * (1 - scale[bone]))
        return rot, loc, scale
    return pose


TAIL_LAG = {"tail.1": (2.0, 0.8), "tail.2": (4.0, 1.2)}

WALK_FRAMES = 30


def walk_pose(t: float) -> tuple:
    """Swimming forward on the spot (one loop, two strokes): it tips into each stroke, the fins
    sweep back together and recover, the body surges a little forward and up on each stroke and
    the tail sweeps side to side a beat behind."""
    w = 2 * math.pi * t
    stroke = math.sin(2 * w)
    rot = {
        "body": (6 + 3 * math.sin(2 * w + 0.5), 0, 4 * math.sin(w)),
        "fin.L": (0, 34 * stroke, 12 * math.sin(2 * w + 1.2)),
        "fin.R": (0, -34 * stroke, -12 * math.sin(2 * w + 1.2)),
        "tail.1": (0, 0, 16 * math.sin(w - 0.8)),
        "tail.2": (0, 0, 24 * math.sin(w - 1.5)),
    }
    loc = {"body": (0, -0.02 * math.sin(2 * w - 0.6), FLOAT + 0.02 + 0.025 * math.sin(2 * w - 0.6))}
    scale = {"body": 1.0 + 0.015 * math.sin(2 * w + 1.0)}
    return rot, loc, scale


def main() -> None:
    a = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = k.soft_body("Bubbo", body_blobs(), VOXEL, TRI_BUDGET_BODY, sole=False, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.53, ao=0.42,
                top=0.045, rich=0.42, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.12)
    # The reflections are drawn. Keep the studio lights from whitening an entire pupil.
    for mat in (mats[k.EYE_MATERIAL], body.data.materials[0], mats["M_Mouth"]):
        bsdf = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Specular IOR Level"].default_value = 0.0
    face = build_face(body, mats)
    fins = build_fins(mats)
    rig = k.build_rig("Bubbo", bone_specs())
    k.skin_body(body, rig)
    k.merge_groups(body, {"eye.L": "body", "eye.R": "body", "mouth": "body", "fin.L": "body", "fin.R": "body"})
    k.attach_parts(body, {**face, **fins})
    k.build_clips(rig, idle_pose, k.sampled(lagged(ATTACK_KEYS, ATTACK_FRAMES, TAIL_LAG), ATTACK_FRAMES),
                  idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(lagged(HIT_KEYS, HIT_FRAMES, TAIL_LAG), HIT_FRAMES),
                         "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    k.finish(TITAN_ID, a, body, rig, [p for parts in (*face.values(), *fins.values()) for p in parts])


main()
