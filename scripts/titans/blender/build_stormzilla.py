"""Builds Stormzilla (the storm-cloud kaiju, Voltjaw's next stage) in headless Blender and exports it as a GLB.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P scripts/titans/blender/build_stormzilla.py -- \
      --out assets/titans/stormzilla.glb --blend-dir <scratch folder>
The shared steps are in titan_kit.py, the storm parts in storm_kit.py; the recipe is docs/titan-bar.md.

From the card: a huge, heavy, crouching kaiju of storm-cloud purple: its back heaped with lumpy
cloud puffs, a crown of tall jagged yellow spikes down its spine and onto its short thick tail,
lightning crackling between the spikes and running in glowing cracks over its skin; a big broad
head with glowing yellow eyes under a scowling brow and a wide toothy grin; a paler lavender belly
in plates; thick pillar legs with blue claws and yellow spikes on the forearms.
About 2.44 m tall to its spike tips (Voltjaw, the stage before, is 1.61 m at rest); front faces -Y.
The fins are two-tone lightning shapes, with blue-white sparks on the clouds.

Moves with weight, sampled on every frame, feet held where they stand: `idle` (3.5 s: a slow
thunderous breath, the head swaying, the tail sweeping), `attack` (1.8 s: it rears back with a
roar, then lunges and bites down, overshoots and settles), `hit` (0.9 s) and `walk` (1.2 s: a
heavy stomping trot on the spot).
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

TITAN_ID = "stormzilla"
PALETTE = {  # linear colour, roughness, metallic, emission
    "M_Dark": ((0.005, 0.001, 0.014), 0.85, 0.0, 0.0),
    "M_Iris": ((0.95, 0.51, 0.0001), 0.75, 0.0, 0.14),
    "M_Pupil": ((1.0, 0.84, 0.028), 0.55, 0.0, 0.35),
    "M_Glint": ((1.0, 1.0, 0.78), 0.45, 0.0, 1.0),
    "M_Tooth": ((0.96, 0.76, 0.46), 0.76, 0.0, 0.0),
    "M_Claw": ((1, 1, 1), 0.6, 0.0, 0.0),
    "M_Spike": ((1.0, 0.59, 0.0001), 0.86, 0.0, 0.04),
    "M_SpikeTip": ((1.0, 0.925, 0.062), 0.66, 0.0, 0.26),
    "M_Arc": ((0.0002, 0.52, 1.0), 0.7, 0.0, 1.28),
}
VIOLET = Vector((0.039, 0.009, 0.117))
INDIGO = Vector((0.022, 0.019, 0.166))
SKY = Vector((0.021, 0.097, 0.34))
LAVENDER = (0.132, 0.058, 0.274)

HEAD = Vector((0, -1.04, 1.24))
FRONT = [(0.5, -0.55, 0.92), (0.58, -0.48, 0.52), (0.56, -0.62, 0.15), (0.56, -0.86, 0.04)]  # shoulder, elbow, wrist, toe (+X)
HIND = [(0.45, 0.6, 0.86), (0.5, 0.42, 0.5), (0.5, 0.7, 0.17), (0.5, 0.48, 0.04)]  # hip, knee, hock, toe
TAIL = [(0.0, 0.9, 0.86), (0.0, 1.22, 0.66), (0.0, 1.48, 0.45), (0.0, 1.68, 0.3)]
TRI_BUDGET_BODY = 14200
VOXEL = 0.011
RELAX = 9


def sx(p, s: int) -> Vector:
    return k.mirror(p, s)


# ---- 1. the soft body ------------------------------------------------------------------------
def puffs() -> list:
    """Staggered banks of cloud with clear dips between the big lobes."""
    out = []
    for y, z, r in [(-0.936, 1.604, 0.186), (-0.56, 1.55, 0.22), (-0.16, 1.58, 0.24),
                    (0.26, 1.54, 0.23), (0.63, 1.43, 0.21), (0.93, 1.22, 0.18)]:
        out.append(((0, y, z), (r, r, r)))
    for s in (-1, 1):
        for x, y, z, r in [
            (0.278, -1.037, 1.61, 0.133), (0.482, -0.93, 1.427, 0.165),
            (0.372, -0.66, 1.565, 0.19), (0.35, -0.26, 1.63, 0.173),
            (0.37, 0.06, 1.49, 0.206), (0.31, 0.42, 1.43, 0.17), (0.30, 0.75, 1.3, 0.197),
            (0.55, -0.48, 1.33, 0.185), (0.59, -0.115, 1.26, 0.205),
            (0.56, 0.27, 1.23, 0.187), (0.56, 0.62, 1.12, 0.223),
            (0.56, 0.04, 0.94, 0.17), (0.57, 0.85, 0.91, 0.18),
            (0.70, -0.68, 1.04, 0.235), (0.81, -0.38, 0.96, 0.178),
            (0.76, -0.64, 0.74, 0.171), (0.736, 0.48, 0.8, 0.195),
        ]:
            out.append(((s * x, y, z), (r, r, r)))
    return out


def body_blobs() -> list:
    blobs = k.labelled("Chest", [((0, -0.43, 1.03), (0.579, 0.51, 0.575))])
    blobs += k.labelled("Belly", [((0, 0.1, 0.93), (0.565, 0.56, 0.539))])
    blobs += k.labelled("Rump", [((0, 0.59, 0.91), (0.48, 0.45, 0.48))])
    blobs += k.labelled("Back", puffs(), "Cloud puffs")
    blobs += k.labelled("Neck", [((0, -0.79, 1.07), (0.415, 0.38, 0.45))])
    blobs += k.labelled("Head", [(tuple(HEAD), (0.547, 0.449, 0.399))])
    blobs += k.labelled("Snout", [((0, -1.39, 1.103), (0.327, 0.232, 0.134)),
                                  ((0, -1.6, 1.126), (0.177, 0.088, 0.086))])
    blobs += k.labelled("Jaw", [((0, -1.24, 0.91), (0.466, 0.347, 0.26)),
                                ((0, -1.395, 0.876), (0.375, 0.236, 0.196))])
    for s in (1, -1):
        blobs += k.labelled(f"{k.side(s)} brow", [((0.226 * s, -1.354, 1.423), (0.197, 0.094, 0.096),
                                                  (0, -21 * s, 0))], "Brows")
        front, back = f"{k.side(s)} front leg", f"{k.side(s)} back leg"
        blobs += k.labelled(front, [((0.537*s, -0.526, 0.92), (0.298, 0.32, 0.39)),
                                    ((0.599*s, -0.55, 0.487), (0.257, 0.262, 0.39)),
                                    ((0.584*s, -0.627, 0.269), (0.251, 0.252, 0.278))], "Legs")
        blobs += k.labelled(f"{k.side(s)} front foot", [((0.582*s, -0.685, 0.113), (0.258, 0.272, 0.147))], "Feet")
        blobs += k.labelled(back, [((0.468*s, 0.56, 0.786), (0.31, 0.334, 0.37)),
                                   ((0.51*s, 0.49, 0.506), (0.227, 0.247, 0.29)),
                                   ((0.514*s, 0.648, 0.29), (0.219, 0.23, 0.289))], "Legs")
        blobs += k.labelled(f"{k.side(s)} back foot", [((0.5*s, 0.6, 0.106), (0.219, 0.245, 0.135))], "Feet")
    # Curl the last third upward over the same three tail bones.
    blobs += k.labelled("Tail", k.path_chain([(TAIL[0], 0.285), (TAIL[1], 0.218), (TAIL[2], 0.161),
                                              ((0, 1.69, 0.396), 0.133), ((0, 1.84, 0.50), 0.098),
                                              ((0, 1.90, 0.636), 0.05)], steps=3))
    return blobs


# ---- 2. paint --------------------------------------------------------------------------------
def base_colour(co: Vector, n: Vector) -> tuple:
    height = k.smoothstep(0.12, 1.42, co.z)
    c = VIOLET.lerp(INDIGO, min(1, 0.88 * height + 0.28 * n.z + 0.17))
    sky = k.smoothstep(0.1, 0.98, n.z) * (0.45 + 0.55 * height)
    return tuple(c.lerp(SKY, sky))


def masks(co: Vector, sparks: KDTree) -> tuple:
    x, y, z = co
    belly = k.smoothstep(0.36, 0.23, abs(x)) * k.smoothstep(0.91, 0.54, z) * k.smoothstep(0.86, 0.54, y)
    jaw = k.smoothstep(-0.985, -1.26, y) * k.smoothstep(1.088, 0.953, z - 0.385 * x * x)
    belly *= k.smoothstep(-1.18, -0.94, y) * k.smoothstep(0.32, 0.445, z)
    return belly, jaw, k.smoothstep(0.077, 0.004, sparks.find(co)[2])


def shade(sh: k.Shader) -> None:
    sh.region(0, (0.123, 0.038, 0.21), line_dark=0.4, width=0.19)
    sh.chevrons(sh.edge(0, 0.21), spacing=0.15, slope=0.29, dark=0.5, depth=0.005, z0=0.0, line=0.1)
    sh.region(1, LAVENDER, line_dark=0.26, width=0.14)
    sh.tint(sh.math("MULTIPLY", sh.edge(1), sh.ramp(sh.comp(2), 0.73, 1.05)), (0.111, 0.162, 0.395))
    sh.noise(1.0, size=0.29, amount=0.087)
    sh.noise(1.0, size=0.06, amount=0.04, depth=0.0007)
    sh.tint(sh.masks[2], (0.0, 0.204, 0.54), 0.38)
    sh.add_glow(sh.masks[2], (0.0, 0.115, 0.37))
    for s in (-1, 1):
        for x, z, w, h, angle in [(0.086, 1.188, 0.071, 0.016, -6), (0.259, 1.464, 0.109, 0.018, 21),
                                  (0.402, 1.287, 0.037, 0.018, -21), (0.69, 0.641, 0.054, 0.024, -38),
                                  (0.606, 0.605, 0.019, 0.024, 26), (0.235, 1.68, 0.052, 0.022, 19)]:
            shine = sh.oval((x * s, 0, z), (0, -1, 0), (w, h), turn=angle * s, soft=0.34)
            sh.tint(shine, (0.046, 0.29, 0.54), 0.85)
            sh.add_glow(shine, (0.003, 0.13, 0.28))


# ---- 3. hard parts ---------------------------------------------------------------------------
def stroke(points, widths, sides=7):
    """Carry a frame along the line so a nearly vertical turn never twists a ring inside out."""
    bm = bmesh.new()
    rings = []
    tangent = (points[1] - points[0]).normalized()
    across = tangent.orthogonal().normalized()
    for i, (p, radius) in enumerate(zip(points, widths)):
        before = points[max(0, i - 1)]
        after = points[min(len(points) - 1, i + 1)]
        bisector = ((p - before).normalized() + (after - p).normalized()).normalized()
        across = tangent.rotation_difference(bisector) @ across
        tangent = bisector
        up = tangent.cross(across)
        rings.append([bm.verts.new(p + (across * math.cos(angle) + up * math.sin(angle)) * radius)
                      for angle in (math.tau * j / sides for j in range(sides))])
    for a, b in zip(rings, rings[1:]):
        for j in range(sides):
            bm.faces.new((a[j-1], a[j], b[j], b[j-1]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1][::-1])
    return bm


def build_face(body, mats: dict) -> list:
    """Each golden eye tapers to a dark inner corner under the brow."""
    bvh = k.body_bvh(body)
    parts = []
    for s in (-1, 1):
        def eye_point(u, v, lift):
            x = (0.277 + u * 0.094) * s
            z = 1.286 + v * 0.097 + u * (0.021 + v * 0.025)
            p, _ = k.surface(bvh, (x, -1.05, z), (0, -1, 0))
            # Bridge the crease between cheek and brow with a convex lens.
            if lift > 0:
                plane = -1.473 + 0.064 * u + 0.021 * v - 0.025 * (1 - u*u - v*v)
                p.y = min(p.y, plane)
            return p + Vector((0, -lift, 0))

        # Each layer closes inside the head. The upper lid follows the rim of the socket.
        for mat, size, lift in [("Dark", 1.157, 0.016), ("Iris", 1, 0.036), ("Pupil", 0.74, 0.054)]:
            bm = bmesh.new()
            rings = []
            for r, depth in [(size, -0.03), (size, lift), (0.87 * size, lift + 0.006), (0.42 * size, lift + 0.01)]:
                rings.append([bm.verts.new(eye_point(math.cos(a) * r, math.sin(a) * r, depth))
                              for a in (i * math.tau / 24 for i in range(24))])
            for a, b in zip(rings, rings[1:]):
                for j in range(len(a)):
                    bm.faces.new((a[j-1], a[j], b[j], b[j-1]))
            for ring, depth in [(rings[0], -0.035), (rings[-1], lift + 0.014)]:
                centre = bm.verts.new(eye_point(0, 0, depth))
                for j in range(len(ring)):
                    bm.faces.new((centre, ring[j-1], ring[j]))
            parts.append(k.part(f"{mat}{s}", bm, mats["M_" + mat], smooth=True, label=f"{k.side(s)} eye",
                                group="Eyes", facing=Vector((0, -1, 0))))
        lid = [eye_point(math.cos(t) * 1.1, math.sin(t) * 1.1, 0.032)
               for t in (0.22 + 3.165 * i / 16 for i in range(17))]
        widths = [0.005 + 0.014 * math.sin(i * math.pi / 16)**0.65 for i in range(17)]
        parts.append(k.part(f"Lid{s}", stroke(lid, widths), mats["M_Dark"], smooth=True, label="Brows"))
        p = eye_point(0.24 * s, 0.32, 0.064)
        parts.append(k.part(f"Glint{s}", k.ellipsoid(p, (0.02, 0.012, 0.021), (10, 5)),
                            mats["M_Glint"], smooth=True, label=f"{k.side(s)} eye", group="Eyes"))
        p, _ = k.surface(bvh, (0.087*s, -1.36, 1.137), (0, -1, 0))
        nostril = k.ellipsoid(p, (0.036, 0.019, 0.013), (12, 6))
        for v in nostril.verts:
            v.co.z += 0.74 * s * (v.co.x - p.x)
        parts.append(k.part(f"Nostril{s}", nostril, mats["M_Dark"], smooth=True, label="Nostrils"))
    parts.extend(bite(bvh, mats))
    return parts


def bite(bvh, mats):
    """A sawtooth grin curving around the cheeks. Each ivory triangle fills a dip in the lip."""
    def point(t, z, lift):
        d = Vector((math.sin(t * 1.33), -math.cos(t * 1.33), 0))
        p, _ = k.surface(bvh, (0, -1.19, z), d)
        return p + d * lift

    def edge(t):
        return 0.999 + 0.156 * t**4 - 0.041 * (1 - t*t) * math.cos(6 * math.pi * t)

    line = [point(i / 48, edge(i / 48), 0.012) for i in range(-48, 49)]
    widths = [0.013 * (1 - 0.78 * (i / 48)**8) for i in range(-48, 49)]
    parts = [k.part("Lip", stroke(line, widths), mats["M_Dark"], smooth=True, label="Mouth")]
    for i in range(-2, 3):
        bm = bmesh.new()
        rows = []
        for j in range(-5, 6):
            t = i / 3 + j / 37
            low = edge(t)
            high = low + (0.066 + 0.004 * i*i) * (1 - 0.96 * abs(j/5))
            rows.append([bm.verts.new(point(t, h, d)) for h, d in
                         [(low, -0.018), (low, 0.013), (high, 0.013), (high, -0.018)]])
        for a, b in zip(rows, rows[1:]):
            for j in range(4):
                bm.faces.new((a[j-1], a[j], b[j], b[j-1]))
        bm.faces.new(rows[0])
        bm.faces.new(rows[-1][::-1])
        parts.append(k.part(f"Tooth{i}", bm, mats["M_Tooth"], smooth=True, label="Mouth"))
    return parts


def flash(root, axis, across, height, width, mats, name, label):
    """Thick lightning fins with a swept tip, two notches and a smaller hot centre on both faces."""
    up = Vector(axis).normalized()
    normal = up.cross(Vector(across)).normalized()
    side = normal.cross(up)
    outline = [(-0.78, -0.26), (-1, 0.53), (-0.55, 0.39), (-0.52, 0.77), (-0.26, 0.66),
               (0.33, 1), (0.43, 0.58), (0.91, 0.72), (0.83, 0.41), (1.18, 0.49), (0.78, -0.26)]
    parts = []
    for mat, scale, thick in [("Spike", 1, 0.37), ("SpikeTip", 0.666, 0.494)]:
        bm = bmesh.new()
        rings = []
        for sign in (-1, 1):
            row = []
            for x, y in outline:
                p = root + up * ((y + 0.09) * scale - 0.09) * height + side * (x * scale * width)
                row.append(bm.verts.new(p + normal * (sign * thick * width * (1 - 0.84 * y * scale))))
            rings.append(row)
            # Split at the valleys. A single concave face can triangulate across a notch.
            for j in range(0, 10, 2):
                bm.faces.new((row[j], row[j+1], row[j+2]))
            bm.faces.new((row[0], row[2], row[8], row[10]))
            bm.faces.new((row[2], row[4], row[6], row[8]))
        a, b = rings
        for j in range(len(a)):
            bm.faces.new((a[j-1], a[j], b[j], b[j-1]))
        parts.append(k.part(name + mat, bm, mats["M_" + mat], label=label, group="Spikes"))
    return parts


def build_spikes(body, mats: dict) -> dict:
    bvh = k.body_bvh(body)
    out = {}
    # Spine, then two flaring side crests. Bridge only fins that share one bone.
    for i, (y, z, top, w, bone) in enumerate([
        (-0.55, 1.66, 2.146, 0.174, "chest"), (-0.11, 1.69, 2.439, 0.265, "spine"),
        (0.355, 1.62, 2.218, 0.211, "hips"), (0.76, 1.48, 1.953, 0.181, "hips"),
    ]):
        root = Vector((0, y, z))
        out.setdefault(bone, []).extend(flash(root, (0, 0, 1), (1.12 if i % 2 else 0.48, 1, 0), top-z, w, mats, f"Crest{i}", "Back spikes"))
        if i in (0, 2):
            ends = []
            for s in (-1, 1):
                base = Vector((0.334*s, y, z-0.115))
                axis = Vector((0.46*s, 0.23, 1)).normalized()
                out[bone].extend(flash(base, axis, (0.69*s, 1, 0), 0.58, 0.182, mats, f"Fin{i}{s}", "Back spikes"))
                ends.append(base + axis * 0.449)
            pts = st.arc_points(*ends, kinks=12, jitter=0.058, bulge=(0, -0.12, 0.222), seed=i+15)
            out[bone].append(st.arc(pts, 0.017, mats["M_Arc"], f"Arc{i}", "Back lightning", "Spikes"))
    for i, (y, z, h) in enumerate([(1.066, 1.0, 0.38), (1.32, 0.75, 0.325), (1.585, 0.551, 0.201)]):
        out[f"tail.{i+1}"] = flash(Vector((0, y, z)), (0, 0.65, 1), (0.43, 1, 0), h, h*0.362, mats,
                                   f"Tail{i}", "Tail spikes")
    for s, side in ((1, "L"), (-1, "R")):
        bone = f"forearm.{side}"
        for j, (y, z, h) in enumerate([(-0.626, 0.422, 0.31), (-0.643, 0.249, 0.186), (-0.78, 0.391, 0.183)]):
            p, _ = k.surface(bvh, (0.59*s, y, z), (s, 0, 0))
            out.setdefault(bone, []).extend(flash(p-Vector((0.035*s, 0, 0)), (0.625*s, -0.28, 1), (s, 0.88, 0),
                                                h, h*0.327, mats, f"Arm{side}{j}", f"{k.side(s)} leg spikes"))
        for foot, centre, bone in [("front", (0.582*s, -0.685, 0.103), f"frontpaw.{side}"),
                                   ("back", (0.5*s, 0.6, 0.096), f"hindpaw.{side}")]:
            for j in (-1, 0, 1):
                d = Vector((0.34*j, -1, 0)).normalized()
                p, _ = k.surface(bvh, Vector(centre) + Vector((j*0.077, 0, 0)), d)
                claw = k.ellipsoid(p + d * 0.014, (0.077, 0.092, 0.088), (12, 7))
                colours = {}
                for v in claw.verts:
                    t = (v.co.z - p.z) / 0.088
                    v.co.x = p.x + (v.co.x - p.x) * (1 - 0.53*t)
                    c = Vector((0.093, 0.048, 0.17)).lerp(Vector((0.07, 0.317, 0.565)), 0.5 + 0.5*t)
                    colours[v] = c
                out.setdefault(bone, []).append(k.part(f"Claw{foot}{side}{j}", claw, mats["M_Claw"], smooth=True,
                                                       colours=colours, label=f"{k.side(s)} {foot} claws", group="Claws"))
    return out


def build_skin_lightning(body, mats: dict) -> list:
    """Forks curl over the temples, shoulders and haunches, pinned to the hide."""
    bvh = k.body_bvh(body)
    parts = []
    for s in (-1, 1):
        for i, (origin, start, end) in enumerate([
            ((0.15, -1, 1.25), (0.475, -0.03, 0.63), (0.723, -0.368, -0.091)),
            ((0.4, -0.5, 0.95), (0.31, -0.36, 0.51), (0.52, -0.35, -0.24)),
            ((0.22, 0.26, 1.03), (0.23, -0.3, 0.64), (0.62, 0.18, 0.02)),
            ((0.4, 0.57, 0.82), (0.28, 0.34, 0.52), (0.45, 0.18, -0.23)),
        ]):
            path = st.arc_points(start, end, kinks=8, jitter=0.073, seed=26+3*i+s)
            runs = [path]
            if i < 3:  # leave the rolling haunch a single bolt so its fork cannot fold in the walk
                runs.append(st.arc_points(path[5], path[5] + Vector((0, 0.22, -0.18)), 3, 0.15, seed=i))
            for j, run in enumerate(runs):
                pts = []
                for aim in run:
                    p, n = k.surface(bvh, sx(origin, s), sx(aim, s))
                    pts.append(p+n*0.006)
                # Keep the fork attached at its root, even where two rays hit almost the same spot.
                clean = [pts[0]]
                for p in pts[1:]:
                    if (p - clean[-1]).length > 0.031:
                        clean.append(p)
                radius = 0.013 if not j else 0.008
                widths = [radius * max(0.15, math.sin(math.pi * m / (len(clean)-1))**0.5)
                          for m in range(len(clean))]
                parts.append(k.part(f"Spark{s}{i}{j}", stroke(clean, widths, 5), mats["M_Arc"],
                                    label="Skin lightning", group="Lightning"))
    return parts


def cloud_weights(body):
    """Spread the compression of the high mantle and the outsides of the elbows over a long bend."""
    for v in body.data.vertices:
        x, y, z = v.co
        side = "L" if x > 0 else "R"
        mantle = k.smoothstep(1.1, 1.45, z) * k.smoothstep(0.12, -0.31, y)
        arm = k.smoothstep(-0.09, -0.46, y) * k.smoothstep(-1.12, -0.83, y)
        arm *= k.smoothstep(0.14, 0.44, abs(x)) * k.smoothstep(0.15, 0.38, z) * k.smoothstep(1.25, 0.81, z)
        if mantle:
            t = k.smoothstep(-0.24, -1.27, y)
            weights = {"head": t*t, "neck": 2*t*(1-t), "chest": (1-t)**2}
            blend = mantle
        elif arm:
            # A constant rate through the elbow leaves room for the deep crouch at contact.
            t = max(0.0, min(1.0, (z - 0.155) / 0.852))
            weights = {"forearm." + side: 1-t, "upperarm." + side: t}
            blend = arm
        else:
            continue
        for g in v.groups:
            g.weight *= 1 - blend
        for name, weight in weights.items():
            if weight:
                group = body.vertex_groups.get(name) or body.vertex_groups.new(name=name)
                group.add([v.index], weight * blend, "ADD")


def pin_face(body):
    """The brow, snout and jaw must move as one with their close-fitting details on the lunge."""
    # Smooth the weight changes across the cloud banks where the neck folds into the back.
    bpy.context.view_layer.objects.active = body
    for v in body.data.vertices:
        v.select = v.co.z > 0.42 and v.co.y < 0.0
    body.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.object.vertex_group_smooth(group_select_mode="ALL", factor=0.75, repeat=6)
    bpy.ops.object.mode_set(mode="OBJECT")
    for v in body.data.vertices:
        weight = k.smoothstep(-0.893, -1.146, v.co.y) * k.smoothstep(0.53, 0.756, v.co.z)
        if weight:
            for g in v.groups:
                g.weight *= 1 - weight
            body.vertex_groups["head"].add([v.index], weight, "ADD")


# ---- 4. skeleton -----------------------------------------------------------------------------
SPINE = [(0, 0.62, 0.9), (0, 0.1, 0.95), (0, -0.42, 1.02), (0, -0.7, 1.06), (0, -0.92, 1.08), (0, -1.45, 1.0)]
SPECS, LEGS = k.quadruped_bones(SPINE, FRONT, HIND, TAIL)
TAIL_BONES = k.tail_bones(SPECS)
GROUND = 0.08
FLOOR = 0.04


# ---- 5. clips --------------------------------------------------------------------------------
IDLE_FRAMES = 105  # 3.5 s


def idle_pose(t: float) -> tuple:
    """A slow, thunderous breath (the chest swelling), the head swaying, the tail sweeping."""
    w = 2 * math.pi * t
    b = math.sin(w)
    rot = {
        "hips": (0, 1.0 * math.sin(w + 0.4), 0),
        "spine": (1.0 * b, 0, 0),
        "chest": (-1.6 * b, -0.8 * math.sin(w + 0.4), 0),
        "neck": (1.8 * math.sin(w + 0.8), 0, 3.0 * math.sin(w - 0.3)),
        "head": (-2.0 * math.sin(w + 1.3), 1.5 * math.sin(w), 4.0 * math.sin(w - 0.5)),
    }
    for i, bone in enumerate(TAIL_BONES, start=1):
        rot[bone] = (2.0 * math.sin(w - 0.6 * i), 0, 8 * math.sin(w - 0.7 * i))
    loc = {"hips": (0, 0, -0.008 * (1 - math.cos(2 * w)) / 2)}
    scale = {"chest": 1.0 + 0.012 * (1 - math.cos(w)) / 2}
    return rot, loc, scale


ATTACK_FRAMES = 54
ATTACK_KEYS = [
    (0, {}, {}, {}),
    # anticipation: it rears back, chest up, head thrown up in a roar
    (16, {"hips": (-4, 0, 0), "chest": (-6, 0, 0), "neck": (-12, 0, 0), "head": (-14, 0, 0)},
     {"hips": (0, 0.05, -0.02)}, {"chest": 1.03}),
    (20, {"hips": (-4, 0, 0), "chest": (-6, 0, 0), "neck": (-14, 0, 0), "head": (-16, 0, 0)},
     {"hips": (0, 0.05, -0.02)}, {"chest": 1.035}),
    # the lunge: head and chest slam forward and down, biting
    (26, {"hips": (5, 0, 0), "chest": (6, 0, 0), "neck": (14, 0, 0), "head": (12, 0, 0)},
     {"hips": (0, -0.08, -0.03)}, {}),
    (29, {"hips": (6, 0, 0), "chest": (8, 0, 0), "neck": (17, 0, 0), "head": (14, 0, 0)},
     {"hips": (0, -0.09, -0.045)}, {}),
    (36, {"hips": (2, 0, 0), "chest": (2, 0, 0), "neck": (5, 0, 3), "head": (3, 0, -4)}, {"hips": (0, -0.05, -0.02)}, {}),
    (45, {"neck": (-1, 0, 0), "head": (-1, 0, 0)}, {"hips": (0, -0.005, 0.004)}, {}),
    (54, {}, {}, {}),
]
TAIL_FOLLOW = {"tail.1": (3.0, -0.8, 0.0), "tail.2": (5.0, -0.9, 0.0), "tail.3": (7.0, -1.0, 0.0)}


def attack_pose(t: float) -> tuple:
    frame = t * ATTACK_FRAMES
    rot, loc, scale = k.keyed(ATTACK_KEYS, frame)
    return k.follow(rot, ATTACK_KEYS, frame, "hips", TAIL_FOLLOW), loc, scale


HIT_FRAMES = 27
HIT_KEYS = [
    (0, {}, {}, {}),
    (4, {"hips": (-2, 0, 2), "chest": (-5, 0, 4), "neck": (-9, 0, 5), "head": (-10, 0, -7)}, {"hips": (0, 0.05, -0.03)}, {}),
    (11, {"hips": (-2, 0, 0), "chest": (-3, 0, 1), "neck": (-3, 0, 2), "head": (-2, 0, -2)}, {"hips": (0, 0.035, -0.02)}, {}),
    (18, {"chest": (1.5, 0, 0), "neck": (1.5, 0, 0), "head": (1, 0, 0)}, {"hips": (0, 0.005, 0)}, {}),
    (27, {}, {}, {}),
]


def hit_pose(t: float) -> tuple:
    frame = t * HIT_FRAMES
    rot, loc, scale = k.keyed(HIT_KEYS, frame)
    return k.follow(rot, HIT_KEYS, frame, "hips", TAIL_FOLLOW), loc, scale


WALK_FRAMES = 36


def walk_pose(t: float) -> tuple:
    """A heavy stomping trot on the spot: short steps, a big body roll and bob."""
    rot, loc, scale = k.quad_walk(t, swing=14, fold=24, bob=0.02, sink=0.02, tail=TAIL_BONES, tail_swing=7, roll=4)
    return rot, loc, scale


def clips(rig, body) -> None:
    k.build_clips(rig, idle_pose, k.sampled(attack_pose, ATTACK_FRAMES), idle_frames=IDLE_FRAMES, idle_step=1,
                  extra={"hit": k.sampled(hit_pose, HIT_FRAMES), "walk": k.sampled(walk_pose, WALK_FRAMES, loop=True)})
    print("planted feet, out of reach (m):", k.plant_feet(rig, ["attack", "hit", "idle"], LEGS, GROUND, FLOOR, release=6))
    print("feet raised to the ground (m):", k.lift_feet(rig, ["walk", "attack", "hit", "idle"], LEGS, FLOOR))
    print("soles raised to the ground (m):", k.ground_soles(rig, body, ["walk", "attack", "hit", "idle"], LEGS))


def main() -> None:
    a = k.args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = k.materials(PALETTE)
    body = k.soft_body("Stormzilla", body_blobs(), VOXEL, TRI_BUDGET_BODY, relax=RELAX)
    bolts = build_skin_lightning(body, mats)
    # Bake the light spill from the actual bolt positions so each branch lights its own cloud.
    points = [v.co for bolt in bolts for v in bolt.data.vertices]
    sparks = KDTree(len(points))
    for i, co in enumerate(points):
        sparks.insert(co, i)
    sparks.balance()
    k.paint_fields(body, base_colour, lambda co, n: masks(co, sparks))
    k.bake_body(body, TITAN_ID, shade, a.blend_dir, a.texture_size, roughness=0.8, ao=0.63, top=0.08, keep_paint=True)
    k.bake_glow(body, TITAN_ID, shade, a.blend_dir, a.texture_size, strength=0.62)
    face = build_face(body, mats)
    spikes = build_spikes(body, mats)
    rig = k.build_rig("Stormzilla", SPECS)
    k.skin_body(body, rig)
    pin_face(body)
    k.attach_parts(body, {"head": face, "skin": bolts, **spikes})
    for surface in [body, *bolts]:
        cloud_weights(surface)
    clips(rig, body)
    # Skip Blender's desktop thumbnail cache on headless Windows builds.
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    k.finish(TITAN_ID, a, body, rig, face + bolts + [p for ps in spikes.values() for p in ps])


main()
