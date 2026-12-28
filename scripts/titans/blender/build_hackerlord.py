"""Builds Hacker Lord (the one-eyed green croc-cat with a long coiling serpent body, from a drawing)
in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_hackerlord.py -- \
      --out assets/titans/hackerlord.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the parts it shares with six others in titans6_kit.py; the recipe
is docs/titan-bar.md.

From a drawing and the card: a bright green beast with ONE big round green eye in the middle of its face, a long
upturned crocodile smile with little white teeth along both jaws, black pointed ears with green tufts in front
of them, a crest of black spikes over its head, and long black whiskers ending in little balls. It
stands on two short front legs with black claws; behind them its body is a long serpent, spotted
black on green with a pale yellow-green belly, that coils round on the ground in an S and then rises
in a big hook high above and behind its head. About 1.23 m to its crest, 1.47 m to the top of the
tail's hook; front faces -Y.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (3 s: breathing, the
head tilting and the eye looking about, the tail's hook swaying and curling), `attack` (1.5 s: Hack:
it rears up and back, the tail cocked, then lunges forward and snaps its snout down, the tail whipping
over, and settles), `hit` (0.8 s: knocked back, the tail flung) and `walk` (1.1 s: it steps on its
front legs while the body slithers side to side behind it).
"""

import math
import os
import sys

import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import titans6_kit as t6  # noqa: E402

TITAN_ID = "hackerlord"
PALETTE = {  # name: (linear colour, roughness, metallic, emission)
    "M_Iris": ((0.001, 0.298, 0.102), 0.3, 0.0, 0.0),
    "M_Pupil": ((0.001, 0.007, 0.005), 0.3, 0.0, 0.0),
    "M_Dark": ((0.001, 0.004, 0.003), 0.8, 0.0, 0.0),
    "M_Black": ((0.006, 0.012, 0.017), 0.61, 0.0, 0.0),
    "M_Tooth": ((0.94, 0.677, 0.293), 0.56, 0.0, 0.09),
    "M_Locks": ((1.0, 1.0, 1.0), 0.7, 0.0, 0.0),
}
GREEN = Vector((0.0015, 0.099, 0.023))
GREEN_TOP = Vector((0.037, 0.351, 0.006))
BELLY = (0.416, 0.625, 0.093)
SPOT = (0.002, 0.012, 0.013)

HEAD = Vector((0, -0.315, 0.938))
EYE = Vector((0, -0.315, 0.959))
EYE_SIZE = (0.151, 0.145)
NOSE = Vector((0, -0.88, 0.735))
CHEST = Vector((0.0, -0.17, 0.52))
LEG = [(0.15, -0.2, 0.46), (0.17, -0.27, 0.28), (0.17, -0.22, 0.08), (0.17, -0.36, 0.02)]  # shoulder, elbow, wrist, toe (+X)
# the serpent body from the chest back: down onto the ground, round in an S, then up into the tail's hook
# (the coil rides 4 cm above the floor: its bones hang off the chest, so it rises and dips with it)
COIL = [((0.0, -0.05, 0.4), 0.16), ((0.06, 0.12, 0.26), 0.145), ((0.2, 0.26, 0.19), 0.13), ((0.4, 0.28, 0.175), 0.12),
        ((0.54, 0.14, 0.165), 0.115), ((0.56, -0.08, 0.16), 0.11), ((0.44, -0.24, 0.155), 0.105)]
TAIL = [((0.44, -0.24, 0.155), 0.105), ((0.66, -0.2, 0.23), 0.105), ((0.78, -0.02, 0.42), 0.1), ((0.78, 0.12, 0.78), 0.095),
        ((0.66, 0.18, 1.12), 0.085), ((0.44, 0.16, 1.36), 0.075), ((0.22, 0.08, 1.4), 0.065), ((0.1, 0.0, 1.3), 0.05)]
TRI_BUDGET_BODY = 14500
VOXEL = 0.007
RELAX = 16


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def curved_path(anchors: list) -> list:
    """Interpolate the width as well as the bend. Space the blobs in proportion to their
    radius so the long straight stretches stay as full as the tight turns."""
    pts = [Vector((*p, r)) for p, r in anchors]
    pts = [2 * pts[0] - pts[1], *pts, 2 * pts[-1] - pts[-2]]
    result = []
    for a, b, c, d in zip(pts, pts[1:], pts[2:], pts[3:]):
        count = max(4, round((c - b).length / (0.21 * (b.w + c.w))))
        for i in range(count):
            t = i / count
            v = b.lerp(c, t * t * (3 - 2 * t)) + ((c - a) * (1 - t) - (d - b) * t) * (t * (1 - t) / 2)
            result.append((tuple(v.xyz), v.w))
    return result + [anchors[-1]]


# Keep the original thirteen tail bones. The skin sweeps farther out round the paw,
# doubling back in front of it before climbing into the high, pointed crook.
SERPENT = curved_path([COIL[0], COIL[1], COIL[2], COIL[3], ((0.59, 0.12, 0.173), 0.114),
                       ((0.565, -0.1, 0.17), 0.11), ((0.434, -0.382, 0.163), 0.105),
                       ((0.584, -0.535, 0.163), 0.103), ((0.817, -0.373, 0.23), 0.103),
                       ((0.883, -0.105, 0.46), 0.098), ((0.846, 0.1, 0.91), 0.086),
                       ((0.773, 0.164, 1.19), 0.082), ((0.62, 0.178, 1.35), 0.076),
                       ((0.461, 0.18, 1.384), 0.071), ((0.335, 0.201, 1.345), 0.059),
                       ((0.253, 0.215, 1.271), 0.037), ((0.197, 0.215, 1.242), 0.012)])


def body_blobs() -> list:
    blobs = k.labelled("Head", [(tuple(HEAD), (0.217, 0.197, 0.196)),
                                ((0, -0.36, 0.846), (0.224, 0.174, 0.116))])
    blobs += k.labelled("Snout", [((0, -0.405, 0.736), (0.185, 0.17, 0.121)),
                                   ((0, -0.577, 0.697), (0.15, 0.23, 0.1)),
                                   ((0, -0.763, 0.691), (0.128, 0.176, 0.088)),
                                   (tuple(NOSE), (0.119, 0.124, 0.111))])
    blobs += k.labelled("Neck", k.path_chain([((0, -0.255, 0.784), 0.16), (tuple(CHEST), 0.18)], steps=4))
    blobs += k.labelled("Body", k.path_chain(SERPENT, steps=1))
    for s in (1, -1):
        leg = [((0.146 * s, -0.19, 0.443), 0.106), ((0.203 * s, -0.25, 0.29), 0.104),
               ((0.194 * s, -0.226, 0.2), 0.085), ((0.18 * s, -0.245, 0.092), 0.074)]
        blobs += k.labelled(f"{k.side(s)} leg", k.path_chain(leg, steps=2), "Legs")
        blobs += k.labelled(f"{k.side(s)} foot", [((0.18 * s, -0.294, 0.053), (0.095, 0.11, 0.065))], "Feet")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def lip(y: float) -> float:
    """The smile rises from the dip behind the nose to a high corner under the whiskers."""
    return 0.668 + 0.11 * k.smoothstep(-0.65, -0.352, y) + 0.047 * k.smoothstep(-0.732, -0.98, y)


def snake_frame(co: Vector) -> tuple:
    """Distance along the coil and angle round it. The pale underside rolls towards
    the inside of the hook as it rises. Use smooth centres, not the remesh normals."""
    _, i, _ = SPINE_TREE.find(co)
    i = min(i, len(SPINE) - 2)
    if i and (co - SPINE[i]).dot(TANGENTS[i]) < 0:
        i -= 1
    d = SPINE[i + 1] - SPINE[i]
    t = max(0, min(1, d.dot(co - SPINE[i]) / d.length_squared))
    p = SPINE[i] + d * t
    along = DISTANCE[i] + t * d.length
    axis = TANGENTS[i].lerp(TANGENTS[i + 1], t).normalized()
    # Roll through the bend towards the inside of the hook. The stripe faces
    # slightly forwards on the ground and up the shaft. Keep a lateral component
    # through the transition so the frame never flips along the rising tangent.
    rise = k.smoothstep(0.185, 0.55, p.z) * k.smoothstep(1.39, 1.07, p.z)
    front = k.smoothstep(-0.21, -0.49, p.y) * k.smoothstep(0.225, 0.16, p.z)
    down = Vector((-rise, 2.1 * rise * (1 - rise) - 0.45 * rise - 0.66 * front, -1 + rise))
    side = axis.cross(down).normalized()
    radial = co - p
    angle = math.atan2(radial.dot(side), radial.dot(axis.cross(side)))
    return along, abs(angle)


SPINE = [Vector(p) for p, _ in SERPENT]
SPINE_TREE = KDTree(len(SPINE))
TANGENTS, DISTANCE = [], []
for index, point in enumerate(SPINE):
    SPINE_TREE.insert(point, index)
    TANGENTS.append((SPINE[min(index + 1, len(SPINE) - 1)] - SPINE[max(0, index - 1)]).normalized())
    DISTANCE.append(DISTANCE[-1] + (point - SPINE[index - 1]).length if index else 0.0)
SPINE_TREE.balance()


def on_coil(co: Vector) -> bool:
    x, y, z = co
    return x > 0.325 or (y > -0.012 and z < 0.49) or (y > -0.089 and z > 1.12)


def masks(co: Vector, n: Vector) -> tuple:
    """R is the belly. G and B unwrap the coil by length and angle for the painted spots."""
    x, y, z = co
    if on_coil(co):
        length, angle = snake_frame(co)
        return k.smoothstep(1.83, 2.63, angle), length / DISTANCE[-1], angle / math.pi

    # The same yellow runs from the chin down the throat, clear of the inner legs.
    jaw = k.smoothstep(-0.27, -0.405, y) * k.smoothstep(0.48, 0.59, z)
    throat = k.smoothstep(0.143, 0.07, abs(x)) * k.smoothstep(-0.19, -0.32, y)
    throat *= k.smoothstep(0.76, 0.68, z) * k.smoothstep(0.22, 0.36, z)
    chin = jaw * k.smoothstep(0.04, -0.04, z - lip(y))
    belly = 1 - (1 - chin) * (1 - throat)
    return belly, 0, 0


def base_colour(co: Vector, n: Vector) -> tuple:
    if on_coil(co):
        _, angle = snake_frame(co)
        return tuple(GREEN.lerp(GREEN_TOP, k.smoothstep(0.1, 2.04, angle)))
    x, y, z = co
    light = 0.05 + 0.62 * k.smoothstep(-0.64, 0.76, n.z)
    face = k.smoothstep(0.49, 0.65, z) * k.smoothstep(-0.23, -0.4, y)
    lip_light = 0.91 - 0.76 * k.smoothstep(0.008, 0.122, z - lip(y))
    cheek = k.smoothstep(0.79, 0.9, z) * k.smoothstep(1.12, 0.95, z)
    lip_light += cheek * (0.51 + 0.22 * k.smoothstep(0.215, 0.135, abs(x)))
    light += (lip_light - light) * face
    return tuple(GREEN.lerp(GREEN_TOP, light))


def snake_paint(sh: k.Shader) -> None:
    """Draw the ellipses per texel, so even a spot on a tight bend has a round edge.
    The rows stagger, wave and lean along the body, with green left between them."""
    op = sh.math
    length = op("MULTIPLY", sh.masks[1], DISTANCE[-1])
    angle = op("MULTIPLY", sh.masks[2], math.pi)
    spots = 0
    for row, step in enumerate((0.227, 0.194, 0.209)):
        phase = op("DIVIDE", length, step)
        wave = op("SINE", op("MULTIPLY", phase, 2.64 + row))
        centre = op("ADD", 0.89 * row, op("MULTIPLY", wave, 0.087))
        across = op("SUBTRACT", angle, centre)
        slant = op("MULTIPLY", across, (0.25, -0.36, 0.33)[row])
        cell = op("ADD", op("ADD", phase, slant), row * 0.38)
        u = op("SUBTRACT", op("FRACT", cell), 0.5)
        v = op("MULTIPLY", across, 1.08)
        d2 = op("ADD", op("MULTIPLY", u, u), op("MULTIPLY", v, v))
        radius2 = op("ADD", 0.137, op("MULTIPLY", wave, 0.038))
        spots = op("MAXIMUM", spots, sh.ramp(op("DIVIDE", d2, radius2), 0.77, 1.02, 1, 0))
    # Fade the pattern at the shoulder and in the pinch inside the tight hairpin.
    inner = sh.ramp(sh.comp(0), 0.49, 0.617)
    inner = op("MULTIPLY", inner, sh.ramp(sh.comp(0), 0.775, 0.69))
    inner = op("MULTIPLY", inner, sh.ramp(sh.comp(1), -0.19, -0.28))
    inner = op("MULTIPLY", inner, sh.ramp(sh.comp(1), -0.46, -0.36))
    spots = op("MULTIPLY", spots, op("SUBTRACT", 1, inner))
    sh.tint(op("MULTIPLY", spots, sh.ramp(length, 0.22, 0.3)), SPOT)
    sh.region(0, BELLY, line_dark=0.125, line_width=0.049, width=0.104)
    # Faint curved scute lines across the yellow underside.
    delta = op("SUBTRACT", math.pi, angle)
    phase = op("ADD", op("MULTIPLY", length, 7.5), op("MULTIPLY", op("MULTIPLY", delta, delta), 0.16))
    lines = op("ABSOLUTE", op("SUBTRACT", op("FRACT", phase), 0.5))
    seams = op("MULTIPLY", sh.ramp(lines, 0, 0.094, 1, 0), sh.edge(0))
    sh.tint(seams, (0.126, 0.26, 0.032), 0.26)
    sh.add_height(seams, -0.00062)


def shade(sh: k.Shader) -> None:
    near = sh.ramp(sh.math("ABSOLUTE", sh.comp(0)), 0.325, 0.294)
    # Each cheek, thigh and side of the snout gets its own cluster, leaving the nose clear.
    for s in (-1, 1):
        for y, z, w, h, tilt in [(-0.807, 0.763, 0.073, 0.025, -23), (-0.699, 0.74, 0.038, 0.024, -31),
                                  (-0.564, 0.769, 0.066, 0.029, 15), (-0.428, 0.795, 0.029, 0.019, 39),
                                  (-0.241, 0.415, 0.041, 0.071, -21), (-0.311, 0.286, 0.025, 0.05, 25),
                                  (-0.194, 0.24, 0.035, 0.056, 28), (-0.157, 0.557, 0.053, 0.039, -29),
                                  (-0.107, 0.713, 0.045, 0.07, 37)]:
            oval = sh.oval((0, y, z), (s, 0, 0), (w, h), turn=tilt * s, soft=0.16)
            sh.tint(sh.math("MULTIPLY", near, oval), SPOT)
        # Stagger a few more spots over the nape and the forelegs.
        mark = sh.oval((0.193 * s, 0, 0.37), (0, -1, 0), (0.034, 0.063), turn=-24 * s, soft=0.17)
        sh.tint(sh.math("MULTIPLY", mark, sh.ramp(sh.comp(1), -0.22, -0.28)), SPOT)
        nape = sh.oval((0.091 * s, 0, 0.652 + 0.047 * s), (0, 1, 0), (0.048, 0.08), turn=-29 * s, soft=0.16)
        sh.tint(nape, SPOT)
        for x, z, r in [(0.147, 0.859, 0.012), (0.171, 0.841, 0.008), (0.134, 0.834, 0.006)]:
            speck = sh.oval((x * s, 0, z), (0, -1, 0), (r, r * 0.75), soft=0.24)
            sh.tint(speck, SPOT, 0.92)
    sh.tint(sh.oval((0.004, 0, 0.523), (0, 1, 0), (0.046, 0.078), turn=-18, soft=0.18), SPOT)
    snake_paint(sh)
    # A pair of small highlights at the turn of the nose.
    for x, y, w, h in [(-0.042, -0.891, 0.035, 0.014), (0.015, -0.902, 0.012, 0.009)]:
        shine = sh.oval((x, y, 0), (0, 0, 1), (w, h), turn=-15, soft=0.43)
        sh.tint(shine, (0.36, 0.704, 0.11), 0.78)
    sh.noise(1.0, size=0.14, amount=0.13)
    sh.noise(1.0, size=0.033, amount=0.055, depth=0.00048)


# ---- 3. hard parts ---------------------------------------------------------------------------
def smile(bvh, mats: dict) -> list:
    # Cast the smile round both cheeks, then round the nose from its centre.
    side = [k.surface(bvh, (0, y, lip(y)), (1, 0, 0))[0] for y in (-0.355 - 0.525 * i / 28 for i in range(29))]
    nose = []
    for i in range(1, 24):
        a = i * math.pi / 24
        d = Vector((math.cos(a), -math.sin(a), 0))
        p, _ = k.surface(bvh, NOSE, d)
        nose.append(k.surface(bvh, (0, NOSE.y, lip(p.y)), d)[0])
    line = side + nose + [sx(p, -1) for p in reversed(side)]
    parts = [k.part("Smile", k.tube(line, 0.0085, 7), mats["M_Dark"], smooth=True, label="Smile")]
    teeth, nostrils = [], []
    for s in (1, -1):
        for j, index in enumerate((4, 9, 14, 19, 24, 30, 36)):
            point = sx(line[index], s)
            out = Vector((s, 0, 0)) if index < 29 else (point - NOSE).xy.to_3d().normalized()
            up = Vector((0, 0, 1 if j % 2 else -1))
            # Rounded roots on the line with alternating tips just outside both lips.
            teeth.append(t6.hair_lock(point - up * 0.01 + out * 0.003, up + out * 0.38, 0.051 if j % 3 else 0.058,
                                      0.046, thin=0.77, flat=out, steps=5, sides=8, fullness=0.44))
        p, n = k.surface(bvh, NOSE, (0.58 * s, -0.74, 0.64))
        nostrils.append(k.ellipsoid(p, Vector((0.022, 0.03, 0.008)), (14, 7), k.frame_to(n, Vector()).to_3x3()))
    parts.append(k.part("Teeth", t6.join_bms(teeth), mats["M_Tooth"], smooth=True, label="Teeth"))
    parts.append(k.part("Nostrils", t6.join_bms(nostrils), mats["M_Dark"], smooth=True, label="Nostrils"))
    return parts


def crown(bvh, mats: dict) -> list:
    ears, tufts, crest = [], [], []
    for s in (1, -1):
        root, n = k.surface(bvh, HEAD, (s, -0.24, 0.72))
        ears.append(t6.hair_lock(root - 0.043 * n, (0.78 * s, 0.1, 1), 0.367, 0.149, thin=0.71,
                                 curl=Vector((-0.163 * s, 0.012, 0)), flat=(0, 1, 0), steps=11, sides=10))
        for j, (width, height, sweep) in enumerate([(0.132, 0.292, 0.125), (0.139, 0.389, 0.175), (0.118, 0.224, 0.185)]):
            root, n = k.surface(bvh, HEAD, (s, 0.15 - j * 0.23, 0.56 - 0.14 * j))
            tufts.append(t6.hair_lock(root - n * 0.043, (s * 0.93, 0.16, 1), height * 1.35, width, thin=0.55,
                                      curl=Vector((s * (sweep - 0.91 * height), 0, 0)), steps=9, sides=8,
                                      flat=(0.21 * s, 1, 0), fullness=0.16))
    for i in range(4):
        root, n = k.surface(bvh, HEAD, ((i - 1.5) * 0.32, 0, 1))
        crest.append(t6.hair_lock(root - 0.022 * n, (-0.17, 0.27, 1), 0.124 - i * 0.007,
                                  0.075, thin=0.82, flat=(0, 1, 0), steps=5, sides=8, fullness=0.43))
    # A bright ridge runs up each green lock, fading to bottle green at the tips.
    leaves = t6.join_bms(tufts)
    leaves.normal_update()
    colours = {}
    for v in leaves.verts:
        light = k.smoothstep(0.165, 0.33, abs(v.co.x)) * k.smoothstep(1.39, 1.22, v.co.z)
        ridge = k.smoothstep(0.52, 0.99, abs(v.normal.y))
        colours[v] = Vector((0.001, 0.061, 0.018)).lerp(Vector((0.074, 0.54, 0.006)), light * (0.54 + 0.46 * ridge))
    hooks = t6.join_bms(ears)
    hooks.normal_update()
    sheen = {}
    for v in hooks.verts:
        stripe = k.smoothstep(0.65, 1, abs(v.normal.y)) * k.smoothstep(1.012, 1.174, v.co.z)
        sheen[v] = Vector((0.002, 0.005, 0.008)).lerp(Vector((0.036, 0.056, 0.048)), stripe)
    return [k.part("Ears", hooks, mats["M_Locks"], smooth=True, colours=sheen, label="Ears"),
            k.part("EarTufts", leaves, mats["M_Locks"], smooth=True, colours=colours, label="Ear tufts"),
            k.part("Crest", t6.join_bms(crest), mats["M_Black"], smooth=True, label="Crest")]


def whiskers(bvh, mats: dict) -> list:
    hairs, tips = [], []
    for s in (1, -1):
        for j in range(3):
            root, n = k.surface(bvh, HEAD + Vector((0, -0.074, -0.073)), (s, -0.37, 0.19 - 0.16 * j))
            points = []
            for i in range(13):
                t = i / 12
                points.append(root - n * 0.012 + Vector((s * (0.377 - j * 0.049) * t,
                                                          -0.114 * t, 0.071 * t - (0.043 + 0.076 * j) * t ** 2)))
            hairs.append(k.tube(points, [0.009 - 0.003 * i / 12 for i in range(13)], 7))
            tips.append(k.ellipsoid(points[-1], Vector((0.017, 0.017, 0.018)), (10, 5)))
    return [k.part("Whiskers", t6.join_bms(hairs), mats["M_Black"], smooth=True, label="Whiskers"),
            k.part("WhiskerTips", t6.join_bms(tips), mats["M_Black"], smooth=True, label="Whisker tips")]


def build_parts(body, mats: dict) -> dict:
    bvh = k.body_bvh(body)
    eye = k.cartoon_eye(bvh, EYE, (0, -1, 0), mats, 1, size=EYE_SIZE, white=(0.51, 0.875, 0.298),
                        iris_share=(0.743, 0.789), look=(0, -0.09), lid_width=0.014)
    # Pool emerald light at the bottom of the iris, clear of the pupil and catch lights.
    iris = eye[0].data
    paint = iris.color_attributes[k.PART_PAINT].data
    for v in iris.vertices:
        colour = Vector(paint[v.index].color[:3])
        if colour.x < 0.12 and colour.y > 0.12:
            low = k.smoothstep(EYE.z, EYE.z - 0.083, v.co.z)
            paint[v.index].color = (*colour.lerp(Vector((0.002, 0.765, 0.156)), low * 0.65), 1)
    parts = {"head": eye + smile(bvh, mats) + crown(bvh, mats) + whiskers(bvh, mats)}
    for s in (1, -1):
        claws = []
        for i in (-1, 0, 1):
            direction = Vector((i * 0.38, -1, 0))
            p, n = k.surface(bvh, (0.18 * s + i * 0.036, -0.29, 0.05), direction)
            claws.append(k.claw(p - n * 0.021, direction, 0.085, 0.035, curl=0.39, rings=6))
        side = "L" if s > 0 else "R"
        parts["foot." + side] = [k.part("Claws" + side, t6.join_bms(claws), mats["M_Black"], smooth=True, label="Claws")]
    return parts


def hold_face(body) -> None:
    """Keep the painted jaw together with the lip, teeth and eye during the snap."""
    for v in body.data.vertices:
        x, y, z = v.co
        if y > -0.065 or abs(x) > 0.3:
            continue
        amount = max(k.smoothstep(0.695, 0.825, z), k.smoothstep(0.3, 0.405, -y) * k.smoothstep(0.48, 0.58, z))
        if amount:
            for g in v.groups:
                g.weight *= 1 - amount
            bone = "jaw" if y < -0.45 and z < 0.81 else "head"
            body.vertex_groups[bone].add([v.index], amount, "ADD")


# ---- 4. skeleton -----------------------------------------------------------------------------
def bone_specs() -> tuple:
    specs = [("root", (0, 0, 0), (0, 0.25, 0), None),
             ("hips", (0, -0.1, 0.42), tuple(CHEST + Vector((0, 0, 0.04))), "root"),  # the chest over the legs: the body's pivot
             ("neck", tuple(CHEST + Vector((0, 0, 0.04))), (0, -0.25, 0.76), "hips"),
             ("head", (0, -0.25, 0.76), (0, -0.32, 1.02), "neck"),
             ("jaw", (0, -0.36, 0.76), (0, -0.84, 0.77), "head")]
    for s, side_ in ((1, "L"), (-1, "R")):
        lg = [tuple(sx(p, s)) for p in LEG]
        specs += [(f"thigh.{side_}", lg[0], lg[1], "hips"), (f"shin.{side_}", lg[1], lg[2], f"thigh.{side_}"),
                  (f"foot.{side_}", lg[2], lg[3], f"shin.{side_}")]
    path = [p for p, _ in COIL] + [p for p, _ in TAIL[1:]]
    parent = "hips"
    for i in range(len(path) - 1):
        specs.append((f"tail.{i + 1}", path[i], path[i + 1], parent))
        parent = f"tail.{i + 1}"
    return specs, [(f"thigh.{s}", f"shin.{s}", f"foot.{s}") for s in "LR"]


SPECS, LEGS = bone_specs()
NAMES = {s[0] for s in SPECS}
GROUND_COIL = len(COIL) - 1  # tail.1 .. tail.6 lie on the ground: they only turn sideways, never dip
GROUND = 0.05
FLOOR = 0.02


def tail_wave(t: float, amount: float, curl: float, phase: float = 0.0) -> dict:
    """The hook (the bones after the coil) swaying, a beat later down its length; the coil turning gently."""
    rot = {}
    w = 2 * math.pi * t
    for i in range(1, len(SPECS)):
        name = f"tail.{i}"
        if name not in NAMES:
            break
        if i <= GROUND_COIL:
            rot[name] = (0, 0, 0.25 * amount * math.sin(w - 0.4 * i + phase))
        else:
            j = i - GROUND_COIL
            rot[name] = (curl * math.sin(w - 0.5 * j + phase), 0, amount * math.sin(w - 0.5 * j + phase + 0.7))
    return rot


def only(rot: dict) -> dict:
    return {b: v for b, v in rot.items() if b in NAMES}


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90


def idle_pose(t: float) -> tuple:
    w = 2 * math.pi * t
    rot = tail_wave(t, 4.0, 3.0)
    rot.update({
        "hips": (1.5 * math.sin(w), 0, 1.0 * math.sin(w + 0.5)),
        "neck": (-2 * math.sin(w - 0.5), 0, 3 * math.sin(w - 0.3)),
        "head": (3 * math.sin(w - 1.0), 6 * math.sin(w + 0.4), 5 * math.sin(w - 0.8)),
        "jaw": (0, 0, 0),
    })
    return level_coil((rot, {"hips": (0, 0, -0.006 * (1 - math.cos(w)) / 2)}, {"hips": 1.0 + 0.01 * math.sin(w)}))


ATTACK_FRAMES = 45
ATTACK_KEYS = [  # Hack: rear up and back, tail cocked; lunge and snap the snout down; tail whips over; settle
    (0, {}, {}, {}),
    (13, {"hips": (-5, 0, 0), "neck": (-18, 0, 0), "head": (14, -7, -22), "tail.8": (4, 5, 0), "tail.9": (5, 5, 0),
          "tail.10": (6, 0, 0), "tail.11": (6, 0, 0)}, {"hips": (0, 0.02, 0.0)}, {}),
    (20, {"hips": (6, 0, 0), "neck": (22, 0, 0), "head": (9, 0, 0), "tail.8": (-16, 0, 0), "tail.9": (-20, 0, 0),
          "tail.10": (-22, 0, 0), "tail.11": (-18, 0, 0)}, {"hips": (0, -0.03, -0.02)}, {}),
    (24, {"hips": (7, 0, 0), "neck": (25, 0, 0), "head": (12, 0, 0), "tail.8": (-18, 0, 0), "tail.9": (-22, 0, 0),
          "tail.10": (-26, 0, 0), "tail.11": (-22, 0, 0)}, {"hips": (0, -0.035, -0.022)}, {}),
    (32, {"hips": (-2, 0, 0), "neck": (-3, 0, 0), "head": (-4, 0, 0), "tail.9": (6, 0, 0), "tail.10": (6, 0, 0)},
     {"hips": (0, -0.01, -0.005)}, {}),
    (39, {"head": (1, 0, 0)}, {}, {}),
    (45, {}, {}, {}),
]


def level_coil(pose: tuple) -> tuple:
    """The chest pitching or rolling would tip the coil lying behind it into the floor: tail.1 turns
    back by as much, so the coil stays lying where it is."""
    rot, loc, scale = pose
    hx = rot.get("hips", (0, 0, 0))[0]
    t1 = rot.get("tail.1", (0, 0, 0))
    rot = dict(rot)
    rot["tail.1"] = (t1[0] - hx, t1[1], t1[2])
    return rot, loc, scale


def attack_pose(t: float) -> tuple:
    return level_coil(k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES))


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"hips": (-4, 0, 3), "neck": (-14, 0, 3), "head": (-5, 0, -8), "tail.8": (6, 4, 10), "tail.9": (7, 5, 12),
         "tail.10": (7, 0, 12)}, {"hips": (0, 0.02, -0.01)}, {}),
    (9, {"hips": (3, 0, -1), "head": (6, 0, 3), "tail.9": (-5, 0, -4)}, {"hips": (0, 0.01, 0)}, {}),
    (15, {"head": (-2, 0, -1)}, {}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return level_coil(k.keyed(HIT_KEYS, t * HIT_FRAMES))


WALK_FRAMES = 33


def walk_pose(t: float) -> tuple:
    rot, loc, scale = k.biped_walk(t, swing=18, fold=30, bob=0.008, sink=0.012, arm_swing=0, sway=0.015)
    rot = only(rot)
    hx = rot.get("hips", (0, 0, 0))[0]
    rot["hips"] = (hx, 0, 0)  # no roll or turn at the chest: the long coil behind would swing into the floor
    rot.update(tail_wave(t, 7.0, 2.0))  # the body slithering behind
    w = 2 * math.pi * t
    rot["neck"] = (2 * math.cos(2 * w), 0, -3 * math.sin(w))
    rot["head"] = (-2 * math.cos(2 * w - 0.8), 0, 2 * math.sin(w))
    return level_coil((rot, loc, scale))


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
    body = k.soft_body("HackerLord", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.iron_folds(body)
    k.eye_rest(body, EYE, (0, -1, 0), EYE_SIZE, amount=0.32)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.8, ao=0.32, top=0.045, rich=0.48)
    parts = build_parts(body, mats)
    rig = k.build_rig("HackerLord", SPECS)
    k.skin_body(body, rig)
    hold_face(body)
    k.attach_parts(body, parts)
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, [p for ps in parts.values() for p in ps])


main()
