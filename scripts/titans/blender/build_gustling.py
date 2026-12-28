"""Builds Gustling (the baby breeze cloud, Galeforce's first stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_gustling.py -- \
      --out assets/titans/gustling.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the storm parts in storm_kit.py; the recipe is docs/titan-bar.md.

From the card: a fluffy little white cloud, wider than tall, made of soft round puffs, with a
curly cream tuft of cloud on its top like a quiff; plum eyes, raised cheeks and a dimpled smile;
pale blue shade under its puffs; wind curls streaming off both sides: light blue ribbons with a
yellow stripe, each winding into a spiral. It floats. About 0.83 m tall (Galeforce, its next stage,
is 1.41 m); front faces -Y.

A floater has no feet to plant: its weight shows in the bob, the squash and the curls lagging.
`idle` (3 s: drifting up and down, the curls turning, the tuft wobbling), `attack` (1.6 s: it
breathes in and swells, then puffs forward in a gust, squashing, and drifts back), `hit` (0.8 s:
knocked back and squashed, wobbling back) and `walk` (1 s: drifting forward on the spot, tipped
into the wind, the curls streaming).
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titan_kit as k  # noqa: E402  (found next to this script)
import storm_kit as st  # noqa: E402

TITAN_ID = "gustling"
PALETTE = {  # name: (linear colour, roughness, metallic, emission)
    "M_Iris": ((0.052, 0.004, 0.079), 0.8, 0.0, 0.0),
    "M_Pupil": ((0.029, 0.001, 0.05), 0.8, 0.0, 0.0),
    k.EYE_MATERIAL: ((1.0, 1.0, 1.0), 0.85, 0.0, 0.0),
    "M_Dark": ((0.014, 0.001, 0.023), 0.85, 0.0, 0.0),
    "M_Swirl": ((1.0, 1.0, 1.0), 0.75, 0.0, 0.0),
}
WHITE = Vector((0.75, 0.88, 0.99))
SHADE = Vector((0.051, 0.46, 0.84))
CREAM = (0.99, 0.73, 0.33)

CENTRE = Vector((0.0, 0.0, 0.42))
FLOAT = 0.1
TUFT = Vector((0.0, 0.04, 0.7))
TRI_BUDGET_BODY = 12100
VOXEL = 0.005


# ---- 1. the soft body ------------------------------------------------------------------------
def body_blobs() -> list:
    """One deep, round chin. The cheeks sit forward, the smaller puffs stagger round the back."""
    blobs = k.labelled("Face", [((0, -0.05, 0.409), (0.32, 0.28, 0.282))])
    for s in (-1, 1):
        blobs += k.labelled("Puffs", [
            ((0.236 * s, -0.055, 0.36), (0.185, 0.194, 0.173)),
            ((0.19 * s, -0.068, 0.534), (0.158, 0.17, 0.154)),
            ((0.271 * s, 0.123, 0.47), (0.142, 0.136, 0.136)),
            ((0.168 * s, 0.163, 0.33), (0.157, 0.16, 0.158)),
            ((0.116 * s, 0.148, 0.545), (0.157, 0.166, 0.144)),
        ])
        blobs += k.labelled("Cheeks", [((0.169 * s, -0.228, 0.343), (0.13, 0.105, 0.101))])
    blobs += k.labelled("Puffs", [((0, 0.195, 0.416), (0.181, 0.172, 0.176))])
    # A rolling forelock, tipped over the brow. The two smaller rolls turn towards the face.
    blobs += k.labelled("Tuft", [
        ((0.049, -0.074, 0.735), (0.122, 0.139, 0.116)),
        ((-0.096, -0.088, 0.713), (0.105, 0.119, 0.101)),
        ((0.157, -0.094, 0.691), (0.084, 0.09, 0.087)),
        ((-0.03, -0.203, 0.686), (0.085, 0.089, 0.085)),
        ((0.077, -0.18, 0.671), (0.082, 0.087, 0.089)),
    ])
    for path in [
        [((-0.132, -0.106, 0.681), 0.054), ((-0.209, -0.096, 0.727), 0.035),
         ((-0.223, -0.094, 0.78), 0.021), ((-0.207, -0.093, 0.808), 0.008)],
        [((-0.14, -0.085, 0.68), 0.049), ((-0.22, -0.082, 0.688), 0.029),
         ((-0.258, -0.08, 0.722), 0.009)],
        [((0.119, -0.068, 0.73), 0.055), ((0.172, -0.044, 0.787), 0.026),
         ((0.218, -0.035, 0.777), 0.008)],
    ]:
        blobs += k.labelled("Tuft", k.path_chain(path, steps=5))
    return blobs


def cloud_body():
    """Fuse the ellipsoids at their actual outlines. Metaballs fill the valleys between puffs."""
    blobs = body_blobs()
    bm = bmesh.new()
    for centre, half in blobs:
        frame = Matrix.Translation(centre) @ Matrix.Diagonal((*half, 1.0))
        steps = 48 if max(half) > 0.06 else 16
        bmesh.ops.create_uvsphere(bm, u_segments=steps, v_segments=steps // 2, radius=1, matrix=frame)
    mesh = bpy.data.meshes.new("Gustling")
    bm.to_mesh(mesh)
    bm.free()
    body = k.link("Gustling", mesh)
    k.remesh_and_sole(body, VOXEL, sole=False, relax=14)
    k.decimate(body, TRI_BUDGET_BODY)
    for face in body.data.polygons:
        face.use_smooth = True
    k.label_soft(body, blobs)
    return body


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    under = k.smoothstep(0.35, -0.54, n.z)
    low = k.smoothstep(0.455, 0.175, co.z)
    # Lift the bottom of the central puff and leave a sky-blue scallop along its rim.
    light = k.smoothstep(0.13, 0.26, co.z) * k.smoothstep(-0.95, -0.5, n.z)
    return tuple(WHITE.lerp(SHADE, max(under, low) * (1 - 0.31 * light)))


def masks(co: Vector, n: Vector) -> tuple:
    fringe = k.smoothstep(-0.13, -0.22, co.y) * k.smoothstep(0.19, 0.105, abs(co.x))
    tuft = k.smoothstep(0.64, 0.715, co.z + 0.08 * fringe)
    return tuft * k.smoothstep(-0.28, 0.54, n.z), k.smoothstep(0.05, -0.66, n.z), k.smoothstep(0.35, 0.16, co.z)


def shade(sh: k.Shader) -> None:
    sh.tint(sh.masks[0], CREAM, 0.95)
    sh.add_glow(sh.masks[1], (0.185, 0.52, 0.77))
    sh.add_glow(sh.masks[2], (0.14, 0.41, 0.6))
    for s in (-1, 1):
        cheek = sh.oval((0.16 * s, 0, 0.364), (0, -1, 0), (0.096, 0.058), soft=0.55)
        sh.tint(cheek, (0.99, 0.84, 0.55), 0.95)
    # Small arcs of reflected sky on the two rolls and a shadow beneath the smile.
    for x, z, w, h, turn in [(-0.057, 0.732, 0.009, 0.037, 63), (0.051, 0.772, 0.009, 0.034, 81),
                             (0.006, 0.29, 0.009, 0.036, -90)]:
        arc = sh.oval((x, 0, z), (0, -1, 0), (w, h), turn=turn, bend=1.35, soft=0.45)
        sh.tint(arc, (0.018, 0.39, 0.66), 0.9)
    for x, z, turn in [(-0.202, 0.615, 54), (0.232, 0.613, -40), (-0.303, 0.436, 43)]:
        fleck = sh.oval((x, 0, z), (0, -1, 0), (0.042, 0.063), turn=turn, soft=0.44)
        sh.tint(fleck, (1, 0.96, 0.84), 0.92)
        sh.add_glow(fleck, (0.48, 0.54, 0.64))
    sh.noise(1.0, size=0.15, amount=0.08)
    sh.noise(1.0, size=0.038, amount=0.055, depth=0.00036)


# ---- 3. hard parts ---------------------------------------------------------------------------
EYE_DIR = (0.44, -1.0, 0.2)  # +X side
SMILE_DIR = (0.0, -1.0, -0.12)


def stroke(bvh, mat, name, curve, width):
    """Taper both ends of a brush stroke and seat its centreline just above the cloud."""
    points, radii = [], []
    for i in range(17):
        t = i / 8 - 1
        x, z = curve(t)
        hit, _ = k.surface(bvh, (x, 0, z), (0, -1, 0))
        r = width * (0.19 + 0.81 * (1 - t * t) ** 0.45)
        points.append(hit - Vector((0, r * 0.60, 0)))
        radii.append(r)
    # Build in the X-Y plane so the kit's tube frame stays continuous round a steep dimple.
    turn = Matrix.Rotation(-math.pi / 2, 3, 'X')
    bm = k.tube([turn @ p for p in points], radii, 7)
    bmesh.ops.transform(bm, matrix=turn.transposed().to_4x4(), verts=bm.verts)
    return k.part(name, bm, mat, smooth=True, label="Mouth")


def reflections(eye, centre, normal, side):
    """Two white catch lights and a small blue reflection, all following the eye as it blinks."""
    tree = k.body_bvh(eye)
    across = (Vector((1, 0, 0)) - normal * normal.x).normalized()
    up = (Vector((0, 0, 1)) - normal * normal.z).normalized()
    parts = []
    for i, (x, z, w, h, colour) in enumerate([
        (0.013, 0.03, 0.0175, 0.022, (1, 1, 1)),
        (-0.017, 0.003, 0.007, 0.008, (1, 1, 1)),
        (-0.019, -0.035, 0.009, 0.014, (0.12, 0.45, 0.58)),
    ]):
        bm = bmesh.new()
        uvs = {}

        def point(a, b, depth):
            at = centre + across * (x + a - 0.24 * b) + up * (z + b)
            hit, _ = k.surface(tree, at + normal * 0.06, -normal)
            v = bm.verts.new(hit + normal * depth)
            delta = v.co - centre
            uvs[v] = (0.5 + side * delta.dot(across), 0.5 + delta.dot(up))
            return v

        # Keep the bright face clear of the dome even when Godot simplifies the mesh.
        top, back = point(0, 0, 0.005), point(0, 0, -0.005)
        angles = [math.tau * j / 16 for j in range(16)]
        rim, skirt = [[point(w * scale * math.cos(t), h * scale * math.sin(t), depth) for t in angles]
                      for scale, depth in ((0.94, 0.004), (1, -0.003))]
        for j in range(len(rim)):
            bm.faces.new((top, rim[j - 1], rim[j]))
            bm.faces.new((rim[j], rim[j - 1], skirt[j - 1], skirt[j]))
            bm.faces.new((back, skirt[j], skirt[j - 1]))
        parts.append(k.part(f"Glint{side}_{i}", bm, eye.data.materials[0], smooth=True, label=f"{k.side(side)} eye",
                            group="Eyes", colours={v: colour for v in bm.verts}, uvs=uvs, facing=normal))
    return parts


def build_face(body, mats: dict) -> dict:
    bvh = k.body_bvh(body)
    ink = mats["M_Dark"]
    def smile_curve(t):
        corner = max(t, 0)
        return 0.067 * t - 0.009 * corner**7, 0.327 + 0.033 * t * t + 0.007 * t + 0.011 * corner**6

    smile = stroke(bvh, ink, "Smile", smile_curve, 0.009)
    dimple = stroke(bvh, ink, "Dimple", lambda t: (-0.064 - 0.016 * t * t, 0.35 + 0.032 * t), 0.008)
    out = {"mouth": [smile, dimple]}
    for s in (-1, 1):
        direction = (0.365 * s, -1, 0.245)
        eyes = k.cartoon_eye(bvh, CENTRE, direction, mats, s, size=(0.055, 0.074), lid_width=0.006)
        # Use the kit's blinking dome. Replace its round dots and upper lid with the card's
        # oval reflections and a painted line across each raised cheek.
        for part in eyes[1:]:
            bpy.data.objects.remove(part, do_unlink=True)
        centre, normal = k.surface(bvh, CENTRE, direction)
        out["eye.L" if s > 0 else "eye.R"] = [eyes[0], *reflections(eyes[0], centre, normal, s)]
        cheek = stroke(bvh, ink, f"Cheek{s}", lambda t: (s * (0.131 + 0.056 * t), 0.43 + 0.009 * t - 0.018 * t * t), 0.007)
        out["mouth"].append(cheek)
    return out


def wind_curl(s, up, centre, radius, lean, root, mat, name):
    """Round the section of the ribbon. A gold streak narrows into the eye of the spiral."""
    forward = name == "swirl.R"
    spin = 1 if forward else s * up
    axis = Vector((s * lean, -1, 0)).normalized()
    steps = 44
    coil = st.spiral_points(centre, axis, (-0.38 * spin * up, 0, -up), radius, radius * 0.108,
                            spin * 1.22, steps=steps)
    # Sweep out from inside the cloud and meet the spiral along its tangent.
    a, d = Vector(root), coil[0]
    tangent = (coil[1] - d).normalized()
    points = []

    def sweep(p, q, r, end, steps):
        for i in range(steps):
            t = i / steps
            points.append(p * (1 - t)**3 + q * (3 * t * (1 - t)**2) + r * (3 * t * t * (1 - t)) + end * t**3)

    if forward:
        # This curl sweeps out, doubles back towards us, then rolls up in front of the cheek.
        tip = Vector((-0.565, -0.161, 0.373))
        sweep(a, Vector((-0.44, -0.115, 0.308)), tip + Vector((0, 0.077, 0.01)), tip, 12)
        sweep(tip, tip - Vector((0, 0.072, 0.009)), d - tangent * 0.094, d, 12)
    else:
        sweep(a, a.lerp(d, 0.35), d - tangent * radius * 0.4, d, 9)
    lead = len(points)
    points += coil

    bm = bmesh.new()
    colours, rings = {}, []
    blue = (0.002, 0.127, 0.45)
    cyan = (0.001, 0.45, 0.82)
    sky = (0.061, 0.77, 0.92)
    gold = (1.0, 0.722, 0.002)
    for i, p in enumerate(points):
        t = max(0, (i - lead) / steps)
        tangent = points[min(i + 1, len(points) - 1)] - points[max(0, i - 1)]
        facing = axis
        if forward and i < lead:
            angle = math.pi * k.smoothstep(18, 3, i)
            facing = Matrix.Rotation(-angle, 3, 'Z') @ axis
        across = facing.cross(tangent).normalized() * spin
        width = radius * (0.048 + 0.433 * (1 - t) ** 0.85)
        if forward and i < lead:
            width *= 0.12 + 0.88 * max(k.smoothstep(12, 4, i), k.smoothstep(12, 21, i))
        depth = width * 0.67
        stripe = 0.27 * (1 - 0.85 * t) * (0.78 + 0.22 * math.cos(10 * t))
        face = [(-0.91, blue), (-0.62, cyan), (-stripe, sky), (0.05 - stripe, gold),
                (0.05 + stripe, gold), (0.10 + stripe, sky), (0.83, cyan)]
        ring = []
        for sign in (1, -1):
            for u, colour in ([(-1, blue)] + face if sign == 1 else [(1, blue)] + face[::-1]):
                v = bm.verts.new(p + across * (width * u) + facing * (sign * depth * math.sqrt(1 - u * u)))
                if forward and i < 12:
                    # Soft blue-white crest inside the wind's narrow return.
                    foam = k.smoothstep(-0.9, 0.1, u)
                    colour = Vector(cyan).lerp(WHITE, foam * 0.96)
                colours[v] = colour
                ring.append(v)
        rings.append(ring)
    for row, nxt in zip(rings, rings[1:]):
        for i in range(len(row)):
            bm.faces.new((row[i - 1], row[i], nxt[i], nxt[i - 1]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1][::-1])
    return k.part(name, bm, mat, smooth=True, colours=colours, label=f"{k.side(s)} wind curls", group="Wind curls")


def build_swirls(mats: dict) -> dict:
    # One high and one low gust on each side. The near pair sweep forward past the cheek.
    specs = [
        ("swirl.L", -1, (0.469, -0.047, 0.232), 0.122, 0.4, (0.261, -0.084, 0.296)),
        ("swirl.L.2", 1, (0.465, 0.119, 0.576), 0.124, 0.29, (0.27, 0.072, 0.484)),
        ("swirl.R", 1, (-0.345, -0.28, 0.356), 0.132, 0.32, (-0.26, -0.09, 0.321)),
        ("swirl.R.2", -1, (-0.354, 0.046, 0.119), 0.108, 0.36, (-0.21, -0.008, 0.255)),
    ]
    out = {}
    for bone, up, centre, radius, lean, root in specs:
        side = 1 if centre[0] > 0 else -1
        out[bone] = [wind_curl(side, up, centre, radius, lean, root, mats["M_Swirl"], bone)]
    return out


# ---- 4. skeleton -----------------------------------------------------------------------------
def bone_specs() -> list:
    c = CENTRE
    return [
        ("root", (0, 0, 0), (0, 0.25, 0), None),
        ("cloud", (0, 0, 0.05), tuple(c), "root"),  # not "body": attach_parts reads that name as "copy the skin's weights"
        ("tuft", tuple(TUFT - Vector((0, 0, 0.06))), tuple(TUFT + Vector((0, 0, 0.1))), "cloud"),
        ("swirl.L", (0.3, 0.04, 0.36), (0.55, 0.04, 0.36), "cloud"),
        ("swirl.R", (-0.3, 0.04, 0.36), (-0.55, 0.04, 0.36), "cloud"),
        # each side's second curl on its own bone, so the two flutter apart
        ("swirl.L.2", (0.34, 0.1, 0.48), (0.56, 0.12, 0.58), "cloud"),
        ("swirl.R.2", (-0.3, 0.06, 0.22), (-0.52, 0.06, 0.12), "cloud"),
        # the face's bones turn about the cloud's middle, so the eyes and smile slide over the skin
        ("eye.L", tuple(c), tuple(c + Vector(EYE_DIR).normalized() * 0.2), "cloud"),
        ("eye.R", tuple(c), tuple(c + Vector((-EYE_DIR[0], EYE_DIR[1], EYE_DIR[2])).normalized() * 0.2), "cloud"),
        ("mouth", tuple(c), tuple(c + Vector(SMILE_DIR).normalized() * 0.2), "cloud"),
    ]


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 90  # 3 s


def idle_pose(t: float) -> tuple:
    """Drifting up and down with a slow roll, the curls turning (a beat after the body), the tuft
    wobbling after them."""
    w = 2 * math.pi * t
    lift, size = k.float_bob(t, FLOAT, bob=0.04, squash=0.02)
    rot = {
        "cloud": (2.5 * math.sin(w + 0.6), 0, 4.0 * math.sin(w)),
        "tuft": (6 * math.sin(w - 0.8), 8 * math.sin(2 * w - 1.0), 0),
        "swirl.L": (0, 10 * math.sin(w - 0.9), 6 * math.sin(2 * w)),
        "swirl.R": (0, -10 * math.sin(w - 1.1), -6 * math.sin(2 * w + 0.3)),
        "swirl.L.2": (0, 9 * math.sin(w - 1.8), 7 * math.sin(2 * w - 0.9)),
        "swirl.R.2": (0, -9 * math.sin(w - 2.0), -7 * math.sin(2 * w - 0.6)),
    }
    glance = 2.5 * math.sin(w + 1.2)  # the eyes look about, the smile a little after
    rot.update({"eye.L": (0, 0, glance), "eye.R": (0, 0, glance), "mouth": (0, 0, 1.2 * math.sin(w + 0.6))})
    return rot, {"cloud": (0, 0, lift)}, {"cloud": size}


ATTACK_FRAMES = 48
ATTACK_KEYS = [
    (0, {}, {"cloud": (0, 0, FLOAT)}, {}),
    # anticipation: it breathes in, swelling and drawing back, the curls pulled in
    (12, {"cloud": (-8, 0, 0), "swirl.L": (0, 0, -18), "swirl.R": (0, 0, 18), "swirl.L.2": (0, 0, -14), "swirl.R.2": (0, 0, 14), "tuft": (-10, 0, 0)},
     {"cloud": (0, 0.06, FLOAT + 0.03)}, {"cloud": 1.14}),
    # the gust: a fast puff forward, squashing flat as it blows, the curls flung back
    (17, {"cloud": (10, 0, 0), "swirl.L": (0, 0, 28), "swirl.R": (0, 0, -28), "swirl.L.2": (0, 0, 22), "swirl.R.2": (0, 0, -22), "tuft": (16, 0, 0)},
     {"cloud": (0, -0.16, FLOAT)}, {"cloud": 0.88}),
    (20, {"cloud": (12, 0, 0), "swirl.L": (0, 0, 32), "swirl.R": (0, 0, -32), "swirl.L.2": (0, 0, 26), "swirl.R.2": (0, 0, -26), "tuft": (20, 0, 0)},
     {"cloud": (0, -0.19, FLOAT - 0.01)}, {"cloud": 0.86}),
    (26, {"cloud": (4, 0, 0), "swirl.L": (0, 0, 12), "swirl.R": (0, 0, -12), "swirl.L.2": (0, 0, 10), "swirl.R.2": (0, 0, -10), "tuft": (-6, 0, 0)},
     {"cloud": (0, -0.14, FLOAT + 0.01)}, {"cloud": 1.03}),
    (36, {"cloud": (-2, 0, 0), "tuft": (3, 0, 0)}, {"cloud": (0, -0.02, FLOAT)}, {"cloud": 0.99}),
    (48, {}, {"cloud": (0, 0, FLOAT)}, {}),
]

HIT_FRAMES = 24
HIT_KEYS = [
    (0, {}, {"cloud": (0, 0, FLOAT)}, {}),
    (3, {"cloud": (-14, 0, 6), "tuft": (-18, 0, 0), "swirl.L": (0, 0, -15), "swirl.R": (0, 0, 15), "swirl.L.2": (0, 0, -12), "swirl.R.2": (0, 0, 12)}, {"cloud": (0, 0.12, FLOAT - 0.01)}, {"cloud": 0.87}),
    (8, {"cloud": (-6, 0, -3), "tuft": (12, 0, 0)}, {"cloud": (0, 0.14, FLOAT + 0.02)}, {"cloud": 1.05}),
    (14, {"cloud": (3, 0, 1), "tuft": (-4, 0, 0)}, {"cloud": (0, 0.05, FLOAT)}, {"cloud": 0.98}),
    (19, {"cloud": (-1, 0, 0)}, {"cloud": (0, 0.01, FLOAT)}, {"cloud": 1.01}),
    (24, {}, {"cloud": (0, 0, FLOAT)}, {}),
]

WALK_FRAMES = 30


def walk_pose(t: float) -> tuple:
    """Drifting forward on the spot: tipped into the wind, bobbing twice a loop, the curls
    streaming back and fluttering, the tuft blown back."""
    w = 2 * math.pi * t
    rot = {
        "cloud": (7 + 2 * math.sin(2 * w + 0.5), 0, 3 * math.sin(w)),
        "tuft": (-12 + 5 * math.sin(2 * w - 0.8), 0, 0),
        "swirl.L": (0, 6 * math.sin(2 * w - 0.6), 14 + 6 * math.sin(2 * w)),
        "swirl.R": (0, -6 * math.sin(2 * w - 0.6), -14 - 6 * math.sin(2 * w)),
        "swirl.L.2": (0, 6 * math.sin(2 * w - 1.4), 12 + 6 * math.sin(2 * w - 0.8)),
        "swirl.R.2": (0, -6 * math.sin(2 * w - 1.4), -12 - 6 * math.sin(2 * w - 0.8)),
    }
    loc = {"cloud": (0, -0.015 * math.sin(2 * w - 0.6), FLOAT + 0.015 + 0.02 * math.sin(2 * w - 0.6))}
    return rot, loc, {"cloud": 1.0 + 0.012 * math.sin(2 * w + 1.0)}


def main() -> None:
    a = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = cloud_body()
    k.paint_fields(body, base_colour, masks)
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.85, ao=0.47, top=0.06, rich=0.38, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.32)
    face = build_face(body, mats)
    swirls = build_swirls(mats)
    rig = k.build_rig("Gustling", bone_specs())
    k.skin_body(body, rig)
    k.merge_groups(body, {b: "cloud" for b in (*swirls, *face)})  # the curls' and face's bones carry only their parts
    k.attach_parts(body, {**face, **swirls})  # the face rides the cloud's bones rigidly (the tuft's weights would tip it)
    k.build_clips(rig, idle_pose, k.sampled(lambda t: k.keyed(ATTACK_KEYS, t * ATTACK_FRAMES), ATTACK_FRAMES),
                  idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(lambda t: k.keyed(HIT_KEYS, t * HIT_FRAMES), HIT_FRAMES),
                         "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    k.finish(TITAN_ID, a, body, rig, [p for group in (face, swirls) for ps in group.values() for p in ps])


main()
