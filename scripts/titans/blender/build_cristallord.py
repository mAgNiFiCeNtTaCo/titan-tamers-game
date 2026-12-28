"""Builds Cristal Lord (the floating pink wisp with a dark mane and a red crystal, from a drawing) in
headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_cristallord.py -- \
      --out assets/titans/cristallord.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the parts it shares with six others in titans6_kit.py; the recipe
is docs/titan-bar.md.

From a drawing and the card: a tall, floating figure of bright magenta-pink, wrapped in long black hair.
A small round pink face with big dark purple eyes and a little smile, a red diamond mark on the
forehead; a crown of spiky black hair standing up and out, a red crystal in the middle of it; a
shaggy black beard under the chin. Pink pointed blades fan out behind its head and shoulders like a
halo. Two long arms of black hair hang down and out, each ending in a big glowing pink blob (its
"Cristl fist"). Its slim pink body ends in a skirt of black hair tendrils over pink spikes; no legs:
it floats. Its crown tops out at 1.70 m, its lowest tendril 0.12 m off the ground, front faces -Y.

Moves with weight, sampled on every frame: `idle` (3 s: a slow float up and down, the hair and the
arms swaying a beat late, the blades breathing), `attack` (1.5 s: Cristl fist: it draws its right fist
back and up, then swings it round and forward in a punch, the body following, and floats back),
`hit` (0.8 s: knocked back and up, the hair flying) and `walk` (1.2 s: it glides, leaning into it, the
skirt and arms trailing and swinging).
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

TITAN_ID = "cristallord"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((0.175, 0.002, 0.25), 0.3, 0.0, 0.0),
    "M_Pupil": ((0.005, 0.0003, 0.007), 0.3, 0.0, 0.0),
    "M_Dark": ((0.003, 0.0002, 0.004), 0.85, 0.0, 0.0),
    "M_Hair": ((1, 1, 1), 0.82, 0.0, 0.0),
    "M_Crystal": ((1, 1, 1), 0.58, 0.0, 0.0),
    "M_Blade": ((0.82, 0.008, 0.72), 0.7, 0.0, 0.27),
}
HEAD = Vector((0, -0.09, 1.145))
ARM = [(0.17, 0, 1.13), (0.36, 0.02, 0.86), (0.5, 0, 0.52)]
FIST = (0.37, -0.075, 0.395)
TRI_BUDGET_BODY = 6800
VOXEL = 0.007
RELAX = 14


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Head", [(tuple(HEAD), (0.209, 0.165, 0.184))])
    blobs += k.labelled("Body", k.path_chain([((0, 0, 1.11), 0.111), ((0, 0.015, 0.93), 0.072),
                                             ((0, 0.02, 0.806), 0.043)], steps=4))
    # The dark core of each arm bows out at the elbow and curls back into the fist.
    arc = [((0.145, 0, 1.15), 0.054), ((0.29, 0.005, 1.035), 0.032),
           ((0.424, 0.02, 0.88), 0.036), ((0.493, 0.01, 0.735), 0.05),
           ((0.425, -0.034, 0.575), 0.041), (FIST, 0.056)]
    for s in (1, -1):
        path = [(tuple(sx(p, s)), r) for p, r in arc]
        blobs += k.labelled(f"{k.side(s)} arm", k.path_chain(path, steps=5), "Arms")
        blobs += k.labelled(f"{k.side(s)} fist", [(tuple(sx(FIST, s)), (0.118, 0.121, 0.125))], "Fists")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    # Cool plum at the temples, rose under the eyes, a pool of pink along the chin.
    front = k.smoothstep(-0.09, -0.23, co.y)
    light = front * k.smoothstep(1.25, 1.03, co.z)
    pink = Vector((0.39, 0.0005, 0.172)).lerp(Vector((0.85, 0.039, 0.34)), light)
    if co.z < 0.91:
        pink = Vector((0.31, 0.001, 0.2)).lerp(Vector((0.83, 0.023, 0.34)), max(0, -n.y))
    return tuple(pink)


def masks(co: Vector, n: Vector) -> tuple:
    arm = k.smoothstep(0.145, 0.205, abs(co.x))
    fist = arm * k.smoothstep(0.555, 0.464, co.z)
    # Light from below wraps up the sides of the fists.
    edge = k.smoothstep(0.1, -0.88, n.z) + 0.32 * k.smoothstep(0.82, 0.24, abs(n.y))
    return arm, fist, fist * min(1, edge)


def shade(sh: k.Shader) -> None:
    sh.region(0, (0.009, 0.002, 0.011), width=0.19)
    sh.noise(sh.masks[0], size=0.018, amount=0.32, stretch=(1, 1, 0.22), depth=0.0007)
    sh.tint(sh.masks[1], (0.126, 0.0003, 0.082))
    sh.tint(sh.masks[2], (0.57, 0.003, 0.31))
    sh.add_glow(sh.masks[2], (0.86, 0.004, 0.48))
    brow = sh.oval((0, 0, 1.17), (0, -1, 0), (0.056, 0.078), soft=0.89)
    sh.add_glow(brow, (0.6, 0, 0.034))
    # A darker core between the rays of the halo, with light spilling down its spine.
    pool = sh.oval((0, 0, 1.15), (0, 1, 0), (0.188, 0.183), soft=0.77)
    sh.tint(pool, (0.112, 0.001, 0.115), 0.92)
    line = sh.oval((0, 0, 0.977), (0, 1, 0), (0.038, 0.199), soft=0.94, bend=0.41)
    sh.tint(line, (0.64, 0.006, 0.295))
    sh.add_glow(line, (0.61, 0.007, 0.41))
    sh.noise(1.0, size=0.071, amount=0.16, stretch=(1, 1, 0.5), depth=0.00032)
    for s in (-1, 1):
        rim = sh.oval((s * FIST[0], 0, 0.31), (0, -1, 0), (0.013, 0.088),
                      turn=90, soft=0.72, bend=-3.2)
        sh.tint(rim, (0.98, 0.023, 0.53), 0.88)
        sh.add_glow(rim, (0.9, 0.038, 0.66))
        cheek = sh.oval((0.103 * s, 0, 1.027), (0, -1, 0), (0.061, 0.029), soft=0.93)
        sh.tint(cheek, (0.83, 0.01, 0.12), 0.53)
        for dx, dz, w, h in [(-0.057, 0.036, 0.012, 0.025), (-0.081, 0.001, 0.006, 0.008)]:
            fleck = sh.oval((s * FIST[0] + dx, 0, FIST[2] + dz), (0, -1, 0), (w, h), turn=-28, soft=0.42)
            sh.tint(fleck, (1, 0.24, 0.68))
            sh.add_glow(fleck, (1, 0.4, 0.83))


# ---- 3. hard parts ---------------------------------------------------------------------------
def sweep(knots, s, mat, label, *, steps=4, thin=0.52, pink=False, roll=0.0):
    """Closed locks swept along a Catmull-Rom curve. Each knot gives x, y, z and half width.
    Two narrow painted ridges run with the strand, catching the pink light at the bend."""
    controls = [Vector((s * x, y, z, r)) for x, y, z, r in knots]
    path = []
    for i, (b, c) in enumerate(zip(controls, controls[1:])):
        a, d = controls[max(0, i - 1)], controls[min(len(controls) - 1, i + 2)]
        for j in range(steps):
            t = j / steps
            path.append(b + 0.5 * t * (c - a + t * (2*a - 5*b + 4*c - d + t * (3*(b-c) + d-a))))
    path.append(controls[-1])
    bm = bmesh.new()
    colours = {}
    rings = []
    # Uneven spacing bunches two samples near the crest for a silk highlight.
    if pink:
        angles = (0, 60, 94, 114, 180, 240, 274, 294)
        palette = [(1, 0.87, 0.92), (0.49, 0.023, 0.31), (0.94, 0.72, 0.99), (0.32, 0.014, 0.38)]
    else:
        angles = (0, 54, 89, 102, 115, 180, 234, 269, 282, 295)
        palette = [(0.004, 0.001, 0.007), (0.078, 0.021, 0.076), (0.039, 0.01, 0.042),
                   (0.64, 0.27, 0.48), (0.096, 0.014, 0.077)]
    for i, p in enumerate(path[:-1]):
        t = i / (len(path) - 1)
        tangent = (path[i+1] - path[max(i-1, 0)]).xyz.normalized()
        side = tangent.cross(Vector((roll * s, 1, 0))).normalized()
        depth = tangent.cross(side)
        ring = []
        gleam = math.sin(math.pi * t)
        streak = (0.19 + 0.81 * math.cos(6 * t + knots[0][0] * 27) ** 6) * gleam
        for j, angle in enumerate(angles):
            a = math.radians(angle)
            offset = side * math.cos(a) + depth * (thin * math.sin(a))
            v = bm.verts.new(p.xyz + offset * max(p.w, 0.001))
            ring.append(v)
            band = j % len(palette)
            if pink:
                strength = 0.52 + 0.48 * k.smoothstep(0, 0.74, t)
            else:
                strength = 0.23 + 0.77 * (streak if band == 3 else gleam ** 2)
            colours[v] = tuple(Vector(palette[band]) * strength)
        rings.append(ring)
    tip = bm.verts.new(path[-1].xyz)
    colours[tip] = (1, 0.9, 1) if pink else (0.006, 0.001, 0.007)
    bm.faces.new(rings[0][::-1])
    for a, b in zip(rings, rings[1:]):
        for j in range(len(a)):
            bm.faces.new((a[j-1], a[j], b[j], b[j-1]))
    for j in range(len(angles)):
        bm.faces.new((rings[-1][j-1], rings[-1][j], tip))
    return k.part(label, bm, mat, smooth=True, label=label, colours=colours)


def ruby(centre, width, height, depth, mat, label):
    """Two long points and a band of triangular facets, lit from the upper left."""
    bm = bmesh.new()
    colours = {}

    def point(x, y, z, colour):
        v = bm.verts.new(Vector(centre) + Vector((width*x, depth*y, height*z)))
        colours[v] = colour
        return v

    top = point(-0.14, 0.26, 1, (0.47, 0.001, 0.05))
    bottom = point(0, -0.24, -1, (0.12, 0, 0.005))
    ring = [point(-1, 0, -0.15, (0.19, 0, 0.025)), point(-0.42, -0.78, -0.16, (1, 0.008, 0.036)),
            point(0, -1, -0.13, (0.59, 0, 0.038)), point(1, 0, -0.09, (0.34, 0.001, 0.034)),
            point(0, 1.6, -0.1, (0.18, 0, 0.004))]
    sparkle = point(-0.26, -0.64, 0.27, (1, 0.89, 0.96))
    for j, v in enumerate(ring):
        a = ring[j-1]
        if j == 2:
            for u, w in [(a, v), (v, top), (top, a)]:
                bm.faces.new((u, w, sparkle))
        else:
            bm.faces.new((a, v, top))
        bm.faces.new((v, a, bottom))
    return k.part(label, bm, mat, colours=colours, label=label)


def face(bvh, mats):
    out = []
    for s in (-1, 1):
        eyes = k.cartoon_eye(bvh, HEAD, (0.58*s, -1, -0.245), mats, s, size=(0.041, 0.052),
                             slant=-14, lid_width=0.005, segs=30)
        # Reflected light pools in the lower iris, below the pupil.
        eye = eyes[0].data
        paint = eye.color_attributes[k.PART_PAINT].data
        for v in eye.vertices:
            c = Vector(paint[v.index].color[:3])
            if c.x > 0.025:
                light = k.smoothstep(1.11, 1.054, v.co.z)
                paint[v.index].color = (*c.lerp(Vector((0.97, 0.018, 0.49)), 0.82 * light), 1)
        out += eyes
    smile = [(0.03 * i, -1, -0.554 + 0.101 * (i / 6) ** 2) for i in range(-6, 7)]
    out.append(t6.line_on(bvh, HEAD, smile, 0.0033, mats["M_Dark"], "Smile", "Mouth", sides=7))
    mark, _ = k.surface(bvh, HEAD, (0, -1, 0.16))
    out.append(ruby(mark, 0.029, 0.057, 0.018, mats["M_Crystal"], "Forehead ruby"))
    out.append(ruby((0, -0.081, 1.517), 0.056, 0.105, 0.055, mats["M_Crystal"], "Crown ruby"))
    return out


def build_parts(body, mats):
    parts = {"head": face(k.body_bvh(body), mats), "chest": [], "body": []}
    for s in (-1, 1):
        def lock(label, knots, **options):
            return sweep(knots, s, mats["M_Hair"], label, **options)

        def light(label, knots, **options):
            return sweep(knots, s, mats["M_Blade"], label, pink=True, **options)

        # Crossed locks above the brow form a cup for the jewel.
        head = parts["head"]
        head += [
            lock("Crown", [(0.038, 0.015, 1.28, 0.042), (0.083, 0.027, 1.51, 0.036),
                           (0.098, 0.035, 1.684 - s * 0.013, 0)], steps=3),
            lock("Beard", [(0.026, -0.17, 0.961, 0.025), (0.086, -0.21, 0.95, 0.024),
                           (0.153, -0.204, 1.034, 0)], steps=3),
            lock("Crown", [(0.02, -0.045, 1.26, 0.071), (0.042, -0.028, 1.46, 0.058),
                           (0.118, -0.004, 1.61, 0.039), (0.22, 0.01, 1.66 + s * 0.023, 0)]),
            lock("Crown", [(0.022, -0.018, 1.32, 0.053), (0.117, -0.034, 1.501, 0.05),
                           (0.208, -0.008, 1.611, 0.031), (0.335 + s * 0.031, -0.042, 1.651 - s * 0.024, 0)]),
            lock("Crown", [(0.01, 0.024, 1.27, 0.084), (0.092, 0.064, 1.45, 0.074),
                           (0.23, 0.079, 1.52, 0.046), (0.306, 0.106, 1.589, 0)]),
            lock("Crown", [(0, -0.066, 1.282, 0.06), (0.102, -0.083, 1.426, 0.047),
                           (0.288, -0.076, 1.475, 0.031), (0.407, -0.022, 1.485 + s * 0.025, 0)]),
            lock("Crown", [(-0.043, -0.053 - s*0.024, 1.295, 0.046), (0.022, -0.111 - s*0.022, 1.39, 0.044),
                           (0.119, -0.12, 1.424, 0.031), (0.231, -0.112, 1.417, 0)], steps=3),
            lock("Fringe", [(0.008, -0.064, 1.353, 0.079), (0.087, -0.161, 1.322, 0.065),
                            (0.097, -0.205, 1.249, 0.046), (0.063, -0.25, 1.19 + s * 0.017, 0)]),
            lock("Fringe", [(0.044, -0.085, 1.303, 0.056), (0.152, -0.136, 1.258, 0.06),
                            (0.179, -0.172, 1.186, 0.037), (0.139, -0.218, 1.134, 0)]),
            lock("Fringe", [(0.137, -0.113, 1.09, 0.036), (0.195, -0.128, 1.146, 0.043),
                            (0.233, -0.086, 1.232, 0)], roll=0.4),
            lock("Beard", [(0.117, -0.155, 1.039, 0.032), (0.066, -0.193, 0.973, 0.039),
                           (0.035, -0.188, 0.894, 0.028), (0.027, -0.174, 0.825, 0)]),
            lock("Beard", [(0.073, -0.147, 0.99, 0.037), (0.124, -0.132, 1.013, 0.026),
                           (0.203, -0.12, 1.09, 0)], steps=3),
        ]
        if s == 1:
            head += [
                lock("Fringe", [(0.072, -0.106, 1.362, 0.05), (0.021, -0.194, 1.313, 0.052),
                                (-0.045, -0.241, 1.239, 0.039), (-0.046, -0.261, 1.159, 0)]),
                lock("Beard", [(0, -0.152, 0.999, 0.05), (0, -0.188, 0.937, 0.043),
                               (0.005, -0.189, 0.772, 0)]),
            ]
        # Stagger the roots in depth so the halo opens like a fan from the back as well.
        for i, (x, z, w) in enumerate([(0.087, 1.69, 0.035), (0.486, 1.568, 0.052),
                                       (0.632, 1.252, 0.055), (0.496, 1.01, 0.047), (0.245, 0.939, 0.032)]):
            y = 0.15 + 0.023*i
            parts["chest"].append(light("Halo blades", [
                (0.04, 0.008, 1.16 + 0.008*i, 0.026), (x*0.46, y*0.68, 1.2 + (z-1.2)*0.51, w*0.73),
                (x*0.71, y, 1.216 + (z-1.2)*0.71, w*0.92), (x, y + 0.017, z, 0)], thin=0.39, steps=3))

        # One continuous wave from temple to wrist. Weights follow the bend, even on the
        # loose strands which can be further from their arm than from the body.
        arm = [
            lock("Arm hair", [(0.13, -0.036, 1.178, 0.048), (0.324, -0.045, 1.036, 0.033),
                              (0.477, -0.04, 0.812, 0.052), (0.46, -0.088, 0.675, 0.066),
                              (0.362, -0.165, 0.53, 0.043), (0.433, -0.222, 0.39, 0)], steps=5),
            lock("Arm hair", [(0.104, 0, 1.153, 0.042), (0.319, 0.032, 1.007, 0.037),
                              (0.451, 0.055, 0.831, 0.046), (0.547, 0.026, 0.725, 0.058),
                              (0.521, -0.053, 0.534, 0.04), (0.42, -0.135, 0.375, 0)]),
            lock("Arm hair", [(0.163, 0.002, 1.14, 0.033), (0.316, 0.051, 1.006, 0.019),
                              (0.376, 0.073, 0.822, 0.034), (0.413, 0.061, 0.704, 0.046),
                              (0.309, 0, 0.552, 0.032), (0.325, -0.046, 0.414, 0)]),
            lock("Arm hair", [(0.299, 0, 1.026, 0.023), (0.451, -0.051, 0.873, 0.018),
                              (0.611, -0.004, 0.736, 0.026), (0.622, 0, 0.585, 0.019),
                              (0.487, -0.105, 0.439, 0)]),
            lock("Arm hair", [(0.221, -0.004, 1.095, 0.016), (0.449, -0.093, 0.85, 0.016),
                              (0.53, -0.144, 0.71, 0.024), (0.407, -0.134, 0.59, 0.018),
                              (0.27, -0.165, 0.509, 0)], steps=3),
            lock("Arm hair", [(0.416, 0.007, 0.891, 0.023), (0.445, -0.089, 0.751, 0.03),
                              (0.3, -0.09, 0.623, 0.031), (0.266, -0.092, 0.446, 0)]),
        ]
        parts["upperarm." + ("L" if s > 0 else "R")] = arm
        parts["hand." + ("L" if s > 0 else "R")] = [
            light("Fist wisps", [(0.321, -0.088, 0.339, 0.052), (0.41, -0.086, 0.277, 0.041),
                                 (0.545, -0.077, 0.357, 0.03), (0.7, -0.036, 0.432, 0.018),
                                 (0.732, -0.019, 0.543, 0.01), (0.689, -0.015, 0.578, 0)]),
            light("Fist wisps", [(0.413, -0.038, 0.386, 0.05), (0.526, -0.011, 0.366, 0.052),
                                 (0.61, 0.021, 0.423, 0.037), (0.56, 0.004, 0.497, 0)]),
            light("Fist wisps", [(0.319, -0.011, 0.346, 0.046), (0.23, -0.042, 0.407, 0.031),
                                 (0.246, -0.065, 0.459, 0)]),
        ]
        parts["body"] += [
            light("Tail glow", [(0.024, 0.018, 0.93, 0.043), (0.105, 0.001, 0.815, 0.05),
                                (0.19, -0.029, 0.68, 0.032), (0.219, -0.024, 0.559, 0)]),
            lock("Tail", [(0.015, 0.02, 0.861, 0.044), (0.107, 0.033, 0.721, 0.049),
                          (0.197, 0.055, 0.652, 0.029), (0.236, 0.083, 0.558, 0)]),
        ]
    parts["body"] += [
        lock("Tail", [(0.019, 0.023, 0.815, 0.022), (0.109, -0.084, 0.581, 0.018),
                      (0.121, -0.06, 0.365, 0.016), (0.023, -0.029, 0.163, 0)]),
        lock("Tail", [(-0.026, 0, 0.828, 0.049), (-0.113, -0.018, 0.656, 0.051),
                      (-0.071, -0.053, 0.527, 0.048), (0.045, -0.09, 0.386, 0.044),
                      (0.03, -0.071, 0.231, 0.023), (0.012, -0.028, 0.119, 0)], steps=5),
        lock("Tail", [(0.032, 0.01, 0.822, 0.042), (0.12, -0.015, 0.671, 0.056),
                      (0.153, 0, 0.511, 0.033), (0.177, 0.043, 0.352, 0.026),
                      (0.061, 0.057, 0.173, 0)], steps=5),
        lock("Tail", [(-0.042, 0.038, 0.778, 0.05), (-0.155, 0.068, 0.593, 0.041),
                      (-0.112, 0.076, 0.446, 0.032), (-0.064, 0.035, 0.394, 0)]),
        lock("Tail", [(-0.018, 0.054, 0.778, 0.046), (-0.055, 0.081, 0.619, 0.052),
                      (0.068, 0.083, 0.436, 0.054), (0.033, 0.064, 0.295, 0.041),
                      (-0.127, -0.01, 0.173, 0)], steps=5),
        light("Tail glow", [(-0.04, -0.006, 0.864, 0.049), (-0.072, -0.077, 0.726, 0.044),
                            (-0.037, -0.112, 0.607, 0.031), (0.045, -0.109, 0.507, 0)]),
        light("Tail glow", [(0.055, 0.022, 0.369, 0.028), (-0.021, 0.036, 0.258, 0.028),
                            (-0.139, 0.01, 0.186, 0)]),
    ]
    return parts


def bind(body, parts, rig):
    """The face and gems move together. Blend along each arm through elbow and wrist."""
    body.parent = rig
    body.modifiers.new("Armature", "ARMATURE").object = rig
    k.attach_parts(body, {bone: parts[bone] for bone in ("head", "chest", "hand.L", "hand.R")})
    # The kit treats the name "body" as a request to copy nearby weights. This skirt
    # rides the actual float bone, right down to the last tip.
    for obj in parts["body"]:
        k.ride(obj, {"body": 1})
    for obj in [body, *parts["upperarm.L"], *parts["upperarm.R"]]:
        groups = {bone.name: obj.vertex_groups.new(name=bone.name) for bone in rig.data.bones}
        for v in obj.data.vertices:
            x, _, z = v.co
            side = ".L" if x > 0 else ".R"
            arm = k.smoothstep(0.156, 0.29, abs(x))
            elbow = k.smoothstep(0.955, 0.761, z)
            wrist = k.smoothstep(0.62, 0.515, z)
            head = k.smoothstep(0.903, 0.982, z)
            spine = k.smoothstep(0.795, 0.915, z)
            for bone, weight in [("body", (1-arm)*(1-spine)), ("spine", (1-arm)*spine*(1-head)),
                                 ("head", (1-arm)*head), ("upperarm"+side, arm*(1-elbow)),
                                 ("forearm"+side, arm*elbow*(1-wrist)), ("hand"+side, arm*wrist)]:
                if weight > 0:
                    groups[bone].add([v.index], weight, "REPLACE")


# ---- 4. skeleton -----------------------------------------------------------------------------
def bone_specs() -> list:
    specs = [("root", (0, 0, 0), (0, 0.25, 0), None),
             ("body", (0, 0.01, 0.6), (0, 0.01, 0.86), "root"),  # the float bone: the whole figure rides it
             ("spine", (0, 0.01, 0.86), (0, 0.01, 1.12), "body"),
             ("chest", (0, 0.01, 1.12), (0, 0.01, 1.22), "spine"),
             ("head", (0, 0.01, 1.22), (0, 0.0, 1.62), "chest")]
    for s, side_ in ((1, "L"), (-1, "R")):
        a = [tuple(sx(p, s)) for p in ARM]
        specs += [(f"upperarm.{side_}", a[0], a[1], "chest"), (f"forearm.{side_}", a[1], a[2], f"upperarm.{side_}"),
                  (f"hand.{side_}", a[2], tuple(sx((0.57, -0.03, 0.18), s)), f"forearm.{side_}")]
    return specs


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90


def idle_pose(t: float) -> tuple:
    """A slow float, the arms and hair swaying a beat late."""
    w = 2 * math.pi * t
    z, sc = k.float_bob(t, 0.0, bob=0.03, squash=0.0)
    rot = {
        "body": (1.5 * math.sin(w - 0.4), 0, 2 * math.sin(w)),
        "spine": (-1.5 * math.sin(w - 0.8), 0, -1.5 * math.sin(w)),
        "head": (3 * math.sin(w - 1.2), 2 * math.sin(w + 0.5), 4 * math.sin(w - 0.6)),
        "upperarm.L": (5 * math.sin(w - 1.0), 0, 4 * math.sin(w - 0.6)), "upperarm.R": (5 * math.sin(w - 1.3), 0, -4 * math.sin(w - 0.9)),
        "forearm.L": (6 * math.sin(w - 1.6), 0, 0), "forearm.R": (6 * math.sin(w - 1.9), 0, 0),
        "hand.L": (8 * math.sin(w - 2.2), 0, 0), "hand.R": (8 * math.sin(w - 2.5), 0, 0),
    }
    return rot, {"body": (0, 0, z)}, {"chest": 1.0 + 0.012 * math.sin(w)}


ATTACK_FRAMES = 45
ATTACK_KEYS = [  # Cristl fist: draw the right fist back and up, swing it round and forward, follow through, float back
    (0, {}, {}, {}),
    (13, {"body": (-6, 0, 12), "spine": (-6, 0, 10), "head": (2, 0, -8), "upperarm.R": (40, 0, -40), "forearm.R": (30, 0, 0),
          "upperarm.L": (-10, 0, 10)},
     {"body": (0, 0.03, 0.05)}, {}),
    (20, {"body": (10, 0, -14), "spine": (10, 0, -12), "head": (-4, 0, 6), "upperarm.R": (-75, 0, -20), "forearm.R": (-15, 0, 0),
          "hand.R": (-20, 0, 0), "upperarm.L": (15, 0, 10)},
     {"body": (0, -0.08, 0.03)}, {}),
    (24, {"body": (12, 0, -16), "spine": (12, 0, -14), "head": (-5, 0, 8), "upperarm.R": (-85, 0, -16), "forearm.R": (-10, 0, 0),
          "hand.R": (-25, 0, 0), "upperarm.L": (18, 0, 12)},
     {"body": (0, -0.09, 0.03)}, {}),
    (32, {"body": (-3, 0, 4), "spine": (-2, 0, 3), "upperarm.R": (12, 0, -6), "hand.R": (10, 0, 0)}, {"body": (0, -0.02, 0.02)}, {}),
    (39, {"body": (1, 0, -1), "upperarm.R": (-3, 0, 0)}, {"body": (0, 0, 0.005)}, {}),
    (45, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"body": (-12, 0, 5), "spine": (-8, 0, 0), "head": (-14, 0, -8), "upperarm.L": (20, 0, 25), "upperarm.R": (20, 0, -25),
         "forearm.L": (15, 0, 0), "forearm.R": (15, 0, 0)},
     {"body": (0, 0.08, 0.05)}, {}),
    (9, {"body": (4, 0, -2), "head": (5, 0, 4), "upperarm.L": (-6, 0, -6), "upperarm.R": (-6, 0, 6)}, {"body": (0, 0.03, 0.01)}, {}),
    (15, {"body": (-1, 0, 1), "head": (-2, 0, -1)}, {"body": (0, 0.005, 0)}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 36


def walk_pose(t: float) -> tuple:
    """A glide: leaning into it, bobbing twice a loop, the arms swinging and trailing."""
    w = 2 * math.pi * t
    rot = {
        "body": (8 + 2 * math.sin(2 * w), 0, 4 * math.sin(w)),
        "spine": (2 * math.sin(2 * w - 0.6), 0, -3 * math.sin(w)),
        "head": (-6 - 2 * math.sin(2 * w - 1.0), 0, 2 * math.sin(w)),
        "upperarm.L": (18 * math.sin(w) + 12, 0, 3), "upperarm.R": (-18 * math.sin(w) + 12, 0, -3),
        "forearm.L": (10 * math.sin(w - 0.6) + 8, 0, 0), "forearm.R": (-10 * math.sin(w - 0.6) + 8, 0, 0),
        "hand.L": (8 * math.sin(w - 1.2), 0, 0), "hand.R": (-8 * math.sin(w - 1.2), 0, 0),
    }
    return rot, {"body": (0, 0, 0.03 + 0.02 * math.sin(2 * w))}, {}


def main() -> None:
    a = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = k.soft_body("CristalLord", body_blobs(), VOXEL, TRI_BUDGET_BODY, sole=False, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.76, ao=0.4, top=0.05, rich=0.4, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.27)
    parts = build_parts(body, mats)
    rig = k.build_rig("CristalLord", bone_specs())
    bind(body, parts, rig)
    k.build_clips(rig, idle_pose, k.sampled(attack_pose, ATTACK_FRAMES), idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(hit_pose, HIT_FRAMES), "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    k.finish(TITAN_ID, a, body, rig, [p for ps in parts.values() for p in ps])


main()
