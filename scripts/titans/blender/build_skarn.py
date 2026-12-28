"""Builds Skarn (the storm thunderbird of the ladder's third rung) in headless Blender and exports it as a
GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_skarn.py -- \
      --out assets/titans/skarn.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py. See docs/titan-bar.md for the recipe.

From the card: a proud storm eagle standing on two strong legs, its great wings raised and spread,
storm-cloud lilac all over, the wings layered thick feathers with dark cloud swirls; a big head with a heavy brow,
a determined eye and a big hooked grey-lilac beak, open in a grin; a fluffy pale ruff round the neck and
chest (its fluff is its signature: tufts, not a smooth bib); feathered thighs, scaly grey shins, big
feet with dark hooked talons; a fan of tail feathers; and cyan bolts turning gold as they stream down and out
from its right leg. About 3.1 m to the wing tips (a stage 3 titan; it evolves from nothing); front faces -Y.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (2.4 s: the wings
breathing open and shut, the head turning sharply), `attack` (1.5 s: "thunder-zap": the wings sweep
up and back, it rears, then beats them down and thrusts its head forward), `hit` (0.8 s) and `walk`
(1.0 s: a proud strut, the wings half open for balance).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)

TITAN_ID = "skarn"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((0.009, 0.238, 0.327), 0.3, 0, 0),
    k.EYE_MATERIAL: ((1, 1, 1), 0.83, 0, 0),  # keep the pupil dark under the sun
    "M_Pupil": ((0.002, 0.001, 0.016), 0.3, 0, 0),
    "M_Dark": ((0.006, 0.002, 0.026), 0.8, 0, 0),
    "M_Plume": ((1, 1, 1), 0.86, 0, 0),
    "M_Beak": ((1, 1, 1), 0.68, 0, 0),
    "M_Talon": ((0.026, 0.016, 0.065), 0.42, 0, 0),
    "M_Bolt": ((1.0, 0.44, 0.001), 0.5, 0, 0.45),
    "M_Spark": ((0.001, 0.585, 0.875), 0.5, 0, 0.34),
}
INK = Vector((0.008, 0.003, 0.031))
DUSK = Vector((0.049, 0.023, 0.117))
LILAC = Vector((0.132, 0.095, 0.247))
SILVER = Vector((0.387, 0.36, 0.51))
CYAN = Vector((0.007, 0.64, 0.97))
FACE = Vector((0, -0.30, 2.19))  # the crown rises above the original head pivot

HEAD = Vector((0.0, -0.24, 1.92))
ARM = [(0.3, 0.12, 1.58), (0.66, 0.18, 1.92), (0.98, 0.22, 2.16), (1.15, 0.24, 2.3)]  # the wing's shoulder, elbow, wrist, hand
LEG = [(0.2, 0.06, 0.82), (0.26, -0.1, 0.5), (0.26, 0.0, 0.16), (0.26, -0.28, 0.03)]  # hip, knee, ankle, toe
FOOT = (0.26, -0.1, 0.07)
TRI_BUDGET_BODY = 6200
VOXEL = 0.008
RELAX = 14


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Hips", [((0, 0.08, 0.91), (0.32, 0.3, 0.28))])
    blobs += k.labelled("Belly", [((0, -0.035, 1.19), (0.445, 0.4, 0.42))])
    blobs += k.labelled("Chest", [((0, -0.1, 1.57), (0.49, 0.42, 0.43))])
    blobs += k.labelled("Neck", k.chain((0, -0.14, 1.69), tuple(FACE), 0.32, 0.29, 2))
    blobs += k.labelled("Head", [(tuple(FACE), (0.397, 0.374, 0.385))])
    for s in (1, -1):
        leg = f"{k.side(s)} leg"
        blobs += k.labelled(leg, [((0.31 * s, 0.0, 0.77), (0.216, 0.24, 0.305))], "Legs")
        blobs += k.labelled(leg, k.chain(sx(LEG[1], s), sx(LEG[2], s), 0.114, 0.096, 3), "Legs")
        toes = [((s * (0.26 + j * 0.109), -0.248 + 0.036 * abs(j), 0.073), (0.073, 0.126, 0.077))
                for j in (-1, 0, 1)]
        blobs += k.labelled(f"{k.side(s)} foot", [(tuple(sx(FOOT, s)), (0.177, 0.211, 0.088))] + toes, "Feet")
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    light = 0.53 * k.smoothstep(-0.6, 0.86, n.z) + 0.47 * k.smoothstep(0.35, -0.48, y)
    body = DUSK.lerp(Vector((0.093, 0.085, 0.172)), light)
    # A deeper violet mantle, with a silver mask that trails down under the beak.
    head = LILAC.lerp(SILVER, max(k.smoothstep(2.34, 2.56, z), k.smoothstep(-0.23, -0.55, y)))
    return tuple(body.lerp(head, k.smoothstep(1.76, 2.11, z)))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    bib = k.smoothstep(1.35, 1.47, z - 0.85 * abs(x)) * k.smoothstep(-0.22, -0.40, y)
    shin = k.smoothstep(0.555, 0.45, z)
    spark = k.smoothstep(0.99, 0.64, z) * k.smoothstep(0.34, 0.61, z) * k.smoothstep(-0.28, -0.479, x)
    return bib, shin, spark


def shade(sh: k.Shader) -> None:
    sh.tint(sh.masks[0], SILVER, 0.82)
    sh.tint(sh.masks[1], (0.132, 0.119, 0.209))
    # Broad curved bands wrap round the shins.
    arc = sh.math("ADD", sh.comp(2), sh.math("MULTIPLY", sh.comp(1), -0.16))
    for z in (0.211, 0.304, 0.397, 0.49):
        line = sh.math("ABSOLUTE", sh.math("SUBTRACT", arc, z))
        sh.tint(sh.ramp(line, 0.004, 0.014, 1, 0), DUSK)
    sh.noise(1.0, size=0.17, amount=0.12)
    sh.noise(1.0, size=0.044, amount=0.04, depth=0.0004)
    for s in (-1, 1):
        for x, z, w, h in [(0.416, 0.85, 0.035, 0.071), (0.359, 0.893, 0.019, 0.031),
                           (0.301, 2.131, 0.043, 0.017)]:
            sh.tint(sh.oval((s * x, 0, z), (0, -1, 0), (w, h), turn=23 * s, soft=0.28), SILVER)
    sh.tint(sh.oval((0.064, 0, 2.519), (0, -1, 0), (0.054, 0.016), turn=-16), (0.89, 0.74, 0.38))
    sh.tint(sh.masks[2], CYAN)
    sh.add_glow(sh.masks[2], tuple(CYAN))


# ---- 3. hard parts ---------------------------------------------------------------------------
def feather_colour(c):
    # Lift the midtones in the vertex paint. The shaded side of a wing gets little sky light.
    return tuple(min(1.0, value ** 0.66) for value in c)


def join_rings(bm, rings, caps=True):
    for a, b in zip(rings, rings[1:]):
        for i in range(len(a)):
            bm.faces.new((a[i - 1], a[i], b[i], b[i - 1]))
    if caps:
        bm.faces.new(rings[0])
        bm.faces.new(rings[-1][::-1])


def loft(name, rows, mat, label, group="", sides=10):
    """Closed oval sections. Each row gives the centre, two half axes and a paint function
    of the coordinates around the oval. Keep the strokes and edge colours on the solid itself."""
    bm = bmesh.new()
    colours = {}
    rings = []
    for centre, u, v, paint in rows:
        ring = []
        for j in range(sides):
            a = math.tau * j / sides
            x, y = math.cos(a), math.sin(a)
            point = bm.verts.new(Vector(centre) + Vector(u) * x + Vector(v) * y)
            colours[point] = feather_colour(paint(x, y))
            ring.append(point)
        rings.append(ring)
    join_rings(bm, rings)
    return k.part(name, bm, mat, smooth=True, colours=colours, label=label, group=group)


def lock(name, start, bend, tip, across, width, thick, mats, label, light=SILVER, dark=LILAC):
    """Swept, overlapping locks of down on the cheeks, breast and crown."""
    rows = []
    for t, r in [(0, 0.48), (0.26, 0.92), (0.5, 1), (0.72, 0.78), (0.91, 0.34), (1, 0.045)]:
        a = Vector(start).lerp(Vector(bend), t)
        b = Vector(bend).lerp(Vector(tip), t)
        side = Vector(across).normalized()
        normal = (b - a).cross(side).normalized()
        c = light.lerp(dark, t ** 3)
        if name.startswith(("Brow", "Ruff", "Pinion", "Sweep")):
            c = c.lerp(Vector((0.81, 0.828, 0.937)), 0.49 * math.exp(-((t - 0.46) / 0.132) ** 2))
        rows.append((a.lerp(b, t), side * width * r, normal * thick * r,
                     lambda x, y, c=c: c.lerp(dark, 0.74 * x ** 4)))
    return loft(name, rows, mats["M_Plume"], label, sides=8)


def bill(mats):
    """The upper bill hooks down over the lip. The dark smile and the lower mandible
    share its sections so there is a clean line all the way back to both cheeks."""
    # Distance forward, half-width, crown, smile, chin and depth of the smile.
    profile = [(0.466, 0.206, 2.131, 2.104, 2.064, 0.012), (0.547, 0.253, 2.167, 2.119, 2.009, 0.021),
               (0.592, 0.246, 2.155, 2.057, 1.953, 0.023), (0.663, 0.234, 2.208, 2.015, 1.917, 0.026),
               (0.734, 0.204, 2.238, 2.019, 1.904, 0.028), (0.804, 0.181, 2.233, 2.028, 1.899, 0.024),
               (0.874, 0.149, 2.195, 2.018, 1.913, 0.021), (0.925, 0.112, 2.136, 1.985, 1.934, 0.017),
               (0.955, 0.068, 2.064, 1.966, 1.946, 0.008), (0.964, 0.032, 1.998, 1.94, 1.929, 0.004),
               (0.968, 0.008, 1.934, 1.925, 1.919, 0.002)]
    bm = bmesh.new()
    colours = {}
    rings = []
    shell = Vector((0.244, 0.213, 0.371))
    ridge = Vector((0.358, 0.393, 0.529))
    jaw = Vector((0.278, 0.137, 0.378))
    for d, w, top, line, low, gap in profile:
        height = top - line
        edge = line - gap
        half = [(0, top, ridge), (0.45, top - 0.065 * height, ridge), (0.82, top - 0.28 * height, shell),
                (1, line + 0.37 * height, shell), (0.975, line + 0.064 * height, shell),
                (0.951, line, INK), (0.91, edge, INK), (0.907, edge * 0.92 + low * 0.08, jaw),
                (0.805, low + 0.27 * (edge - low), jaw), (0.54, low + 0.059 * (edge - low), jaw), (0, low, DUSK)]
        ring = []
        for x, z, c in half + [(-x, z, c) for x, z, c in half[-2:0:-1]]:
            point = bm.verts.new((x * w, -d, z))
            colours[point] = c
            ring.append(point)
        rings.append(ring)
    join_rings(bm, rings, caps=False)
    # The lip groove makes these outlines concave. Fan the caps from inside the bill.
    for ring, offset in [(rings[0], 0.004), (rings[-1], -0.002)]:
        centre = bm.verts.new((ring[0].co + ring[len(ring) // 2].co) * 0.5 + Vector((0, offset, 0)))
        colours[centre] = shell
        for i in range(len(ring)):
            bm.faces.new((ring[i - 1], ring[i], centre))
    parts = [k.part("Bill", bm, mats["M_Beak"], smooth=True, colours=colours, label="Beak")]
    for s in (1, -1):
        nostril = k.ellipsoid(sx((0.139, -0.837, 2.155), s), Vector((0.014, 0.032, 0.018)), (10, 5))
        parts.append(k.part(f"Nostril{s}", nostril, mats["M_Dark"], smooth=True, label="Beak"))
    return parts


def build_head(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = bill(mats)
    for s in (1, -1):
        parts += k.cartoon_eye(bvh, FACE, (s * 0.713, -1, 0.246), mats, s, size=(0.139, 0.116),
                               lid_width=0.018, slant=19, white=(0.63, 0.89, 1), iris_share=(0.72, 0.85),
                               look=(-0.19, -0.024), segs=30)

        def plume(name, a, b, c, side, w, h, label="Crest"):
            parts.append(lock(f"{name}{s}", sx(a, s), sx(b, s), sx(c, s), sx(side, s), w, h, mats, label))

        plume("Brow", (0.042, -0.669, 2.282), (0.174, -0.634, 2.528), (0.387, -0.31, 2.364), (0, 0, 1), 0.093, 0.078)
        plume("Sweep", (0.107, -0.47, 2.452), (0.254, -0.146, 2.646), (0.39, 0.253, 2.357), (0, 0, 1), 0.102, 0.145)
        plume("Tuft", (0.22, -0.265, 2.323), (0.373, -0.03, 2.398), (0.401, 0.19, 2.182), (0, 0, 1), 0.097, 0.105)
        plume("Cheek", (0.25, -0.41, 2.192), (0.44, -0.302, 2.045), (0.36, -0.141, 1.863), (0.2, 1, 0), 0.218, 0.119)
        plume("RuffOuter", (0.225, -0.19, 1.998), (0.469, -0.308, 1.845), (0.497, -0.222, 1.51), (1, 0.65, 0), 0.171, 0.143, "Ruff")
        plume("RuffSide", (0.179, -0.314, 1.95), (0.357, -0.477, 1.664), (0.278, -0.437, 1.388), (1, 0.49, 0), 0.185, 0.12, "Ruff")
    parts.append(lock("RuffHeart", (0, -0.35, 1.89), (0, -0.639, 1.58), (0, -0.505, 1.19),
                      (1, 0, 0), 0.264, 0.157, mats, "Ruff"))
    parts.append(lock("ChinFluff", (0, -0.386, 2.093), (0, -0.753, 1.889), (0, -0.581, 1.67),
                      (1, 0, 0), 0.335, 0.155, mats, "Cheeks", SILVER * 1.16, LILAC * 1.3))
    return parts


def wing(s: int, mats: dict) -> list:
    """A folding arch. The flight feathers curve out and then in under the cloud bank.
    The short plumes across the wrist turn back over the leading edge."""
    parts = []
    label = f"{k.side(s)} wing"

    def feather(name, profile, colours, rim=False):
        rows = []
        for (x, y, z, w, depth), c in zip(profile, colours, strict=True):
            def paint(u, v, c=c):
                if rim and u > 0.83:
                    return c.lerp(CYAN, k.smoothstep(0.195, 0.356, c.z))
                return c.lerp(INK, 0.8 * u ** 6)
            rows.append(((x * s, y, z), (s * w, 0, 0), (0, depth, 0), paint))
        parts.append(loft(f"{name}{s}", rows, mats["M_Plume"], label, "Wings", sides=12))

    # The individual vanes overlap well into the wing. Lapis at the base gives way to
    # icy blues at the exposed ends, with a narrow bright outer edge.
    for i, (x, z) in enumerate([(0.492, 1.47), (0.639, 1.35), (0.819, 1.27), (1.006, 1.16),
                                (1.186, 1.045), (1.366, 0.91), (1.542, 0.755)]):
        f = i / 6
        top = 1.78 + f * 0.86
        profile = []
        colours = []
        for t, r in [(0, 0.44), (0.21, 0.93), (0.42, 1), (0.6, 0.95), (0.78, 0.76),
                     (0.915, 0.48), (0.984, 0.21), (1, 0.055)]:
            bow = math.sin(math.pi * t)
            cx = (0.41 + 0.754 * f) * (1 - t) + x * t + (0.153 + 0.212 * f) * bow
            y = 0.164 + 0.029 * i + 0.14 * t * t - 0.049 * bow
            profile.append((cx, y, top * (1 - t) + z * t, (0.127 + 0.058 * f) * r, 0.068 * r))
            c = INK.lerp(Vector((0.121, 0.077, 0.207)), k.smoothstep(0.22, 0.68, t))
            colours.append(c.lerp(Vector((0.092, 0.226, 0.348)), k.smoothstep(0.53, 1, t)))
        feather(f"Primary{i}_", profile, colours, rim=True)

    # A continuous bridge from the shoulder to the crook of the wing, also visible from behind.
    feather("Mantle", [(0.35, 0.139, 1.536, 0.098, 0.098), (0.586, 0.17, 1.7, 0.346, 0.15),
                       (0.82, 0.196, 1.85, 0.474, 0.174), (0.981, 0.212, 2, 0.505, 0.201),
                       (1.136, 0.244, 2.225, 0.451, 0.194), (1.203, 0.273, 2.469, 0.361, 0.186),
                       (1.186, 0.276, 2.721, 0.271, 0.145), (1.114, 0.261, 2.904, 0.197, 0.107),
                       (1.076, 0.24, 2.965, 0.073, 0.038)],
            [DUSK, DUSK, LILAC, DUSK, DUSK, LILAC, LILAC, SILVER, LILAC])
    for i in range(5):
        f = i / 4
        x = 0.61 + 0.96 * f
        y = 0.105 + 0.024 * i
        z = 1.684 - 0.213 * f
        purple = Vector((0.151, 0.075, 0.207))
        feather(f"Covert{i}_", [(x - 0.22 * f, y, 2.09 + 0.55 * f, 0.09, 0.052),
                                 (x + 0.018, y, 1.97 + 0.33 * f, 0.204, 0.127),
                                 (x + 0.083, y, z + 0.21, 0.195, 0.13),
                                 (x + 0.056, y + 0.026, z + 0.085, 0.157, 0.109),
                                 (x, y + 0.057, z + 0.019, 0.097, 0.058),
                                 (x - 0.034, y + 0.062, z, 0.034, 0.019)],
                [DUSK, DUSK, purple, purple * 1.38, purple, DUSK])
    feather("Crest", [(1.515, 0.14, 2.25, 0.025, 0.023), (1.413, 0.137, 2.398, 0.199, 0.108),
                      (1.322, 0.134, 2.572, 0.308, 0.151), (1.221, 0.126, 2.737, 0.315, 0.167),
                      (1.145, 0.128, 2.88, 0.255, 0.143), (1.081, 0.137, 2.979, 0.177, 0.112),
                      (1.005, 0.143, 3.055, 0.105, 0.075), (0.915, 0.154, 3.105, 0.077, 0.042),
                      (0.83, 0.16, 3.127, 0.016, 0.012)],
            [DUSK, LILAC, SILVER * 0.72, SILVER, SILVER, SILVER, SILVER * 1.17, SILVER, LILAC])

    for j, (x, y, z) in enumerate([(1.834, 0.147, 1.977), (1.791, 0.101, 2.276), (1.62, 0.093, 2.511)]):
        parts.append(lock(f"Pinion{s}_{j}", sx((1.21, y, z + 0.4), s), sx((x - 0.142, y - 0.104, z + 0.435), s),
                          sx((x, y, z), s), sx((1, 0, 0.71), s), 0.153, 0.104, mats, label))

    # The pale leading edge sweeps up from the shoulder, then turns into the crest.
    parts.append(lock(f"Shoulder{s}", sx((0.321, 0.084, 1.723), s), sx((0.656, 0.053, 2.081), s),
                      sx((0.884, 0.099, 2.15), s), sx((-0.44, 0, 1), s), 0.174, 0.123, mats, label))
    for j in range(3):
        parts.append(lock(f"Back{s}_{j}", sx((1.066, 0.303, 2.39 + 0.14 * j), s),
                          sx((0.697 + 0.263 * j, 0.495, 2.058 + 0.083 * j), s),
                          sx((0.63 + 0.376 * j, 0.348 + 0.046 * j, 1.514 + 0.044 * j), s),
                          sx((1, 0, -0.2 + 0.17 * j), s), 0.224, 0.107, mats, label, LILAC * 1.6, DUSK))

    # A dark curling stroke pressed into each rounded cloud. Sample its height on the
    # ellipsoid so it sits flush even as it winds towards the crown of the lobe.
    for i, (x, y, z, r, light, turn) in enumerate([
        (0.722, 0.041, 1.777, 0.141, DUSK, 1), (1.202, 0.07, 1.883, 0.23, DUSK, -1),
        (1.5, 0.048, 2.119, 0.216, LILAC, 1), (1.081, -0.004, 2.247, 0.302, LILAC, -1),
        (0.702, 0.002, 2.013, 0.19, LILAC, 1), (1.138, -0.027, 2.73, 0.248, SILVER, -1)]):
        centre = sx((x, y, z), s)
        # Draw out one side of each cloud into the next layer. Bend its stroke with it.
        lean = (-0.31, 0.23, -0.42, 0.17, 0.3, 0.16)[i]

        def sweep(point):
            h = (point.z - z) / r
            point.x += s * lean * r * h
            point.z += r * max(h, 0) ** 2 * (0.23 if i == 5 else 0.34)
            return point

        depth = r * 0.38
        bm = k.ellipsoid(centre, Vector((r * 1.155, depth, r)), (16, 11 if i in (3, 5) else 8))
        colours = {}
        for v in bm.verts:
            h = (v.co.z - z) / r
            v.co = sweep(v.co.copy())
            shade = 1.08 + 0.45 * h + 0.19 * abs(v.co.y - y) / depth
            colours[v] = feather_colour(light * shade)
        parts.append(k.part(f"Cloud{s}_{i}", bm, mats["M_Plume"], smooth=True, label=label, group="Wings", colours=colours))
        points, widths = [], []
        for j in range(25):
            t = j / 24
            a = math.pi * ((0.69, 0.52, 0.83, 0.83, 0.55, 0.595)[i] + t * 2.46)
            rad = 0.988 - 0.91 * t
            offset = (turn * r * 1.155 * rad * math.cos(a), -depth * math.sqrt(1 - rad * rad) - 0.002, r * rad * math.sin(a))
            points.append(sweep(centre + sx(offset, s)))
            widths.append(r * (0.02 + 0.049 * math.sin(t * math.pi) ** 0.6))
        rows = []
        for j, (p, w) in enumerate(zip(points, widths)):
            tangent = points[min(j + 1, len(points) - 1)] - points[max(j - 1, 0)]
            across = Vector((tangent.z, 0, -tangent.x)).normalized()
            rows.append((p, across * w, (0, max(0.006, w * 0.77), 0), lambda u, v: (1, 1, 1)))
        parts.append(loft(f"Curl{s}_{i}", rows, mats["M_Dark"], label, "Wings", sides=5))
    return parts


def build_tail(mats: dict) -> list:
    return [lock(f"Tail{i}", (0.07 * i, 0.163, 0.926), (0.255 * i, 0.69, 0.72 - 0.039 * abs(i)),
                 (0.264 * i, 1.097 - 0.116 * abs(i), 0.401 + 0.035 * abs(i)), (1, 0, 0), 0.16, 0.057,
                 mats, "Tail feathers", DUSK, Vector((0.036, 0.249, 0.485))) for i in range(-2, 3)]


def build_bolts(mats: dict) -> list:
    """Three streaming forks. Their roots ride the hips, clear of the swinging foot."""
    parts = []
    for i, (reach, y, z) in enumerate([(0.932, 0.058, 0.94), (0.67, -0.093, 0.857), (0.387, -0.207, 0.757)]):
        rows = []
        for t, kink, w in [(0, 0, 0.048), (0.28, 0.044, 0.073), (0.32, -0.061, 0.058),
                           (0.518, 0.079, 0.059), (0.544, -0.042, 0.056), (0.746, 0.047, 0.046),
                           (0.769, -0.023, 0.036), (1, 0.118, 0.003)]:
            loc = (-0.303 - reach * t - kink, y * min(1, t * 3) - 0.073, z * (1 - t) + (0.087 + 0.044 * abs(i - 1)) * t)
            rows.append((loc, (w * 1.24, 0, 0), (0, w * 0.62, 0), lambda u, v: (1, 1, 1)))
        for material, section in [("M_Spark", rows[:4]), ("M_Bolt", rows[3:])]:
            if material == "M_Spark":
                p, u, v, paint = section[-1]
                section[-1] = (Vector(p).lerp(Vector(rows[4][0]), 0.21), Vector(u) * 0.76, Vector(v) * 0.77, paint)
            parts.append(loft(f"{material}{i}", section, mats[material], "Lightning", sides=6))
    return parts


def build_cuffs(mats):
    parts = []
    for s in (1, -1):
        for j in (-1, 0, 1):
            parts.append(lock(f"Cuff{s}_{j}", sx((0.29 + j * 0.063, -0.112, 0.72), s),
                              sx((0.294 + j * 0.106, -0.234 + abs(j) * 0.025, 0.542), s),
                              sx((0.27 + j * 0.155, -0.18 + abs(j) * 0.051, 0.415 + abs(j) * 0.012), s),
                              sx((1, j * 0.5, 0), s), 0.084, 0.063, mats, "Leg feathers", LILAC, DUSK))
    return parts


def build_talons(mats: dict) -> dict:
    out = {}
    for s, side in ((1, "L"), (-1, "R")):
        claws = []
        for j in (-1, 0, 1, 2):
            back = j == 2
            x = 0.26 if back else 0.26 + j * 0.117
            y = 0.065 if back else -0.324 + abs(j) * 0.042
            direction = sx((0, 1, 0.25) if back else (0.34 * j, -1, 0.34), s)
            bm = k.claw(sx((x, y, 0.096), s), direction, 0.141 if back else 0.157, 0.061, curl=0.72, rings=6)
            claws.append(k.part(f"Talon{side}{j}", bm, mats["M_Talon"], smooth=True, label=f"{k.side(s)} talons", group="Talons"))
        out[f"foot.{side}"] = claws
    return out


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.08, 0.82), (0, 0.0, 1.08), (0, -0.06, 1.4), (0, -0.12, 1.62), tuple(HEAD + Vector((0, 0.04, -0.1))),
         tuple(HEAD + Vector((0, -0.25, 0.1)))]
WING_SPECS = []
for _s, _side in ((1, "L"), (-1, "R")):
    WING_SPECS.append((f"wing.{_side}", tuple(sx(ARM[0], _s)), tuple(sx(ARM[2], _s)), "chest"))
# legs only: the biped's arm bones stand in the wings' place but carry nothing (their weights are merged into the chest)
SPECS, LEGS = k.biped_bones(SPINE, [(0.24, -0.05, 1.35), (0.3, -0.12, 1.2), (0.3, -0.2, 1.1), (0.3, -0.25, 1.05)], LEG,
                            tail=[(0, 0.2, 0.9), (0, 0.45, 0.65)], extra=WING_SPECS)
GROUND = 0.06
FLOOR = 0.03


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 72


def idle_pose(t: float) -> tuple:
    """The wings breathing open and shut, the chest swelling, the head turning sharply like a bird's
    (quick turns, then holding)."""
    w = 2 * math.pi * t
    b = math.sin(w)
    turn = 14 * math.tanh(3 * math.sin(w - 0.4))  # a bird's sharp, held head turns
    rot = {
        "spine": (1.0 * b, 0, 0), "chest": (-1.5 * b, 0, 0),
        "neck": (2.0 * math.sin(w + 0.6), 0, turn * 0.3),
        "head": (-2.0 * math.sin(w + 1.0), 0, turn * 0.7),
        "wing.L": (0, 6 * math.sin(w - 0.5), 4 * math.sin(w - 0.5)), "wing.R": (0, -6 * math.sin(w - 0.5), -4 * math.sin(w - 0.5)),
        "tail.1": (3 * math.sin(w - 1.0), 0, 2 * math.sin(w)),
    }
    loc = {"hips": (0, 0, -0.008 * (1 - math.cos(w)) / 2)}
    return rot, loc, {"chest": 1.0 + 0.012 * b}


ATTACK_FRAMES = 45
ATTACK_KEYS = [  # wings sweep up and back, it rears, then beats them down and thrusts its head forward
    (0, {}, {}, {}),
    (13, {"spine": (-8, 0, 0), "chest": (-10, 0, 0), "neck": (-6, 0, 0), "head": (-10, 0, 0),
          "wing.L": (-25, -25, 0), "wing.R": (-25, 25, 0), "tail.1": (-12, 0, 0)},
     {"hips": (0, 0.05, -0.02)}, {}),
    (20, {"spine": (10, 0, 0), "chest": (14, 0, 0), "neck": (10, 0, 0), "head": (16, 0, 0),
          "wing.L": (20, 35, 0), "wing.R": (20, -35, 0), "tail.1": (10, 0, 0)},
     {"hips": (0, -0.05, -0.05)}, {}),
    (24, {"spine": (12, 0, 0), "chest": (16, 0, 0), "neck": (12, 0, 0), "head": (18, 0, 0),
          "wing.L": (22, 40, 0), "wing.R": (22, -40, 0), "tail.1": (12, 0, 0)},
     {"hips": (0, -0.06, -0.06)}, {}),
    (34, {"spine": (3, 0, 0), "chest": (4, 0, 0), "head": (4, 0, 0), "wing.L": (4, 8, 0), "wing.R": (4, -8, 0)},
     {"hips": (0, -0.02, -0.02)}, {}),
    (40, {"head": (-1, 0, 0), "wing.L": (0, -2, 0), "wing.R": (0, 2, 0)}, {"hips": (0, 0, 0.003)}, {}),
    (45, {}, {}, {}),
]


def attack_pose(t: float) -> tuple:
    return k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES)


HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {}, {}),
    (4, {"spine": (-5, 0, 3), "chest": (-7, 0, 5), "neck": (-6, 0, 5), "head": (-12, 0, -10),
         "wing.L": (0, -18, 0), "wing.R": (0, 18, 0)},
     {"hips": (0, 0.04, -0.03)}, {}),
    (10, {"spine": (-3, 0, 2), "chest": (-4, 0, 3), "head": (-4, 0, -3), "wing.L": (0, -6, 0), "wing.R": (0, 6, 0)},
     {"hips": (0, 0.025, -0.02)}, {}),
    (17, {"chest": (2, 0, 0), "head": (2, 0, 0)}, {"hips": (0, 0.004, 0)}, {}),
    (24, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    return k.keyed(HIT_KEYS, t * HIT_FRAMES)


WALK_FRAMES = 30


def walk_pose(t: float) -> tuple:
    """A proud strut: the head bobbing forward and back with each step, the wings lifting a little for
    balance."""
    rot, loc, scale = k.biped_walk(t, swing=18, fold=36, bob=0.016, sink=0.03, arm_swing=0, sway=0.03)
    w = 2 * math.pi * t
    rot["neck"] = (6 * math.sin(2 * w), 0, 0)
    rot["head"] = (-5 * math.sin(2 * w - 0.4), 0, rot["head"][2])
    rot["wing.L"] = (0, -5 * (0.5 - 0.5 * math.cos(2 * w)), 0)
    rot["wing.R"] = (0, 5 * (0.5 - 0.5 * math.cos(2 * w)), 0)
    return rot, loc, scale


def clips(rig, body) -> None:
    k.build_clips(rig, idle_pose, k.sampled(attack_pose, ATTACK_FRAMES), idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(hit_pose, HIT_FRAMES), "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    print("planted feet, out of reach (m):", k.plant_feet(rig, ["attack", "hit", "idle"], LEGS, GROUND, FLOOR, release=5))
    print("feet raised to the ground (m):", k.lift_feet(rig, ["walk", "attack", "hit", "idle"], LEGS, FLOOR))
    print("soles raised to the ground (m):", k.ground_soles(rig, body, ["walk", "attack", "hit", "idle"], LEGS, tolerance=0.0001))


def main() -> None:
    a = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = k.soft_body("Skarn", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.85, ao=0.45, top=0.06, rich=0.45, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.34)
    head = build_head(body, mats)
    wings = {f"wing.{side}": wing(s, mats) for s, side in ((1, "L"), (-1, "R"))}
    tail = build_tail(mats)
    bolts = build_bolts(mats)
    cuffs = build_cuffs(mats)
    talons = build_talons(mats)
    rig = k.build_rig("Skarn", SPECS)
    k.skin_body(body, rig)
    k.merge_groups(body, {"wing.L": "chest", "wing.R": "chest", "upperarm.L": "chest", "upperarm.R": "chest",
                          "forearm.L": "chest", "forearm.R": "chest", "hand.L": "chest", "hand.R": "chest"})
    # Hold the mask and the skin just beneath the eyes together during a dive.
    for v in body.data.vertices:
        weight = k.smoothstep(1.79, 2.043, v.co.z)
        if weight:
            for g in v.groups:
                g.weight *= 1 - weight
            body.vertex_groups["head"].add([v.index], weight, "ADD")
    ruff = [p for p in head if p.name.startswith("Ruff")]  # the ruff rides the chest, the face the head
    face = [p for p in head if p not in ruff]
    k.attach_parts(body, {"head": face, "skin": ruff + cuffs, **wings, "tail.1": tail, **talons})
    k.attach_parts(body, {"hips": bolts})
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, head + [p for ps in wings.values() for p in ps] + tail + bolts + cuffs
             + [p for ps in talons.values() for p in ps])


main()
