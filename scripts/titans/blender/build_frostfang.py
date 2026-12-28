"""Builds Frostfang (the ice-armoured wolf, Frostnip's next stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_frostfang.py -- \
      --out assets/titans/frostfang.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the water parts in water_kit.py; the recipe is docs/titan-bar.md.

From the card: a snarling wolf in a low, ready stance, deep blue fur with spiky tufts, white on its
muzzle, chest ruff, belly, lower legs and tail tip; tall pointed ears; angry glowing ice-blue eyes
under heavy white brows; the jaw wide open (upper muzzle and lower jaw apart, a dark mouth between)
with a few big icy fangs; armour of cut ice plates on its shoulders, forearms and hind shins, with
ice spikes on the shoulders; icy claws; a big fluffy tail curling up. About 1.18 m to the ear tips
(Frostnip, its first stage, is 0.66 m); front faces -Y. Its frost breath on the card is left out (a
cloud in front of the mouth would hang there in every move).

Moves with weight, sampled on every frame, paws held where they stand: `idle` (2.5 s: a growling
breath, the head low and swaying, the tail swishing), `attack` (1.4 s: it crouches back, lunges with
a snapping bite, lands past rest and settles), `hit` (0.7 s: the head snaps away, the weight rocks
back) and `walk` (0.8 s: a prowling trot on the spot).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import water_kit as w  # noqa: E402

TITAN_ID = "frostfang"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Iris": ((0.001, 0.45, 0.76), 0.42, 0.0, 0.24),
    "M_Glint": ((0.55, 1.0, 1.0), 0.3, 0.0, 0.8),
    "M_Dark": ((0.002, 0.006, 0.028), 0.84, 0.0, 0.0),
    "M_Nose": ((0.003, 0.007, 0.022), 0.34, 0.0, 0.0),
    "M_Tooth": ((0.32, 0.85, 1.0), 0.32, 0.0, 0.035),
    "M_Ice": ((0.26, 0.99, 1.0), 0.35, 0.0, 0.0),
    "M_Locks": ((1.0, 1.0, 1.0), 0.82, 0.0, 0.0),
}
FUR = Vector((0.001, 0.049, 0.375))
FUR_BACK = Vector((0.001, 0.013, 0.15))
WHITE = (0.45, 0.77, 1.0)
MOUTH_DARK = (0.001, 0.009, 0.065)
EAR_IN = (0.001, 0.009, 0.063)

HEAD = Vector((0.0, -0.465, 0.845))
MUZZLE = Vector((0.0, -0.69, 0.808))
JAW = Vector((0.0, -0.652, 0.596))
GAPE_AIR = 0.713

# Keep the original joints and pivots. The weight of the forelegs falls outside them.
FRONT = [(0.13, -0.25, 0.5), (0.14, -0.21, 0.29), (0.13, -0.27, 0.1), (0.13, -0.36, 0.02)]  # shoulder, elbow, wrist, toe (+X)
HIND = [(0.14, 0.2, 0.5), (0.15, 0.27, 0.3), (0.14, 0.3, 0.12), (0.14, 0.22, 0.02)]  # hip, knee, hock, toe
TAIL = [(0, 0.34, 0.6), (0, 0.46, 0.7), (0, 0.53, 0.83), (0, 0.53, 0.95), (0, 0.48, 1.03)]
PAWS = [(0.224, -0.343, 0.055), (0.176, 0.262, 0.052)]
EAR_ROOT, EAR_TIP = (0.1, -0.41, 0.95), (0.15, -0.38, 1.18)
TRI_BUDGET_BODY = 13400
VOXEL = 0.007
RELAX = 12


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    blobs = k.labelled("Chest", [((0, -0.205, 0.54), (0.265, 0.25, 0.269))])
    blobs += [((0, 0, 0.52), (0.2, 0.235, 0.185))]
    blobs += k.labelled("Rump", [((0, 0.205, 0.51), (0.194, 0.18, 0.183))])
    blobs += k.labelled("Ruff", [((0, -0.358, 0.55), (0.216, 0.16, 0.237))])
    blobs += k.labelled("Head", [(tuple(HEAD), (0.26, 0.209, 0.207))])
    blobs += k.labelled("Muzzle", [(tuple(MUZZLE), (0.143, 0.167, 0.065))])
    blobs += k.labelled("Jaw", [(tuple(JAW), (0.126, 0.186, 0.045), (-17, 0, 0))])
    blobs += k.labelled("Mouth", [((0, -0.565, 0.712), (0.113, 0.087, 0.073))])
    blobs += k.labelled("Neck", k.chain((0, -0.26, 0.65), (0, -0.39, 0.825), 0.178, 0.166, 3))
    for s in (1, -1):
        side = k.side(s)
        blobs += k.labelled(f"{side} cheek", [((0.155 * s, -0.54, 0.778), (0.095, 0.09, 0.093))], "Cheeks")
        ear = [((0.132 * s, -0.413, 0.957), 0.088), ((0.171 * s, -0.405, 1.075), 0.059),
               ((0.208 * s, -0.401, 1.168), 0.016)]
        blobs += k.labelled(f"{side} ear", [(c, (h[0], h[1] * 0.59, h[2])) for c, h in
                                             k.path_chain(ear, steps=4)], "Ears")
        front = [((0.173 * s, -0.225, 0.507), 0.125), ((0.199 * s, -0.217, 0.304), 0.092),
                 ((0.22 * s, -0.291, 0.104), 0.082)]
        hind = [((0.152 * s, 0.19, 0.447), 0.12), ((0.168 * s, 0.293, 0.297), 0.087),
                ((0.177 * s, 0.314, 0.101), 0.073)]
        for name, leg, at, scale in (("front", front, PAWS[0], 1), ("back", hind, PAWS[1], 0.84)):
            blobs += k.labelled(f"{side} {name} leg", k.path_chain(leg, steps=3), "Legs")
            paw = [((at[0] * s, at[1], at[2]), (0.113 * scale, 0.121 * scale, 0.072))]
            for j in (-1, 0, 1):
                toe = (at[0] * s + j * 0.064 * scale, at[1] - (0.099 - 0.018 * abs(j)) * scale, 0.04)
                paw.append((toe, (0.045 * scale, 0.052 * scale, 0.047)))
            blobs += k.labelled(f"{side} {name} paw", paw, "Paws")
    plume = [((0, 0.323, 0.555), 0.075), ((0, 0.493, 0.604), 0.093),
             ((0, 0.627, 0.731), 0.128), ((0, 0.633, 0.872), 0.103), ((0, 0.563, 0.98), 0.051)]
    return blobs + k.labelled("Tail", k.path_chain(plume, steps=3))


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    lit = k.smoothstep(-0.55, 0.85, n.z)
    sky = k.smoothstep(0.34, 0.78, co.z)
    c = FUR_BACK.lerp(FUR, 0.25 * sky + 0.75 * lit)
    return tuple(c.lerp(Vector((0.001, 0.075, 0.435)), sky * lit**3))


def masks(co: Vector, n: Vector) -> tuple:
    """Snow on the face, breast, socks and brush. Dark lips wrap around the bite."""
    x, y, z = abs(co.x), co.y, co.z
    soft = k.smoothstep
    muzzle = soft(-0.53, -0.614, y) * soft(0.858, 0.814, z - 0.017 * math.sin(33 * x))
    cheek = soft(0.14, 0.095, math.hypot(y + 0.537, z - 0.737)) * soft(0.835, 0.793, z)
    ruff = soft(-0.208, -0.367, y) * soft(0.82, 0.71, z) * soft(0.255, 0.168, x) * soft(0.19, 0.325, z)
    belly = soft(0.48, 0.339, z) * soft(0.17, 0.1, x) * soft(-0.12, -0.66, n.z)
    legs = soft(0.228, 0.141, z)
    tip = soft(0.76, 0.828, z + 0.04 * math.cos(x * 53 + y * 13)) * soft(0.4, 0.51, y)
    opening = soft(-0.585, -0.684, y) * soft(0.146, 0.109, x)
    inner = soft(0.12, 0.55, n.z if z < GAPE_AIR else -n.z) * soft(0.145, 0.067, abs(z - GAPE_AIR))
    throat = soft(1.25, 0.76, Vector((x / 0.115, (y + 0.62) / 0.101, (z - 0.702) / 0.096)).length)
    mouth = max(inner * opening, throat)
    ear = soft(1.01, 1.04, z) * soft(-0.62, -0.94, n.y) * soft(0.085, 0.134, x)
    return max(muzzle, cheek, ruff, belly, legs, tip), mouth, ear


def shade(sh: k.Shader) -> None:
    sh.region(0, WHITE, width=0.19)
    sh.region(2, EAR_IN, width=0.18)
    sh.fur(1.0, length=0.078, width=0.018, dark=0.11, light=0.09, depth=0.0005)
    # Paired flecks of light combed along the temples and bright hindquarters.
    for s in (-1, 1):
        for point, direction, turn, half in (
                ((0.045 * s, -0.55, 0.988), (0, -1, 0), -33 * s, (0.009, 0.029)),
                ((0.021 * s, -0.55, 0.974), (0, -1, 0), -21 * s, (0.005, 0.014)),
                ((0.208 * s, -0.53, 0.85), (0, -1, 0), -52 * s, (0.008, 0.024)),
                ((0.23 * s, 0.233, 0.584), (s, 0, 0), 49 * s, (0.013, 0.048)),
                ((0.23 * s, 0.268, 0.545), (s, 0, 0), 39 * s, (0.009, 0.025))):
            spot = sh.oval(point, direction, half, turn=turn, soft=0.42)
            sh.tint(spot, (0.064, 0.48, 0.89), 0.72)
    sh.region(1, MOUTH_DARK, width=0.13)
    # A narrow blue shadow curves under the white edge of the lip.
    for s in (-1, 1):
        stroke = sh.oval((s * 0.114, -0.713, 0.775), (s, 0, 0), (0.084, 0.009), turn=11 * s, soft=0.55)
        sh.tint(stroke, (0.001, 0.011, 0.057), 0.85)
    # Cold light wells up from the throat, leaving a dark edge behind the fangs.
    breath = sh.oval((0, -0.6, 0.697), (0, -1, 0), (0.116, 0.094), soft=0.86)
    breath = sh.math("MULTIPLY", breath, sh.edge(1))
    sh.tint(breath, (0.001, 0.19, 0.56))
    sh.add_glow(breath, (0.0, 0.39, 1.0))


# ---- 3. hard parts ---------------------------------------------------------------------------
def bridge(bm, rings, cap=True):
    """Join consecutive rings, optionally leaving the last open for a peak."""
    bm.faces.new(rings[0])
    for a, b in zip(rings, rings[1:]):
        for i in range(len(a)):
            bm.faces.new((a[i - 1], a[i], b[i], b[i - 1]))
    if cap:
        bm.faces.new(rings[-1][::-1])


def build_locks(mats):
    """Tapered locks swept back in overlapping rows. The pale ridge follows each bend."""
    parts = []

    def lock(name, a, mid, end, width, height, snow=False, centre=False):
        for s in ((1,) if centre else (1, -1)):
            start, bend, tip = (sx(p, s) for p in (a, mid, end))
            along = (tip - start).normalized()
            up = Vector((0, 0, 1)) if abs(along.z) < 0.85 else Vector((0, -1, 0))
            across = along.cross(up).normalized()
            crest = across.cross(along)
            bm, paint, rings = bmesh.new(), {}, []
            low, high = ((0.32, 0.55, 0.82), WHITE) if snow else (FUR_BACK, (0.001, 0.225, 0.63))
            for t, r in ((0, 0.72), (0.28, 1), (0.48, 0.93), (0.67, 0.66), (0.85, 0.29), (1, 0.035)):
                c = start * (1 - t)**2 + bend * (2 * t * (1 - t)) + tip * t * t
                ring = []
                for j in range(8):
                    theta = j * math.pi / 4
                    h = math.sin(theta)
                    v = bm.verts.new(c + r * (width * math.cos(theta) * across + height * h * crest))
                    paint[v] = tuple(Vector(low).lerp(Vector(high), (0.55 + 0.41 * h + 0.04 * t)**1.25))
                    if not snow and j in (1, 3) and t in (0.48, 0.67):
                        paint[v] = (0.003, 0.29, 0.75)
                    ring.append(v)
                rings.append(ring)
            bridge(bm, rings)
            parts.append(k.part(name, bm, mats["M_Locks"], smooth=True, colours=paint, label=name, group="Fur"))

    lock("Forelock", (0, -0.53, 0.99), (0, -0.46, 1.113), (0, -0.315, 1.126), 0.081, 0.043, centre=True)
    lock("Crown", (0.06, -0.52, 0.998), (0.104, -0.38, 1.057), (0.112, -0.247, 1.04), 0.064, 0.043)
    lock("Mane", (0, -0.386, 0.977), (0, -0.22, 1.061), (0, -0.08, 0.973), 0.131, 0.066, centre=True)
    lock("Mane", (0.093, -0.351, 0.944), (0.178, -0.166, 1.025), (0.17, -0.016, 0.866), 0.09, 0.063)
    lock("Mane", (0, -0.299, 0.886), (0, -0.068, 0.982), (0, 0.054, 0.807), 0.146, 0.073, centre=True)
    lock("Mane", (0.159, -0.35, 0.862), (0.228, -0.193, 0.951), (0.225, 0.023, 0.797), 0.075, 0.081)
    lock("Mane", (0, -0.195, 0.768), (0, 0.006, 0.876), (0, 0.147, 0.707), 0.164, 0.068, centre=True)
    lock("Temple", (0.166, -0.543, 0.873), (0.257, -0.49, 0.843), (0.32, -0.364, 0.913), 0.079, 0.066)
    lock("Cheek tufts", (0.116, -0.564, 0.778), (0.24, -0.574, 0.741), (0.34, -0.434, 0.851), 0.079, 0.08, True)
    lock("Cheek tufts", (0.11, -0.535, 0.743), (0.231, -0.545, 0.667), (0.312, -0.407, 0.73), 0.085, 0.077, True)
    lock("Cheek tufts", (0.105, -0.521, 0.682), (0.193, -0.507, 0.648), (0.259, -0.408, 0.57), 0.076, 0.07, True)
    lock("Chin", (0, -0.751, 0.591), (0, -0.753, 0.543), (0, -0.739, 0.456), 0.055, 0.039, True, True)
    lock("Chin", (0.043, -0.732, 0.597), (0.049, -0.736, 0.556), (0.071, -0.712, 0.478), 0.041, 0.035, True)
    lock("Bib", (0, -0.442, 0.54), (0, -0.531, 0.415), (0, -0.424, 0.255), 0.134, 0.085, True, True)
    lock("Bib", (0.069, -0.435, 0.571), (0.11, -0.505, 0.47), (0.146, -0.413, 0.31), 0.09, 0.076, True)
    lock("Haunch", (0.141, 0.22, 0.57), (0.19, 0.31, 0.53), (0.185, 0.435, 0.35), 0.08, 0.073)
    lock("Brush", (0, 0.486, 0.58), (0, 0.635, 0.516), (0, 0.802, 0.639), 0.104, 0.064, centre=True)
    lock("Brush", (0.053, 0.55, 0.66), (0.169, 0.701, 0.641), (0.119, 0.821, 0.805), 0.07, 0.073)
    lock("Brush", (0.07, 0.591, 0.757), (0.114, 0.694, 0.855), (0.103, 0.534, 1.034), 0.081, 0.078, True)
    lock("Brush", (0, 0.631, 0.786), (0, 0.809, 0.926), (0, 0.638, 1.065), 0.13, 0.092, True, True)
    lock("Brush", (0, 0.621, 0.845), (0, 0.626, 1.065), (0, 0.432, 1.098), 0.131, 0.093, True, True)
    return parts


def glare(bvh, mats, s):
    """Sculpt the dark socket, luminous wedge and hooked white eyebrow over the same curve."""
    parts = []
    for layer, material in (("Socket", "M_Dark"), ("Eye", "M_Iris"), ("Brow", "M_Locks")):
        bm, rings, paint = bmesh.new(), [], {}
        for i in range(21):
            t = (i + 0.1) / 20.2
            h = math.sin(math.pi * t)**0.62
            x = 0.063 + 0.137 * t
            lip = 0.914 + 0.051 * t + 0.005 * h
            depth = 0.069 * h
            if layer == "Eye":
                x = 0.084 + 0.092 * t
                lip = 0.911 + 0.033 * t + 0.004 * h
                depth = 0.043 * h
            if layer == "Brow":
                x = 0.046 + 0.155 * t
                lip = 0.906 + 0.04 * t + 0.017 * h
                depth = -0.051 * h
            ring = []
            for f, rise in ((0, 0.002), (0.16, 0.011), (0.57, 0.016), (0.87, 0.01), (1, 0.002),
                            (1, -0.008), (0, -0.008)):
                z = lip - depth * f
                p, _ = k.surface(bvh, (s * x, -0.465, z), (0, -1, 0))
                lift = rise * h + (0.023 if layer == "Eye" else 0.003)
                if layer == "Eye" and rise < 0:
                    lift = 0.006
                if layer == "Brow":
                    lift += 0.022 * h if rise > 0 else -0.012
                v = bm.verts.new(p - Vector((0, lift, 0)))
                if layer == "Eye":
                    paint[v] = (0.01, 0.018 + 0.97 * h * math.sin(math.pi * f), 0.13 + 0.49 * h)
                elif layer == "Brow":
                    paint[v] = (0.005, 0.032, 0.11) if f == 0 else WHITE
                ring.append(v)
            rings.append(ring)
        bridge(bm, rings)
        parts.append(k.part(layer, bm, mats[material], smooth=True, colours=paint,
                            label=f"{k.side(s)} eye", group="Eyes"))
    p, _ = k.surface(bvh, (s * 0.123, -0.465, 0.912), (0, -1, 0))
    glint = k.ellipsoid(p - Vector((0, 0.039, 0)), Vector((0.009, 0.007, 0.007)), (10, 5))
    parts.append(k.part("Glint", glint, mats["M_Glint"], smooth=True, label=f"{k.side(s)} eye", group="Eyes"))
    return parts


def build_face(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = []
    loc, _ = k.surface(bvh, MUZZLE, (0, -1, 0.25))
    nose = k.ellipsoid(loc, Vector((0.055, 0.036, 0.037)), (18, 9))
    for v in nose.verts:
        v.co.x *= 1 + 8 * (v.co.z - loc.z)
    parts.append(k.part("Nose", nose, mats["M_Nose"], smooth=True, label="Nose"))
    for s in (1, -1):
        parts += glare(bvh, mats, s)
        # A pair of tapered creases where the nose wrinkles into the snarl.
        for i, (y, width) in enumerate(((-0.773, 0.034), (-0.746, 0.046))):
            ridge = []
            for j in range(7):
                t = j / 6
                p, _ = k.surface(bvh, (s * (0.004 + width * t), y - 0.018 * t * t, 0.81), (0, 0, 1))
                ridge.append(p)
            line = k.tube(ridge, [0.0035, 0.004, 0.004, 0.004, 0.0035, 0.002, 0.001], sides=7)
            parts.append(k.part(f"Snarl{s}_{i}", line, mats["M_Dark"], smooth=True, label="Muzzle creases"))
        for row, sign, teeth in (
                ("Top", 1, ((0.081, -0.788, 0.101, 0.036), (0.091, -0.733, 0.064, 0.027), (0.088, -0.683, 0.061, 0.025))),
                ("Bottom", -1, ((0.047, -0.77, 0.073, 0.029), (0.084, -0.703, 0.058, 0.024), (0.081, -0.664, 0.047, 0.019)))):
            for i, (x, y, length, r) in enumerate(teeth):
                root, _ = w.gape_surface(bvh, (s * x, y, GAPE_AIR), (0, 0, sign))
                base = root + Vector((0, 0, sign * 0.011))
                # A broad cut base, arched outer edge and a clear, blue point.
                tooth, rings, paint = bmesh.new(), [], {}
                for t, width in ((0, 1), (0.39, 0.78), (0.71, 0.42), (1, 0.025)):
                    centre = base + Vector((s * 0.009 * t, -0.02 * t * (1 - t), -sign * length * t))
                    ring = []
                    for j in range(6):
                        a = math.pi * j / 3
                        offset = Vector((0.89 * math.sin(a), math.cos(a), 0))
                        v = tooth.verts.new(centre + offset * r * width)
                        paint[v] = (0.012, 0.29, 0.86) if j in (0, 3) else (0.81 - 0.79 * t, 0.97, 1)
                        ring.append(v)
                    rings.append(ring)
                bridge(tooth, rings)
                parts.append(k.part(f"{row}Tooth{s}_{i}", tooth, mats["M_Tooth"], colours=paint, label="Teeth"))
    return parts


def bind_face(body):
    """Keep the skin under each brow and tooth with it even at full recoil.
    Fade into the ear hinges, back of the neck and corners of the open mouth."""
    for v in body.data.vertices:
        _, y, z = v.co
        forehead = k.smoothstep(-0.437, -0.531, y) * k.smoothstep(1.055, 0.988, z)
        jaw = k.smoothstep(-0.548, -0.635, y)
        blend = max(jaw, forehead * k.smoothstep(0.708, 0.789, z))
        if blend:
            for g in v.groups:
                g.weight *= 1 - blend
            lower = k.smoothstep(0.731, 0.684, z)
            body.vertex_groups["head"].add([v.index], blend * (1 - lower), "ADD")
            body.vertex_groups["jaw"].add([v.index], blend * lower, "ADD")


def shield(name, origin, normal, size, mat, label):
    """A ridged crystal with a stepped sapphire rim and alternating bright facets."""
    bm, rings, paint = bmesh.new(), [], {}
    m = k.frame_to(Vector(normal), Vector(origin))
    width, height, thick = size
    outline = [(0, 1), (0.69, 0.57), (1, -0.31), (0.8, -0.93), (0, -0.55), (-0.8, -0.93),
               (-1, -0.31), (-0.69, 0.57)]
    for scale, lift, col in ((0.65, -1, (0.002, 0.03, 0.14)), (1, -0.25, (0.002, 0.035, 0.19)),
                             (0.99, 0.09, (0.001, 0.015, 0.068)), (0.91, 0.17, (0.003, 0.102, 0.48)),
                             (0.86, 0.28, (0.002, 0.39, 0.76)), (0.54, 0.84, None)):
        ring = []
        for i, (x, z) in enumerate(outline):
            v = bm.verts.new(m @ Vector((x * width * scale, z * height * scale, thick * (lift - 0.54 * x * x))))
            ring.append(v)
            paint[v] = col or ((0.91, 1, 1) if i in (0, 7) else (0.001, 0.18, 0.53) if i % 2 else (0.003, 0.52, 0.95))
        rings.append(ring)
    # An off-centre ridge and two bright facets break up each face.
    peak = bm.verts.new(m @ Vector((-0.11 * width, 0.12 * height, thick)))
    paint[peak] = (0.002, 0.48, 0.77)
    bridge(bm, rings, cap=False)
    for i, a in enumerate(rings[-1]):
        b = rings[-1][i - 1]
        if i in (1, 6):
            v = bm.verts.new(a.co.lerp(b.co, 0.68).lerp(peak.co, 0.32) + Vector(normal) * 0.002)
            paint[v] = (0.96, 1, 1)
            for x, y in ((a, b), (b, peak), (peak, a)):
                bm.faces.new((x, y, v))
        else:
            bm.faces.new((a, b, peak))
    return k.part(name, bm, mat, colours=paint, label=label, group="Ice armour")


def build_armour(body, mats: dict) -> dict:
    bvh = k.body_bvh(body)
    out = {}
    ice = mats["M_Ice"]
    for s, side in ((1, "L"), (-1, "R")):
        label = f"{k.side(s)} armour"

        def plate(name, origin, d, size):
            return shield(name, sx(origin, s), sx(d, s), size, ice, label)

        out[f"upperarm.{side}"] = [
            plate("Shoulder", (0.315, -0.228, 0.613), (1, -0.44, 0.36), (0.214, 0.186, 0.1)),
            plate("Guard", (0.311, -0.225, 0.448), (1, -0.32, 0.16), (0.118, 0.107, 0.065))]
        out[f"forearm.{side}"] = [
            plate("Cuff", (0.216, -0.344, 0.238), (0.17, -1, 0.28), (0.125, 0.125, 0.052)),
            plate("Bracer", (0.303, -0.247, 0.229), (1, 0.18, 0.04), (0.114, 0.116, 0.052)),
            plate("Inner", (0.13, -0.249, 0.211), (-1, 0.14, 0), (0.089, 0.103, 0.037))]
        out[f"shin.{side}"] = [
            plate("Greave", (0.243, 0.311, 0.192), (1, 0.26, 0.05), (0.083, 0.107, 0.041))]
        for bone, root, d, length in (("forearm", (0.287, -0.222, 0.215), (0.34, 0.57, 1), 0.188),
                                      ("upperarm", (0.316, -0.127, 0.638), (0.43, 0.61, 1), 0.164)):
            shard = w.ice_shard(sx(root, s), sx(d, s), length, 0.046)
            paint = {v: (0.004, 0.16, 0.62) if v.co.z < root[2] + 0.08 else (0.68, 1, 1) for v in shard.verts}
            out[f"{bone}.{side}"].append(k.part("Shard", shard, ice, colours=paint, label=label, group="Ice armour"))
        for paw, at, size in (("frontpaw", PAWS[0], 1), ("hindpaw", PAWS[1], 0.76)):
            claws = []
            for j in (-1, 0, 1):
                p = sx(at, s) + Vector((s * j * 0.062 * size, 0, -0.009))
                root, _ = k.surface(bvh, p, (0, -1, 0))
                claw = k.claw(root + Vector((0, 0.011, 0)), sx((j * 0.19, -1, 0.1), s),
                              0.073 * size, 0.03 * size, curl=0.52, rings=4)
                paint = {v: (0.004, 0.11, 0.47) if v.co.y > root.y else
                         (0.54, 1, 1) if v.co.z > root.z + 0.01 else (0.004, 0.32, 0.78) for v in claw.verts}
                claws.append(k.part("Claw", claw, ice, colours=paint, label=f"{k.side(s)} claws", group="Claws"))
            out[f"{paw}.{side}"] = claws
    return out


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.24, 0.56), (0, 0.03, 0.56), (0, -0.2, 0.6), (0, -0.3, 0.7), (0, -0.42, 0.8), (0, -0.8, 0.78)]
EARS = [(f"ear.{side}", tuple(sx(EAR_ROOT, s)), tuple(sx(EAR_TIP, s)), "head") for s, side in ((1, "L"), (-1, "R"))]
JAW_BONE = [("jaw", (0, -0.5, 0.72), (0, -0.74, 0.64), "head")]
SPECS, LEGS = k.quadruped_bones(SPINE, FRONT, HIND, TAIL, EARS + JAW_BONE)
TAIL_BONES = k.tail_bones(SPECS)
GROUND = 0.04
FLOOR = 0.02


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 75


def idle_pose(t: float) -> tuple:
    """A growling breath, the head low and swaying, the jaw working, the tail swishing."""
    wv = 2 * math.pi * t
    b = math.sin(wv)
    rot = {
        "hips": (0, 1.5 * math.sin(wv + 0.4), 0),
        "spine": (1.5 * b, 0, 0),
        "chest": (-2.0 * b, -1.0 * math.sin(wv + 0.4), 0),
        "neck": (2.0 * math.sin(wv + 0.8), 0, 4.0 * math.sin(wv - 0.3)),
        "head": (-2.0 * math.sin(2 * wv + 1.2), 4.0 * math.sin(wv + 0.3), 5.0 * math.sin(wv)),
        "jaw": (4.0 * math.sin(2 * wv), 0, 0),
        "ear.L": (4 * math.sin(2 * wv - 0.5), 0, 0), "ear.R": (4 * math.sin(2 * wv - 0.7), 0, 0),
    }
    for i, bone in enumerate(TAIL_BONES, start=1):
        rot[bone] = (3.0 * math.sin(wv - 0.5 * i), 0, 12 * math.sin(wv - 0.6 * i))
    loc = {"hips": (0.004 * math.sin(wv + 0.4), 0, -0.006 * (1 - math.cos(2 * wv)) / 2)}
    return rot, loc, {}


ATTACK_FRAMES = 42
ATTACK_KEYS = [  # crouch back, lunge with a snapping bite, land past rest, settle
    (0, {}, {}, {}),
    (10, {"hips": (4, 0, 0), "spine": (3, 0, 0), "chest": (6, 0, 0), "neck": (-10, 0, 0), "head": (-6, 0, 0), "jaw": (12, 0, 0),
          "ear.L": (-15, 0, 0), "ear.R": (-15, 0, 0)},
     {"hips": (0, 0.02, -0.035)}, {}),
    (15, {"hips": (-4, 0, 0), "chest": (-8, 0, 0), "neck": (14, 0, 0), "head": (8, 0, 0), "jaw": (20, 0, 0),
          "upperarm.L": (-20, 0, 0), "upperarm.R": (-16, 0, 0), "ear.L": (-25, 0, 0), "ear.R": (-25, 0, 0)},
     {"hips": (0, -0.022, -0.012)}, {}),
    (18, {"hips": (-2, 0, 0), "chest": (-4, 0, 0), "neck": (16, 0, 0), "head": (12, 0, 0), "jaw": (-8, 0, 0),
          "upperarm.L": (-14, 0, 0), "upperarm.R": (-12, 0, 0), "ear.L": (-20, 0, 0), "ear.R": (-20, 0, 0)},
     {"hips": (0, -0.028, -0.022)}, {}),
    (23, {"chest": (5, 0, 0), "neck": (4, 0, 0), "head": (-4, 0, 0), "jaw": (4, 0, 0)}, {"hips": (0, -0.018, -0.028)}, {}),
    (31, {"chest": (-1, 0, 0), "neck": (-1, 0, 0), "head": (1, 0, 0)}, {"hips": (0, -0.005, -0.008)}, {}),
    (42, {}, {}, {}),
]
TAIL_FOLLOW = {"tail.1": (2.0, -1.4, 0.0), "tail.2": (3.5, -1.2, 0.0), "tail.3": (5.0, -1.0, 0.0), "tail.4": (6.5, -0.8, 0.0)}


def attack_pose(t: float) -> tuple:
    frame = t * ATTACK_FRAMES
    rot, loc, scale = k.keyed(ATTACK_KEYS, frame)
    return k.follow(rot, ATTACK_KEYS, frame, "hips", TAIL_FOLLOW), loc, scale


HIT_FRAMES = 21
HIT_KEYS = [
    (0, {}, {}, {}),
    (3, {"chest": (1, 0, 3), "neck": (-14, 0, 8), "head": (-14, 0, -10), "jaw": (10, 0, 0), "ear.L": (28, 0, 0), "ear.R": (28, 0, 0)},
     {"hips": (0, 0.012, -0.02)}, {}),
    (8, {"chest": (1, 0, 1), "neck": (-6, 0, 3), "head": (-4, 0, -3), "ear.L": (-8, 0, 0), "ear.R": (-8, 0, 0)}, {"hips": (0, 0.008, -0.015)}, {}),
    (13, {"neck": (3, 0, 0), "head": (2, 0, 0), "ear.L": (4, 0, 0), "ear.R": (4, 0, 0)}, {"hips": (0, 0.002, 0)}, {}),
    (21, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    frame = t * HIT_FRAMES
    rot, loc, scale = k.keyed(HIT_KEYS, frame)
    return k.follow(rot, HIT_KEYS, frame, "hips", TAIL_FOLLOW), loc, scale


WALK_FRAMES = 24


def walk_pose(t: float) -> tuple:
    """A prowling trot on the spot, the head held low and steady."""
    rot, loc, scale = k.quad_walk(t, swing=20, fold=32, bob=0.012, sink=0.014, tail=TAIL_BONES, tail_swing=12, roll=3)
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
    body = k.soft_body("Frostfang", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.75, ao=0.5, top=0.06, rich=0.42, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.52)
    face = build_face(body, mats)
    armour = build_armour(body, mats)
    locks = build_locks(mats)
    rig = k.build_rig("Frostfang", SPECS)
    k.skin_body(body, rig)
    bind_face(body)
    teeth = [p for p in face if p.name.startswith("BottomTooth")]
    head = [p for p in face if p not in teeth]
    k.attach_parts(body, {"head": head, "jaw": teeth, "skin": locks, **armour})
    # Sweep the brush out from behind the mane, retaining the original four tail pivots.
    for ob in [body] + locks:
        for v in ob.data.vertices:
            _, y, z = v.co
            bend = k.smoothstep(0.335, 0.56, y) * k.smoothstep(0.46, 0.74, z)
            v.co.x += 0.16 * bend
            v.co.y += 0.041 * bend
    clips(rig, body)
    k.finish(TITAN_ID, a, body, rig, face + locks + [p for ps in armour.values() for p in ps])


main()
