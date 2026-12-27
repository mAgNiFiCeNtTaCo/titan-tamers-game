"""Builds Sparkit (the static kitten, Voltjaw's first stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_sparkit.py -- \
      --out assets/titans/sparkit.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the storm parts in storm_kit.py; the recipe is docs/titan-bar.md.

From the card: a fluffy, round kitten whose fur stands on end with static: a big round head with
tufty cheeks, pointed ears with pink insides, big dark shiny eyes, a small pink nose and a sweet
smile; a warm tan coat with an orange-tan blaze on the forehead, a cream face and chest, going a
soft lilac-grey down the legs, belly and the big bushy raised tail; a pair of gold lightning bolts sticking
out of each cheek like whiskers; gold and cyan crackles of static all over its fur and round its tail.
About 0.88 m to the ear tips (Voltjaw, its next stage, is 1.61 m at rest); front faces -Y.

Moves with weight, sampled on every frame, paws held where they stand: `idle` (2 s: breathing, the
bushy tail swishing, an ear twitch, a head tilt), `attack` (1.5 s: a crouch with the rump wiggling,
a pounce, a landing that sinks past rest, a hop back), `hit` (0.7 s: the fur puffing up, recoiling)
and `walk` (0.67 s: a quick, light kitten trot on the spot).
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
import storm_kit as st  # noqa: E402

TITAN_ID = "sparkit"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((0.056, 0.027, 0.104), 0.8, 0.0, 0.0),
    "M_Pupil": ((0.009, 0.004, 0.019), 0.8, 0.0, 0.0),
    k.EYE_MATERIAL: ((1, 1, 1), 0.85, 0.0, 0.0),
    "M_Dark": ((0.012, 0.002, 0.008), 0.85, 0.0, 0.0),
    "M_Nose": ((0.73, 0.073, 0.102), 0.52, 0.0, 0.0),
    "M_Bolt": ((1, 1, 1), 0.8, 0.0, 0.0),
    "M_Arc": ((0.002, 0.566, 1.0), 0.65, 0.0, 1.89),
    "M_Spark": ((1.0, 0.52, 0.022), 0.65, 0.0, 1.1),
}
HONEY = Vector((0.588, 0.168, 0.022))
VIOLET = Vector((0.164, 0.092, 0.265))
MAUVE = Vector((0.275, 0.116, 0.196))
CREAM = (0.945, 0.603, 0.255)
EYE = (0.049, 0.055)

HEAD = Vector((0.0, -0.16, 0.495))
MUZZLE = Vector((0.0, -0.338, 0.446))
FRONT = [(0.10, -0.08, 0.25), (0.10, -0.09, 0.14), (0.095, -0.10, 0.055), (0.095, -0.17, 0.02)]  # shoulder, elbow, wrist, toe (+X)
HIND = [(0.10, 0.17, 0.25), (0.11, 0.21, 0.145), (0.10, 0.215, 0.06), (0.10, 0.15, 0.02)]  # hip, knee, hock, toe
TAIL = [((0.0, 0.25, 0.30), 0.06), ((0.03, 0.36, 0.40), 0.09), ((0.05, 0.41, 0.53), 0.11), ((0.04, 0.38, 0.66), 0.11),
        ((0.02, 0.31, 0.74), 0.08)]
EAR_BASE = Vector((0.12, -0.13, 0.62))
EAR_TIP = Vector((0.18, -0.15, 0.80))
TRI_BUDGET_BODY = 17700
VOXEL = 0.0045
RELAX = 9


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def lock(root, bend, tip, radius, s=1):
    """One broad curl with a rounded end. Keep the roots inside the coat."""
    path = [(tuple(sx(p, s)), r) for p, r in ((root, radius), (bend, radius * 0.82), (tip, 0.014))]
    return k.path_chain(path, steps=3)


def body_blobs() -> list:
    paw = (0.064, 0.079, 0.051)
    blobs = k.labelled("Chest", [((0, -0.07, 0.29), (0.208, 0.164, 0.156))])
    blobs += [((0, 0.06, 0.28), (0.195, 0.175, 0.158))]
    blobs += k.labelled("Rump", [((0, 0.17, 0.28), (0.175, 0.13, 0.156))])
    blobs += k.labelled("Head", [(tuple(HEAD), (0.267, 0.225, 0.216))])
    blobs += k.labelled("Muzzle", [(tuple(MUZZLE), (0.125, 0.076, 0.085))])
    blobs += k.labelled("Neck", k.chain((0, -0.1, 0.32), (0, -0.15, 0.4), 0.14, 0.14, 2))
    # Swept forelock, with one little strand turning back against the others.
    blobs += k.labelled("Crown", lock((-0.053, -0.177, 0.675), (-0.055, -0.22, 0.751), (-0.029, -0.198, 0.794), 0.036))
    blobs += k.labelled("Crown", lock((0, -0.17, 0.68), (0.025, -0.218, 0.76), (0.112, -0.207, 0.798), 0.044))
    blobs += k.labelled("Crown", lock((0.021, -0.21, 0.711), (0.064, -0.242, 0.728), (0.116, -0.21, 0.735), 0.031))
    blobs += k.labelled("Bib", lock((0, -0.208, 0.258), (0, -0.225, 0.197), (0, -0.203, 0.139), 0.048))
    for s in (1, -1):
        front, back, paws = f"{k.side(s)} front leg", f"{k.side(s)} back leg", "Paws"
        # Broad ear bases, with enough room between the tips for the swept crest.
        ear = [((0.148, -0.142, 0.611), 0.098), ((0.191, -0.139, 0.715), 0.067),
               ((0.226, -0.124, 0.808), 0.032), ((0.241, -0.115, 0.862), 0.012)]
        blobs += k.labelled(f"{k.side(s)} ear", [(tuple(sx(c, s)), (h[0], h[1] * 0.59, h[2]))
                                                 for c, h in k.path_chain(ear, steps=4)], "Ears")
        blobs += k.labelled(f"{k.side(s)} cheek", [(tuple(sx((0.128, -0.261, 0.421), s)), (0.132, 0.106, 0.112))], "Cheeks")
        # The whiskers sit between the two outward points, above a scalloped chin.
        for a, b, c, r in [
            ((0.196, -0.2, 0.507), (0.251, -0.209, 0.542), (0.289, -0.19, 0.572), 0.04),
            ((0.211, -0.245, 0.452), (0.279, -0.246, 0.463), (0.329, -0.217, 0.494), 0.049),
            ((0.207, -0.231, 0.397), (0.27, -0.21, 0.371), (0.32, -0.179, 0.366), 0.051),
            ((0.173, -0.24, 0.374), (0.209, -0.211, 0.323), (0.254, -0.18, 0.307), 0.041),
            ((0.114, -0.24, 0.36), (0.125, -0.237, 0.306), (0.152, -0.212, 0.284), 0.034),
        ]:
            blobs += k.labelled(f"{k.side(s)} cheek", lock(a, b, c, r, s), "Cheeks")
        for a, b, c in [
            ((0.06, -0.18, 0.26), (0.082, -0.214, 0.229), (0.094, -0.234, 0.185)),
            ((0.113, -0.146, 0.266), (0.166, -0.182, 0.234), (0.162, -0.21, 0.174)),
            ((0.153, -0.062, 0.299), (0.223, -0.079, 0.267), (0.247, -0.066, 0.207)),
            ((0.156, 0.04, 0.276), (0.226, 0.055, 0.222), (0.237, 0.093, 0.187)),
            ((0.144, 0.158, 0.3), (0.212, 0.19, 0.265), (0.246, 0.24, 0.236)),
        ]:
            blobs += k.labelled("Bib", lock(a, b, c, 0.047, s))
        blobs += k.labelled(back, [(tuple(sx(HIND[0], s) + Vector((0, 0.01, -0.015))), (0.09, 0.11, 0.12))], "Legs")  # thigh
        blobs += k.labelled(front, k.chain(sx(FRONT[0], s), sx(FRONT[1], s), 0.068, 0.056, 2), "Legs")
        blobs += k.labelled(front, k.chain(sx(FRONT[1], s), sx(FRONT[2], s), 0.056, 0.05, 2), "Legs")
        blobs += k.labelled(back, k.chain(sx(HIND[1], s), sx(HIND[2], s), 0.062, 0.048, 2), "Legs")
        blobs += k.labelled(f"{k.side(s)} front paw", [(tuple(sx((0.095, -0.137, 0.044), s)), paw)], paws)
        blobs += k.labelled(f"{k.side(s)} back paw", [(tuple(sx((0.10, 0.19, 0.044), s)), paw)], paws)
    # One continuous plume. Stagger the curls up its two sides, then hook the tip over.
    plume = [((0, 0.237, 0.3), 0.057), ((0.06, 0.365, 0.408), 0.075),
             ((0.126, 0.455, 0.55), 0.09), ((0.179, 0.484, 0.69), 0.099),
             ((0.233, 0.44, 0.778), 0.073), ((0.347, 0.398, 0.846), 0.018)]
    blobs += k.labelled("Tail", k.path_chain(plume, steps=4))
    for i, (p, r) in enumerate(plume[1:4]):
        blobs += k.labelled("Tail", st.locks(p, r * 0.64, 5, r * 1.22, 0.028, (1, 0, 0), (0, 1, 0),
                                            phase=i * 32, curl=0.46, lean=(0.15, 0, 0.37), curl_to=(0, 0, 1)))
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    x, y, z = abs(co.x), co.y, co.z
    # A warm pool round the face falls away into a violet collar and cooler flanks.
    face = k.smoothstep(0.035, -0.28, y) * k.smoothstep(0.31, 0.487, z)
    gold = k.smoothstep(0.36, 0.08, x) * face
    back = k.smoothstep(0.28, 0.46, z) * k.smoothstep(0.27, 0.025, x)
    c = VIOLET.lerp(MAUVE, k.smoothstep(0.105, 0.37, z))
    c = c.lerp(HONEY, max(gold, back * 0.74))
    collar = k.smoothstep(0.41, 0.306, z) * k.smoothstep(0.254, 0.318, z)
    c = c.lerp(VIOLET, collar * k.smoothstep(0.042, -0.164, y))
    if z > 0.58:
        c = c.lerp(MAUVE, k.smoothstep(0.645, 0.832, z) * k.smoothstep(0.146, 0.04, x))
    # Violet to peach and vanilla along the tail, with cool light caught at the tip.
    tail = k.smoothstep(0.255, 0.345, y) if z < 0.5 else k.smoothstep(0.09, 0.23, y)
    plume = VIOLET.lerp(MAUVE, k.smoothstep(0.44, 0.73, z))
    plume = plume.lerp(Vector(CREAM), k.smoothstep(0.624, 0.829, z + 0.03 * n.z))
    c = c.lerp(plume, tail)
    return tuple(c.lerp(Vector((0.463, 0.438, 0.626)), k.smoothstep(0.094, 0.036, z)))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = abs(co.x), co.y, co.z
    cheek = math.hypot((x - 0.083) / 0.192, (z - 0.403) / 0.094)
    muzzle = k.smoothstep(1.26, 0.76, cheek) * k.smoothstep(-0.16, -0.302, y)
    bib = k.smoothstep(-0.132, -0.209, y) * k.smoothstep(0.326, 0.27, z) * k.smoothstep(0.116, 0.19, z)
    bib *= k.smoothstep(0.196, 0.115, x)
    # The ears narrow towards the top and have a dark rim framing the pink.
    along = (z - 0.623) / 0.207
    width = 0.077 - 0.057 * along
    inner = k.smoothstep(width + 0.022, width - 0.022, abs(x - 0.156 - 0.075 * along))
    inner *= k.smoothstep(0.0, 0.24, along) * k.smoothstep(1.11, 0.88, along)
    inner *= k.smoothstep(-0.19, -0.64, n.y) * k.smoothstep(0, -0.11, y)
    # Light from the static is strongest over the shoulders and the plume.
    rim = max(k.smoothstep(0.155, 0.248, x) * k.smoothstep(0.065, 0.21, z), k.smoothstep(0.415, 0.534, y))
    return max(muzzle, bib), inner, rim


def shade(sh: k.Shader) -> None:
    sh.tint(sh.masks[0], CREAM, 0.65)
    sh.region(0, CREAM, width=0.51)
    sh.tint(sh.edge(1, 0.25), (0.108, 0.016, 0.045))
    pink = sh.ramp(sh.masks[1], 0.63, 0.875)
    sh.tint(pink, (0.686, 0.071, 0.09))
    sh.tint(sh.math("MULTIPLY", pink, sh.ramp(sh.comp(2), 0.679, 0.794)), (0.263, 0.019, 0.051), 0.87)
    # Three lobes above the bridge of the nose and two little cream brows.
    front = sh.ramp(sh.comp(1), -0.22, -0.28)
    for x, z, w, h, turn in [(0, 0.516, 0.043, 0.117, 0), (-0.041, 0.528, 0.026, 0.078, 21),
                             (0.041, 0.528, 0.026, 0.078, -21), (-0.09, 0.611, 0.018, 0.025, 33),
                             (0.09, 0.603, 0.018, 0.025, -33)]:
        dab = sh.oval((x, 0, z), (0, -1, 0), (w, h), turn=turn, soft=0.19)
        sh.tint(sh.math("MULTIPLY", front, dab), CREAM)
    # Two small scallops rise into each inner ear, like the cheek ruff below.
    for s in (-1, 1):
        for x, z, w, h in [(0.146, 0.685, 0.029, 0.021), (0.175, 0.663, 0.027, 0.023)]:
            dab = sh.oval((s * x, 0, z), (0, -1, 0), (w, h), turn=-27 * s, soft=0.24)
            sh.tint(sh.math("MULTIPLY", dab, sh.ramp(sh.comp(1), 0, -0.11)), (0.382, 0.148, 0.122))
    chin = sh.oval((0, 0, 0.367), (0, -1, 0), (0.009, 0.036), turn=90, soft=0.34, bend=-1.16)
    sh.tint(sh.math("MULTIPLY", front, chin), (0.311, 0.086, 0.134), 0.76)
    # Two tiny toe seams on each paw.
    for s in (-1, 1):
        for x in (0.077, 0.113):
            toe = sh.oval((s * x, 0, 0.026), (0, -1, 0), (0.005, 0.023), turn=7 * s, soft=0.4)
            sh.tint(toe, (0.032, 0.013, 0.053), 0.91)
            sh.add_height(toe, -0.001)
    sh.fur(1.0, length=0.053, width=0.016, dark=0.103, light=0.08, depth=0.00051)
    sh.noise(1.0, size=0.108, amount=0.095)
    # Cool light bleeding into the fur around the charged edges.
    sh.add_glow(sh.masks[2], (0.014, 0.219, 0.54))
    for s in (-1, 1):
        charge = sh.oval((s * 0.239, 0, 0.604), (0, -1, 0), (0.094, 0.055), turn=26 * s, soft=0.94)
        sh.add_glow(sh.math("MULTIPLY", charge, sh.ramp(sh.comp(1), 0, -0.155)), (0, 0.45, 0.92))


# ---- 3. hard parts ---------------------------------------------------------------------------
def build_face(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = []
    for s in (1, -1):
        out = (0.424 * s, -1, 0.122)
        eyes = k.cartoon_eye(bvh, HEAD, out, mats, s, size=EYE, lid_width=0.0055, slant=-12)
        # Warm reflected light low in a deep plum eye, a cool blue rim above.
        centre, _ = k.surface(bvh, HEAD, out)
        eye = eyes[0].data
        paint = eye.color_attributes[k.PART_PAINT].data
        for v in eye.vertices:
            c = Vector(paint[v.index].color[:3])
            if c.z > 0.025:
                h = (v.co.z - centre.z) / EYE[1]
                c = c.lerp(Vector((0.42, 0.211, 0.107)), k.smoothstep(0, -0.74, h) * 0.68)
                c = c.lerp(Vector((0.015, 0.206, 0.324)), k.smoothstep(0.18, 0.91, h) * 0.83)
                paint[v.index].color = (*c, 1)
        for spot, scale in zip(eyes[1:3], (1.3, 1.34)):
            centre = spot.data.vertices[0].co.copy()
            for v in spot.data.vertices:
                v.co = centre.lerp(v.co, scale)
        parts += eyes

    def lip(x, z):
        p, _ = k.surface(bvh, (x, -0.24, z), (0, -1, 0))
        return p - Vector((0, 0.002, 0))

    # Slightly heart-shaped button with a dark rim. A single continuous W meets its stem.
    for mat, lift, w, h in [("M_Dark", 0, 0.029, 0.02), ("M_Nose", 0.007, 0.022, 0.014)]:
        bm = k.ellipsoid(Vector(), Vector((w, 0.014, h)), (18, 9))
        for v in bm.verts:
            v.co.x *= 1 + 0.41 * v.co.z / h
            v.co += lip(0, 0.477) - Vector((0, lift, 0))
        parts.append(k.part("Nose", bm, mats[mat], smooth=True, label="Nose"))
    smile = []
    for i in range(-12, 13):
        t = abs(i) / 12
        smile.append(lip(i * 0.0065, 0.445 - 0.029 * math.sin(math.pi * t) ** 0.8 + 0.005 * t))
    parts.append(k.part("Smile", k.tube(smile, 0.0063, 9), mats["M_Dark"], smooth=True, label="Mouth"))
    parts.append(k.part("Stem", k.tube([lip(0, z) for z in (0.441, 0.456, 0.471)], 0.005, 9),
                        mats["M_Dark"], smooth=True, label="Mouth"))
    for p in (smile[0], smile[-1]):
        parts.append(k.part("Dimple", k.ellipsoid(p, Vector((0.009, 0.008, 0.008)), (10, 5)),
                            mats["M_Dark"], smooth=True, label="Mouth"))
    return parts


def build_bolts(body, mats: dict) -> list:
    """Two flashes per cheek, with the same painted rim on the front and back."""
    bvh = k.body_bvh(body)
    parts = []
    # The two notches are offset so the stroke through the elbow stays broad.
    outline = [(0, 0), (0.147, 0.061), (0.143, 0.025), (0.267, 0.061), (0.106, -0.035), (0.109, 0.004)]
    fill = [(0.038, 0.007), (0.138, 0.048), (0.133, 0.012), (0.219, 0.038), (0.115, -0.02), (0.118, 0.014)]
    ink = (0.021, 0.005, 0.009)
    for s in (1, -1):
        for high in (True, False):
            z = 0.445 if high else 0.408
            p, _ = k.surface(bvh, (0.132 * s, -0.24, z), (0, -1, 0))
            bm = bmesh.new()
            colours = {}

            def ring(shrink, depth, colour):
                verts = []
                for a, b in zip(outline, fill):
                    u, v = [i + (j - i) * shrink for i, j in zip(a, b)]
                    dx, dz = (u, v + 0.057 * u) if high else (0.93 * u, -v - 0.216 * u)
                    vert = bm.verts.new(p + Vector((s * dx, depth + 0.005 - 0.135 * dx, dz)))
                    colours[vert] = colour
                    verts.append(vert)
                return verts

            prev = None
            for shrink, depth, colour in [(1, -0.009, (1, 0.76, 0.021)), (0.78, -0.008, ink), (0, -0.006, ink),
                                          (0, 0.006, ink), (0.78, 0.008, ink), (1, 0.009, (1, 0.58, 0.018))]:
                row = ring(shrink, depth, colour)
                if prev:
                    for i in range(6):
                        bm.faces.new((prev[i - 1], prev[i], row[i], row[i - 1]))
                if shrink == 1:
                    for face in [(0, 1, 5), (1, 2, 5), (2, 4, 5), (2, 3, 4)]:
                        bm.faces.new([row[i] for i in face])
                prev = row
            parts.append(k.part("Whisker", bm, mats["M_Bolt"], colours=colours,
                                label=f"{k.side(s)} whisker bolt", group="Whisker bolts"))
    return parts


def flash(a, b, bow, mat, phase):
    """Slide parallel rings along a jagged arc. The rings stay in order even across
    a sharp kink, where turning a tube to follow the path can fold it back on itself."""
    bm = bmesh.new()
    along = (b - a).normalized()
    across = along.cross(Vector(bow)).normalized()
    out = across.cross(along)
    radius = 0.0068
    profile = (0, 0.52, 0.835, 0.71, 1.0, 0.84, 0.47, 0)
    prev = None
    for i, height in enumerate(profile):
        t = i / (len(profile) - 1)
        kick = math.sin(i * 2.48 + phase) * 0.024 * height
        centre = a.lerp(b, t) + out * (height * Vector(bow).length) + across * kick
        r = radius * (0.2 + 0.8 * math.sin(math.pi * t) ** 0.43)
        row = [bm.verts.new(centre + (out * math.cos(j * math.pi / 3) + across * math.sin(j * math.pi / 3)) * r)
               for j in range(6)]
        if prev:
            for j in range(6):
                bm.faces.new((prev[j - 1], prev[j], row[j], row[j - 1]))
        if i in (0, len(profile) - 1):
            bm.faces.new(row)
        prev = row
    return k.part("Crackle", bm, mat, label="Static crackles")


def bind_flashes(body, parts):
    """Interpolate the two anchors' weights along each arc. The six points round
    a ring must move together when the nearest patch of fur changes mid-spark."""
    kd = KDTree(len(body.data.vertices))
    for v in body.data.vertices:
        kd.insert(v.co, v.index)
    kd.balance()
    for arc in parts:
        verts = arc.data.vertices
        start, end = [k.weights_of(body, kd, verts[j].co) for j in (0, len(verts) - 6)]
        for name in sorted(start.keys() | end.keys()):
            group = arc.vertex_groups.new(name=name)
            for j in range(0, len(verts), 6):
                t = j / (len(verts) - 6)
                w = (1 - t) * start.get(name, 0) + t * end.get(name, 0)
                if w > 0:
                    group.add(list(range(j, j + 6)), w, "REPLACE")


def build_crackles(body, mats: dict) -> list:
    """Short arcs of gold and cyan. Both ends follow the coat as the tail flexes."""
    bvh = k.body_bvh(body)
    parts = []
    for s in (1, -1):
        for i, (origin, start, end, bow, mat) in enumerate([
            ((0, -0.045, 0.27), (1, -0.43, 0.18), (1, 0.06, -0.49), (0.093, -0.081, 0), "M_Arc"),
            ((0, 0.146, 0.27), (1, -0.39, 0.6), (1, 0.61, -0.18), (0.117, -0.016, 0), "M_Spark"),
            ((0, -0.16, 0.49), (1, -0.31, 0.39), (0.68, -0.59, 0.76), (0.064, -0.076, 0.038), "M_Arc"),
            ((0.126, 0.455, 0.55), (0.51, -0.85, 0.47), (0.96, -0.16, -0.56), (0.079, -0.052, 0), "M_Arc"),
            ((0.182, 0.472, 0.69), (1, 0.15, 0.41), (0.4, 1, -0.21), (0.083, 0.072, 0.031), "M_Spark"),
        ]):
            origin = Vector(origin)
            a, an = k.surface(bvh, origin, sx(start, s))
            b, bn = k.surface(bvh, origin, sx(end, s))
            parts.append(flash(a - an * 0.018, b - bn * 0.018, sx(bow, s), mats[mat], 7 * i + s))
    # A flash runs over the forelock and the tip of the plume.
    for i, (origin, dirs, bow) in enumerate([
        (HEAD, ((-0.54, -0.8, 0.82), (0.03, -0.98, 1.06)), (-0.026, -0.064, 0.114)),
        ((0.233, 0.44, 0.778), ((0.8, -0.7, -0.28), (0.17, -0.93, 0.38)), (0.049, -0.065, 0.041)),
    ]):
        a, b = [k.surface(bvh, origin, d)[0] for d in dirs]
        parts.append(flash(a.lerp(Vector(origin), 0.1), b.lerp(Vector(origin), 0.1), bow, mats["M_Arc"], i))
    return parts


def smooth_fur(body):
    """Keep the face on the head bone, with a gradual bend behind the ruff.
    The bib moves with the chest as the forelegs reach forward beneath it."""
    groups = body.vertex_groups
    smooth = k.smoothstep
    for v in body.data.vertices:
        x, y, z = v.co
        if z <= 0.04:
            continue
        side = ".L" if x > 0 else ".R"
        x = abs(x)
        fore = y < 0.046
        upper = ("upperarm" if fore else "thigh") + side
        lower = ("forearm" if fore else "shin") + side
        foot = ("frontpaw" if fore else "hindpaw") + side
        if z < 0.295:
            # Fade each leg out where it meets the belly.
            leg = smooth(0.295, 0.057, z) * smooth(0.0, 0.117, abs(y - 0.046))
            leg *= smooth(0.0, 0.05, x + max(0, 0.123 - z))
            if fore:
                wrist = smooth(0.118, 0.016, z)
                elbow = smooth(0.18, 0.016, z)
            else:
                wrist = smooth(0.108, 0.028, z)
                elbow = smooth(0.192, 0.108, z)
            weights = {foot: leg * wrist, lower: leg * (1 - wrist) * elbow, upper: leg * (1 - wrist) * (1 - elbow)}
        else:
            weights = {}
            leg = 0
        tail = (1 - leg) * smooth(0.125, 0.259, y + 0.52 * max(0, z - 0.43)) * smooth(0.231, 0.454, z)
        head = smooth(0.32, 0.658, z - 0.87 * y) * smooth(0.202, 0.32, z) * (1 - leg - tail)
        ear = smooth(0.61, 0.749, z) * smooth(0.087, 0.17, x)
        weights["ear" + side] = head * ear
        neck = head * (1 - head) * (1 - ear) * 0.32
        weights["head"] = head * (1 - ear) - neck
        weights["neck"] = neck
        chest = smooth(0.195, -0.093, y)
        trunk = 1 - leg - tail - head
        weights["hips"] = trunk * (1 - chest) ** 2
        weights["spine"] = trunk * (2 * chest * (1 - chest))
        weights["chest"] = trunk * chest ** 2
        if tail:
            first = smooth(0.487, 0.318, z)
            last = smooth(0.544, 0.73, z)
            middle = smooth(0.393, 0.56, z)
            for i, share in enumerate((first, (1 - first) * (1 - middle), (1 - first) * middle * (1 - last), (1 - first) * middle * last)):
                weights[TAIL_BONES[i]] = tail * share
        blend = smooth(0.04, 0.067, z)
        for g in v.groups:
            g.weight *= 1 - blend
        for name, w in weights.items():
            if w > 0:
                groups[name].add([v.index], w * blend, "ADD")


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.20, 0.29), (0, 0.03, 0.29), (0, -0.09, 0.32), (0, -0.13, 0.38), (0, -0.16, 0.45), (0, -0.38, 0.45)]
EARS = [(f"ear.{side}", tuple(sx(EAR_BASE, s)), tuple(sx(EAR_TIP, s)), "head") for s, side in ((1, "L"), (-1, "R"))]
SPECS, LEGS = k.quadruped_bones(SPINE, FRONT, HIND, [p for p, _ in TAIL], EARS)
TAIL_BONES = k.tail_bones(SPECS)
GROUND = 0.04
FLOOR = 0.02


# ---- 5. clips (docs/art-style.md, Movement) ----------------------------------------------------
IDLE_FRAMES = 60  # 2 s


def idle_pose(t: float) -> tuple:
    """Breathing, a head tilt, an ear twitch now and then, and the bushy tail swishing slowly
    (each bone later than the one before)."""
    w = 2 * math.pi * t
    b = math.sin(w)
    tilt = 7.0 * math.sin(w + 0.3)
    twitch = max(0.0, math.sin(2 * w - 1.0)) ** 8
    rot = {
        "hips": (0, 1.5 * math.sin(w + 0.4), 0),
        "spine": (1.5 * b, 0, 0),
        "chest": (-2.0 * b, -1.0 * math.sin(w + 0.4), 0),
        "neck": (2.0 * math.sin(w + 0.8), 0, 3.0 * math.sin(w - 0.3)),
        "head": (-3.0 * math.sin(2 * w + 1.2), tilt, 4.0 * math.sin(w)),
        "ear.L": (0, 0, 14 * twitch), "ear.R": (0, 0, -6 * twitch),
    }
    for i, bone in enumerate(TAIL_BONES, start=1):
        rot[bone] = (4.0 * math.sin(w - 0.5 * i), 0, 12 * math.sin(w - 0.7 * i))
    loc = {"hips": (0.004 * math.sin(w + 0.4), 0, -0.004 * (1 - math.cos(2 * w)) / 2)}
    return rot, loc, {}


ATTACK_FRAMES = 45
ATTACK_KEYS = [  # frame, rotations, locations, scales
    (0, {}, {}, {}),
    # anticipation: a low crouch, chest down, rump up and wiggling, ears flat, tail low; the spine
    # arched up (curled down, the belly touches the ground)
    (6, {"hips": (-3, 0, -2), "spine": (-3, 0, 0), "chest": (12, 0, 0), "neck": (-12, 0, 0), "head": (-4, 0, 0),
         "ear.L": (-14, 0, 10), "ear.R": (-14, 0, -10), "tail.1": (12, 0, 0)},
     {"hips": (0, 0.012, -0.02)}, {}),
    (10, {"hips": (-3, 0, 2), "spine": (-3, 0, 0), "chest": (12, 0, 0), "neck": (-12, 0, 0), "head": (-4, 0, 0),
          "ear.L": (-14, 0, 10), "ear.R": (-14, 0, -10), "tail.1": (12, 0, 0)},
     {"hips": (0, 0.014, -0.024)}, {}),
    # the pounce: up and forward, front paws reaching
    (15, {"hips": (10, 0, 0), "chest": (-14, 0, 0), "neck": (-14, 0, 0), "head": (12, 0, 0),
          "upperarm.L": (-50, 0, 0), "upperarm.R": (-44, 0, 0), "forearm.L": (28, 0, 0), "forearm.R": (22, 0, 0),
          "thigh.L": (26, 0, 0), "thigh.R": (22, 0, 0), "shin.L": (10, 0, 0), "shin.R": (10, 0, 0),
          "ear.L": (20, 0, 0), "ear.R": (20, 0, 0)},
     {"hips": (0, -0.034, 0.075)}, {}),
    (17, {"hips": (5, 0, 0), "chest": (-4, 0, 0), "neck": (-10, 0, 0), "head": (6, 0, 0),
          "upperarm.L": (-28, 0, 0), "upperarm.R": (-24, 0, 0), "forearm.L": (14, 0, 0), "forearm.R": (10, 0, 0),
          "thigh.L": (-12, 0, 0), "thigh.R": (-12, 0, 0), "shin.L": (-22, 0, 0), "shin.R": (-22, 0, 0)},
     {"hips": (0, -0.055, 0.045)}, {}),
    # landing: squashing past rest
    (19, {"hips": (3, 0, 0), "chest": (7, 0, 0), "neck": (-4, 0, 0), "head": (-6, 0, 0),
          "upperarm.L": (-10, 0, 0), "upperarm.R": (-8, 0, 0), "thigh.L": (-6, 0, 0), "thigh.R": (-6, 0, 0)},
     {"hips": (0, -0.06, -0.005)}, {}),
    (22, {"hips": (1, 0, 0), "chest": (10, 0, 0), "neck": (-3, 0, 0), "head": (-5, 0, 0), "ear.L": (-10, 0, 0), "ear.R": (-10, 0, 0)},
     {"hips": (0, -0.06, -0.02)}, {}),  # deeper and the belly touches the ground
    (26, {"chest": (2, 0, 0), "neck": (-3, 0, 0), "head": (3, 0, 0)}, {"hips": (0, -0.06, -0.017)}, {}),
    # a little hop back
    (29, {"hips": (-2, 0, 0), "upperarm.L": (10, 0, 0), "upperarm.R": (10, 0, 0), "forearm.L": (-40, 0, 0),
          "forearm.R": (-40, 0, 0), "thigh.L": (15, 0, 0), "thigh.R": (15, 0, 0), "shin.L": (-45, 0, 0),
          "shin.R": (-45, 0, 0)},
     {"hips": (0, -0.028, 0.05)}, {}),
    (31, {"hips": (-1, 0, 0), "upperarm.L": (-5, 0, 0), "upperarm.R": (-5, 0, 0)}, {"hips": (0, -0.005, 0.02)}, {}),
    (33, {"chest": (3, 0, 0), "head": (-3, 0, 0)}, {"hips": (0, 0.0, -0.016)}, {}),
    (39, {"chest": (-1, 0, 0), "head": (1, 0, 0)}, {"hips": (0, 0.0, 0.005)}, {}),
    (45, {}, {}, {}),
]
TAIL_FOLLOW = {"tail.1": (2.0, -1.2, 0.0), "tail.2": (3.5, -1.0, 0.0), "tail.3": (5.0, -0.9, 0.0), "tail.4": (6.5, -0.8, 0.0)}


def attack_pose(t: float) -> tuple:
    frame = t * ATTACK_FRAMES
    rot, loc, scale = k.keyed(ATTACK_KEYS, frame)
    return k.follow(rot, ATTACK_KEYS, frame, "hips", TAIL_FOLLOW), loc, scale


HIT_FRAMES = 21
HIT_KEYS = [  # struck from the front: recoils, the fur puffing up (chest and tail swell), ears flat
    (0, {}, {}, {}),
    (3, {"hips": (-3, 0, 0), "chest": (-6, 0, 4), "neck": (-14, 0, 6), "head": (-14, 0, -8), "ear.L": (-20, 0, 15), "ear.R": (-20, 0, -15)},
     {"hips": (0, 0.03, -0.03)}, {"chest": 1.06, "tail.2": 1.12}),
    (8, {"hips": (-3, 0, 0), "chest": (-5, 0, 2), "neck": (-6, 0, 2), "head": (-4, 0, -3), "ear.L": (-8, 0, 6), "ear.R": (-8, 0, -6)},
     {"hips": (0, 0.025, -0.025)}, {"chest": 1.03, "tail.2": 1.06}),
    (13, {"chest": (2, 0, 0), "neck": (3, 0, 0), "head": (2, 0, 0)}, {"hips": (0, 0.005, 0)}, {}),
    (21, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    frame = t * HIT_FRAMES
    rot, loc, scale = k.keyed(HIT_KEYS, frame)
    return k.follow(rot, HIT_KEYS, frame, "hips", TAIL_FOLLOW), loc, scale


WALK_FRAMES = 20


def walk_pose(t: float) -> tuple:
    """A quick light kitten trot on the spot, the tail held up and swaying."""
    rot, loc, scale = k.quad_walk(t, swing=22, fold=34, bob=0.01, sink=0.012, tail=TAIL_BONES, tail_swing=10, roll=3)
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
    body = k.soft_body("Sparkit", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.iron_folds(body, limit=0.66, passes=7)
    # Scoop out the pink ear lining.
    for v in body.data.vertices:
        if v.co.z > 0.62 and v.co.y < -0.13:
            v.co.y += 0.022 * masks(v.co, v.normal)[1] * k.smoothstep(-0.135, -0.168, v.co.y)
    body.data.update()
    for s in (1, -1):
        k.eye_rest(body, HEAD, (0.424 * s, -1, 0.122), EYE, 0.74)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.8, ao=0.38, top=0.06, rich=0.65, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.275)
    face = build_face(body, mats)
    bolts = build_bolts(body, mats)
    crackles = build_crackles(body, mats)
    rig = k.build_rig("Sparkit", SPECS)
    k.skin_body(body, rig)
    smooth_fur(body)
    k.attach_parts(body, {"head": face + bolts})
    bind_flashes(body, crackles)
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, face + bolts + crackles)


main()
