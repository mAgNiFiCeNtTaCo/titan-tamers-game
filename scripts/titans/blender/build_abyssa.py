"""Builds Abyssa (the glowing deep-sea kraken of the ladder's fourth rung) in headless Blender and exports
it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_abyssa.py -- \
      --out assets/titans/abyssa.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the ladder titans' extra parts in ladder_kit.py; the recipe is
docs/titan-bar.md.

From the card: a huge kraken. A big lumpy mantle swept up and back, armoured with spiked plates, deep
green with orange-brown patches down its sides and face; a broad face with two huge glowing yellow eyes
under heavy brows and a wavy smug smile; eight thick blue-teal tentacles spreading round it and curling
up at their ends, spotted with glowing cyan and violet, a row of pale lilac suckers under each. It rests
hovering about 0.2 m over the ground on its tentacles (a floater: no feet). About 2.4 m to the top of the
mantle (a stage 3 titan; it evolves from nothing); front faces -Y. The spots and eyes glow
(titan_kit.bake_glow).

Moves with weight, sampled on every frame: `idle` (3 s: a slow bob, the tentacles rippling and
curling, the mantle swelling), `attack` (1.6 s: "smash": it rises, the front tentacles rear up and
slam down in front, then it sinks back), `hit` (0.8 s) and `walk` (1.4 s: gliding, the tentacles
rippling in a wave round it).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import ladder_kit as lk  # noqa: E402

TITAN_ID = "abyssa"
PALETTE = {
    "M_Iris": ((1.0, 0.52, 0.001), 0.55, 0.0, 0.77),
    "M_Glint": ((1.0, 0.97, 0.71), 0.35, 0.0, 1.0),
    "M_Pupil": ((0.10, 0.035, 0.009), 0.8, 0.0, 0.0),
    "M_Dark": ((0.002, 0.001, 0.008), 0.92, 0.0, 0.0),
    "M_Paint": ((1, 1, 1), 0.82, 0.0, 0.0),
}
INK = (0.003, 0.002, 0.012)
JADE = (0.0, 0.09, 0.081)
INDIGO = (0.018, 0.012, 0.063)
COPPER = (0.175, 0.051, 0.005)
TENTACLES = 8
TRI_BUDGET_BODY = 12400
VOXEL = 0.011
RELAX = 14

# Four silhouettes, from the pair that strikes to the pair behind the mantle.
# (x, y, height, radius). Each narrows round the turn so the hook stays open.
ARMS = [
    [(0.22, -0.33, 0.812, 0.237), (0.28, -0.57, 0.737, 0.207), (0.29, -0.81, 0.536, 0.188),
     (0.39, -1.03, 0.45, 0.17), (0.57, -1.19, 0.414, 0.162), (0.78, -1.26, 0.437, 0.149),
     (0.968, -1.29, 0.524, 0.139), (1.09, -1.31, 0.66, 0.126), (1.148, -1.31, 0.816, 0.113),
     (1.125, -1.31, 0.953, 0.098), (1.026, -1.34, 1.019, 0.08), (0.91, -1.38, 1.0, 0.061),
     (0.852, -1.425, 0.908, 0.042)],
    [(0.35, -0.10, 0.87, 0.247), (0.57, -0.17, 0.8, 0.221), (0.8, -0.25, 0.67, 0.19),
     (1.05, -0.32, 0.62, 0.175), (1.31, -0.38, 0.66, 0.167), (1.51, -0.41, 0.82, 0.154),
     (1.55, -0.39, 1.06, 0.146), (1.45, -0.33, 1.28, 0.137), (1.34, -0.24, 1.48, 0.123),
     (1.37, -0.18, 1.67, 0.11), (1.52, -0.15, 1.76, 0.092), (1.68, -0.16, 1.71, 0.07),
     (1.74, -0.2, 1.58, 0.048)],
    [(0.31, 0.20, 0.82, 0.24), (0.52, 0.39, 0.68, 0.213), (0.73, 0.55, 0.57, 0.189),
     (0.98, 0.68, 0.59, 0.174), (1.19, 0.8, 0.77, 0.16), (1.29, 0.87, 1.05, 0.147),
     (1.25, 0.92, 1.31, 0.139), (1.10, 0.97, 1.57, 0.13), (1.01, 0.99, 1.82, 0.12),
     (1.08, 0.96, 2.04, 0.102), (1.27, 0.91, 2.13, 0.089), (1.39, 0.84, 2.05, 0.064),
     (1.414, 0.8, 1.915, 0.047)],
    [(0.10, 0.31, 0.74, 0.23), (0.22, 0.55, 0.59, 0.21), (0.27, 0.79, 0.48, 0.19),
     (0.32, 1.04, 0.46, 0.174), (0.43, 1.28, 0.5, 0.16), (0.58, 1.47, 0.61, 0.15),
     (0.72, 1.56, 0.81, 0.14), (0.8, 1.59, 1.04, 0.128), (0.79, 1.6, 1.25, 0.116),
     (0.68, 1.62, 1.4, 0.101), (0.52, 1.64, 1.44, 0.089), (0.4, 1.65, 1.36, 0.066),
     (0.38, 1.62, 1.24, 0.046)],
]


def tentacle(i: int) -> tuple:
    s = 1 if i < 4 else -1
    pair = min(i, 7 - i)
    path = []
    for j, (x, y, z, r) in enumerate(ARMS[pair]):
        # Stagger the high curls as they cross in profile.
        z += s * (0, 0.085, 0.07, 0.1)[pair] * k.smoothstep(4, 10, j)
        path.append((Vector((s * x, y, z)), r))
    x, y, _ = path[0][0]
    return path, Vector((x, y, 0)).normalized()


PATHS = [tentacle(i) for i in range(TENTACLES)]


def interpolate(path, t):
    """Catmull-Rom through the joints, with a linear taper."""
    j = min(int(t), len(path) - 2)
    a, b, c, d = (path[max(0, min(len(path) - 1, index))][0] for index in range(j - 1, j + 3))
    f = t - j
    p = b + 0.5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * b - a - 3 * c + d)))
    return p, (1 - f) * path[j][1] + f * path[j + 1][1]


def underside(i, t):
    path, out = PATHS[i]
    along = (interpolate(path, t + 0.04)[0] - interpolate(path, t - 0.04)[0]).normalized()
    # Twist the strip of cups into view on the raised section of the arm.
    pair = min(i, 7 - i)
    down = out * along.z - Vector((0, 0, along.dot(out)))
    turn = Vector((0, -1 if pair < 2 else 1, 0))
    down = down.lerp(turn, (0.51, 0.24, 0.30, 0.52)[pair] * k.smoothstep(2, 7, t))
    return (down - along * down.dot(along)).normalized()


def body_blobs() -> list:
    blobs = k.labelled("Mantle", [((0, 0.08, 1.55), (0.59, 0.58, 0.565), (-35, 0, 0)),
                                  ((0, 0.42, 1.80), (0.48, 0.46, 0.51), (-48, 0, 0)),
                                  ((0, 0.80, 2.0), (0.3, 0.31, 0.39), (-52, 0, 0))])
    blobs += k.labelled("Face", [((0, -0.32, 1.26), (0.59, 0.44, 0.46)),
                                 ((0, -0.42, 1.09), (0.49, 0.397, 0.292))])
    blobs += k.labelled("Body", [((0, 0, 0.84), (0.51, 0.48, 0.364))])
    for i, (path, _) in enumerate(PATHS):
        samples = [interpolate(path, j / 3) for j in range(37)]
        blobs += k.labelled(f"Tentacle {i + 1}", k.path_chain(samples, 1), "Tentacles")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def arm_field():
    """Nearest points along all eight curves, for painting across bends and up to the tips."""
    tree = KDTree(TENTACLES * 121)
    samples = []
    for i, (path, _) in enumerate(PATHS):
        for j in range(121):
            p, r = interpolate(path, j / 10)
            tree.insert(p, len(samples))
            samples.append((j / 10, r, underside(i, j / 10)))
    tree.balance()
    return tree, samples


TREE, SAMPLES = arm_field()


def arm_at(co):
    p, index, distance = TREE.find(co)
    t, r, down = SAMPLES[index]
    weight = k.smoothstep(2.2, 1.44, distance / r) * k.smoothstep(0.55, 1.55, t)
    return weight, t, down.dot((co - p).normalized())


def base_colour(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    cheek = k.smoothstep(-0.2, -0.73, y)
    high = k.smoothstep(-0.36, 0.84, n.z)
    jade = Vector((0.001, 0.019, 0.033)).lerp(JADE, max(high, cheek * 0.82))
    colour = jade.lerp(INDIGO, k.smoothstep(1.45, 1.82, z) * (1 - high))
    arm, t, below = arm_at(co)
    shoulder = Vector((0.033, 0.015, 0.012)).lerp(COPPER, high)
    blue = Vector((0.001, 0.015, 0.053)).lerp((0.0, 0.066, 0.137), k.smoothstep(0.8, -0.6, below))
    blue = blue.lerp((0.049, 0.037, 0.125), k.smoothstep(0.70, 0.88, below))
    return tuple(colour.lerp(shoulder.lerp(blue, k.smoothstep(1.5, 3.5, t)), arm))


def masks(co: Vector, n: Vector) -> tuple:
    arm, t, below = arm_at(co)
    spots = arm * k.smoothstep(1.65, 2.8, t) * k.smoothstep(0.90, 0.69, below)
    return spots, arm * k.smoothstep(2.6, 1.3, t), (1 - arm) * k.smoothstep(1.64, 1.97, co.z)


def shade(sh: k.Shader) -> None:
    sh.noise(1.0, 0.25, 0.14)
    sh.noise(1.0, 0.064, 0.05, depth=0.00045)
    sh.scales(sh.masks[2], 0.31, 0.21, 0.002, jitter=0.15)
    sh.spots(sh.masks[1], 0.12, 0.31, (0.44, 0.12, 0.012), amount=0.7)
    sh.spots(sh.masks[2], 0.195, 0.24, (0.009, 0.34, 0.22))
    # Pools of violet ringed in ink, with smaller cyan centres.
    cells = sh.node("ShaderNodeTexVoronoi", voronoi_dimensions="3D", feature="F1")
    sh.link(sh.scaled_pos((3.04, 3.0, 3.86)), cells.inputs["Vector"])
    d = cells.outputs["Distance"]
    pattern = sh.edge(0, 0.24)
    for radius, paint in [(0.556, INK), (0.509, (0.04, 0.018, 0.112)), (0.389, INK),
                          (0.353, (0, 0.135, 0.293)), (0.253, (0, 0.292, 0.46))]:
        spot = sh.math("MULTIPLY", pattern, sh.ramp(d, radius - 0.023, radius + 0.023, 1, 0))
        sh.tint(spot, paint)
    sh.add_glow(sh.math("MULTIPLY", pattern, sh.ramp(d, 0.13, 0.34, 1, 0)), (0.0, 0.23, 0.41))
    sh.add_height(spot, 0.001)
    sh.spots(sh.masks[0], 0.173, 0.16, (0.0, 0.255, 0.42), ring=(INDIGO, 0.4))
    sh.spots(sh.masks[2], 0.128, 0.21, (0.006, 0.32, 0.19))


# ---- 3. hard parts ---------------------------------------------------------------------------
def close_rows(bm, rows):
    for a, b in zip(rows, rows[1:]):
        for j in range(len(a)):
            bm.faces.new((a[j - 1], a[j], b[j], b[j - 1]))
    bm.faces.new(rows[0][::-1])
    bm.faces.new(rows[-1])


def painted_disc(name, label, mat, centre, normal, width, height, rings, sides=16):
    """A closed lathe with a colour on each ring. Heights are in widths from the skin."""
    bm = bmesh.new()
    colours = {}
    frame = k.frame_to(normal, centre)
    rows = []
    for radius, z, colour in rings:
        row = []
        for j in range(sides):
            a = 2 * math.pi * j / sides
            v = bm.verts.new(frame @ Vector((width * radius * math.cos(a), height * radius * math.sin(a), z * width)))
            colours[v] = colour
            row.append(v)
        rows.append(row)
    close_rows(bm, rows)
    return k.part(name, bm, mat, smooth=True, colours=colours, label=label)


def build_face(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = []
    paint = mats["M_Paint"]

    def front(x, z, lift=0):
        p, _ = k.surface(bvh, (x, -0.28, z), (0, -1, 0))
        return p - Vector((0, lift, 0))

    def stroke(name, points, radii, mat, label, colour=None):
        bm = k.tube(points, radii, 9)
        colours = {v: colour for v in bm.verts} if colour else None
        parts.append(k.part(name, bm, mat, smooth=True, label=label, colours=colours))

    for s in (1, -1):
        label = k.side(s) + " eye"
        centre = front(0.351 * s, 1.355)
        normal = Vector((0.49 * s, -1, 0.08)).normalized()
        rot = k.frame_to(normal, Vector()).to_3x3()
        parts.append(painted_disc("Socket", label, paint, centre, normal, 0.188, 0.196,
                                  [(0.74, -0.57, INK), (1, -0.03, INK), (0.94, 0.17, (0.135, 0.125, 0.242)),
                                   (0.81, 0.26, (0.29, 0.168, 0.165)), (0.755, 0.27, INK), (0.56, 0.20, INK)], 24))
        iris = centre + normal * 0.036
        parts.append(k.part("Iris", k.ellipsoid(iris, (0.134, 0.14, 0.062), (24, 12), rot),
                            mats["M_Iris"], smooth=True, label=label))

        def eye_point(x, z, depth=0):
            h = 0.062 * math.sqrt(1 - (x / 0.134)**2 - (z / 0.14)**2)
            return iris + rot @ Vector((x, z, h + depth))

        # Short bent bar with bulbous ends, as on the card.
        pupil = [eye_point(s * x, z, -0.014) for x, z in
                 [(-0.085, -0.016), (-0.073, -0.014), (-0.054, -0.009), (-0.023, 0.001),
                  (0.008, 0.004), (0.034, 0.003), (0.052, 0.006), (0.065, 0.007)]]
        stroke("Pupil", pupil, [0.008, 0.031, 0.033, 0.024, 0.024, 0.03, 0.028, 0.007], mats["M_Pupil"], label)
        for x, z, r in [(-0.042, 0.066, 0.039), (0.017, 0.079, 0.016)]:
            parts.append(k.part("Glint", k.ellipsoid(eye_point(x, z), (r, r, r * 0.46), (12, 6), rot),
                                mats["M_Glint"], smooth=True, label=label))
        # Sweep the arch in the face plane. Its cross sections always face along
        # the arch even at the ends, where a tube's default up axis would flip.
        arch = [(0.151, 1.379, 0.016, 0.019), (0.166, 1.411, 0.05, 0.07),
                (0.187, 1.469, 0.071, 0.091), (0.231, 1.532, 0.081, 0.094),
                (0.292, 1.578, 0.077, 0.091), (0.37, 1.596, 0.064, 0.088),
                (0.44, 1.58, 0.056, 0.083), (0.49, 1.536, 0.044, 0.073),
                (0.523, 1.47, 0.023, 0.052), (0.532, 1.404, -0.014, 0.018)]
        bm = bmesh.new()
        rows, colours = [], {}
        for j, (x, z, lift, r) in enumerate(arch):
            p = front(s * x, z, lift)
            x0, z0 = arch[max(j - 1, 0)][:2]
            x1, z1 = arch[min(j + 1, len(arch) - 1)][:2]
            up = Vector((s * (z0 - z1), 0, x1 - x0)).normalized()
            row = []
            for segment in range(12):
                a = math.pi * segment / 6
                v = bm.verts.new(p + r * (math.cos(a) * up - Vector((0, 1.24 * math.sin(a), 0))))
                light = k.smoothstep(-0.031, 0.087, v.co.z - z + 0.45 * (z - 1.493))
                colours[v] = tuple(Vector((0.012, 0.11, 0.205)).lerp((0.0, 0.42, 0.34), light))
                if segment == 2 and j in (3, 6):
                    colours[v] = (0.12, 0.68, 0.55)
                row.append(v)
            rows.append(row)
        close_rows(bm, rows)
        parts.append(k.part("Brow", bm, paint, smooth=True, label=label, colours=colours))
        nostril = [front(s * x, z, 0.005) for x, z in
                   [(0.082, 1.274), (0.093, 1.306), (0.111, 1.325), (0.131, 1.325), (0.144, 1.305)]]
        stroke("Nostril", nostril, [0.004, 0.014, 0.017, 0.013, 0.004], mats["M_Dark"], "Nostrils")

    # Shallow double wave, hooking up at the corners.
    lip = [(0, 1.087), (0.07, 1.089), (0.12, 1.102), (0.17, 1.13), (0.21, 1.14),
           (0.25, 1.132), (0.32, 1.098), (0.37, 1.084), (0.41, 1.09), (0.44, 1.113),
           (0.464, 1.115), (0.478, 1.09)]
    wave = [(-x, z) for x, z in lip[:0:-1]] + lip
    stroke("Smile", [front(x, z, 0.008) for x, z in wave],
           [0.012 if abs(x) < 0.47 else 0.004 for x, z in wave], mats["M_Dark"], "Mouth")
    stroke("Lip", [front(x, z - 0.035, 0.002) for x, z in wave[8:15]],
           [0.004, 0.013, 0.016, 0.017, 0.016, 0.013, 0.004], paint, "Mouth", (0.0, 0.53, 0.46))
    return parts


def build_crest(body, mats: dict) -> list:
    """Overlapping shell plates, with swept ridges and a warm skirt on either side."""
    bvh = k.body_bvh(body)
    parts = []

    def plate(origin, direction, width, length, height, colour, spike=0):
        p, n = k.surface(bvh, origin, direction)
        n = (n + Vector(direction).normalized()).normalized()
        along = Vector((0, 1, 0.54))
        across = along.cross(n).normalized()
        along = n.cross(across)
        bm = k.ellipsoid(Vector(), (1, 1, 1), (10, 5))
        colours = {}
        for v in bm.verts:
            x, y, z = v.co
            v.co = p + across * (width * x * (1 - 0.27 * y + 0.08 * (1 - z))) + along * (length * (y + 0.43 * z)) + n * (height * z)
            light = k.smoothstep(-0.22, 0.85, z + 0.21 * y - 0.38 * x)
            colours[v] = tuple(Vector((0.061, 0.032, 0.138)).lerp(colour, light))
        if spike:
            # Short swept keel, dark at its base with a sea-green leading edge.
            tip = k.ellipsoid(Vector(), (1, 1, 1), (8, 4))
            tint = {}
            foot = p + along * (length * 0.17) + n * (height * 0.84)
            for v in tip.verts:
                x, y, z = v.co
                v.co = foot + spike * (across * (0.51 * x * (1 - 0.5 * z)) + along * (y + 0.83 * z) + n * z)
                tint[v] = tuple(Vector((0.049, 0.037, 0.14)).lerp(colour, k.smoothstep(0.11, 0.86, z - x * 0.42)))
            parts.append(k.part("Keel", tip, mats["M_Paint"], smooth=True, colours=tint, label="Mantle crust"))
        shell = k.part("Scute", bm, mats["M_Paint"], smooth=True, colours=colours, label="Mantle crust")
        lk.outward(shell)  # The steeply swept cheek plates can get reversed by recalculating normals.
        parts.append(shell)

    for j, (y, z, size) in enumerate([(-0.1, 1.61, 1.0), (0.21, 1.77, 0.93), (0.52, 1.93, 0.78), (0.83, 2.0, 0.61)]):
        centre = (0, y, z)
        plate(centre, (0, -0.62, 1), 0.245 * size, 0.23 * size, 0.105 * size,
              (0.093, 0.43, 0.27) if j else (0.221, 0.226, 0.425), spike=(0.116, 0.092, 0.065, 0.047)[j])
        for s in (1, -1):
            plate(centre, (s * 0.88, -0.51, 0.79), 0.199 * size, 0.215 * size, 0.107 * size,
                  (0.046, 0.351, 0.305), spike=0.104 * size)
            plate(centre, (s, -0.12, 0.15), 0.168 * size, 0.19 * size, 0.105 * size, (0.074, 0.22, 0.339))
    for s in (1, -1):
        for j in range(4):
            plate((0, -0.208 + 0.285 * j, 1.21 + 0.176 * j), (s, 0.11, -0.12),
                  0.176, 0.248, 0.119, (0.564, 0.249, 0.043))
    return parts


def build_suckers(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    cups = []
    for i, (path, _) in enumerate(PATHS):
        for t in (4.4, 5.45, 6.5, 7.55, 8.6, 9.6, 10.6, 11.55):
            c, r = interpolate(path, t)
            p, n = k.surface(bvh, c, underside(i, t))
            cups.append(painted_disc("Cup", f"Tentacle {i + 1} suckers", mats["M_Paint"], p, n, 0.55 * r, 0.55 * r,
                                     [(0.79, -0.42, INK), (1, 0.18, INDIGO), (0.88, 0.34, (0.39, 0.45, 0.66)),
                                      (0.56, 0.33, (0.31, 0.37, 0.56)), (0.42, 0.19, INK)], 9))
    return cups


# ---- 4. skeleton -----------------------------------------------------------------------------
def bone_specs() -> list:
    specs = [("root", (0, 0, 0), (0, 0.25, 0), None), ("body", (0, 0, 0.5), (0, 0, 0.95), "root"),
             ("head", (0, 0, 0.95), (0, 0.35, 2.1), "body")]
    for i, (path, _) in enumerate(PATHS):
        idx = [0, 3, 6, 9, 12]
        for j in range(4):
            specs.append((f"tentacle{i}.{j + 1}", path[idx[j]][0], path[idx[j + 1]][0], "body" if j == 0 else f"tentacle{i}.{j}"))
    return specs


SPECS = bone_specs()


def tentacle_curl(rot: dict, i: int, degrees: list) -> None:
    """Curls tentacle i's bones (more up and in for positive degrees) about the axis across it."""
    out = PATHS[i][1]
    axis = Vector((-out.y, out.x, 0.0))
    for j, d in enumerate(degrees):
        prev = rot.get(f"tentacle{i}.{j + 1}", (0.0, 0.0, 0.0))
        t = lk.axis_turn(axis, -d)
        rot[f"tentacle{i}.{j + 1}"] = (prev[0] + t[0], prev[1] + t[1], prev[2] + t[2])


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90
HOVER = 0.0


def idle_pose(t: float) -> tuple:
    """A slow bob, the mantle swelling and swaying, each tentacle rippling a beat after the last."""
    w = 2 * math.pi * t
    z, sq = k.float_bob(t, HOVER, bob=0.03, squash=0.0)
    rot = {"head": (3 * math.sin(w - 0.6), 2 * math.sin(w + 0.4), 2 * math.sin(w))}
    for i in range(TENTACLES):
        ph = w - 0.8 * i
        tentacle_curl(rot, i, [2.5 * math.sin(ph), 4 * math.sin(ph - 0.6), 6 * math.sin(ph - 1.2), 7 * math.sin(ph - 1.8)])
    return rot, {"body": (0, 0, z)}, {"head": 1.0 + 0.015 * math.sin(w)}


ATTACK_FRAMES = 48
FRONT = [0, TENTACLES - 1]  # the two tentacles either side of straight ahead


def attack_pose(t: float) -> tuple:
    """It rises, the front tentacles rear up high, then slam down in front; the body follows and sinks
    back."""
    f = t * ATTACK_FRAMES
    keys = [(0, {}, {}, {}),
            (14, {"head": (-10, 0, 0)}, {"body": (0, 0.05, 0.1)}, {}),
            (21, {"head": (12, 0, 0)}, {"body": (0, -0.08, 0.02)}, {}),
            (25, {"head": (14, 0, 0)}, {"body": (0, -0.09, 0.01)}, {}),
            (36, {"head": (3, 0, 0)}, {"body": (0, -0.02, 0.0)}, {}),
            (48, {}, {}, {})]
    rot, loc, scale = k.keyed(keys, f)
    lift = k.spline([(0, {"x": (0, 0, 0)}), (14, {"x": (1, 0, 0)}), (21, {"x": (-0.25, 0, 0)}), (25, {"x": (-0.3, 0, 0)}),
                     (36, {"x": (0, 0, 0)}), (48, {"x": (0, 0, 0)})], f, "x")
    for i in FRONT:
        tentacle_curl(rot, i, [28 * lift, 18 * lift, -12 * lift, -18 * lift])
        # Open the striking arms to either side of the face as the body rises.
        bone = f"tentacle{i}.1"
        x, y, z = rot[bone]
        rot[bone] = (x, y, z + (21 if i == 0 else -21) * max(0, lift))
    for i in range(TENTACLES):
        if i not in FRONT:
            tentacle_curl(rot, i, [6 * max(0.0, lift), 6 * max(0.0, lift), 0, 0])
    return rot, loc, scale


HIT_FRAMES = 24
HIT_KEYS = [(0, {}, {}, {}),
            (4, {"head": (-12, 0, 6)}, {"body": (0, 0.06, 0.03)}, {}),
            (10, {"head": (-4, 0, 2)}, {"body": (0, 0.03, 0.01)}, {}),
            (17, {"head": (2, 0, 0)}, {"body": (0, 0.005, 0)}, {}),
            (24, {}, {}, {})]


def hit_pose(t: float) -> tuple:
    rot, loc, scale = k.keyed(HIT_KEYS, t * HIT_FRAMES)
    jolt = math.sin(math.pi * min(1.0, t * 2.2)) * (1.0 - t)
    for i in range(TENTACLES):
        tentacle_curl(rot, i, [8 * jolt, 10 * jolt, 8 * jolt, 6 * jolt])
    return rot, loc, scale


WALK_FRAMES = 42


def walk_pose(t: float) -> tuple:
    """Gliding: a wave of curling runs round the tentacles, the body bobbing twice a loop."""
    w = 2 * math.pi * t
    rot = {"head": (3 + 2 * math.sin(2 * w), 0, 2 * math.sin(w))}
    for i in range(TENTACLES):
        ph = w - 2 * math.pi * i / TENTACLES
        tentacle_curl(rot, i, [5 * math.sin(ph), 8 * math.sin(ph - 0.7), 10 * math.sin(ph - 1.4), 8 * math.sin(ph - 2.1)])
    return rot, {"body": (0, 0, 0.025 * math.sin(2 * w))}, {}


def clips(rig, body) -> None:
    k.build_clips(rig, idle_pose, k.sampled(attack_pose, ATTACK_FRAMES), idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(hit_pose, HIT_FRAMES), "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    print("lowest skin (m):", round(lk.lowest_skin(rig, body, ["idle", "attack", "hit", "walk"]), 4))


def main() -> None:
    a = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = k.soft_body("Abyssa", body_blobs(), VOXEL, TRI_BUDGET_BODY, sole=False, relax=RELAX)
    k.iron_folds(body)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.8, ao=0.55, top=0.06, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.5)
    face = build_face(body, mats)
    crest = build_crest(body, mats)
    suckers = build_suckers(body, mats)
    rig = k.build_rig("Abyssa", SPECS)
    k.skin_body(body, rig)
    # Keep the lips, sockets and surrounding skin on the same bone throughout the strike.
    for v in body.data.vertices:
        x, y, z = v.co
        if abs(x) < 0.76 and -0.95 < y < 1.24:
            weight = k.smoothstep(0.78, 1.035, z) * k.smoothstep(0.76, 0.62, abs(x))
            if weight:
                for group in v.groups:
                    group.weight *= 1 - weight
                body.vertex_groups["head"].add([v.index], weight, "ADD")
    k.attach_parts(body, {"head": face + crest, "skin": suckers})
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, face + crest + suckers)


main()
