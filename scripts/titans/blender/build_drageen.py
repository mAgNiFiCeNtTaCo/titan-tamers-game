"""Builds Drageen (the tall, winged dragon) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_drageen.py -- \
      --out assets/titans/drageen.glb --blend-dir <scratch folder> [--overrides knobs.json] [--parts-out drageen.parts.json]
The shared steps are in titan_kit.py; the recipe is docs/titan-bar.md.

From the card: a tall, thin blue dragon covered in red and dark blue spots, a yellow leaf-shaped
belly with dark veins, big round black eyes and a smile, pointed ears and a red crest of spikes,
thin arms with grey claws held up, long legs with red-clawed toes, a long tail ending in a red
flame, and yellow wings on blue spars with red tips. Its idle flaps the wings slowly; its move
`attack` raises them and sweeps a gust forward. About 2.0 m to the wing tips; front faces -Y.

The crest curls over a wine-red heart. The gold wings sweep up into red hooks, with a deep
scallop between each pair of fingers. The tail flame has painted seams of light on both sides.
The feet hold their ground in `idle` (breathing, slow wing beats with the tail and head following),
`attack` (a crouch with the wings drawn high and back, a fast forward sweep, overshoot and settle),
`hit` and `walk` (a long-legged stride on the spot).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)

TITAN_ID = "drageen"
## Shape knobs (titan_kit, "Shape knobs"): each default is the number the committed model is built with.
KNOBS = [
    k.knob("wing_span", "Wing span", "Wings", 1.0, 0.8, 1.2, "x"),
    k.knob("tail_length", "Tail length", "Tail", 1.0, 0.8, 1.25, "x"),
    k.knob("crest_length", "Crest length", "Crest", 1.0, 0.7, 1.4, "x"),
    k.knob("ear_length", "Ear length", "Ears", 0.17, 0.13, 0.18, "m"),
    k.knob("belly_roundness", "Belly roundness", "Belly", 1.0, 0.9, 1.15, "x"),
    k.knob("tail_flame_size", "Tail flame size", "Tail flame", 1.0, 0.85, 1.3, "x"),
]
K = k.knob_values(TITAN_ID, KNOBS)
PALETTE = {  # name: (linear colour, roughness, metallic, emission)
    "M_Paint": ((1, 1, 1), 0.83, 0.0, 0.0),
    "M_Spar": ((0.001, 0.056, 0.312), 0.76, 0.0, 0.0),
    "M_Red": ((0.49, 0.001, 0.034), 0.7, 0.0, 0.0),
    "M_Claw": ((0.115, 0.14, 0.17), 0.4, 0.18, 0.0),
    k.EYE_MATERIAL: ((1, 1, 1), 0.91, 0.0, 0.0),
    "M_Iris": ((0.028, 0.043, 0.102), 0.7, 0.0, 0.0),
    "M_Pupil": ((0.001, 0.001, 0.005), 0.75, 0.0, 0.0),
    "M_Dark": ((0.001, 0.002, 0.012), 0.86, 0.0, 0.0),
    k.FLAME_MATERIAL: ((1, 1, 1), 0.7, 0.0, 0.0),
}
BLUE = Vector((0.001, 0.189, 0.69))
BLUE_BACK = Vector((0.0004, 0.039, 0.26))
LEAF = (0.78, 0.57, 0.0001)
SPOT_RED = (0.43, 0.0003, 0.028)
SPOT_BLUE = (0.001, 0.019, 0.16)

HEAD = Vector((0.0, -0.03, 1.62))
SNOUT = Vector((0.0, -0.16, 1.565))
ARM = [(0.19, 0.0, 1.31), (0.35, -0.02, 1.10), (0.47, -0.07, 1.20)]  # shoulder, elbow, wrist (+X)
LEG = [(0.10, 0.02, 0.80), (0.12, -0.03, 0.43), (0.13, 0.03, 0.11)]  # hip, knee, ankle
TAIL = [((0.0, 0.14, 0.80), 0.075), ((0.12, 0.30, 0.66), 0.055), ((0.28, 0.40, 0.52), 0.045),
        ((0.44, 0.44, 0.48), 0.04), ((0.58, 0.44, 0.56), 0.035)]
TAIL = [(k.stretched(TAIL[0][0], p, K["tail_length"]), r) for p, r in TAIL]  # the knob stretches it from its root
WING_ROOT = (0.11, 0.13, 1.33)
WRIST = (0.52, 0.24, 1.88)
# Keep the four original tail joints. The skin sweeps further out and turns up at the tip.
PLUME = [((0, 0.13, 0.81), 0.071), ((0.175, 0.265, 0.70), 0.05),
         ((0.36, 0.34, 0.61), 0.042), ((0.535, 0.36, 0.581), 0.036),
         ((0.675, 0.35, 0.58), 0.032), ((0.797, 0.32, 0.635), 0.031)]
PLUME = [(k.stretched(PLUME[0][0], p, K["tail_length"]), r) for p, r in PLUME]
TRI_BUDGET_BODY = 10900
VOXEL = 0.008
## Rounds of volume-keeping smoothing on the sculpt (titan_kit.remesh_and_sole), as Diamondknite.
RELAX = 14


def sx(p, s: int) -> Vector:
    return Vector((p[0] * s, p[1], p[2]))


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    belly = K["belly_roundness"]
    blobs: list = k.labelled("Belly", [((0, 0.0, 1.04), (0.232 * belly, 0.177 * belly, 0.32))])
    blobs += k.labelled("Chest", [((0, 0.0, 1.27), (0.17, 0.145, 0.16))])
    blobs += k.labelled("Hips", [((0, 0.02, 0.82), (0.17, 0.14, 0.12))])  # pelvis
    blobs += k.labelled("Head", [(tuple(HEAD), (0.194, 0.163, 0.179))])
    blobs += k.labelled("Snout", [(tuple(SNOUT), (0.132, 0.083, 0.085))])
    blobs += k.labelled("Head", [((0, 0.04, 1.71), (0.14, 0.12, 0.08))])  # the round crown
    blobs += k.labelled("Neck", k.chain((0, 0.0, 1.38), (0, -0.02, 1.52), 0.09, 0.085, 2))
    for s in (1, -1):
        arm, leg = f"{k.side(s)} arm", f"{k.side(s)} leg"
        blobs += k.labelled(arm, k.chain(sx(ARM[0], s), sx(ARM[1], s), 0.043, 0.033, 5), "Arms")
        blobs += k.labelled(arm, k.chain(sx(ARM[1], s), sx(ARM[2], s), 0.034, 0.033, 4), "Arms")
        blobs += k.labelled(f"{k.side(s)} hand", [(tuple(sx(ARM[2], s) + Vector((0.02 * s, -0.01, 0.02))), (0.052, 0.04, 0.056))],
                            "Hands")
        # A gentle outward bow above the ankle and a wide, splayed forefoot.
        path = [(LEG[0], 0.071), ((0.134, -0.016, 0.61), 0.053), ((0.157, -0.03, 0.42), 0.044),
                ((0.168, 0.005, 0.24), 0.043), ((0.168, 0.02, 0.1), 0.051)]
        blobs += k.labelled(leg, k.path_chain([(sx(p, s), r) for p, r in path], steps=5), "Legs")
        foot = [((0.173 * s, -0.028, 0.046), (0.083, 0.106, 0.052))]
        for x, y in ((0.159, -0.126), (0.22, -0.105), (0.26, -0.058)):
            foot += [((x * s, y, 0.041), (0.041, 0.062, 0.04))]
        blobs += k.labelled(f"{k.side(s)} foot", foot, "Feet")
    blobs += k.labelled("Tail", k.path_chain(PLUME, steps=6))
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    light = 0.66 * k.smoothstep(0.94, -0.52, n.y) + 0.34 * k.smoothstep(-0.7, 0.85, n.z)
    blue = BLUE_BACK.lerp(BLUE, light)
    sheen = k.smoothstep(0.48, 0.98, -0.42 * n.x - 0.82 * n.y + 0.38 * n.z)
    return tuple(blue.lerp(Vector((0.046, 0.395, 0.84)), sheen * 0.56))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    h = (z - 1.038) / 0.303
    f = (x / (0.208 * K["belly_roundness"])) ** 2 * (1.0 + 0.73 * max(h, 0)) + h * h
    leaf = k.smoothstep(1.36, 0.64, f) * k.smoothstep(-0.012, -0.073, y)
    face = k.smoothstep(1.44, 1.50, z) * k.smoothstep(-0.01, -0.09, y)
    return leaf, (1 - leaf) * (1 - face), 0.0


def shade(sh: k.Shader) -> None:
    sh.spots(sh.masks[1], 0.103, 0.222, SPOT_RED, bump=0.0003, seed_scale=(1.17, 1, 0.96))
    sh.spots(sh.masks[1], 0.119, 0.209, SPOT_BLUE, seed_scale=(1.03, 0.94, 0.84))
    # Keep a broken trail of spots right along the visible sides of the long, narrow limbs.
    for s in (1, -1):
        for x, z, r, colour in [(0.074, 1.371, 0.018, SPOT_RED), (0.212, 1.283, 0.016, SPOT_BLUE),
                                (0.275, 1.21, 0.017, SPOT_RED), (0.347, 1.108, 0.019, SPOT_RED),
                                (0.443, 1.179, 0.013, SPOT_BLUE), (0.498, 1.227, 0.018, SPOT_RED),
                                (0.137, 0.635, 0.018, SPOT_RED), (0.155, 0.466, 0.016, SPOT_BLUE),
                                (0.177, 0.305, 0.018, SPOT_RED), (0.152, 0.165, 0.016, SPOT_BLUE)]:
            spot = sh.oval((x * s, 0, z + 0.009 * s), (0, -1, 0), (r, r * 1.22), turn=-19 * s)
            sh.tint(spot, colour)
    sh.region(0, LEAF, line_dark=0.99, line_width=0.143)
    leaf = sh.edge(0)
    sh.chevrons(leaf, spacing=0.097, slope=-0.92, dark=0.998, depth=0.0016, z0=0.837,
                line=0.132, centre_line=0.014)
    sh.noise(1.0, size=0.138, amount=0.105)
    sh.noise(1.0, size=0.036, amount=0.042, depth=0.00022)


# ---- 3. hard parts ---------------------------------------------------------------------------
def lock(name, mat, path, radius, mode, label, group=""):
    """A swept, pointed lock. Keep the broad face towards the viewer even round a tight curl."""
    bm = bmesh.new()
    colours, uvs = {}, {}
    rings = []
    sides = 12
    flame = mode == "fire"
    for i, (p, width) in enumerate(zip(path, radius)):
        t = i / (len(path) - 1)
        d = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        across = Vector((d.z, 0, -d.x)).normalized()
        front = across.cross(d).normalized()
        row = []
        for j in range(sides):
            a = math.tau * j / sides
            lit = abs(math.sin(a))
            v = bm.verts.new(p + (across * math.cos(a) + front * (0.64 * math.sin(a))) * width)
            row.append(v)
            col = Vector((0.28, 0.001, 0.082)).lerp(Vector((0.786, 0.004, 0.196)), lit)
            if flame:
                heat = k.smoothstep(0.63, 1, lit) * k.smoothstep(0.79, 0.37, t)
                col = col.lerp(Vector((1, 0.08, 0.355)), heat)
                col = col.lerp(Vector((1, 0.81, 0.48)), heat ** 4)
                uvs[v] = (j / sides, t)
            elif mode == "ear":
                base = BLUE_BACK.lerp(Vector(LEAF), k.smoothstep(0, 0.32, t) * lit ** 3)
                col = base.lerp(col, k.smoothstep(0.32, 0.72, t + 0.14 * (1 - lit)))
            else:
                heart = k.smoothstep(0.63, 1, lit) * k.smoothstep(0.64, 0.4, t)
                col = col.lerp(Vector((0.17, 0.003, 0.095)), heart)
            colours[v] = tuple(col)
        rings.append(row)
    for lo, hi in zip(rings, rings[1:]):
        for j in range(sides):
            bm.faces.new((lo[j - 1], lo[j], hi[j], hi[j - 1]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    return k.part(name, bm, mat, smooth=True, colours=colours, uvs=uvs, label=label, group=group)


EYE_SIZE = (0.052, 0.059)


def eye_seats(body):
    """Soften the join between forehead and broad muzzle. The eyes sit nearly upright here."""
    bvh = k.body_bvh(body)
    for s in (1, -1):
        p, _ = k.surface(bvh, (s * 0.075, 0, 1.659), (0, -1, 0))
        normal = Vector((s * 0.34, -1, 0.145)).normalized()
        for v in body.data.vertices:
            delta = v.co - p
            if abs(delta.y) > 0.084:
                continue
            radius = math.hypot(delta.x / EYE_SIZE[0], delta.z / EYE_SIZE[1])
            v.co -= normal * (delta.dot(normal) * k.smoothstep(1.57, 0.42, radius))
    body.data.update()


def build_face(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = []
    for s in (1, -1):
        eyes = k.cartoon_eye(bvh, (s * 0.075, 0, 1.659), (0, -1, 0), mats, s, size=EYE_SIZE,
                             lid_width=0.007, segs=36)
        # Widen the main reflection around its high point, keeping the blink UVs in step.
        glint = eyes[1].data
        centre = glint.vertices[0].co.copy()
        uv = glint.uv_layers.active.data
        origin = next(uv[l.index].uv.copy() for l in glint.loops if l.vertex_index == 0)
        for v in glint.vertices:
            v.co = centre.lerp(v.co, 1.52)
        for loop in glint.loops:
            uv[loop.index].uv = origin.lerp(uv[loop.index].uv, 1.52)
        parts += eyes
        ear = HEAD + Vector((0.139 * s, 0.003, 0.056))
        length = K["ear_length"]
        path = [ear + sx((x, y, z), s) * length for x, y, z in
                [(0, 0, 0), (0.14, 0.02, 0.2), (0.22, 0.06, 0.4), (0.25, 0.08, 0.65),
                 (0.24, 0.1, 0.88), (0.21, 0.12, 1.11), (0.19, 0.15, 1.31)]]
        parts.append(lock(f"Ear{s}", mats["M_Paint"], path, [0.031, 0.052, 0.059, 0.055, 0.04, 0.022, 0.002],
                          "ear", f"{k.side(s)} ear", "Ears"))
        loc, _ = k.surface(bvh, SNOUT, (0.193 * s, -1, 0.315))
        parts.append(k.part(f"Nostril{s}", k.ellipsoid(loc, Vector((0.009, 0.008, 0.012)), (10, 5)),
                            mats["M_Dark"], smooth=True, label="Nose"))

    # A wide little double curve turning up into dimples on the cheeks.
    smile, widths = [], []
    for i in range(27):
        t = (i - 13) / 13
        z = 1.547 + 0.037 * t ** 4 - 0.009 * math.sin(math.pi * t) ** 2
        p, n = k.surface(bvh, (0.109 * t, -0.06, z), (0, -1, 0))
        smile.append(p + n * 0.002)
        widths.append(0.006 + 0.002 * abs(t))
    parts.append(k.part("Smile", k.tube(smile, widths, 9), mats["M_Dark"], smooth=True, label="Mouth"))
    for s in (1, -1):
        arc = []
        for i in range(-3, 4):
            x = (0.109 + i * 0.005) * s
            p, n = k.surface(bvh, (x, -0.06, 1.583 + i * 0.002 - 0.00075 * i * i), (0, -1, 0))
            arc.append(p + n * 0.001)
        parts.append(k.part(f"Dimple{s}", k.tube(arc, [0.001, 0.004, 0.006, 0.008, 0.006, 0.004, 0.001], 7),
                            mats["M_Dark"], smooth=True, label="Mouth"))

    for i, (y, height, width, turn) in enumerate([(-0.107, 0.29, 0.098, 1), (0.003, 0.216, 0.096, -1),
                                                   (0.089, 0.149, 0.071, 1)]):
        root = Vector((0, y, 1.708 - 0.012 * i))
        path = [root + Vector((x * width * turn, t * 0.112, t * height)) * K["crest_length"]
                for t, x in [(0, 0), (0.15, 0), (0.32, -0.08), (0.48, -0.18),
                             (0.63, -0.25), (0.78, -0.21), (0.91, -0.07), (1, 0.12)]]
        parts.append(lock(f"Crest{i}", mats["M_Paint"], path,
                          [width * f for f in (0.43, 0.88, 1, 0.91, 0.69, 0.43, 0.2, 0.02)], "crest", "Crest"))
    return parts


def build_claws(body, mats: dict) -> dict:
    """Three grey claws on each hand (they ride the hand bones), three red claws on each foot."""
    bvh = k.body_bvh(body)
    out = {}
    for s, side in ((1, "L"), (-1, "R")):
        hand = sx(ARM[2], s) + Vector((0.02 * s, -0.01, 0.02))
        claws = []
        for j, angle in enumerate((25, 52, 81)):
            a = math.radians(angle)
            d = Vector((s * math.sin(a), -0.27, math.cos(a))).normalized()
            loc, _ = k.surface(bvh, hand, d)
            claw = k.claw(loc - d * 0.019, d, 0.127 if j < 2 else 0.088, 0.024, 0.085, rings=4)
            claws.append(k.part(f"HandClaw{s}_{j}", claw, mats["M_Claw"], smooth=True,
                                label=f"{k.side(s)} hand claws", group="Claws"))
        out[f"hand.{side}"] = claws
        toes = []
        for j, (x, y, lean) in enumerate([(0.159, -0.126, 0.12), (0.22, -0.105, 0.62), (0.26, -0.058, 1.45)]):
            d = Vector((lean * s, -1, 0.1)).normalized()
            loc, _ = k.surface(bvh, sx((x, y, 0.04), s), d)
            claw = k.claw(loc - d * 0.024, d, 0.128, 0.029, 0.31, rings=5)
            toes.append(k.part(f"Toe{s}_{j}", claw, mats["M_Red"], smooth=True,
                               label=f"{k.side(s)} toe claws", group="Claws"))
        out[f"foot.{side}"] = toes
    return out


def wing(s: int, mats: dict) -> list:
    """Three billowing panels joined along the ribs. Two quadratic curves per panel describe
    the arch and the scallop. Paint red into the corners of the membrane on both sides."""
    w = {"label": f"{k.side(s)} wing", "group": "Wings", "smooth": True}
    top = [(0.078, 1.374), (0.32, 1.385), (0.555, 1.50), (0.671, 1.56),
           (0.718, 1.69), (0.77, 1.84), (0.725, 1.978)]
    bottom = [(0.078, 1.278), (0.487, 1.44), (0.76, 1.034), (0.748, 1.485),
              (0.997, 1.295), (0.761, 1.807), (0.933, 1.659)]
    divisions, ribs = 10, 12
    end = divisions * 3

    def curve(points, i):
        j = 2 * min(2, i // divisions)
        u = i / divisions - 0.5 * j
        a, b, c = map(Vector, points[j:j + 3])
        return a.lerp(b, u).lerp(b.lerp(c, u), u)

    def at(i, j):
        u, v = i / divisions, j / ribs
        x, z = curve(top, i).lerp(curve(bottom, i), v)
        x += 0.035 * math.sin(math.pi * v) * k.smoothstep(2, 3, u)
        y = 0.066 + 0.213 * x + 0.033 * math.sin(math.pi * v) * abs(math.sin(math.pi * u))
        return sx((0.078 + (x - 0.078) * K["wing_span"], y, z), s)

    bm, colours = bmesh.new(), {}
    faces = []
    for side in (-1, 1):
        rows = []
        for i in range(end + 1):
            u = i / divisions
            a = abs(math.sin(math.pi * u))
            row = []
            for j in range(ribs + 1):
                v = j / ribs
                p = at(i, j) + Vector((0, side * (0.002 + 0.009 * (1 - v)), 0))
                vert = bm.verts.new(p)
                row.append(vert)
                gold = Vector((0.60, 0.366, 0.001)).lerp(Vector((0.98, 0.847, 0.045)),
                                                        0.2 + 0.8 * a ** 0.6 * math.sin(math.pi * v) ** 0.4)
                # Extend the red cap along the very last finger, from the high hook to its point.
                red = k.smoothstep(0.53, 0.62, v - 1.18 * abs(round(u) - u)) * min(1, u)
                red = max(red, k.smoothstep(2.59, 2.7, u))
                ruby = Vector((0.41, 0.001, 0.103)).lerp(Vector((0.784, 0.003, 0.19)), 0.2 + 0.8 * a)
                colours[vert] = tuple(gold.lerp(ruby, red))
            rows.append(row)
        for left, right in zip(rows, rows[1:]):
            for j in range(ribs):
                bm.faces.new((left[j], right[j], right[j + 1], left[j + 1]))
        faces.append(rows)

    # Close the rim between the two skins.
    def rim(rows):
        return [r[0] for r in rows] + rows[-1][1:] + [r[-1] for r in rows[-2::-1]] + rows[0][-2:0:-1]

    f, b = map(rim, faces)
    for i in range(len(f)):
        bm.faces.new((f[i - 1], f[i], b[i], b[i - 1]))
    parts = [k.part(f"Membrane{s}", bm, mats["M_Paint"], colours=colours, **w)]
    edge = [at(i, 0) for i in range(end + 1)]
    widths = [0.023 - 0.012 * i / end - 0.009 * k.smoothstep(26, 30, i) for i in range(end + 1)]
    # Lay the curve flat for the sweep so the tube's up axis stays clear of the tangent.
    arch = k.tube([Vector((p.x, p.z, -p.y)) for p in edge], widths, 9)
    for v in arch.verts:
        v.co = (v.co.x, -v.co.z, v.co.y)
    parts.append(k.part(f"Arch{s}", arch, mats["M_Spar"], **w))
    for i in (divisions, divisions * 2):
        points = [at(i, j) for j in range(9)]
        parts.append(k.part(f"Spar{s}_{i}", k.tube(points, [0.017 - j * 0.0018 for j in range(9)], 8),
                            mats["M_Spar"], **w))
    return parts


def build_tail_flame(mats: dict) -> list:
    """Four curling tongues. Their UVs run from the root to the tip for the game's flame shader."""
    tip = Vector(PLUME[-1][0])
    size = K["tail_flame_size"]
    parts = []
    for i, (dx, dy, dz, curl, width) in enumerate([(0.092, 0.012, 0.294, 0.063, 0.083),
                                                  (0.224, -0.018, 0.292, -0.052, 0.09),
                                                  (0.307, 0.011, 0.122, -0.093, 0.083),
                                                  (0.225, 0.018, -0.036, -0.052, 0.063)]):
        d = Vector((dx, dy, dz))
        across = Vector((dz, 0, -dx)).normalized()
        path = []
        for t in (0, 0.14, 0.3, 0.48, 0.65, 0.8, 0.92, 1):
            bend = curl * (t * t - 0.65 * math.sin(math.pi * t))
            base = Vector((-0.018, dy, 0.028 - 0.021 * i))
            path.append(tip + (base + d * t + across * bend) * size)
        widths = [width * f * size for f in (0.32, 0.77, 1, 0.91, 0.67, 0.42, 0.19, 0.024)]
        parts.append(lock(f"TailFlame{i}", mats[k.FLAME_MATERIAL], path, widths, "fire", "Tail flame"))
    return parts


# ---- 4. skeleton and clips -------------------------------------------------------------------
def bone_specs() -> list:
    specs = [
        ("root", (0, 0, 0), (0, 0.25, 0), None),
        ("hips", (0, 0.02, 0.82), (0, 0.01, 1.02), "root"),
        ("spine", (0, 0.01, 1.02), (0, 0.0, 1.22), "hips"),
        ("chest", (0, 0.0, 1.22), (0, 0.0, 1.38), "spine"),
        ("neck", (0, 0.0, 1.38), (0, -0.02, 1.52), "chest"),
        ("head", (0, -0.02, 1.52), (0, -0.03, 1.74), "neck"),
    ]
    for s, side in ((1, "L"), (-1, "R")):
        specs += [
            (f"upperarm.{side}", tuple(sx(ARM[0], s)), tuple(sx(ARM[1], s)), "chest"),
            (f"forearm.{side}", tuple(sx(ARM[1], s)), tuple(sx(ARM[2], s)), f"upperarm.{side}"),
            (f"hand.{side}", tuple(sx(ARM[2], s)), tuple(sx((0.53, -0.09, 1.28), s)), f"forearm.{side}"),
            (f"thigh.{side}", tuple(sx(LEG[0], s)), tuple(sx(LEG[1], s)), "hips"),
            (f"shin.{side}", tuple(sx(LEG[1], s)), tuple(sx(LEG[2], s)), f"thigh.{side}"),
            (f"foot.{side}", tuple(sx(LEG[2], s)), tuple(sx((0.135, -0.14, 0.03), s)), f"shin.{side}"),
            (f"wing.{side}", tuple(sx(WING_ROOT, s)), tuple(sx(WRIST, s)), "chest"),
        ]
    parent = "hips"
    for i in range(len(TAIL) - 1):
        specs.append((f"tail.{i + 1}", TAIL[i][0], TAIL[i + 1][0], parent))
        parent = f"tail.{i + 1}"
    return specs


# ---- 5. clips (docs/art-style.md, Movement) ----------------------------------------------------
# Long legs on small feet: the feet are held where they stand (LEGS, titan_kit.plant_feet); the wings
# ride one bone each, so their weight shows in timing: they lag the chest on the way up and down.
TAIL_BONES = [f"tail.{i}" for i in range(1, len(TAIL))]
IDLE_FRAMES = 90  # 3 s


def idle_pose(t: float) -> tuple:
    """Slow wing beats (up quicker than down), breathing that lifts the chest, the weight drifting
    from foot to foot, a curious head tilt that follows the chest, the tail swishing with each bone
    a beat after the one before, the hands bobbing."""
    w = 2 * math.pi * t
    b = math.sin(w)
    beat = math.sin(w) + 0.25 * math.sin(2 * w - 0.5)  # a beat that rises quicker than it falls
    rot = {
        "hips": (0, 1.5 * math.sin(w + 0.4), 2.0 * math.sin(w + 0.2)),
        "spine": (1.2 * b, 0, -1.0 * math.sin(w + 0.2)),
        "chest": (-2.0 * b, 0, -1.0 * math.sin(w + 0.5)),
        "neck": (1.0 * math.sin(w + 0.9), 0, 1.5 * math.sin(w + 0.7)),
        "head": (-2.0 * math.sin(w + 1.2), 4.0 * math.sin(w + 0.5), 3.0 * math.sin(w + 0.9)),
        "wing.L": (0, -10 * beat, 4 * math.sin(w + 0.6)),
        "wing.R": (0, 10 * beat, -4 * math.sin(w + 0.6)),
        "upperarm.L": (0, -3 * math.sin(w + 0.8), 0),
        "upperarm.R": (0, 3 * math.sin(w + 0.8), 0),
        "forearm.L": (-3 * math.sin(w + 1.1), 0, 0),
        "forearm.R": (-3 * math.sin(w + 1.3), 0, 0),
    }
    for i, bone in enumerate(TAIL_BONES, start=1):
        rot[bone] = (2.5 * math.sin(w - 0.7 * i), 0, 8 * math.sin(w - 0.7 * i))
    loc = {"hips": (0.012 * math.sin(w + 0.2), 0, -0.012 * (1 - math.cos(2 * w)) / 2)}
    return rot, loc


ATTACK_FRAMES = 42
ATTACK_KEYS = [  # frame, rotations, locations: wings drawn up and back, a gust swept forward, settle
    (0, {}, {}),
    # anticipation: a crouch, the chest rearing back, the wings drawn high and back
    (11, {"wing.L": (0, -18, -38), "wing.R": (0, 18, 38), "spine": (-4, 0, 0), "chest": (-12, 0, 0), "head": (-8, 0, 0),
          "upperarm.L": (0, -25, 0), "upperarm.R": (0, 25, 0), "forearm.L": (-15, 0, 0), "forearm.R": (-15, 0, 0)},
     {"hips": (0, 0.03, -0.06)}),
    # the sweep: fast, the wings driving forward, the body thrown after them
    (15, {"wing.L": (0, 30, 40), "wing.R": (0, -30, -40), "chest": (14, 0, 0), "spine": (8, 0, 0), "head": (6, 0, 0),
          "upperarm.L": (-40, 10, 0), "upperarm.R": (-40, -10, 0)},
     {"hips": (0, -0.06, -0.02)}),
    # overshoot past the line of the sweep
    (18, {"wing.L": (0, 38, 46), "wing.R": (0, -38, -46), "chest": (17, 0, 0), "spine": (10, 0, 0), "head": (9, 0, 0),
          "upperarm.L": (-46, 12, 0), "upperarm.R": (-46, -12, 0)},
     {"hips": (0, -0.08, -0.035)}),
    # recovery, easing out, a small settle past rest
    (28, {"wing.L": (0, 6, 8), "wing.R": (0, -6, -8), "chest": (4, 0, 0), "spine": (2, 0, 0), "head": (-2, 0, 0),
          "upperarm.L": (-10, 0, 0), "upperarm.R": (-10, 0, 0)},
     {"hips": (0, -0.02, -0.01)}),
    (34, {"wing.L": (0, -4, -3), "wing.R": (0, 4, 3), "chest": (-2, 0, 0), "head": (1, 0, 0)}, {"hips": (0, 0.005, 0.004)}),
    (42, {}, {}),
]
## Follow-through: each tail bone takes the chest's lean and turn a few frames late (delay, shares).
TAIL_FOLLOW = {bone: (1.6 * i, -0.5 - 0.1 * i, 0.0) for i, bone in enumerate(TAIL_BONES, start=1)}


def attack_pose(t: float) -> tuple:
    frame = t * ATTACK_FRAMES
    rot, loc, scale = k.keyed(ATTACK_KEYS, frame)
    rot = k.follow(rot, ATTACK_KEYS, frame, "chest", TAIL_FOLLOW)
    return rot, loc, scale


HIT_FRAMES = 22
HIT_KEYS = [  # struck from the front: snapped back, the wings thrown open, then a recovery past rest
    (0, {}, {}),
    (3, {"spine": (-6, 0, 0), "chest": (-12, 0, 4), "neck": (-6, 0, 0), "head": (-16, 0, -6),
         "wing.L": (0, -25, -10), "wing.R": (0, 25, 10), "upperarm.L": (0, -20, 0), "upperarm.R": (0, 20, 0)},
     {"hips": (0, 0.04, -0.015)}),
    (8, {"spine": (-3, 0, 0), "chest": (-6, 0, 2), "head": (-8, 0, -3), "wing.L": (0, -10, -4), "wing.R": (0, 10, 4)},
     {"hips": (0, 0.045, -0.025)}),
    (14, {"chest": (3, 0, -1), "head": (4, 0, 1), "wing.L": (0, 5, 2), "wing.R": (0, -5, -2)}, {"hips": (0, 0.0, -0.008)}),
    (22, {}, {}),
]


def hit_pose(t: float) -> tuple:
    frame = t * HIT_FRAMES
    rot, loc, scale = k.keyed(HIT_KEYS, frame)
    return k.follow(rot, HIT_KEYS, frame, "chest", TAIL_FOLLOW), loc, scale


WALK_FRAMES = 32


def walk_pose(t: float) -> tuple:
    """A long-legged stride on the spot (one loop, two steps): each leg swings with the knee folding
    as the foot comes through, the body riding lowest as a foot lands and swaying over the standing
    leg, the chest turning against the hips, the wings half folded and bobbing, the tail swinging."""
    w = 2 * math.pi * t
    s, c = math.sin(w), math.cos(w)
    lift_l, lift_r = max(0.0, c) ** 2, max(0.0, -c) ** 2
    rot = {
        "thigh.L": (-20 * s - 14 * lift_l, 0, 0), "thigh.R": (20 * s - 14 * lift_r, 0, 0),
        "shin.L": (34 * lift_l, 0, 0), "shin.R": (34 * lift_r, 0, 0),
        "foot.L": (20 * s - 22 * lift_l, 0, 0), "foot.R": (-20 * s - 22 * lift_r, 0, 0),
        "hips": (0, 3 * c, 5 * s),
        "spine": (2, 0, -2 * s),
        "chest": (2 + 1.5 * math.cos(2 * w), 0, -5 * s),
        "head": (-1.5 * math.cos(2 * w - 0.6), 0, 3 * s),
        "wing.L": (0, -6 - 4 * math.cos(2 * w - 0.8), 0), "wing.R": (0, 6 + 4 * math.cos(2 * w - 0.8), 0),
        "upperarm.L": (8 * s, 0, 0), "upperarm.R": (-8 * s, 0, 0),
    }
    for i, bone in enumerate(TAIL_BONES, start=1):
        rot[bone] = (1.5 * math.sin(2 * w - 0.7 * i), 0, -9 * math.sin(w - 0.5 - 0.45 * i))
    loc = {"hips": (-0.02 * c, 0, 0.012 * math.cos(2 * w) - 0.02)}
    return rot, loc


## The legs whose feet are held on the ground (titan_kit.plant_feet): (upper, lower, foot) bones, how
## near the floor a toe tip counts as standing on it, and its height at rest.
LEGS = [(f"thigh.{s}", f"shin.{s}", f"foot.{s}") for s in "LR"]
GROUND = 0.055
FLOOR = 0.03


def clips(rig) -> None:
    k.build_clips(rig, idle_pose, k.sampled(attack_pose, ATTACK_FRAMES), idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(hit_pose, HIT_FRAMES), "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    print("planted feet, out of reach (m):", k.plant_feet(rig, ["attack", "hit", "idle"], LEGS, GROUND, FLOOR, release=6))
    print("feet raised to the ground (m):", k.lift_feet(rig, ["walk", "attack", "hit", "idle"], LEGS, FLOOR))


def skin_ankles(body) -> None:
    """Blend the foot into the shin by height. Heat weights pinch the inside of a bowed ankle
    when the foot rolls up in the walk. Keep the toes moving rigidly with their claws."""
    groups = body.vertex_groups
    for v in body.data.vertices:
        if v.co.z > 0.24:
            continue
        side = "L" if v.co.x > 0 else "R"
        shin = k.smoothstep(0.085, 0.234, v.co.z)
        for index in [g.group for g in v.groups]:
            groups[index].remove([v.index])
        groups[f"shin.{side}"].add([v.index], shin, "REPLACE")
        groups[f"foot.{side}"].add([v.index], 1.0 - shin, "REPLACE")


def main() -> None:
    a = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = k.soft_body("Drageen", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    eye_seats(body)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.81, ao=0.47, top=0.08, rich=0.45)
    face = build_face(body, mats)
    claws = build_claws(body, mats)
    wings = {"wing.L": wing(1, mats), "wing.R": wing(-1, mats)}
    tail = build_tail_flame(mats)
    rig = k.build_rig("Drageen", bone_specs())
    k.skin_body(body, rig)
    k.merge_groups(body, {"wing.L": "chest", "wing.R": "chest"})
    skin_ankles(body)
    k.attach_parts(body, {"head": face, "tail.4": tail, **claws, **wings})
    clips(rig)
    k.finish(TITAN_ID, a, body, rig, face + tail + [p for ps in (*claws.values(), *wings.values()) for p in ps])


main()
