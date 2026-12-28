"""Builds Diamondknite (the crystal-spiked knight with a sword and a shield) in headless Blender and
exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_diamondknite.py -- \
      --out assets/titans/diamondknite.glb --blend-dir <scratch folder> [--overrides knobs.json] [--parts-out diamondknite.parts.json]
The .blend is also saved as <blend-dir>/diamondknite.blend, to open and look over in Blender.
The shared steps are in titan_kit.py; the recipe is docs/titan-bar.md.

From the card: a turquoise dragon with a mint chevron belly, big clawed feet, overlapping
black crystals with ruby points, and a heavy hooked tail. Two upright lights and a small smile
under the gold brow. Webbed scarlet fins, blue crest, stepped ice sword and spiral buckler.
Idle breathes, attack winds up and slashes with a trailing tail, hit rocks back, walk waddles.

Front faces -Y in Blender (+Z in Godot), feet on z = 0, about 1.8 m to the crest. Card-left (the
shield) is -X, card-right (the sword and the tail curl) is +X.
"""

import math
import os
import sys

import bmesh
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)

TITAN_ID = "diamondknite"
## Shape knobs (titan_kit, "Shape knobs"): each default is the number the committed model is built with;
## only a rebuild with --overrides looks different.
KNOBS = [
    k.knob("belly_size", "Belly size", "Belly", 1.0, 0.9, 1.12, "x"),
    k.knob("tail_length", "Tail length", "Tail", 1.0, 0.8, 1.2, "x"),
    k.knob("back_spike_length", "Back spike length", "Back spikes", 1.0, 0.6, 1.4, "x"),
    k.knob("helmet_spike_length", "Helmet spike length", "Helmet spikes", 0.15, 0.08, 0.22, "m"),
    k.knob("crest_height", "Crest height", "Crest", 0.16, 0.10, 0.24, "m"),
    k.knob("sword_length", "Sword length", "Sword", 0.9, 0.65, 1.1, "m"),
]
K = k.knob_values(TITAN_ID, KNOBS)

# ---- palette (linear RGB), picked from the card art: name: (colour, roughness, metallic, emission)
PALETTE = {
    "M_Chin": ((0.12, 0.44, 0.37), 0.73, 0.0, 0.0),
    "M_Helmet": ((0.014, 0.225, 0.26), 0.39, 0.12, 0.0),
    "M_Ink": ((0.003, 0.005, 0.016), 0.75, 0.0, 0.0),
    "M_Visor": ((0.009, 0.049, 0.090), 0.48, 0.1, 0.0),
    "M_Eye": ((0.065, 0.92, 1.0), 0.45, 0.0, 1.4),
    "M_Halo": ((0.001, 0.22, 0.30), 0.45, 0.0, 0.45),
    "M_Gold": ((0.80, 0.37, 0.016), 0.36, 0.10, 0.05),
    "M_Spike": ((0.013, 0.016, 0.032), 0.45, 0.06, 0.0),
    "M_Fin": ((0.42, 0.0003, 0.005), 0.65, 0.0, 0.0),
    "M_Crest": ((0.009, 0.078, 0.51), 0.33, 0.08, 0.08),
    "M_Blade": ((1, 1, 1), 0.36, 0.0, 0.0),
    "M_Jewel": ((0.001, 0.28, 0.36), 0.32, 0.0, 0.14),
    "M_Shield": ((0.009, 0.091, 0.61), 0.41, 0.05, 0.0),
    "M_Steel": ((0.37, 0.47, 0.61), 0.38, 0.15, 0.0),
    "M_Glow": ((0.20, 0.57, 1.0), 0.4, 0.0, 0.48),
    "M_Gem": ((0.39, 0.001, 0.007), 0.34, 0.0, 0.08),
}
BODY_TEAL = Vector((0.0002, 0.16, 0.171))
BODY_BACK = Vector((0.0004, 0.021, 0.041))
BELLY = (0.174, 0.515, 0.349)

# ---- key positions (metres) -----------------------------------------------------------------
HEAD_C = Vector((0.0, -0.106, 1.36))  # helmet centre
HEAD_R = Vector((0.29, 0.265, 0.256))  # helmet half-sizes
SHOULDER = (0.31, 0.0, 1.0)
ELBOW = (0.50, 0.04, 0.77)  # set back from the shoulder-hand line, so the arm bends
HAND_L = Vector((0.57, -0.16, 0.56))  # sword hand (+X, card-right)
HAND_R = Vector((-0.57, -0.16, 0.56))  # shield hand (-X, card-left)
TAIL = [  # tail centre line from the rump to the tip, with blob radius
    ((0.0, 0.26, 0.48), 0.20), ((0.06, 0.42, 0.40), 0.17), ((0.18, 0.56, 0.38), 0.15),
    ((0.34, 0.64, 0.42), 0.13), ((0.50, 0.66, 0.52), 0.11), ((0.62, 0.62, 0.68), 0.095),
    ((0.68, 0.56, 0.86), 0.08), ((0.68, 0.50, 1.02), 0.065), ((0.62, 0.46, 1.14), 0.05),
]
TAIL = [(k.stretched(TAIL[0][0], p, K["tail_length"]), r) for p, r in TAIL]  # the knob stretches it from its root
# Give the curl room beyond the sword arm. Keep the original eight bone pivots.
CURL = [((x + dx * K["tail_length"], y, z + dz * K["tail_length"]), width)
        for ((x, y, z), _), (dx, dz, width) in zip(TAIL, [
            (0, 0, 0.20), (0, 0, 0.19), (0.03, 0, 0.183), (0.09, 0, 0.17),
            (0.15, 0, 0.157), (0.20, 0.015, 0.137), (0.24, 0.05, 0.108),
            (0.25, 0.09, 0.085), (0.25, 0.11, 0.062)])]
TRI_BUDGET_BODY = 10000
VOXEL = 0.01
## Rounds of volume-keeping smoothing on the sculpt (titan_kit.remesh_and_sole).
RELAX = 14


def side_pt(p: tuple, s: int) -> Vector:
    return Vector((p[0] * s, p[1], p[2]))


def hand(s: int) -> Vector:
    return HAND_L if s > 0 else HAND_R


def finger_tips(s: int) -> list:
    """Where the three fingers of a hand end (curled forward and down round the grip)."""
    h = hand(s)
    return [h + Vector((dx * s, -0.085, -0.035 + dz)) for dx, dz in ((0.055, -0.023), (0.0, 0.0), (-0.055, 0.029))]


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    """(centre, half-sizes) of every blob in the body sculpt."""
    belly = K["belly_size"]
    blobs: list = k.labelled("Belly", [((0, -0.01, 0.61), (0.344 * belly, 0.293 * belly, 0.328))])
    blobs += [((0, 0.12, 0.56), (0.31, 0.27, 0.25))]  # rump
    blobs += k.labelled("Chest", [((0, 0.0, 0.92), (0.274, 0.213, 0.247))])
    blobs += k.labelled("Neck", [((0, 0.02, 1.10), (0.195, 0.181, 0.162))])
    blobs += k.labelled("Jaw", [((0, -0.13, 1.16), (0.16, 0.12, 0.08))])  # under the helmet
    for s in (1, -1):
        h = hand(s)
        leg, arm, hand_part = f"{k.side(s)} leg", f"{k.side(s)} arm", f"{k.side(s)} hand"
        blobs += k.labelled(leg, [((0.276 * s, -0.05, 0.40), (0.171, 0.192, 0.207))], "Legs")  # thigh
        blobs += k.labelled(leg, [((0.27 * s, -0.04, 0.19), (0.12, 0.12, 0.13))], "Legs")  # shin
        blobs += k.labelled(f"{k.side(s)} foot", [((0.28 * s, -0.10, 0.055), (0.149, 0.19, 0.087))], "Feet")
        blobs += k.labelled(arm, [(tuple(side_pt(SHOULDER, s)), (0.134, 0.136, 0.13))], "Arms")  # chunky shoulder
        blobs += k.labelled(arm, [(tuple(side_pt((0.51, 0.07, 0.78), s)), (0.085, 0.08, 0.08))], "Arms")  # elbow knob
        blobs += k.labelled(hand_part, [(tuple(h + Vector((0, -0.01, 0.0))), (0.098, 0.094, 0.085))], "Hands")  # palm
        blobs += k.labelled(arm, k.chain(side_pt(SHOULDER, s), side_pt(ELBOW, s), 0.116, 0.094, 4), "Arms")
        blobs += k.labelled(arm, k.chain(side_pt(ELBOW, s), h + Vector((0, 0.02, 0.05)), 0.117, 0.096, 3), "Arms")  # forearm, thick at the wrist
        for tip in finger_tips(s):
            blobs += k.labelled(hand_part, k.chain(h + (tip - h) * 0.35, tip, 0.04, 0.032, 2), "Hands")
    blobs += k.labelled("Tail", k.path_chain(CURL))
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    """Bright turquoise high on the limbs, petrol blue in the shade and along the spine."""
    shade = 0.58 * k.smoothstep(-0.55, 0.78, n.y) + 0.42 * k.smoothstep(0.45, -0.64, n.z)
    # Cool the flanks between belly and arms, and the high ridge beneath the armor.
    flank = k.smoothstep(0.135, 0.29, abs(co.x)) * k.smoothstep(0.44, 0.31, abs(co.x))
    shade += (1 - shade) * 0.71 * flank * k.smoothstep(0.47, 0.74, co.z)
    ridge = 0.06 + 0.89 * k.smoothstep(-0.45, 0.74, n.z)
    shade += (ridge - shade) * k.smoothstep(0.21, 0.38, co.y)
    return tuple(BODY_TEAL.lerp(BODY_BACK, shade))


def masks(co: Vector, n: Vector) -> tuple:
    x, y, z = co
    f = (x / 0.245) ** 2 + ((z - 0.744) / 0.426) ** 2
    front = k.smoothstep(-0.063, -0.164, y)
    belly = k.smoothstep(1.23, 0.77, f) * front
    # Leave a smooth patch on each limb and a lighter underside on the curl.
    scales = 0.43 + 0.57 * max(k.smoothstep(-0.85, 0.2, n.y), k.smoothstep(0.12, 0.8, n.z))
    tail = k.smoothstep(0.32, 0.52, y) * k.smoothstep(-0.25, -0.88, n.z)
    return belly, scales, tail


def shade(sh: k.Shader) -> None:
    sh.region(0, BELLY, line_dark=0.48, line_width=0.09)
    belly = sh.edge(0)
    skin = sh.math("SUBTRACT", 1.0, belly)
    sh.tint(sh.masks[2], (0.074, 0.233, 0.245))
    sh.scales(sh.math("MULTIPLY", skin, sh.masks[1]), size=0.053, dark=0.29,
              depth=0.00165, jitter=0.23, groove=0.105, stretch=(1, 1, 1.25))
    sh.tint(sh.math("MULTIPLY", belly, sh.ramp(sh.comp(2), 0.41, 0.78, 1, 0)), (0.033, 0.151, 0.175), 0.86)
    # A soft highlight across the middle of each breast plate.
    across = sh.ramp(sh.math("ABSOLUTE", sh.comp(0)), 0.045, 0.23, 0.0, 1.0)
    sh.tint(sh.math("MULTIPLY", belly, across), (0.004, 0.13, 0.15), 0.62)
    sh.chevrons(belly, spacing=0.145, slope=0.8, dark=0.45, depth=0.002, z0=0.46, line=0.056)
    sh.noise(1.0, size=0.27, amount=0.09)
    sh.noise(1.0, size=0.046, amount=0.045)


# ---- 3. spikes, gems and claws placed on the skin --------------------------------------------
def spike_specs() -> list:
    """(inside point, out direction, length, radius, part) for every dark crystal spike."""
    specs = []
    back = K["back_spike_length"]
    spine = [((0, 0.02, 1.04), 0.22), ((0, 0.06, 0.92), 0.21), ((0, 0.10, 0.80), 0.2),
             ((0, 0.14, 0.68), 0.18), ((0, 0.18, 0.57), 0.15)]
    for s in (1, -1):
        arm, leg = f"{k.side(s)} arm spikes", f"{k.side(s)} leg spikes"
        for i, (p, ln) in enumerate(spine):
            ln *= back
            specs.append((Vector(p), Vector((0.95 * s, 0.45, 0.3)), ln, 0.06, "Back spikes"))  # outer back row
            if i % 2 == 0:
                specs.append((Vector(p), Vector((0.3 * s, 0.7, 0.75)), ln * 0.8, 0.05, "Back spikes"))  # inner back row, tilted up
        specs.append((side_pt(SHOULDER, s), Vector((0.6 * s, 0.3, 0.75)), 0.22, 0.075, arm))  # shoulder
        specs.append((side_pt(SHOULDER, s), Vector((0.9 * s, 0.5, 0.2)), 0.16, 0.06, arm))
        specs.append((side_pt(SHOULDER, s).lerp(side_pt(ELBOW, s), 0.6), Vector((1.0 * s, 0.5, 0.25)), 0.13, 0.045, arm))
        for t in (0.3, 0.65):
            specs.append((side_pt(ELBOW, s).lerp(hand(s), t), Vector((1.0 * s, 0.6, 0.1)), 0.11, 0.04, arm))  # forearm
        for z in (0.33, 0.5):
            specs.append((Vector((0.24 * s, 0.0, z)), Vector((1.0 * s, 0.35, 0.15)), 0.13, 0.05, leg))  # thigh
        for z in (0.14, 0.24):
            specs.append((Vector((0.27 * s, -0.02, z)), Vector((0.8 * s, 0.7, 0.0)), 0.1, 0.04, leg))  # shin
        # Swept plates overlap across the collar and down the shin.
        for x, z, size in [(0.21, 1.01, 0.149), (0.306, 0.975, 0.121), (0.374, 0.942, 0.094)]:
            specs.append((Vector((s * x, 0, z)), Vector((0.22 * s, -1, 0.38)), size, 0.053, arm))
        for j in range(3):
            specs.append((Vector((0.27 * s, -0.04, 0.145 + 0.057 * j)),
                          Vector((s * (0.45 - j * 0.22), -1, 0.04)), 0.108, 0.049, leg))
    for i in range(2, len(CURL) - 1):
        tan = (Vector(CURL[i + 1][0]) - Vector(CURL[i - 1][0])).normalized()
        for side in (Vector((-tan.z, -0.42, tan.x)), Vector((tan.z, 0.6, -tan.x))):
            specs.append((Vector(CURL[i][0]), side, 0.177 - 0.009 * i, 0.063 - 0.004 * i, "Tail spikes"))
    return specs


def sweep(path, radii, normal, sides=7, closed=False):
    """Keep one axis fixed through vertical turns so the rings never twist."""
    bm = bmesh.new()
    rows = []
    for i, pt in enumerate(path):
        a = path[i - 1] if i or closed else pt
        b = path[(i + 1) % len(path)] if closed or i + 1 < len(path) else pt
        u = normal.cross(b - a).normalized()
        v = (b - a).cross(u).normalized()
        rows.append([bm.verts.new(pt + radii[i] * (u * math.cos(t) + v * math.sin(t)))
                     for t in (math.tau * j / sides for j in range(sides))])
    if closed:
        rows.append(rows[0])
    else:
        bm.faces.new(rows[0])
        bm.faces.new(rows[-1][::-1])
    for a, b in zip(rows, rows[1:]):
        for i in range(sides):
            bm.faces.new((a[i-1], a[i], b[i], b[i-1]))
    return bm


def tail_hook():
    """A tapering dark sickle curling back over the last tail joint."""
    end = Vector(CURL[-1][0])
    arc = [(0.036, -0.046, 0.066), (0, 0, 0.078), (-0.06, 0.031, 0.069),
           (-0.132, 0.032, 0.054), (-0.194, 0.001, 0.043), (-0.227, -0.049, 0.032),
           (-0.224, -0.098, 0.019), (-0.19, -0.128, 0.003)]
    path = [end + Vector((x, 0.25 * x, z)) for x, z, _ in arc]
    return sweep(path, [r for _, _, r in arc], Vector((-0.25, 1, 0)), 9)


def build_skin_parts(body, mats: dict) -> list:
    bvh = k.body_bvh(body)
    parts = []
    for i, (inside, out, length, radius, label) in enumerate(spike_specs()):
        loc, nrm = k.surface(bvh, inside, out)
        d = (nrm * 0.6 + out.normalized()).normalized()
        if out.y < -0.9:
            d = Vector((0.52 if inside.x > 0 else -0.52, -0.16, 1)).normalized()
        elif label == "Tail spikes":
            d = (d + Vector((0.45, 0, 0.68))).normalized()
        group = "Back spikes" if label == "Back spikes" else "Tail spikes" if label == "Tail spikes" else \
            "Arm spikes" if "arm" in label else "Leg spikes"
        parts.append(k.part(f"Spike{i}", k.shard(loc - d * 0.025, d, length + 0.025, radius), mats["M_Spike"], label=label, group=group))
        if out.y < -0.9 and inside.z > 1:
            parts.append(k.part(f"CollarRuby{i}", k.shard(loc + Vector((0, -0.042, 0.034)), d, 0.092, 0.025),
                                mats["M_Gem"], label="Gems"))
    for i in (4, 5, 7):
        loc, _ = k.surface(bvh, CURL[i][0], (-0.55, -1, 0.4))
        d = Vector((0.18, -0.24, 1))
        parts.append(k.part(f"TailRuby{i}", k.shard(loc - d * 0.026, d, 0.137, 0.028), mats["M_Gem"], label="Gems"))
    parts.append(k.part("Hook", tail_hook(), mats["M_Spike"], label="Tail spikes"))
    for s in (1, -1):  # three toe claws per foot
        foot = Vector((0.28 * s, -0.10, 0.067))
        for j, dx in enumerate((-0.56, 0.0, 0.56)):
            loc, nrm = k.surface(bvh, foot, Vector((dx, -1.0, -0.05)))
            d = Vector((dx * 0.8, -1.0, -0.02)).normalized()
            parts.append(k.part(f"Toe{s}_{j}", k.claw(loc - d * 0.035, d, 0.125, 0.055, 0.34, rings=5), mats["M_Spike"], label=f"{k.side(s)} toe claws",
                                group="Claws"))
    return parts


def build_hand_claws(body, mats: dict) -> dict:
    """Three claws at the sword hand's finger tips (they ride its hand bone). The shield hand has
    none: they would poke through the shield's back."""
    bvh = k.body_bvh(body)
    out = {}
    for s in (1,):
        h = hand(s)
        parts = []
        for j, tip in enumerate(finger_tips(s)):
            d = Vector(((tip.x - h.x) * 4, -1, -0.24)).normalized()
            loc, _ = k.surface(bvh, h + (tip - h) * 0.84, d)
            parts.append(k.part(f"HandClaw{s}_{j}", k.claw(loc - d * 0.024, d, 0.112, 0.038, 0.68, rings=5), mats["M_Spike"],
                                label=f"{k.side(s)} hand claws", group="Claws"))
        out["hand.L" if s > 0 else "hand.R"] = parts
    return out


# ---- 4. helmet, sword, shield ----------------------------------------------------------------
def on_helmet(theta: float, phi: float, scale: float) -> Vector:
    """A point on the helmet: theta degrees round from the front (+ towards +X), phi up from the middle."""
    t, p = math.radians(theta), math.radians(phi)
    return HEAD_C + Vector((HEAD_R.x * math.cos(p) * math.sin(t), -HEAD_R.y * math.cos(p) * math.cos(t),
                            HEAD_R.z * math.sin(p))) * scale


def band(th: tuple, ph: tuple, s_out: float, s_in: float, steps: tuple, wrap: bool = False) -> bmesh.types.BMesh:
    """A curved slab lying on the helmet (visor, gold band, ridge): a closed solid between two shells."""
    bm = bmesh.new()
    nt, nph = steps
    cols = nt if wrap else nt + 1
    shells = []
    for s in (s_out, s_in):
        grid = [[bm.verts.new(on_helmet(th[0] + (th[1] - th[0]) * i / nt, ph[0] + (ph[1] - ph[0]) * j / nph, s))
                 for j in range(nph + 1)] for i in range(cols)]
        shells.append(grid)
    o, n = shells
    for i in range(nt):
        a = (i + 1) % cols
        for j in range(nph):
            bm.faces.new((o[i][j], o[a][j], o[a][j + 1], o[i][j + 1]))
            bm.faces.new((n[i][j + 1], n[a][j + 1], n[a][j], n[i][j]))
        bm.faces.new((o[i][0], n[i][0], n[a][0], o[a][0]))
        bm.faces.new((o[a][nph], n[a][nph], n[i][nph], o[i][nph]))
    if not wrap:
        for i in (0, nt):
            for j in range(nph):
                bm.faces.new((o[i][j], o[i][j + 1], n[i][j + 1], n[i][j]))
    return bm


def frill(s: int, mat):
    """Three swept points, joined by dark folds in a scarlet membrane."""
    root = HEAD_C + Vector((0.213 * s, 0.003, -0.024))
    points = [(0.019, 0.186), (0.097, 0.189), (0.235, 0.302), (0.21, 0.186),
              (0.219, 0.115), (0.275, 0.091), (0.34, 0.109), (0.267, 0.012),
              (0.238, -0.046), (0.247, -0.091), (0.299, -0.177), (0.15, -0.133), (0.016, -0.15)]
    rim = [root + Vector((s * x, 0.52 * x + 0.029 * math.sin(i * 1.5), z))
           for i, (x, z) in enumerate(points)]
    bm = k.wing_skin(root, rim, Vector((-0.5 * s, 1, 0)), 0.067, rings=5, billow=0.08)
    paint = {}
    for v in bm.verts:
        delta = v.co - root
        light = k.smoothstep(0.03, 0.28, abs(delta.x))
        fold = math.cos(10 * math.atan2(delta.z, abs(delta.x)))
        paint[v] = (0.31 + light * 0.58 + fold * 0.11, 1, 1)
    return k.part(f"Frill{s}", bm, mat, colours=paint, label=f"{k.side(s)} helmet fin", group="Helmet fins")


def build_helmet(mats: dict) -> list:
    helm = {"label": "Helmet", "smooth": True}
    shell = k.ellipsoid(HEAD_C, HEAD_R, (40, 24))
    paint = {}
    for v in shell.verts:
        x, y, _ = v.co - HEAD_C
        light = 0.39 + 0.61 * k.smoothstep(0.17, -0.25, x + y * 0.52)
        paint[v] = (light, light, light)
    parts = [k.part("Helmet", shell, mats["M_Helmet"], colours=paint, **helm)]
    # Mint chin peeking out under the visor. Both ends tuck under cheek guards.
    parts.append(k.part("Jaw", band((-45, 45), (-68, -9), 1.021, 0.91, (24, 9)), mats["M_Chin"], **helm))
    for name, angle, lo, hi, scale, colour, steps in [
        ("Socket", 57, -10, 14, 1.047, "Ink", 4),
        ("Visor", 54, -8.3, 12.8, 1.065, "Visor", 5),
        ("Brow", 180, 11, 21, 1.071, "Ink", 2),
        ("GoldBand", 180, 12.6, 19.5, 1.083, "Gold", 2),
        ("Seam", 1, 19, 89, 1.014, "Ink", 9),
    ]:
        bm = band((-angle, angle), (lo, hi), scale, 0.94, (48 if angle == 180 else 2 if angle == 1 else 26, steps), wrap=angle == 180)
        parts.append(k.part(name, bm, mats["M_" + colour], **helm))

    def oval(name, th, ph, scale, size, colour, **tags):
        rot = Matrix.Rotation(math.radians(th), 3, "Z") @ Matrix.Rotation(math.radians(-ph), 3, "X")
        bm = k.ellipsoid(on_helmet(th, ph, scale), Vector(size), (16, 8), rot)
        parts.append(k.part(name, bm, mats["M_" + colour], smooth=True, **tags))

    oval("Slot", 0, 2, 1.065, (0.027, 0.009, 0.052), "Ink", label="Helmet")
    for s in (1, -1):
        eye = {"label": f"{k.side(s)} eye", "group": "Eyes"}
        oval(f"Socket{s}", 23 * s, 2, 1.068, (0.036, 0.012, 0.052), "Ink", **eye)
        oval(f"Halo{s}", 23 * s, 2, 1.091, (0.027, 0.013, 0.046), "Halo", **eye)
        oval(f"Eye{s}", 23 * s, 2, 1.125, (0.014, 0.012, 0.031), "Eye", **eye)
        parts.append(frill(s, mats["M_Fin"]))
        edge = [on_helmet(s * t, ph, 1.022) for t, ph in [(60, 14), (60, 3), (57, -8), (52, -15), (51, -25), (56, -37)]]
        parts.append(k.part(f"Cheek{s}", sweep(edge, [0.011] * len(edge), Vector((s, -1, 0))), mats["M_Ink"], **helm))
        for j, (theta, phi, depth) in enumerate(((42, -2, 1.07), (48, -18, 1.01), (25, 32, 1.0))):
            parts.append(k.part(f"Stud{s}_{j}", k.ellipsoid(on_helmet(theta * s, phi, depth), Vector((0.012,) * 3), (8, 5)),
                                mats["M_Gold"], **helm))
        for i, (th, ph) in enumerate(((144, 60), (116, 44), (160, 26))):
            base = on_helmet(th * s, ph, 0.93)
            d = (base - HEAD_C).normalized() + Vector((0, 0.44, 0.25))
            bm = k.shard(base, d, K["helmet_spike_length"], 0.042)
            parts.append(k.part(f"HelmSpike{s}_{i}", bm, mats["M_Spike"], label="Helmet spikes"))
    for j in (-1, 0, 1):
        th = 24 * j
        n = (on_helmet(th, 16, 1) - HEAD_C).normalized()
        r = 0.036 if not j else 0.024
        for depth, size, colour in [(1.093, r + 0.008, "Ink"), (1.115, r, "Gem" if j else "Crest")]:
            bm = k.gem(on_helmet(th, 16, depth), Vector((size, size, 0.019)), n)
            parts.append(k.part(f"Band{colour}{j}", bm, mats["M_" + colour], label="Helmet"))
    smile = [on_helmet(t, -19 + 5 * (t / 22) ** 4, 1.026) for t in range(-22, 23, 2)]
    parts.append(k.part("Smile", k.tube(smile, 0.0046, 7), mats["M_Ink"], smooth=True, label="Mouth"))
    crest = K["crest_height"]
    base = on_helmet(0, 90, 0.84)
    parts.append(k.part("Crest", k.shard(base, Vector((0.29, 0.46, 1)), 2 * crest, 0.069, curl=0.08, sides=5),
                        mats["M_Crest"], label="Crest"))
    return parts


def build_sword(mats: dict) -> list:
    axis = Vector((0.49, -0.24, 0.86)).normalized()
    m = k.frame_to(axis, HAND_L + Vector((0, -0.052, 0)), Vector((0, -1, 0)))
    normal = m.to_3x3().col[1]
    length = K["sword_length"]
    bm = bmesh.new()
    paint = {}
    # Twin steps on the cutting edges. A pale bevel runs along the lit side,
    # with a narrow bright ridge between the two blue faces.
    section = [(-1, 0, (0.73, 0.99, 1)), (-0.79, 0.37, (0.38, 0.86, 1)),
               (-0.76, 0.41, (0.033, 0.43, 0.58)), (-0.09, 0.97, (0.015, 0.32, 0.49)),
               (0, 1, (0.55, 0.94, 1)), (0.09, 0.97, (0.36, 0.91, 1.0)),
               (1, 0, (0.085, 0.46, 0.66)), (0, -1, (0.11, 0.52, 0.67))]
    rows = []
    for t, width in [(0, 0.074), (0.31, 0.074), (0.35, 0.062), (0.63, 0.062),
                     (0.67, 0.051), (0.88, 0.051), (1, 0.002)]:
        row = []
        for x, y, colour in section:
            v = bm.verts.new(m @ Vector((width * x, width * y * 0.43, 0.133 + t * length)))
            paint[v] = tuple(c * (0.84 + t * 0.16) for c in colour)
            row.append(v)
        rows.append(row)
    for a, b in zip(rows, rows[1:]):
        for i in range(len(section)):
            bm.faces.new((a[i-1], a[i], b[i], b[i-1]))
    bm.faces.new(rows[0])
    bm.faces.new(rows[-1][::-1])
    bar = [m @ Vector((0.144 * i / 4, 0, 0.142 - 0.024 * (i / 4) ** 2)) for i in range(-4, 5)]
    guard = sweep(bar, [0.009, 0.023, 0.026, 0.029, 0.031, 0.029, 0.026, 0.023, 0.009], normal, 8)
    grip = bmesh.new()
    bmesh.ops.create_cone(grip, cap_ends=True, segments=10, radius1=0.022, radius2=0.027, depth=0.32)
    bmesh.ops.transform(grip, matrix=m @ Matrix.Translation((0, 0, -0.02)), verts=grip.verts)
    sword = {"label": "Sword"}
    parts = [
        k.part("Blade", bm, mats["M_Blade"], colours=paint, **sword),
        k.part("Guard", guard, mats["M_Gold"], smooth=True, **sword),
        k.part("Grip", grip, mats["M_Ink"], smooth=True, **sword),
        k.part("Pommel", k.ellipsoid(m @ Vector((0, 0, -0.18)), Vector((0.035,) * 3), (10, 6)), mats["M_Gold"], **sword),
    ]
    for i, (z, mat) in enumerate(((0.143, "Crest"), (0.133 + 0.22 * length, "Jewel"))):
        for depth, w, colour in [(0.031, 0.034, "Ink"), (0.038, 0.025, mat)]:
            gem = k.gem(Vector(), Vector((w, w * 1.42, 0.017)))
            # The gem's local -Y points out from the blade.
            for v in gem.verts:
                v.co = m @ Vector((v.co.x, depth - v.co.y, z + v.co.z))
            parts.append(k.part(f"Blade{colour}{i}", gem, mats["M_" + colour], **sword))
    return parts


## How far in front of the card-left hand's middle the shield's middle is: its back clears the
## fist and fingers, and a grip runs from inside the fist to the shield's back.
SHIELD_OUT = 0.155


def build_shield(mats: dict) -> list:
    """The round shield held by a grip in the card-left fist (it rides the hand bone): the grip
    starts inside the fist and ends inside the shield, so the shield never floats."""
    normal = Vector((-0.275, -0.96, 0.055)).normalized()
    centre = HAND_R + normal * SHIELD_OUT
    m = k.frame_to(normal, centre)
    boss = bmesh.new()
    bmesh.ops.create_cone(boss, cap_ends=True, segments=10, radius1=0.04, radius2=0.032, depth=SHIELD_OUT)
    bmesh.ops.transform(boss, matrix=k.frame_to(normal, HAND_R + normal * (SHIELD_OUT / 2)), verts=boss.verts)
    radius = 0.225
    disk = bmesh.new()
    bmesh.ops.create_cone(disk, cap_ends=True, cap_tris=True, segments=48, radius1=radius, radius2=radius, depth=0.05)
    bmesh.ops.transform(disk, matrix=m, verts=disk.verts)
    paint = {}
    for v in disk.verts:
        local = m.inverted() @ v.co
        light = 0.33 + 0.67 * k.smoothstep(-0.23, 0.175, local.y - 0.35 * local.x)
        paint[v] = (light, light, light)
    rim = [m @ Vector((radius * math.cos(a), radius * math.sin(a), 0.008))
           for a in (math.tau * i / 48 for i in range(48))]
    spiral = []
    for i in range(44):
        a = 2.76 * math.pi * i / 43
        r = 0.023 + 0.15 * i / 43
        spiral.append(m @ Vector((r * math.cos(a), r * math.sin(a), 0.027)))
    shield = {"label": "Shield"}
    rivets = [k.part(f"ShieldRivet{i}", k.ellipsoid(m @ Vector((radius * math.cos(a), radius * math.sin(a), 0.028)),
                                                  Vector((0.011,) * 3), (7, 4)), mats["M_Visor"], smooth=True, **shield)
              for i, a in enumerate(math.tau * (j + 0.5) / 8 for j in range(8))]
    return [
        k.part("Shield", disk, mats["M_Shield"], colours=paint, **shield),
        k.part("ShieldBoss", boss, mats["M_Steel"], smooth=True, **shield),
        k.part("ShieldRim", sweep(rim, [0.024] * 48, normal, 8, closed=True), mats["M_Steel"], smooth=True, **shield),
        k.part("ShieldSpiral", sweep(spiral, [0.009] * 44, normal, 6), mats["M_Glow"], smooth=True, **shield),
        k.part("Setting", k.gem(centre + 0.037 * normal, Vector((0.042, 0.054, 0.021)), normal), mats["M_Ink"], **shield),
        k.part("ShieldGem", k.gem(centre + 0.047 * normal, Vector((0.031, 0.041, 0.019)), normal), mats["M_Jewel"], **shield),
    ] + rivets


# ---- 5. skeleton -----------------------------------------------------------------------------
def bone_specs() -> list:
    """(name, head, tail, parent) of every bone. .L is +X (the sword side)."""
    specs = [
        ("root", (0, 0, 0), (0, 0.25, 0), None),
        ("hips", (0, 0.04, 0.50), (0, 0.02, 0.75), "root"),
        ("spine", (0, 0.02, 0.75), (0, 0.01, 0.95), "hips"),
        ("chest", (0, 0.01, 0.95), (0, 0.01, 1.08), "spine"),
        ("neck", (0, 0.01, 1.08), (0, 0.0, 1.17), "chest"),
        ("head", (0, 0.0, 1.17), (0, 0.0, 1.50), "neck"),
    ]
    for s, side in ((1, "L"), (-1, "R")):
        h = hand(s)
        wrist = side_pt(ELBOW, s).lerp(h, 0.75)
        specs += [
            (f"upperarm.{side}", tuple(side_pt((0.26, 0.0, 1.0), s)), tuple(side_pt(ELBOW, s)), "chest"),
            (f"forearm.{side}", tuple(side_pt(ELBOW, s)), tuple(wrist), f"upperarm.{side}"),
            (f"hand.{side}", tuple(wrist), tuple(h + (h - wrist) * 0.8), f"forearm.{side}"),
            (f"thigh.{side}", (0.22 * s, 0.0, 0.52), (0.27 * s, -0.04, 0.24), "hips"),
            (f"shin.{side}", (0.27 * s, -0.04, 0.24), (0.28 * s, -0.05, 0.08), f"thigh.{side}"),
            (f"foot.{side}", (0.28 * s, -0.05, 0.08), (0.28 * s, -0.24, 0.03), f"shin.{side}"),
        ]
    parent = "hips"
    for i in range(len(TAIL) - 1):
        specs.append((f"tail.{i + 1}", TAIL[i][0], TAIL[i + 1][0], parent))
        parent = f"tail.{i + 1}"
    return specs


# ---- 6. clips --------------------------------------------------------------------------------
# Moves with weight (docs/art-style.md): poses are keys on a smooth spline (no stops at the keys),
# the body leads and the tail follows a beat later, each tail bone later than the one before it.
TAIL_BONES = [f"tail.{i}" for i in range(1, len(TAIL))]


def idle_pose(t: float) -> tuple:
    """Breathing that lifts the chest, the weight drifting from foot to foot, the shield and sword
    drifting with it, a slow wave down the tail; t from 0 to 1 loops."""
    w = 2 * math.pi * t
    b = math.sin(w)
    rot = {
        "hips": (0, 1.5 * math.sin(w + 0.4), 2.0 * math.sin(w + 0.3)),
        "spine": (1.4 * b, 0, 0),
        "chest": (-3.0 * b, 1.2 * math.sin(w + 0.6), 0),
        "neck": (1.5 * math.sin(w + 1.0), 0, 0),
        "head": (-2.0 * math.sin(w + 1.3), 0, 2.5 * math.sin(w + 0.8)),
        "upperarm.L": (2.5 * math.sin(w + 0.4), -3.0 * b, 0),
        "upperarm.R": (-2.5 * math.sin(w + 0.9), 3.0 * b, 0),
        "forearm.L": (-2.5 * math.sin(w + 1.2), 0, 0),
        "forearm.R": (-2.5 * math.sin(w + 1.5), 0, 0),
        "hand.L": (0, 0, 3.0 * math.sin(w + 1.8)),
    }
    for i, bone in enumerate(TAIL_BONES, start=1):
        rot[bone] = (1.5 * math.sin(w - 0.6 * i + 1.0), 0, 4.0 * math.sin(w - 0.6 * i))
    loc = {"hips": (0.008 * math.sin(w + 0.4), 0, -0.01 * (1 - math.cos(2 * w)) / 2)}
    return rot, loc


def spline(keys: list, frame: float, bone: str, kind: int, axis: int) -> float:
    """One channel through key poses (frame, rot, loc): a smooth curve through every key with no
    stop at the middle keys (finite-difference tangents), resting at the first and last."""
    times = [key[0] for key in keys]
    values = [key[1 + kind].get(bone, (0.0, 0.0, 0.0))[axis] for key in keys]
    if frame <= times[0]:
        return values[0]
    if frame >= times[-1]:
        return values[-1]
    i = max(j for j in range(len(times) - 1) if times[j] <= frame)
    t0, t1, v0, v1 = times[i], times[i + 1], values[i], values[i + 1]

    def tangent(j: int) -> float:
        if j == 0 or j == len(times) - 1:
            return 0.0
        return (values[j + 1] - values[j - 1]) / (times[j + 1] - times[j - 1])

    h = t1 - t0
    u = (frame - t0) / h
    return ((2 * u ** 3 - 3 * u ** 2 + 1) * v0 + (u ** 3 - 2 * u ** 2 + u) * h * tangent(i)
            + (-2 * u ** 3 + 3 * u ** 2) * v1 + (u ** 3 - u ** 2) * h * tangent(i + 1))


def keyed(keys: list, frame: float, tail_lag: float, tail_follow: float) -> tuple:
    """The pose at `frame`: every keyed bone on its spline; each tail bone swings against the
    chest's twist `tail_lag` frames later than the one before it (follow-through)."""
    bones = {b for key in keys for b in key[1]} | {b for key in keys for b in key[2]}
    rot = {b: tuple(spline(keys, frame, b, 0, a) for a in range(3)) for b in bones}
    loc = {b: tuple(spline(keys, frame, b, 1, a) for a in range(3)) for b in bones if any(b in key[2] for key in keys)}
    for i, bone in enumerate(TAIL_BONES, start=1):
        late = frame - tail_lag * i
        twist = spline(keys, late, "chest", 0, 2)
        lean = spline(keys, late, "chest", 0, 0)
        rot[bone] = (-0.25 * lean * (1 + 0.1 * i), 0.0, -tail_follow * twist * (0.6 + 0.12 * i))
    return rot, loc


def sampled(pose_fn, frames: int, loop: bool = False) -> list:
    """Key poses on every frame (the importer keeps every key)."""
    return [(f, *pose_fn((f % frames) / frames if loop else f / frames)) for f in range(frames + 1)]


ATTACK_FRAMES = 36
ATTACK_KEYS = [  # frame, rotations, locations: a sword slash
    (0, {}, {}),
    # anticipation: weight back and down, the body coils, the sword arm draws back
    (4, {"chest": (2, 0, 6), "spine": (0, 0, 2)}, {"hips": (0, 0.01, -0.015)}),
    (10, {"spine": (-3, 0, 10), "chest": (-6, 0, 24), "neck": (0, 0, -6), "head": (4, 0, -14),
          # Keep the wind-up in front of the tail hook and clear of the webbed fin.
          "upperarm.L": (0, -50, -25), "forearm.L": (-45, 0, 0), "hand.L": (15, 0, -15),
          "upperarm.R": (-15, 12, 0), "forearm.R": (-20, 0, 0), "thigh.L": (6, 0, 0), "thigh.R": (-4, 0, 0)},
     {"hips": (0, 0.03, -0.045)}),
    # the strike: fast, the weight thrown onto the front foot
    (14, {"spine": (6, 0, -12), "chest": (12, 0, -28), "head": (-6, 0, 12), "upperarm.L": (-55, 12, -12),
          "forearm.L": (-8, 0, 0), "hand.L": (0, 0, 10), "upperarm.R": (-28, -6, 0), "forearm.R": (-25, 0, 0),
          "thigh.L": (-12, 0, 0), "thigh.R": (9, 0, 0)},
     {"hips": (0, -0.06, -0.03)}),
    # overshoot past the line of the cut
    (17, {"spine": (8, 0, -15), "chest": (15, 0, -34), "head": (-8, 0, 14), "upperarm.L": (-62, 24, -16),
          "forearm.L": (-5, 0, 0), "hand.L": (0, 0, 16), "upperarm.R": (-28, -6, 0), "forearm.R": (-25, 0, 0),
          "thigh.L": (-12, 0, 0), "thigh.R": (9, 0, 0)},
     {"hips": (0, -0.075, -0.035)}),
    # recovery, easing out, a small settle past rest
    (24, {"spine": (3, 0, -6), "chest": (5, 0, -12), "head": (-3, 0, 5), "upperarm.L": (-25, 8, -6),
          "forearm.L": (-10, 0, 0), "upperarm.R": (-10, 0, 0), "thigh.L": (-6, 0, 0), "thigh.R": (4, 0, 0)},
     {"hips": (0, -0.04, -0.02)}),
    (30, {"chest": (-2, 0, 3), "head": (1, 0, -2), "upperarm.L": (4, 0, 0)}, {"hips": (0, 0.005, -0.008)}),
    (36, {}, {}),
]


def attack_pose(t: float) -> tuple:
    rot, loc = keyed(ATTACK_KEYS, t * ATTACK_FRAMES, 1.6, 0.7)
    settle_tail(rot, t)
    return rot, loc


def settle_tail(rot: dict, t: float) -> None:
    """Ease the delayed joints back to rest before the next move."""
    for bone in TAIL_BONES:
        rot[bone] = tuple(a * k.smoothstep(1, 0.74, t) for a in rot[bone])


HIT_FRAMES = 18
HIT_KEYS = [  # struck from the front: snapped back, arms thrown out, then a recovery past rest
    (0, {}, {}),
    (3, {"spine": (8, 0, 0), "chest": (16, 0, 4), "neck": (6, 0, 0), "head": (20, 0, -6),
         "upperarm.L": (0, -20, 0), "upperarm.R": (0, 20, 0), "forearm.L": (-20, 0, 0), "forearm.R": (-20, 0, 0),
         "thigh.L": (-8, 0, 0), "thigh.R": (6, 0, 0)},
     {"hips": (0, 0.05, -0.01)}),
    (7, {"spine": (5, 0, 0), "chest": (10, 0, 2), "head": (12, 0, -3), "upperarm.L": (0, -10, 0),
         "upperarm.R": (0, 10, 0), "forearm.L": (-12, 0, 0), "forearm.R": (-12, 0, 0)},
     {"hips": (0, 0.06, -0.03)}),
    (12, {"spine": (-2, 0, 0), "chest": (-5, 0, -1), "head": (-6, 0, 1)}, {"hips": (0, -0.01, -0.01)}),
    (18, {}, {}),
]


def hit_pose(t: float) -> tuple:
    rot, loc = keyed(HIT_KEYS, t * HIT_FRAMES, 1.2, 0.0)
    for i, bone in enumerate(TAIL_BONES, start=1):  # the tail flicks up and back after the blow
        rot[bone] = (spline(HIT_KEYS, t * HIT_FRAMES - 1.2 * i, "chest", 0, 0) * (0.3 + 0.08 * i), 0.0, 0.0)
    settle_tail(rot, t)
    return rot, loc


WALK_FRAMES = 30


def walk_pose(t: float) -> tuple:
    """A heavy waddle on the spot (one loop, two steps): the legs swing with the knee bending as the
    foot comes through, the body rides lowest as each foot lands and sways over the standing leg,
    the chest turns against the hips, the arms swing a little and a wave runs down the tail."""
    w = 2 * math.pi * t
    s, c = math.sin(w), math.cos(w)
    rot = {
        "thigh.L": (-22 * s, 0, 0), "thigh.R": (22 * s, 0, 0),
        "shin.L": (30 * max(0.0, c) ** 2, 0, 0), "shin.R": (30 * max(0.0, -c) ** 2, 0, 0),
        "foot.L": (22 * s - 30 * max(0.0, c) ** 2, 0, 0), "foot.R": (-22 * s - 30 * max(0.0, -c) ** 2, 0, 0),
        "hips": (0, 4 * c, 6 * s),
        "spine": (2, 0, -3 * s),
        "chest": (2 + 1.5 * math.cos(2 * w), 0, -6 * s),
        "head": (-1.5 * math.cos(2 * w), 0, 3 * s),
        "upperarm.L": (10 * s, 0, 0), "upperarm.R": (-10 * s, 0, 0),
        "forearm.L": (-6 - 4 * s, 0, 0), "forearm.R": (-6 + 4 * s, 0, 0),
    }
    for i, bone in enumerate(TAIL_BONES, start=1):
        rot[bone] = (1.5 * math.sin(2 * w - 0.7 * i), 0, 8 * math.sin(w - 0.5 - 0.45 * i))
    loc = {"hips": (-0.025 * c, 0, 0.012 * math.cos(2 * w) - 0.022)}
    return rot, loc


def hard_part_uvs(parts: list) -> None:
    """Use fixed box projections for vertex-painted solids. Smart UV packing can
    split identical rivets differently between runs. Only the body samples images."""
    for part in parts:
        mesh = part.data
        uv = mesh.uv_layers.new(name="UVMap")
        for face in mesh.polygons:
            axis = max(range(3), key=lambda i: abs(face.normal[i]))
            u, v = (axis + 1) % 3, (axis + 2) % 3
            sign = 1 if face.normal[axis] > 0 else -1
            for index in face.loop_indices:
                point = mesh.vertices[mesh.loops[index].vertex_index].co
                uv.data[index].uv = (0.5 + sign * point[u] / 4, 0.5 + point[v] / 4)


def main() -> None:
    a = k.args()
    k.bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = k.soft_body("Diamondknite", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.75, ao=0.48, top=0.06, rich=0.42)
    skin_parts = build_skin_parts(body, mats)
    claws = build_hand_claws(body, mats)
    helmet = build_helmet(mats)
    sword = build_sword(mats)
    shield = build_shield(mats)
    rig = k.build_rig("Diamondknite", bone_specs())
    k.skin_body(body, rig)
    k.attach_parts(body, {"body": skin_parts, "head": helmet, "hand.L": sword + claws["hand.L"],
                          "hand.R": shield})
    k.build_clips(rig, idle_pose, sampled(attack_pose, ATTACK_FRAMES), idle_step=2,
                  extra={"hit": sampled(hit_pose, HIT_FRAMES), "walk": sampled(walk_pose, WALK_FRAMES, loop=True)})
    legs = [(f"thigh.{side}", f"shin.{side}", f"foot.{side}") for side in ("L", "R")]
    moves = ["attack", "hit", "idle", "walk"]
    k.plant_feet(rig, moves[:3], legs, 0.045, 0.03)
    k.lift_feet(rig, moves, legs, 0.03)
    k.ground_soles(rig, body, moves, legs)
    parts = skin_parts + claws["hand.L"] + helmet + sword + shield
    hard_part_uvs(parts)
    k.finish(TITAN_ID, a, body, rig, parts)


main()
