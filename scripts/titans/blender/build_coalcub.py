"""Builds Coalcub (the coal bear cub) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_coalcub.py -- \
      --out assets/titans/coalcub.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py; the recipe is docs/titan-bar.md.

From the card: a snuggly, chubby bear cub of soft charcoal fur, round ears, a big black nose on a
lighter grey muzzle, a small smile, glowing golden eyes, and embers glowing orange all over its coat
(a spray over the brow, cheek crescents and curls on the forelegs and flanks). About 0.76 m tall and 1.1 m long; front faces -Y.
The embers and the warm pools around the eyes glow (titan_kit.bake_glow).

Moves with weight, sampled on every frame, paws held where they stand: `idle` (3 s: slow sleepy
breathing, a sway, a little head nod, the ears flicking), `attack` (1.5 s: a smash: it rears up on
its hind legs, slams both front paws down, the body squashing, then settles), `hit` (0.8 s) and
`walk` (0.9 s: a heavy, rolling cub's waddle on the spot).
"""

import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)

TITAN_ID = "coalcub"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((0.33, 0.078, 0.0002), 0.7, 0.0, 0.0),
    "M_Pupil": ((0.95, 0.61, 0.001), 0.7, 0.0, 0.0),
    k.EYE_MATERIAL: ((1.0, 1.0, 1.0), 0.85, 0.0, 0.0),
    "M_Dark": ((0.0001, 0.00005, 0.00025), 0.85, 0.0, 0.0),
    "M_Nose": ((0.003, 0.002, 0.005), 0.64, 0.0, 0.0),
    "M_Sheen": ((0.041, 0.04, 0.058), 0.78, 0.0, 0.0),
    # Give the loose fur the same charcoal base under both showcase and field lighting.
    "M_Fur": ((0.03, 0.027, 0.044), 0.85, 0.0, 0.0),
}
COAL = Vector((0.01, 0.007, 0.014))
COAL_TOP = Vector((0.026, 0.024, 0.041))
MUZZLE_GREY = (0.046, 0.045, 0.065)
HEAD = Vector((0.0, -0.318, 0.513))
MUZZLE = Vector((0.0, -0.479, 0.452))
FRONT = [(0.14, -0.13, 0.28), (0.15, -0.14, 0.155), (0.145, -0.15, 0.06), (0.145, -0.23, 0.02)]  # shoulder, elbow, wrist, toe
HIND = [(0.15, 0.21, 0.28), (0.16, 0.24, 0.155), (0.15, 0.245, 0.06), (0.15, 0.17, 0.02)]  # hip, knee, hock, toe
TAIL = [(0.0, 0.33, 0.36), (0.0, 0.40, 0.40)]
EARS_AT = (0.15, -0.23, 0.69)
TRI_BUDGET_BODY = 11500
VOXEL = 0.006
RELAX = 14


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    paw = (0.087, 0.106, 0.055)
    blobs: list = k.labelled("Chest", [((0, -0.12, 0.37), (0.24, 0.2, 0.22))])
    blobs += [((0, 0.05, 0.36), (0.26, 0.24, 0.23))]  # the round belly
    blobs += k.labelled("Rump", [((0, 0.21, 0.34), (0.205, 0.15, 0.2))])
    blobs += k.labelled("Head", [(tuple(HEAD), (0.261, 0.222, 0.205))])
    blobs += k.labelled("Head", [((0, -0.31, 0.63), (0.15, 0.13, 0.08))])
    blobs += k.labelled("Muzzle", [(tuple(MUZZLE), (0.123, 0.094, 0.105))])
    blobs += k.labelled("Neck", k.chain((0, -0.16, 0.4), (0, -0.22, 0.47), 0.17, 0.16, 2))
    blobs += k.labelled("Tail", k.chain(TAIL[0], TAIL[1], 0.065, 0.067, 2))
    for s in (1, -1):
        front, back, paws = f"{k.side(s)} front leg", f"{k.side(s)} back leg", "Paws"
        blobs += k.labelled(f"{k.side(s)} cheek", [(tuple(sx((0.142, -0.397, 0.448), s)), (0.12, 0.115, 0.112))], "Cheeks")  # fluffy
        blobs += k.labelled(back, [(tuple(sx(HIND[0], s) + Vector((0, 0.0, -0.01))), (0.12, 0.14, 0.15))], "Legs")
        blobs += k.labelled(front, [(tuple(sx(FRONT[0], s)), (0.1, 0.11, 0.12))], "Legs")
        blobs += k.labelled(front, k.chain(sx(FRONT[0], s), sx(FRONT[1], s), 0.095, 0.09, 2), "Legs")
        blobs += k.labelled(front, k.chain(sx(FRONT[1], s), sx(FRONT[2], s), 0.09, 0.074, 2), "Legs")
        blobs += k.labelled(back, k.chain(sx(HIND[1], s), sx(HIND[2], s), 0.085, 0.072, 2), "Legs")
        blobs += k.labelled(f"{k.side(s)} front paw", [(tuple(sx((0.145, -0.17, 0.045), s)), paw)], paws)
        blobs += k.labelled(f"{k.side(s)} back paw", [(tuple(sx((0.15, 0.22, 0.045), s)), paw)], paws)
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    high = k.smoothstep(0.06, 0.68, co.z)
    light = 0.46 * high + 0.54 * k.smoothstep(-0.42, 0.93, n.z)
    return tuple(COAL.lerp(COAL_TOP, light))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    muzzle = math.hypot(x / 0.12, (z - 0.463) / 0.11)
    muzzle = k.smoothstep(1.24, 0.8, muzzle) * k.smoothstep(-0.46, -0.52, y)
    return muzzle, k.smoothstep(-0.36, -0.45, y), 0.0


def ember_map(name, spots, curls=()):
    """A stencil in millimetres. Each stroke lays down a soft halo and a much hotter centre.
    The projections are only for the bake. In the game the curls bend with the skin."""
    img = bpy.data.images.get(name)
    if img:
        return img
    size = 1024
    heat = np.zeros((size, size), np.float32)

    def dab(x, z, w, h, degrees, peak):
        x += 512
        z += 64
        a = math.radians(degrees)
        c, s = math.cos(a), math.sin(a)
        margin = int(3 * max(w, h))
        i, j = max(0, int(x) - margin), max(0, int(z) - margin)
        patch = heat[j:int(z) + margin, i:int(x) + margin]
        v, u = np.indices(patch.shape, dtype=np.float32)
        u += i - x
        v += j - z
        d = ((u * c + v * s) / w) ** 2 + ((v * c - u * s) / h) ** 2
        value = 0.33 * np.exp(-0.38 * d) + 0.67 * np.maximum(0, 1 - d * 0.74)
        np.maximum(patch, peak * value, out=patch)

    for spot in spots:
        dab(*spot)
    for x, z, radius, start, sweep in curls:
        for i in range(100):
            t = i / 99
            a = math.radians(start + sweep * t)
            r = radius * (1 - 0.91 * t)
            w = radius * (0.213 - 0.084 * t)
            dab(x + r * math.cos(a), z + r * math.sin(a), w, w, 0, 0.59 + 0.22 * t)

    img = bpy.data.images.new(name, size, size, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    pixels = np.repeat(heat[:, :, None], 4, axis=2)
    pixels[:, :, 3] = 1
    img.pixels.foreach_set(pixels.ravel())
    img.update()
    return img


def embers(sh):
    # x, height, half width, half height, tilt and heat. Mirror the V on the forehead,
    # two cheek crescents and a small scattering over the bib and above each paw.
    front = ember_map("Brow and paws", [
        (0, 636, 6, 8, 12, 0.83), (33, 648, 8, 13, 37, 0.89), (59, 674, 12, 15, -36, 1),
        (94, 682, 6, 8, -33, 0.85), (26, 687, 5, 6, 19, 0.68),
        (221, 534, 9, 9, 0, 0.8), (231, 495, 11, 16, 32, 0.95),
        (212, 448, 12, 18, 17, 0.91), (213, 433, 13, 19, -13, 1),
        (204, 418, 12, 16, -38, 0.87), (167, 402, 9, 12, -28, 0.7),
        (28, 213, 8, 12, -27, 0.83), (73, 242, 15, 24, -40, 1),
        (125, 263, 8, 13, -30, 0.82), (182, 224, 9, 13, 32, 0.91),
        (223, 202, 11, 16, -17, 0.74), (98, 167, 7, 9, 5, 0.76),
        (212, 147, 6, 9, 0, 0.81),
    ], [(152, 128, 45, 43, -440)])
    # The side curls sit high on the haunch. A trail of smaller sparks runs down to the hocks.
    side = ember_map("Flanks", [
        (-174, 315, 12, 19, 8, 0.92), (-134, 257, 9, 11, 0, 0.85),
        (-161, 207, 7, 12, 25, 0.69), (-95, 413, 7, 11, -12, 0.9),
        (-76, 359, 18, 30, -27, 1), (-82, 337, 14, 18, 7, 0.75),
        (-40, 292, 9, 15, 7, 0.77), (8, 340, 11, 15, 15, 0.95),
        (62, 404, 8, 15, -15, 0.86), (82, 466, 10, 15, -30, 0.84),
        (103, 510, 21, 13, 28, 1), (168, 499, 7, 9, -34, 0.75),
        (142, 315, 8, 14, -17, 0.85), (226, 332, 13, 19, 15, 0.75),
        (264, 419, 8, 12, 0, 0.92), (271, 276, 7, 10, 14, 0.84),
        (196, 247, 8, 13, 0, 0.72), (220, 151, 7, 11, 23, 0.8),
        (259, 118, 7, 9, 18, 0.7),
    ], [(161, 406, 52, 80, 447)])
    back = ember_map("Rump", [
        (169, 421, 11, 17, 26, 0.87), (137, 359, 9, 13, 20, 0.79),
        (173, 303, 13, 22, -32, 1), (204, 265, 7, 10, 10, 0.68),
        (111, 240, 10, 13, 12, 0.83), (59, 278, 7, 10, 8, 0.8),
        (53, 497, 11, 18, -40, 0.95), (96, 478, 8, 9, 12, 0.82),
    ])

    x, y, z = (sh.comp(i) for i in range(3))
    x = sh.math("ABSOLUTE", x)

    ridge = ember_map("Shoulders", [
        (18, 140, 9, 13, -37, 0.76), (58, 98, 14, 21, 38, 0.97),
        (91, 49, 8, 11, 28, 0.73), (119, 145, 7, 11, 14, 0.83),
        (68, 188, 8, 13, -11, 0.79),
    ])

    def project(img, u, gate, v=z):
        coords = sh.node("ShaderNodeCombineXYZ")
        sh.link(sh.math("MULTIPLY", u, 1000 / 1024), coords.inputs[0])
        sh.link(sh.math("MULTIPLY", v, 1000 / 1024), coords.inputs[1])
        shift = sh.node("ShaderNodeVectorMath", operation="ADD")
        sh.link(coords.outputs[0], shift.inputs[0])
        shift.inputs[1].default_value = (0.5, 0.0625, 0)
        tex = sh.node("ShaderNodeTexImage", image=img, extension="CLIP")
        sh.link(shift.outputs[0], tex.inputs["Vector"])
        return sh.math("MULTIPLY", tex.outputs["Color"], gate)

    # Stop the high markings wrapping over the crown.
    low = sh.ramp(z, 0.41, 0.29)
    face = sh.ramp(y, -0.35, -0.42)
    gate = sh.math("MULTIPLY", sh.ramp(y, -0.1, -0.195), sh.math("MAXIMUM", face, low))
    heat = project(front, x, gate)
    heat = sh.math("MAXIMUM", heat, project(side, y, sh.ramp(x, 0.085, 0.165)))
    heat = sh.math("MAXIMUM", heat, project(back, x, sh.ramp(y, 0.205, 0.305)))
    heat = sh.math("MAXIMUM", heat, project(ridge, x, sh.ramp(z, 0.48, 0.54), y))
    halo = sh.ramp(heat, 0.018, 0.36)
    coal = sh.ramp(heat, 0.33, 0.47)
    hot = sh.ramp(heat, 0.62, 0.97)
    sh.tint(halo, (0.19, 0.002, 0.0), 0.47)
    sh.tint(coal, (0.49, 0.003, 0.0))
    sh.tint(hot, (0.8, 0.108, 0.0))
    sh.add_glow(halo, (0.18, 0.001, 0.0))
    sh.add_glow(coal, (0.84, 0.002, 0.0))
    sh.add_glow(hot, (1.0, 0.112, 0.0))


def shade(sh: k.Shader) -> None:
    for x in (0.123, 0.169):
        for s in (-1, 1):
            toe = sh.oval((s * x, 0, 0.012), (0, -1, 0), (0.006, 0.041), turn=s * 6)
            sh.tint(toe, (0.0006, 0.0002, 0.001))
    sh.region(0, MUZZLE_GREY, width=0.78)
    sh.noise(1.0, size=0.14, amount=0.14)
    sh.fur(1.0, length=0.052, width=0.018, dark=0.092, light=0.07, depth=0.00031)
    for s in (-1, 1):
        socket = sh.oval((s * 0.109, 0, 0.55), (0, -1, 0), (0.068, 0.071), soft=0.52)
        socket = sh.math("MULTIPLY", socket, sh.masks[1])
        sh.tint(socket, (0.009, 0.003, 0.01))
        sh.add_glow(socket, (0.087, 0.021, 0.001))
        brow = sh.oval((s * 0.116, 0, 0.619), (0, -1, 0), (0.037, 0.016), turn=-14 * s)
        sh.tint(sh.math("MULTIPLY", brow, sh.masks[1]), (0.070, 0.068, 0.095))
    embers(sh)


# ---- 3. hard parts ---------------------------------------------------------------------------
def ear(s: int, mat):
    """A rounded rim rolled into a dark cup. The inside edge sinks into the temple."""
    bm = bmesh.new()
    colours = {}
    centre = sx((0.216, -0.33, 0.664), s)
    out = Vector((0.32 * s, -1, 0.15)).normalized()
    across = Vector((0, 0, 1)).cross(out).normalized()
    up = out.cross(across)
    rings = []
    for r, depth, light in [(0.09, 0.024, 0.55), (0.34, 0.027, 0.45), (0.53, 0.036, 0.14),
                            (0.6, 0.044, 0.21), (0.66, 0.049, 0.77), (0.8, 0.048, 1.0),
                            (0.94, 0.032, 0.84), (1, 0.003, 0.65), (0.93, -0.028, 0.52),
                            (0.72, -0.049, 0.75), (0.42, -0.06, 0.82), (0.1, -0.064, 0.68)]:
        row = []
        for i in range(28):
            t = math.tau * i / 28
            p = across * (0.089 * math.cos(t)) + up * (0.092 * math.sin(t))
            v = bm.verts.new(centre + r * p + out * depth)
            colours[v] = ((0.84 + 0.16 * math.sin(t)) * light,) * 3
            row.append(v)
        if rings:
            prev = rings[-1]
            for j in range(len(row)):
                bm.faces.new((prev[j - 1], prev[j], row[j], row[j - 1]))
        rings.append(row)
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1][::-1])
    return k.part("Cup", bm, mat, smooth=True, colours=colours, label=f"{k.side(s)} ear", group="Ears")


def lock(mat, start, control, tip, width, label):
    """A broad lock turning out from under the coat and tapering into a short point."""
    a, b, c = map(Vector, (start, control, tip))
    bm = bmesh.new()
    colours = {}
    axis = (c - a).normalized()
    flat = Vector((0, -1, 0))
    wide = flat.cross(axis).normalized()
    last = None
    for t, r in [(0, 0.6), (0.22, 1), (0.46, 0.90), (0.7, 0.53), (0.9, 0.19), (1, 0.055)]:
        mid = a.lerp(b, t).lerp(b.lerp(c, t), t)
        row = []
        for i in range(10):
            angle = i * math.tau / 10
            offset = wide * math.cos(angle) + flat * (0.74 * math.sin(angle))
            v = bm.verts.new(mid + width * r * offset)
            colours[v] = (0.79 + 0.14 * offset.z,) * 3
            row.append(v)
        if last:
            for j in range(len(row)):
                bm.faces.new((last[j - 1], last[j], row[j], row[j - 1]))
        else:
            bm.faces.new(row[::-1])
        last = row
    bm.faces.new(last)
    return k.part("Lock", bm, mat, smooth=True, colours=colours, label=label)


def build_face(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = []
    fur = mats["M_Fur"]
    parts.append(lock(fur, (-0.068, -0.35, 0.679), (0.016, -0.36, 0.71), (0.064, -0.33, 0.764), 0.044, "Crown"))
    parts.append(lock(fur, (-0.012, -0.322, 0.687), (0.064, -0.302, 0.735), (0.12, -0.30, 0.734), 0.034, "Crown"))
    for s in (1, -1):
        for a, b, c, w in [
            ((0.2, -0.369, 0.526), (0.269, -0.43, 0.492), (0.32, -0.415, 0.472), 0.049),
            ((0.207, -0.349, 0.471), (0.26, -0.408, 0.422), (0.294, -0.39, 0.392), 0.048),
        ]:
            parts.append(lock(fur, sx(a, s), sx(b, s), sx(c, s), w, "Cheek tufts"))
        eyes = k.cartoon_eye(bvh, HEAD, (0.52 * s, -1, 0.172), mats, s,
                             size=(0.033, 0.042), lid_width=0.0045, segs=32)
        # The card's gold light pools at the bottom of the eye under a dark amber lid.
        eye = eyes[0].data
        paint = eye.color_attributes[k.PART_PAINT].data
        for v in eye.vertices:
            c = Vector(paint[v.index].color[:3])
            if c.x > 0.04:
                light = k.smoothstep(0.57, 0.527, v.co.z)
                c.y *= 0.48 + 0.88 * light
                paint[v.index].color = (*c, 1)
        parts += eyes

    def face_at(x, z):
        return k.surface(bvh, (x, -0.36, z), (0, -1, 0))[0]

    def oval(name, centre, half, material, segs=(14, 8)):
        bm = k.ellipsoid(centre, Vector(half), segs)
        parts.append(k.part(name, bm, mats[material], smooth=True, label="Nose", facing=Vector((0, -1, -0.42))))

    nose = face_at(0, 0.484) + Vector((0, -0.005, 0))
    bm = k.ellipsoid(nose, Vector((0.077, 0.044, 0.052)), (28, 14))
    for v in bm.verts:
        v.co.x *= 1 + 0.23 * (v.co.z - nose.z) / 0.052
    parts.append(k.part("Nose", bm, mats["M_Nose"], smooth=True, label="Nose"))
    oval("Sheen", nose + Vector((0, -0.035, 0.027)), (0.041, 0.008, 0.01), "M_Sheen", (20, 8))
    for s in (-1, 1):
        oval("Nostril", nose + Vector((0.037 * s, -0.032, -0.015)), (0.016, 0.008, 0.018), "M_Dark")

    # Two soft arcs meet just under the nose and hook up at the cheeks.
    def stroke(name, points, radii):
        # Trace in the XZ plane so the tube frame stays continuous through both steep corners.
        line = [Vector((x, z, -face_at(x, z).y + 0.002)) for x, z in points]
        bm = k.tube(line, radii, 8)
        for v in bm.verts:
            v.co = Vector((v.co.x, -v.co.z, v.co.y))
        parts.append(k.part(name, bm, mats["M_Dark"], smooth=True, label="Mouth", facing=Vector((0, -1, -0.42))))

    smile = []
    widths = []
    for i in range(-18, 19):
        t = abs(i) / 18
        x = math.sin(t * 1.48) * 0.105
        smile.append((math.copysign(x, i), 0.417 - 0.018 * math.sin(t * math.pi) + 0.038 * t ** 3))
        widths.append(0.0065 * (1 - 0.23 * t ** 8))
    stroke("Smile", smile, widths)
    chin = [(0.058 * i / 8, 0.372 + 0.014 * (i / 8) ** 2) for i in range(-8, 9)]
    stroke("Chin", chin, [0.0049 - 0.0036 * (i / 8) ** 2 for i in range(-8, 9)])
    stroke("NoseLine", [(0, z) for z in (0.416, 0.432, 0.45, 0.462)], 0.0045)
    return parts


def skin_cub(body):
    """Keep the face rigid and spread each deep bend through the whole short leg.
    At the slam the elbow doubles back. Let the paw and shoulder carry most of
    the coat there, sharing less with the elbow and wrist to avoid a hard fold."""
    for v in body.data.vertices:
        x, y, z = v.co
        head = k.smoothstep(-0.125, -0.37, y) * k.smoothstep(0.19, 0.343, z)
        neck = 0.57 * (1 - k.smoothstep(0.0, 0.17, abs(y + 0.205))) * k.smoothstep(0.19, 0.36, z)
        hips = k.smoothstep(0.03, 0.17, y)
        chest = k.smoothstep(0.059, -0.062, y)
        tail = k.smoothstep(0.313, 0.41, y) * k.smoothstep(0.25, 0.37, z)
        side = "L" if x > 0 else "R"
        lateral = k.smoothstep(0.0, 0.042, abs(x))
        down = max(0, min(1, (0.38 - z) / 0.38))
        reach = down * (1 - k.smoothstep(0.025, 0.1, z) * (1 - lateral) * k.smoothstep(0.32, 0.16, z))
        # At the underside of the muzzle the chin has to follow the head exactly.
        reach *= k.smoothstep(-0.516, -0.41, y)
        front = reach * k.smoothstep(0.060, -0.105, y)
        hind = reach * k.smoothstep(0.06, 0.167, y)
        trunk = (1 - front - hind) * (1 - tail)
        weights = {
            "tail.1": tail,
            "head": trunk * head,
            "neck": trunk * (1 - head) * neck,
            "chest": trunk * (1 - head) * (1 - neck) * chest,
            "spine": trunk * (1 - chest) * (1 - hips) * (1 - neck) * (1 - head),
            "hips": trunk * hips * (1 - chest),
        }
        bend = 0.2 * (1 - down) * lateral * max(front, hind)
        for share, arm, leg, paw in [(front, "upperarm.", "forearm.", "frontpaw."),
                                     (hind, "thigh.", "shin.", "hindpaw.")]:
            weights[arm + side] = share * bend
            weights[leg + side] = share * bend
            weights[paw + side] = share * (1 - 2 * bend)
        for g in v.groups:
            g.weight = 0
        for bone, weight in weights.items():
            if weight:
                body.vertex_groups[bone].add([v.index], weight, "REPLACE")


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.24, 0.36), (0, 0.05, 0.36), (0, -0.12, 0.39), (0, -0.18, 0.45), (0, -0.25, 0.5), (0, -0.48, 0.49)]
EARS = [(f"ear.{side}", tuple(sx(EARS_AT, s) + Vector((0, 0, -0.04))), tuple(sx(EARS_AT, s) + Vector((0.01 * s, 0, 0.05))), "head")
        for s, side in ((1, "L"), (-1, "R"))]
SPECS, LEGS = k.quadruped_bones(SPINE, FRONT, HIND, TAIL, EARS)
GROUND = 0.04
FLOOR = 0.02


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90


def idle_pose(t: float) -> tuple:
    """Slow sleepy breathing (the belly swells), a sway over the legs, a little nod, the ears
    flicking now and then."""
    w = 2 * math.pi * t
    b = math.sin(w)
    flick = max(0.0, math.sin(3 * w - 1.0)) ** 6
    rot = {
        "hips": (0, 2.0 * math.sin(w + 0.4), 0),
        "spine": (1.5 * b, 0, 0),
        "chest": (-2.0 * b, -1.5 * math.sin(w + 0.4), 0),
        "neck": (2.5 * math.sin(w + 0.8), 0, 2.0 * math.sin(w - 0.3)),
        "head": (-3.5 * math.sin(w + 1.3), 2.0 * math.sin(w + 0.2), 4.0 * math.sin(w)),
        "ear.L": (0, 0, 18 * flick), "ear.R": (0, 0, -18 * flick),
        "tail.1": (4 * math.sin(w - 0.8), 0, 6 * math.sin(2 * w - 0.8)),
    }
    loc = {"hips": (0.004 * math.sin(w + 0.4), 0, -0.004 * (1 - math.cos(2 * w)) / 2)}
    return rot, loc, {"spine": 1.0 + 0.015 * b}


ATTACK_FRAMES = 45
ATTACK_KEYS = [  # a smash: rears up on the hind legs, both front paws slam down, squash, settle
    (0, {}, {}, {}),
    (8, {"hips": (3, 0, 0), "chest": (6, 0, 0), "neck": (-8, 0, 0), "head": (-6, 0, 0)}, {"hips": (0, 0.02, -0.03)}, {}),
    # the front paws leave the ground first (a little hop of the front), then the body rears up
    (11, {"hips": (-2, 0, 0), "chest": (2, 0, 0), "upperarm.L": (-45, 0, 0), "upperarm.R": (-45, 0, 0),
          "forearm.L": (80, 0, 0), "forearm.R": (80, 0, 0)}, {"hips": (0, 0.01, -0.02)}, {}),
    (18, {"hips": (-24, 0, 0), "spine": (-8, 0, 0), "chest": (-6, 0, 0), "neck": (12, 0, 0), "head": (8, 0, 0),
          "upperarm.L": (-55, 0, 0), "upperarm.R": (-55, 0, 0), "forearm.L": (60, 0, 0), "forearm.R": (60, 0, 0),
          "ear.L": (-15, 0, 0), "ear.R": (-15, 0, 0)},
     {"hips": (0, 0.025, -0.02)}, {}),
    (22, {"hips": (8, 0, 0), "spine": (4, 0, 0), "chest": (10, 0, 0), "neck": (-10, 0, 0), "head": (-8, 0, 0),
          "upperarm.L": (-12, 0, 0), "upperarm.R": (-12, 0, 0), "forearm.L": (8, 0, 0), "forearm.R": (8, 0, 0),
          "ear.L": (20, 0, 0), "ear.R": (20, 0, 0)},
     {"hips": (0, -0.01, -0.035)}, {"spine": 1.04}),
    (25, {"hips": (5, 0, 0), "chest": (12, 0, 0), "neck": (-6, 0, 0), "head": (-10, 0, 0), "ear.L": (-10, 0, 0), "ear.R": (-10, 0, 0)},
     {"hips": (0, -0.01, -0.05)}, {"spine": 1.05}),
    (31, {"hips": (1, 0, 0), "chest": (2, 0, 0), "neck": (-2, 0, 0), "head": (3, 0, 0), "ear.L": (6, 0, 0), "ear.R": (6, 0, 0)},
     {"hips": (0, -0.004, -0.012)}, {}),
    (38, {"chest": (-1, 0, 0), "head": (-1, 0, 0)}, {"hips": (0, 0, 0.004)}, {}),
    (45, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"hips": (-3, 0, 0), "chest": (-6, 0, 4), "neck": (-12, 0, 6), "head": (-12, 0, -8), "ear.L": (0, 0, 20), "ear.R": (0, 0, -20)},
     {"hips": (0, 0.03, -0.03)}, {}),
    (9, {"hips": (-2, 0, 0), "chest": (-4, 0, 2), "neck": (-5, 0, 2), "head": (-4, 0, -3)}, {"hips": (0, 0.025, -0.022)}, {}),
    (15, {"chest": (2, 0, 0), "neck": (2, 0, 0), "head": (2, 0, 0)}, {"hips": (0, 0.004, 0)}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 27


def walk_pose(t: float) -> tuple:
    """A heavy, rolling waddle: short swings, the body rolling over each step, the head bobbing."""
    rot, loc, scale = k.quad_walk(t, swing=16, fold=28, bob=0.01, sink=0.012, tail=["tail.1"], tail_swing=8, roll=6)
    rot["head"] = (rot["head"][0], 3 * math.sin(2 * math.pi * t), rot["head"][2])
    return rot, loc, scale


def clips(rig, body) -> None:
    k.build_clips(rig, idle_pose, k.sampled(attack_pose, ATTACK_FRAMES), idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(hit_pose, HIT_FRAMES), "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    print("planted feet, out of reach (m):", k.plant_feet(rig, ["attack", "hit", "idle"], LEGS, GROUND, FLOOR, release=5))
    print("feet raised to the ground (m):", k.lift_feet(rig, ["walk", "attack", "hit", "idle"], LEGS, FLOOR))
    print("soles raised to the ground (m):", k.ground_soles(rig, body, ["walk", "attack", "hit", "idle"], LEGS))


def main() -> None:
    args = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = k.soft_body("Coalcub", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    # Turn the eye beds towards the player above the curved cheeks.
    bvh = k.body_bvh(body)
    for s in (-1, 1):
        centre, _ = k.surface(bvh, HEAD, (0.52 * s, -1, 0.172))
        normal = Vector((s * 0.32, -1, 0.24)).normalized()
        for v in body.data.vertices:
            delta = v.co - centre
            v.co -= normal * (delta.dot(normal) * k.smoothstep(0.105, 0.029, delta.length))
    body.data.update()
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, args.blend_dir, args.texture_size, roughness=0.8, ao=0.44, top=0.06, rich=0.46, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, args.blend_dir, args.texture_size, strength=0.36)
    face = build_face(body, mats)
    rig = k.build_rig("Coalcub", SPECS)
    k.skin_body(body, rig)
    skin_cub(body)
    k.clean_weights(body)
    coat = [
        lock(mats["M_Fur"], (-0.066, -0.35, 0.295), (0.004, -0.384, 0.262), (0.015, -0.315, 0.213), 0.033, "Bib"),
        lock(mats["M_Fur"], (0.012, -0.358, 0.302), (0.041, -0.373, 0.282), (0.051, -0.346, 0.246), 0.024, "Bib"),
    ]
    for s in (-1, 1):
        for a, b, c, w in [
            ((0.22, -0.16, 0.385), (0.277, -0.139, 0.35), (0.296, -0.127, 0.293), 0.04),
            ((0.22, 0.207, 0.362), (0.28, 0.2, 0.31), (0.298, 0.21, 0.254), 0.043),
            ((0.225, 0.231, 0.312), (0.267, 0.24, 0.273), (0.285, 0.26, 0.22), 0.033),
        ]:
            coat.append(lock(mats["M_Fur"], sx(a, s), sx(b, s), sx(c, s), w, "Coat tufts"))
    ears = [ear(s, mats["M_Fur"]) for s in (1, -1)]
    k.attach_parts(body, {"head": face, "ear.L": ears[:1], "ear.R": ears[1:], "body": coat})
    clips(rig, body)
    k.finish(TITAN_ID, args, body, rig, face + ears + coat)


main()
