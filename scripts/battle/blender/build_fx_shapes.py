"""Small painted burst meshes for Titan Tamers. Run in background Blender 5.x with
--out <file.glb> --preview <sheet.png>. The shader supplies colour and gloss.
All coordinates below are Z up. UV values refer to the final, Y-up glTF.
"""

import argparse
import json
import struct
import sys
from math import atan2, cos, pi, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree


class Shape:
    """Indexed sections share their edges, including at forks and water beads."""

    def __init__(self):
        self.points = []
        self.tones = []
        self.faces = []
        self.flow = {}

    def point(self, xyz, tone):
        self.points.append(V(xyz))
        self.tones.append(max(.45, min(1., tone)))
        return len(self.points) - 1

    def join(self, a, b):
        """Join closed sections. A single vertex makes a pole."""
        for i in range(max(len(a), len(b))):
            j = i + 1
            if len(a) == 1:
                self.faces.append((a[0], b[j % len(b)], b[i]))
            elif len(b) == 1:
                self.faces.append((a[i], a[j % len(a)], b[0]))
            else:
                assert len(a) == len(b)
                self.faces.append((a[i], a[j % len(a)], b[j % len(b)], b[i]))

    def double(self, a, b):
        """Fan out to twice the section count, keeping corresponding radii aligned."""
        assert len(b) == 2 * len(a)
        for i, v in enumerate(a):
            w = a[(i + 1) % len(a)]
            l, m, r = b[2*i], b[2*i+1], b[(2*i+2) % len(b)]
            self.faces.extend([(v, l, m), (v, m, w), (w, m, r)])

    def pole(self, xyz, tone):
        return [self.point(xyz, tone)]

    def oval(self, n, x, z, rx, ry, tone):
        return [self.point((x + rx*cos(a), ry*sin(a), z), tone - .075*sin(a))
                for a in (tau*i/n for i in range(n))]

    def fit_width(self, width):
        xs = [p.x for p in self.points]
        for p in self.points:
            p.x *= width / (max(xs) - min(xs))


def fork(s, ring, centre):
    """Split a stalk into two closed sections with a common dividing edge."""
    q = len(ring) // 4
    left = ring[q:3*q+1] + [centre]
    right = ring[3*q:] + ring[:q+1] + [centre]
    return left[-1:] + left[:-1], right[q:] + right[:q]


def leaf():
    s = Shape()
    stem = s.oval(4, 0, 0, .019, .016, .55)
    s.faces.append(stem)
    # Broad wings curl towards the viewer. The bright spine sits between two
    # narrow painted furrows. Stagger the two margins like a hand-cut scallop.
    rows = [(.115, .023, .018, .000), (.21, .134, .046, .012),
            (.36, .198, .076, .022), (.49, .226, .090, .026),
            (.61, .202, .086, .019), (.72, .192, .060, .009),
            (.865, .104, -.002, -.020)]
    for i, (z, width, bow, bend) in enumerate(rows):
        full = min(1, width / .17)
        section = []
        margin = .86 if i%2 else .54
        for x, y, tone in [(1, -.060, margin), (.55, .022, .51), (0, .047, .95),
                           (-.55, .022, .50), (-1, -.066, margin), (-.24, -.010, .45),
                           (0, -.067, 1), (.24, -.010, .45)]:
            wave = .045 * (-1)**i if abs(x) == 1 else 0
            if abs(x) == 1 and i in (2, 4):
                wave -= .08*x
            section.append(s.point((bend + width*(x + wave), bow + y*(.24+.76*full),
                                    z + .027*x*full), tone - .14*(1-full)))
        if i == 0:
            s.double(stem, section)
        else:
            s.join(stem, section)
        stem = section
    s.join(stem, s.pole((-.078, -.113, 1), 1))
    s.fit_width(.45)
    return s


def sprig():
    s = Shape()
    foot = s.oval(8, 0, 0, .021, .017, .50)
    s.faces.append(foot)
    bud = s.oval(8, 0, .12, .043, .028, .58)
    s.join(foot, bud)
    left, right = fork(s, bud, s.point((0, 0, .135), .45))
    for side, prev, length, rise in [(-1, left, .246, .185), (1, right, .354, .326)]:
        for t, radius in [(.13, .038), (.34, .094), (.56, .112), (.79, .075)]:
            section = []
            for x, y, tone in [(1, -.4, .63), (.43, .54, .94), (-.43, .54, .49),
                               (-1, -.4, .68), (-.24, -.11, .45), (.08, -.72, 1)]:
                w = radius * rise / .326
                if abs(x) == 1 and t == .34:
                    x *= .78
                section.append(s.point((side*(.020 + (length-.020)*t) + x*w*.72,
                                        .043*sin(pi*t) + y*w*.66,
                                        .12 + t*rise + .032*sin(pi*t) - side*x*w*.67), tone))
            s.join(prev, section)
            prev = section
        s.join(prev, s.pole((side*length, -.041, .12+rise), 1))
    return s


def petal():
    s = Shape()
    # Two soft lobes with a dipped centre. The outside rolls back at the lip.
    half = [(0, 0), (.092, .088), (.187, .23), (.266, .434), (.287, .60),
            (.246, .738), (.146, .8), (.070, .771), (0, .638)]
    outline = half + [(-x, z) for x, z in half[-2:0:-1]]
    edge = [s.point((x, -.13*(x/.29)**2 - .075*((z-.4)/.4)**2, z), .46+.64*z)
            for x, z in outline]
    for side in (-1, 1):
        ring = [s.point((x*.73, .055 + side*.045 - .129*(x/.29)**2, .45+.75*(z-.45)),
                        .45 if x == 0 else .5+.38*z) for x, z in outline[::2]]
        s.double(ring, edge)
        s.join(ring, s.pole((0, .111 + side*.048, .416), .45))
    return s


def star():
    s = Shape()
    # One padded point and half a valley on either side, swept five times.
    def contour(profile, side):
        ring = []
        for k in range(5):
            a = -k*tau/5
            for x, z, depth, tone in profile:
                ring.append(s.point((x*cos(a)-z*sin(a), depth*side,
                                     x*sin(a)+z*cos(a)), tone + .07*cos(a)))
        return ring

    edge = contour([(-.135, .216, 0, .46), (-.078, .462, 0, .57), (0, .524, 0, .77),
                    (.078, .462, 0, .54), (.135, .216, 0, .46)], 0)
    for side in (-1, 1):
        puff = contour([(-.096, .166, .116, .46), (-.053, .354, .094, .68),
                        (0, .428, .114, 1), (.053, .354, .094, .54),
                        (.096, .166, .116, .46)], side)
        s.join(edge, puff)
        s.join(puff, s.pole((0, .227*side, 0), .94))
    s.fit_width(1)
    return s


def rock(outline, depth, slope):
    """Bevel a hand-shaped stone. Tilt both cut planes and taper the back."""
    bm = bmesh.new()
    rings = []
    for side in (-1, 1):
        ring = [bm.verts.new((x*(1-side*.09) + .046*side,
                              side*(depth + slope*x) + .16*z, z*(1-side*.12))) for x, z in outline]
        bm.faces.new(ring)
        rings.append(ring)
    for i in range(len(outline)):
        a, b = rings
        bm.faces.new((a[i-1], a[i], b[i], b[i-1]))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bmesh.ops.bevel(bm, geom=list(bm.edges)+list(bm.verts), offset=.092,
                    segments=1, affect='EDGES', clamp_overlap=True)
    bm.verts.index_update()
    s = Shape()
    high = max(v.co.z for v in bm.verts)
    low = min(v.co.z for v in bm.verts)
    for v in bm.verts:
        x, y, z = v.co
        # Dark broken faces below the sunlit cut, with mineral flecks on the bevel.
        s.point((x, y, z), .34+.59*(z-low)/(high-low) + .17*sin(9*x-4*y+3*z))
    s.faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    s.fit_width(1)
    return s


def droplet():
    s = Shape()
    prev = s.pole((0, 0, 0), .48)
    for z, r, tone, x in [(.048, .169, .52, 0), (.168, .275, .56, 0),
                          (.317, .309, .58, 0), (.508, .245, .53, .015),
                          (.718, .105, .61, .058)]:
        ring = s.oval(10, x, z, r, r, tone)
        # One reflected glint on either side as the drop spins.
        if z == .508:
            for i in (2,7):
                s.tones[ring[i]] = 1
        s.join(prev, ring)
        prev = ring
    s.join(prev, s.pole((.025, 0, 1), 1))
    return s


def shard():
    s = Shape()
    prev = s.pole((-.065, 0, 0), .62)
    for z, scale in [(.244, 1), (.66, .82), (.789, .81)]:
        ring = []
        for i, r in enumerate([.177, .21, .144, .191, .153, .195]):
            a = i*tau/6 + .23
            tone = .45+.14*z+.28*(i%2) if z != .66 else .99-.53*(i%2)
            ring.append(s.point((scale*r*cos(a)+.04*z, scale*r*sin(a),
                                 z+.052*sin(a*2)), tone))
        s.join(prev, ring)
        prev = ring
    s.join(prev, s.pole((.071, -.035, 1), 1))
    return s


def crown():
    s = Shape()
    # Each bay goes from the valley to the two shoulders of a jet.
    heights = [.92, .64, .83, 1., .71, .87, .59, .98, .76, .94, .68]
    bays = len(heights)
    walls = []
    for side in (1, -1):
        wall = []
        for level in range(3):
            row = []
            for i, h in enumerate(heights):
                for j in range(3):
                    t = (0, .259, .741)[j]
                    wave = sin(i*2.38)
                    lip = .245 + .067*wave if not j else .16+.40*h
                    a = tau*(i + (t if level == 2 else j/3))/bays
                    z = [0, .161 + .024*wave, lip][level]
                    r = [.50, .547, .557 + .266*lip][level] + side*[.052, .035, .017][level]
                    tone = [.45, .49+.08*cos(i*2), 1 if not j else .92][level]
                    row.append(s.point((r*cos(a), r*sin(a), z), tone+.055*side))
                    s.flow[row[-1]] = [0, .21, (.43 if not j else .62) - side*.013][level]
            if wall:
                s.join(wall[-1], row)
            wall.append(row)
        walls.append(wall[-1])
    outer, inner = walls
    for i, h in enumerate(heights):
        k = 3*i
        for j in (k, k+2):
            l = (j+1) % len(outer)
            s.faces.append((outer[j], outer[l], inner[l], inner[j]))
        base = [outer[k+2], inner[k+2], inner[k+1], outer[k+1]]
        a = tau*(i+.5)/bays
        out, tangent = V((cos(a), sin(a), 0)), V((-sin(a), cos(a), 0))
        up = V((0, 0, 1))
        bend = .74+.21*sin(1.77*i)
        axis = cos(bend)*up + sin(bend)*out
        across = cos(bend)*out - sin(bend)*up
        size = .054 + .022*(.5+.5*cos(2.7*i))
        centre = out*(.861+.052*sin(2.23*i)) + up*(h-.91*size) + tangent*(.048*cos(i*3))
        # Give the short jets a rounder head while keeping the outermost spray.
        if h < .9 and abs(out.x) < .94 and abs(out.y) < .94:
            size *= 1.36
        neck = []
        for j in range(4):
            u = pi/4+j*pi/2
            neck.append(s.point(centre-axis*(1.34*size) +
                                size*(.61*cos(u)*across + .78*sin(u)*tangent), .93))
        s.join(base, neck)
        s.flow.update(dict.fromkeys(neck, .77))
        for d, r, tone in [(-.79, .645, .85), (0, 1., .99), (.76, .67, 1)]:
            bead = []
            for j in range(6):
                u = pi/6+j*pi/3
                bead.append(s.point(centre + size*(axis*d + r*(cos(u)*across + sin(u)*tangent)),
                                    tone-.09*cos(u)))
            if d < 0:
                # Extra vertex on each flank of the round drop.
                a0, b, c, e = neck
                s.faces.extend([(a0, b, bead[1]), (a0, bead[1], bead[0]), (b, bead[2], bead[1]),
                                (b, c, bead[3], bead[2]), (c, e, bead[4]), (c, bead[4], bead[3]),
                                (e, bead[5], bead[4]), (e, a0, bead[0], bead[5])])
            else:
                s.join(prev, bead)
            prev = bead
            s.flow.update(dict.fromkeys(bead, .90+.086*d))
        tip = s.pole(centre + size*axis, 1)
        s.flow[tip[0]] = 1
        s.join(prev, tip)
    return s


BUILDERS = {
    "leaf": (leaf, 120),
    "petal": (petal, 70),
    "vine_leafpair": (sprig, 160),
    "star": (star, 160),
    "rock_a": (lambda: rock([(-.49, -.16), (-.29, -.407), (.238, -.36), (.499, -.086),
                             (.371, .285), (-.057, .423), (-.439, .252)], .36, .06), 90),
    "rock_b": (lambda: rock([(-.521, -.085), (-.351, -.252), (.384, -.188), (.52, .004),
                             (.306, .152), (-.236, .254), (-.462, .141)], .289, -.15), 90),
    "rock_c": (lambda: rock([(-.513, -.306), (.181, -.456), (.518, -.286), (.382, .095),
                             (.053, .566), (-.201, .451)], .326, .165), 90),
    "shard": (shard, 40),
    "droplet": (droplet, 100),
    "crown": (crown, 900),
}


def check_topology(name, bm, limit):
    count = len(bm.faces)
    assert count <= limit, (name, count, limit)
    assert all(f.calc_area() > 1e-8 for f in bm.faces), (name, "degenerate face")
    seen = set()
    todo = [next(iter(bm.verts))]
    while todo:
        v = todo.pop()
        if v not in seen:
            seen.add(v)
            todo.extend(e.other_vert(v) for e in v.link_edges)
    assert len(seen) == len(bm.verts), (name, "loose parts")
    assert all(v.is_manifold for v in bm.verts), (name, "pinched or loose vertices")
    border = [e for e in bm.edges if e.is_boundary]
    assert len(border) == (66 if name == "crown" else 0), (name, "unexpected openings")
    assert all(v.co.z == 0 for e in border for v in e.verts), name
    assert all(e.is_boundary or e.is_contiguous for e in bm.edges), (name, "mixed winding")
    # The missing floor lies at z=0 and contributes zero to signed volume.
    volume = sum(a.co.dot(b.co.cross(c.co)) for a, b, c in (f.verts for f in bm.faces)) / 6
    assert volume > 0, (name, "inside out", volume)
    bm.faces.index_update()
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm)
    for i, j in tree.overlap(tree):
        if i < j:
            a, b = bm.faces[i], bm.faces[j]
            assert set(a.verts).intersection(b.verts), (name, "self intersection", i, j)


def paint_uvs(me, shape):
    colors = me.color_attributes.new(name="Tone", type='FLOAT_COLOR', domain='POINT')
    for dst, t in zip(colors.data, shape.tones):
        dst.color = (t, t, t, 1)
    me.color_attributes.active_color = colors
    uv = me.uv_layers.new(name="UVMap")
    low = [min(p[i] for p in shape.points) for i in range(3)]
    span = [max(p[i] for p in shape.points)-low[i] for i in range(3)]
    for face in me.polygons:
        # Project on the dominant plane for the tint-only pieces.
        axes = sorted(range(3), key=lambda i: abs(face.normal[i]))
        u, v = sorted(axes[:2])
        for index in face.loop_indices:
            vertex = me.loops[index].vertex_index
            p = shape.points[vertex]
            x, y = (p[u]-low[u])/span[u], (p[v]-low[v])/span[v]
            if me.name == "crown":
                x = atan2(p.y, p.x) / tau % 1
                if x < 1e-6 and face.center.y < 0:
                    x = 1.
                # Normalize each jet to its own bead, including the short ones.
                y = shape.flow[vertex]
            # Blender's exporter flips the vertical texture coordinate.
            uv.data[index].uv = (x, 1-y)


def build(name, shape, limit):
    me = bpy.data.meshes.new(name)
    me.from_pydata(shape.points, [], shape.faces)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    check_topology(name, bm, limit)
    for face in bm.faces:
        face.smooth = name != "shard"
    if name.startswith("rock_"):
        # Broad fractures stay planar. Let only the narrow bevels roll into them.
        bm.verts.index_update()
        normals = [sum((f.normal * f.calc_area() for f in v.link_faces), V()).normalized() for v in bm.verts]
    bm.to_mesh(me)
    bm.free()
    if name.startswith("rock_"):
        me.update()
        me.normals_split_custom_set([
            normals[me.loops[i].vertex_index].lerp(face.normal, .58).normalized()
            for face in me.polygons for i in face.loop_indices
        ])
    me.update()
    paint_uvs(me, shape)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def export_check(objects, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    result = bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', export_yup=True,
                                       export_materials='NONE', export_normals=True, export_texcoords=True,
                                       export_vertex_color='ACTIVE', export_active_vertex_color_when_no_material=True,
                                       export_animations=False)
    assert result == {'FINISHED'}
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20+n])
    assert not doc.get("materials")
    assert len(doc["nodes"]) == len(doc["meshes"]) == len(objects)
    for mesh in doc["meshes"]:
        prim, = mesh["primitives"]
        assert {"NORMAL", "TEXCOORD_0", "COLOR_0"} <= prim["attributes"].keys(), mesh["name"]
    counts = {ob.name: len(ob.data.polygons) for ob in objects}
    for ob in objects:
        bpy.data.objects.remove(ob, do_unlink=True)
    result = bpy.ops.import_scene.gltf(filepath=str(path))
    assert result == {'FINISHED'}
    bpy.context.view_layer.update()
    print("Mesh             Tris  Limit    X      Y      Z")
    imported = []
    for name, (_, limit) in BUILDERS.items():
        ob = bpy.data.objects[name]
        imported.append(ob)
        assert ob.matrix_world.is_identity, name
        me = ob.data
        assert len(me.polygons) == counts[name] and me.uv_layers, name
        colors = me.color_attributes[0].data
        rgb = [v.color[:3] for v in colors]
        assert all(r == g == b and .449 <= r <= 1 for r, g, b in rgb), name
        assert min(rgb)[0] < .65 and max(rgb)[0] > .9, name
        print(f"{name:15} {counts[name]:4}   {limit:4}  " + "  ".join(f"{d:.3f}" for d in ob.dimensions))
    print(f"Round trip OK, COLOR_0 on {len(imported)} meshes, {len(data)} bytes")
    return imported


def preview(objects, path):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x, scene.render.resolution_y = 1600, 1200
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = 'Standard'
    scene.world.color = (.172,)*3
    shading = scene.display.shading
    shading.light = 'STUDIO'
    shading.studio_light = 'studio.sl'
    shading.color_type = 'VERTEX'
    shading.show_object_outline = False
    shading.show_specular_highlight = True
    scene.display.render_aa = '16'
    cam = bpy.data.objects.new("Sheet", bpy.data.cameras.new("Sheet"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = 4
    cam.location.z = 10
    for i, ob in enumerate(objects):
        ob.rotation_mode = 'XYZ'  # the glTF import leaves quaternions
        ob.rotation_euler = (-pi/2+.31, 0, 0)
        ob.rotation_euler.rotate_axis('Z', -.394)
        rot = ob.rotation_euler.to_matrix()
        points = [rot @ v.co for v in ob.data.vertices]
        mid, span = [], []
        for j in range(2):
            lo, hi = min(p[j] for p in points), max(p[j] for p in points)
            mid.append(.5*(lo+hi))
            span.append(hi-lo)
        wide = ob.name == "crown"
        scale = min((1.75 if wide else .805)/span[0], .805/span[1])
        ob.scale = (scale,)*3
        ob.location = (i%4-1.5+.5*wide-scale*mid[0], 1-i//4-scale*mid[1], 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(path)
    result = bpy.ops.render.render(write_still=True)
    assert result == {'FINISHED'}
    assert path.stat().st_size > 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--preview", required=True, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.world = bpy.data.worlds.new("Grey")
    objects = [build(name, fn(), limit) for name, (fn, limit) in BUILDERS.items()]
    preview(export_check(objects, args.out.resolve()), args.preview.resolve())


if __name__ == "__main__":
    main()
