"""Builds every person of the game but the tamer, in headless Blender: the townspeople's eight models
(assets/story/people/<name>.glb), the healer (assets/story/buildings/medical/healer.glb) and the gym leader
(assets/story/buildings/gym/leader.glb). Needs Blender 5.0 or newer (made with 5.3). Never run it in a live
Blender window. From the repo root:

  blender -b --factory-startup -P scripts/story/blender/build_people.py -- [--only kid,healer] [--blend-dir <dir>]
      [--size 1024] [--look <dir>]

Each person is one skinned mesh with one material, a colour and a normal texture (their JPEGs beside the GLB, as
Godot takes them out), the blend shapes `blink` and `talk` (the mouth), and the clips idle, fidget, talk, wave and walk. The parts are in
people_kit.py (head, face, hands, paint), people_clothes.py, people_hair.py and people_motion.py. Their colours
lie in the mesh: scripts/story/people_paint.gd dresses one model as many people. --look also saves a quick
picture of each (front and back) to a folder.
"""

import argparse
import math
import os
import sys
import traceback

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import keeper_kit
import people_clothes as wear
import people_hair as hairs
import people_kit as kit
import people_motion as motion
import room_paint
import tamer_body as base

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
PEOPLE = "assets/story/people"
HEALER = "assets/story/buildings/medical"
GYM = "assets/story/buildings/gym"

# ---------------------------------------------------------------- the builds

GROWN = [(0.0, 0.0), (0.10, 0.104), (0.45, 0.490), (0.80, 0.872), (0.905, 0.985), (1.08, 1.165), (1.25, 1.350), (1.30, 1.398), (1.36, 1.455)]
"""A grown-up's heights beside the tamer's: longer legs, shoulders at 1.35 m (where the gym leader's cape sits)."""
GROWN_HEAD = (1.566, 0.965)

BUILDS = {
    "kid": motion.Build(),
    "small": motion.Build(size=0.965),
    "man": motion.Build(GROWN, GROWN_HEAD, [(0.45, 1.06), (0.80, 1.02), (0.95, 1.06), (1.10, 1.13), (1.22, 1.17), (1.30, 1.10), (1.36, 1.05)],
                        [(0.45, 1.06), (0.80, 1.06), (0.95, 1.08), (1.12, 1.13), (1.25, 1.10), (1.36, 1.05)], 1.10),
    "woman": motion.Build(GROWN, GROWN_HEAD, [(0.45, 0.98), (0.80, 1.05), (0.95, 0.94), (1.10, 0.99), (1.22, 1.02), (1.30, 0.98), (1.36, 0.95)],
                          [(0.45, 0.98), (0.80, 1.04), (0.95, 0.96), (1.13, 1.06), (1.25, 1.0), (1.36, 0.95)], 0.96),
    "old_man": motion.Build(GROWN, GROWN_HEAD, [(0.45, 1.04), (0.80, 1.08), (0.95, 1.16), (1.10, 1.14), (1.22, 1.11), (1.30, 1.06), (1.36, 1.03)],
                            [(0.45, 1.04), (0.80, 1.12), (0.95, 1.26), (1.10, 1.20), (1.25, 1.08), (1.36, 1.03)], 1.06, 0.975),
    "old_woman": motion.Build(GROWN, GROWN_HEAD, [(0.45, 1.06), (0.80, 1.14), (0.95, 1.13), (1.10, 1.09), (1.22, 1.04), (1.30, 1.0), (1.36, 0.97)],
                              [(0.45, 1.06), (0.80, 1.14), (0.95, 1.18), (1.12, 1.16), (1.25, 1.04), (1.36, 0.97)], 1.02, 0.94),
}


# ---------------------------------------------------------------- who wears what

def legs_and_feet(style: str, socks: float = 0.0) -> list:
    """Shoes, and bare legs with socks up to `socks` when they show."""
    out = []
    for s, tag in ((-1.0, "L"), (1.0, "R")):
        if socks > 0.0:
            out.append(wear.bare_leg(s, tag, socks))
        out += wear.shoe(s, tag, style)
    return out


def boy() -> list:
    """A hoodie with a kangaroo pocket, shorts and trainers."""
    top = wear.top("rolled", "band")
    tree = base.bvh_of(top)
    pocket = wear.patch(tree, [(-0.070, 0.958), (-0.050, 1.022), (0.0, 1.024), (0.050, 1.022), (0.070, 0.958), (0.066, 0.944), (0.0, 0.942), (-0.066, 0.944)], 0.0065, "top", kit.torso_weights, name="pocket")
    parts = [top, wear.neckline("under"), pocket, wear.trousers("shorts")]
    for s in (-1, 1):
        parts.append(wear.piping(tree, [(s * x, z) for x, z in [(0.072, 0.956), (0.060, 0.989), (0.050, 1.021)]], 0.005, "trim", 0.008))
        parts.append(wear.piping(tree, [(s * x, z) for x, z in [(0.039, 1.124), (0.076, 1.138), (0.110, 1.152), (0.132, 1.160)]], 0.009, "trim"))
    parts.append(wear.patch(tree, [(0, 1.154), (0.037, 1.11), (0, 1.063), (-0.037, 1.11)], 0.008, "metal", kit.torso_weights))
    return parts + wear.hood(tree) + legs_and_feet("trainer", 0.248)


def tinkerer() -> list:
    """Dungarees over a striped tee, the legs turned up over boots."""
    top = wear.top("short", "tucked")
    tree = base.bvh_of(top)
    trousers = wear.trousers("long", 1.02)
    bib = wear.braces(tree)
    pocket = base.bvh_of(bib[1])
    gear = []
    for k in range(32):
        a = math.tau * (k + 0.5) / 32
        r = 0.030 if k % 4 < 2 else 0.022
        gear.append((r * math.sin(a), 1.045 + r * math.cos(a)))
    cog = wear.patch(pocket, gear, 0.005, "trim", kit.torso_weights)
    waist = wear.stripe(0.916, 0.155, 0.128, 0.051, "bottom")
    bib.append(wear.piping(base.bvh_of(bib[0]), [(-0.043, 1.081), (0, 1.081), (0.043, 1.081)], 0.005, "shoes", 0.008))
    return [top, wear.neckline("top"), trousers, waist, cog, wear.buttons(base.bvh_of(cog), [1.045], "shoes", size=0.011)] + bib + wear.bare_arms() + legs_and_feet("shoe")


def girl() -> list:
    """A pinafore dress over a puffed blouse, long socks."""
    top = wear.top("short", "tucked")
    tree = base.bvh_of(top)
    skirt = wear.skirt(0.50, 1.0, "bottom", 8, band_colour="trim")
    bib = wear.braces(tree)
    bodice = wear.flower(base.bvh_of(bib[1]), 0, 1.045, 0.033, "trim", 0.005)
    sash = wear.stripe(0.916, 0.155, 0.128, 0.043, "trim")
    bow = wear.bow((0, -0.128, 0.914), 0.051, "trim", "hips", -kit.Y)
    return [top, wear.collar(tree, "trim", 0.8, 0.5), wear.neckline("trim"), skirt, sash] + bib + bodice + bow + wear.bare_arms() + legs_and_feet("shoe", 0.345)


def explorer() -> list:
    """An open jacket with a scarf, shorts, high socks and boots: the kid who is always out."""
    top = wear.top("rolled", "band")
    tree = base.bvh_of(top)
    parts = [top, wear.neckline("under"), wear.placket(tree, 0.900, 1.235, "trim", 0.0085), wear.trousers("shorts")]
    parts.append(wear.patch(tree, wear.rounded(-0.074, 1.108, 0.038, 0.040), 0.007, "bottom", kit.torso_weights, name="pocket"))
    parts.append(wear.piping(tree, [(-0.11, 1.146), (-0.074, 1.137), (-0.036, 1.146)], 0.008, "trim", 0.010))
    parts.append(wear.buttons(base.bvh_of(parts[-2]), [1.117], "metal", -0.074, 0.009))
    parts.append(wear.piping(tree, [(-0.115, 1.14), (-0.065, 1.115), (0, 1.10), (0.065, 1.115), (0.115, 1.14)], 0.013, "trim", side=-1))
    return parts + wear.scarf("extra") + legs_and_feet("boot", 0.36)


def man() -> list:
    """A shirt with rolled sleeves under a waistcoat, trousers with a belt, boots."""
    top = wear.top("rolled", "tucked", 0.98)
    tree = base.bvh_of(top)
    parts = [top, wear.collar(tree, "top", 1.0, 1.0), wear.neckline("under"), wear.placket(tree, 1.080, 1.235, "top", 0.011), wear.buttons(tree, [1.150, 1.195], "trim", 0.0, 0.0058)]
    tie = wear.bow((0, 0.110, 1.214), 0.048, "shoes", kit.torso_weights, kit.Y)
    return parts + tie + wear.vest(tree) + [wear.trousers("long", 1.0)] + wear.belt() + legs_and_feet("shoe")


def woman() -> list:
    """A blouse, a long skirt and an apron with a pocket and a bow."""
    top = wear.top("rolled", "tucked", 0.98)
    tree = base.bvh_of(top)
    skirt = wear.skirt(0.30, 0.85, "bottom", 8, band_colour="trim")
    apron = wear.apron(tree, base.bvh_of(skirt), 0.44)
    pocket = wear.patch(base.bvh_of(apron[0]), wear.rounded(0.0, 0.745, 0.050, 0.038), 0.005, "extra", wear.skirt_weights(), name="pocket")
    bib = base.bvh_of(apron[1])
    embroidery = wear.flower(bib, 0, 1.091, 0.043, "bottom", 0.005)
    embroidery.append(wear.piping(bib, [(0, 1.061), (0.002, 1.028), (-0.005, 0.985)], 0.0035, "bottom", 0.003))
    for s in (-1, 1):
        embroidery.append(wear.patch(bib, wear.leaf(0.021 * s, 1.012 + s * 0.009, 0.026, 0.95 * s), 0.005, "bottom", kit.torso_weights))
    edging = wear.piping(base.bvh_of(apron[0]), [(-0.049, 0.781), (0, 0.781), (0.049, 0.781)], 0.007, "bottom", 0.008, wear.skirt_weights())
    return [top, wear.collar(tree, "trim", 0.9, 0.7), wear.neckline("under"), skirt, edging] + apron + embroidery + [pocket] + legs_and_feet("shoe", 0.20)


def grandpa() -> list:
    """A knitted cardigan with big buttons over a shirt, loose trousers, soft shoes."""
    top = wear.top("long", "loose", 1.0)
    tree = base.bvh_of(top)
    parts = [top, wear.collar(tree, "under", 1.0, 0.9), wear.neckline("under"), wear.placket(tree, 0.840, 1.225, "trim", 0.013), wear.buttons(tree, [0.88, 0.95, 1.02, 1.09, 1.16], "metal", 0.0, 0.0085)]
    parts += [wear.patch(tree, wear.rounded(s * 0.086, 0.925, 0.034, 0.036), 0.0055, "top", kit.torso_weights, name="pocket") for s in (-1.0, 1.0)]
    for s in (-1, 1):
        parts.append(wear.piping(tree, [(s * x, 0.96) for x in (0.052, 0.086, 0.12)], 0.009, "under", 0.009))
    return parts + [wear.trousers("long", 1.06)] + legs_and_feet("shoe")


def grandma() -> list:
    """A long dress under a knitted shawl with a brooch."""
    top = wear.top("long", "tucked", 1.0)
    tree = base.bvh_of(top)
    skirt = wear.skirt(0.24, 0.80, band_colour="extra")
    return [top, wear.collar(tree, "trim", 0.8, 0.6), wear.neckline("trim"), skirt] + wear.shawl(tree) + legs_and_feet("shoe", 0.20)


def healer() -> list:
    """The healer's long white coat, trimmed in red, with a red heart, over a red skirt."""
    top = wear.top("rolled", "tucked", 1.0)
    tree = base.bvh_of(top)
    parts = [top, wear.collar(tree, "trim", 1.0, 0.9), wear.neckline("under"), wear.placket(tree, 0.930, 1.232, "trim", 0.0085)]
    skirt = wear.skirt(0.43, 0.30)
    tails = wear.coat_tails([base.bvh_of(skirt)], "top", 0.50)
    parts += [skirt, tails] + wear.belt(0.936, "bottom", 0.026)
    parts.append(wear.patch(tree, wear.heart(-0.070, 1.150, 0.036), 0.0065, "red", kit.torso_weights, name="heart"))
    parts.append(wear.buttons(tree, [1.023, 1.096, 1.169], "metal", 0.027, 0.009))
    for s in (-1, 1):
        parts.append(wear.piping(base.bvh_of(tails), [(s * x, z) for x, z in [(0.067, 0.771), (0.106, 0.765), (0.142, 0.771)]], 0.009, "trim", weights=wear.skirt_weights(0.6)))
    return parts + legs_and_feet("shoe", 0.345)


def leader() -> list:
    """Hazel's gym clothes: a short jacket with gold bands and our gold leaf, shorts over leggings, tall boots."""
    top = wear.top("rolled", "band", 1.0)
    tree = base.bvh_of(top)
    parts = [top, wear.collar(tree, "trim", 1.15, 1.1), wear.neckline("under"), wear.placket(tree, 0.900, 1.235, "trim", 0.0095)]
    pin = wear.patch(tree, wear.leaf(-0.070, 1.145, 0.045), 0.0065, "metal", kit.torso_weights, name="pin")
    parts.extend([pin, wear.piping(base.bvh_of(pin), [(-0.087, 1.114), (-0.070, 1.144), (-0.058, 1.170)], 0.003, "top", 0.003)])
    for s in (-1, 1):
        parts.append(wear.piping(tree, [(s * x, z) for x, z in [(0.010, 0.970), (0.060, 1.001), (0.098, 1.027), (0.131, 1.058)]], 0.010, "trim"))
    parts.append(wear.buttons(tree, [1.026, 1.084, 1.142], "metal", 0.030, 0.009))
    return parts + [wear.trousers("shorts")] + legs_and_feet("boot", 0.36)


class Person:
    """One model: where it goes, its build, clothes, hair and what else is on its head, its face and its ways."""

    def __init__(self, folder: str, build: str, clothes, hair, colours: dict, extras: tuple = (), manner: str = "ease", habit: str = "stretch", stoop: float = 0.0,
                 eyes: tuple = (1.0, 1.0), iris: tuple = ("6a4a2a", "c99a58", "3a2414"), age: float = 0.0, freckles: float = 0.0, hair_level: float = 0.62, pattern=None,
                 room: bool = False) -> None:
        self.folder, self.build, self.clothes, self.hair, self.colours, self.extras = folder, BUILDS[build], clothes, hair, colours, extras
        self.manner, self.habit, self.stoop, self.eyes, self.iris = manner, habit, stoop, eyes, iris
        self.age, self.freckles, self.hair_level, self.pattern, self.room = age, freckles, hair_level, pattern or {}, room


GREEN = ("3f8f63", "a6e08e", "1f5444")
BLUE = ("3f78b0", "a4dcf2", "1f3f6a")
BROWN = ("7a4e2a", "d8a060", "3e2412")
GREY = ("6d7f8c", "c4d6dc", "35434e")

PEOPLE_BUILT = {
    "boy": Person(PEOPLE, "kid", boy, hairs.messy, {"skin": "e9ae86", "hair": "4c2d1d", "top": "d6533c", "bottom": "3f5478", "trim": "f0e4cb", "shoes": "e9e2d4", "under": "f0e4cb", "socks": "f0e8d8"},
                  habit="stretch", iris=BROWN, freckles=0.8, pattern={"top": "yoke"}),
    "tinkerer": Person(PEOPLE, "small", tinkerer, hairs.curls, {"skin": "b97a52", "hair": "2c1a14", "top": "f2c14e", "bottom": "3f5f86", "trim": "f6ecd6", "shoes": "7a4a2c"},
                       habit="scratch", iris=("368d92", "94f1d8", "163d58"), pattern={"top": "stripes"}),
    "girl": Person(PEOPLE, "small", girl, hairs.bob, {"skin": "f2c09c", "hair": "7a3f22", "top": "f6ead2", "bottom": "3f8f8a", "trim": "f6ead2", "shoes": "8a3c34", "socks": "f4eee2"},
                   habit="bounce", iris=BLUE, pattern={"bottom": "border", "bottom_at": 0.548}),
    "explorer": Person(PEOPLE, "kid", explorer, hairs.pigtails, {"skin": "dfa077", "hair": "c98a3c", "top": "4d8f56", "bottom": "7a5a3a", "trim": "f2e2b8", "shoes": "6b4128", "extra": "e0603a", "under": "f4ead6", "socks": "e8dcc4"},
                       habit="chin", iris=("27816e", "8cedaf", "0d3652"), freckles=0.6),
    "man": Person(PEOPLE, "man", man, hairs.short_part, {"skin": "d99a6c", "hair": "3a2418", "top": "e8dcc0", "bottom": "4a4238", "trim": "f3ead2", "shoes": "5a3823", "extra": "3f6a8c", "under": "e8dcc0"},
                  habit="scratch", manner="hip", eyes=(0.92, 0.80), iris=BROWN, pattern={"extra": "check"}),
    "woman": Person(PEOPLE, "woman", woman, hairs.bun, {"skin": "e8b08a", "hair": "8a4526", "top": "e07a5a", "bottom": "6a3f4e", "trim": "f6ead2", "shoes": "5a3426", "extra": "f3e6c8", "under": "f6ead2", "socks": "f0e4d0"},
                    habit="hair", eyes=(0.97, 0.90), iris=("9c592a", "ffcd73", "60243a"), pattern={"top": "dots", "extra": "border", "extra_at": 0.47}),
    "grandpa": Person(PEOPLE, "old_man", grandpa, hairs.elder_sides, {"skin": "e6a982", "hair": "ece6da", "top": "8a5a3c", "bottom": "5a5648", "trim": "d8b98a", "shoes": "4e3222", "under": "efe6d0"},
                      extras=(hairs.beard, hairs.moustache), manner="behind", habit="chin", stoop=0.55, eyes=(0.90, 0.74), iris=BLUE, age=1.0, hair_level=0.86, pattern={"top": "knit"}),
    "grandma": Person(PEOPLE, "old_woman", grandma, hairs.elder_bun, {"skin": "ecb692", "hair": "dcd6d2", "top": "8d6aa8", "bottom": "5e4a7c", "trim": "f4e9d4", "shoes": "4a2f2c", "extra": "e6cfa4", "socks": "e8dcd0"},
                      extras=(hairs.glasses,), manner="clasp", habit="nod", stoop=0.7, eyes=(0.92, 0.80), iris=GREY, age=0.9, hair_level=0.86, pattern={"extra": "knit", "bottom": "border", "bottom_at": 0.31}),
    "healer": Person(HEALER, "woman", healer, hairs.long_wave, {"skin": "f0bd98", "hair": "7a4a30", "top": "f6f2ea", "bottom": "b8323e", "trim": "d2414c", "shoes": "a83238", "under": "fbeee6", "socks": "f6f2ea"},
                     manner="clasp", habit="nod", eyes=(1.0, 0.94), iris=("a04a39", "ffc26c", "602138"), room=True),
    "leader": Person(GYM, "woman", leader, hairs.ponytail, {"skin": "e9ae86", "hair": "9a4a28", "top": "3f8a3c", "bottom": "5a3e2a", "trim": "e0b048", "shoes": "6a4228", "under": "f2e8cc", "socks": "f0e6cc"},
                     manner="hip", habit="nod", eyes=(1.02, 0.97), iris=GREEN, freckles=0.5, pattern={"top": "yoke"}, room=True),
}


# Eye width and height, tilt of the outside corner, brow angle and weight,
# one raised brow, smile width, lift at the corners and opening at rest.
# Distances here are millimetres on the unscaled head.
EXPRESSIONS = {
    "boy":      (1.12, 1.10, 1.6,  1, 1.05, 3, 24, 8,  7),
    "tinkerer": (1.12, 1.16, 0.0, -2, 1.10, 5, 21, 6,  2),
    "girl":     (1.13, 1.13, 1.0, -1, 0.85, 0, 21, 6,  6),
    "explorer": (1.13, 1.04, 3.0,  4, 1.05, 2, 25, 8,  3),
    "man":      (1.09, 1.06, 0.0,  1, 1.30, 3, 24, 7,  1),
    "woman":    (1.10, 1.10, 1.8, -2, 0.95, 1, 23, 7,  4),
    "grandpa":  (1.12, 1.10, 0.0, -3, 1.60, 3, 19, 5,  6),
    "grandma":  (1.08, 1.07, 0.0, -2, 1.10, 0, 22, 7,  2),
    "healer":   (1.09, 1.12, 0.4, -3, 0.85, 0, 22, 6,  3),
    "leader":   (1.11, 1.04, 3.2,  4, 1.05, 2, 24, 7,  5),
}


def set_face(name: str) -> None:
    """The face's own measures (kit's drawing reads them): grown-ups' eyes are smaller and lower-lidded."""
    person = PEOPLE_BUILT[name]
    width, height, tilt, angle, weight, lift, smile, rise, opening = EXPRESSIONS[name]
    kit.look.tilt, kit.look.angle, kit.look.weight = tilt / 1000, angle / 1000, weight
    kit.look.lift, kit.look.smile = lift / 1000, smile / 1000
    kit.look.rise, kit.look.opening = rise / 1000, opening / 1000
    wide, tall = person.eyes[0] * width, person.eyes[1] * height
    kit.EYE_W, kit.EYE_TOP, kit.EYE_LOW = 0.0212 * wide, 0.0200 * tall, 0.0165 * (0.35 + 0.65 * tall)
    kit.SHAPES["blink"], kit.SHAPES["talk"] = [], []
    kit.look.iris, kit.look.iris_light, kit.look.iris_dark = person.iris
    kit.look.age, kit.look.freckles, kit.look.hair_level, kit.look.pattern = person.age, person.freckles, person.hair_level, person.pattern


def parts_of(person: Person) -> list:
    head = kit.head(under_hat=person.hair is hairs.bob)
    tree = base.bvh_of(head)
    parts = [head, kit.neck(), kit.ear(1.0), kit.ear(-1.0)] + kit.face(tree)
    for add in (person.hair, *person.extras):
        parts += add(tree)
    for s, tag in ((-1.0, "L"), (1.0, "R")):
        parts += kit.hand(s, tag)
    parts += person.clothes()
    for ob in parts:
        for o in bpy.context.view_layer.objects:
            o.select_set(o is ob)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return [kit.thin(p) for p in parts]


def build_person(name: str, blend_dir: str, size: int, look_dir: str) -> None:
    person = PEOPLE_BUILT[name]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    set_face(name)
    mesh = base.join(parts_of(person), name.capitalize())
    kit.shading_normals(mesh)
    kit.face_shapes(mesh)
    kit.unwrap(mesh)
    kit.colour_parts(mesh, person.colours)
    base.Painter = kit.PeoplePainter  # the bake's own painter is the tamer's
    base.bake_paint(mesh, name, size, blend_dir)
    finish_material(mesh, name, blend_dir)
    person.build.grow(mesh)
    armature = keeper_kit.rig(name + "_rig", motion.bones(person.build, keeper_kit.bones()))
    mesh.parent = armature
    mesh.modifiers.new("Armature", "ARMATURE").object = armature
    motion.clips(armature, person.build, person.manner, person.habit, person.stoop)
    if look_dir:
        take_look(mesh, armature, os.path.join(look_dir, name))
    if person.room:  # a room's keeper faces +z, out of the room; the others look along -z as the tamer does
        armature.rotation_euler = (0.0, 0.0, math.pi)
    folder = os.path.join(ROOT, person.folder)
    os.makedirs(folder, exist_ok=True)
    export(armature, mesh, os.path.join(folder, name + ".glb"), os.path.join(blend_dir, name + ".blend"))


def finish_material(mesh: bpy.types.Object, name: str, blend_dir: str) -> None:
    """The baked material reads its textures as saved, labelled Non-Color, so the JPEGs carry no colour profile
    (Godot's JPEG reader refuses one; room_paint.paint_and_bake), times the mesh's colours."""
    mat = mesh.data.materials[0]
    mat.name = "M_People_" + name
    for node in mat.node_tree.nodes:
        if node.type == "TEX_IMAGE":
            baked = node.image
            image_name = baked.name
            baked.name = image_name + "-baked"
            img = bpy.data.images.load(os.path.join(os.path.abspath(blend_dir), image_name + ".png"))
            img.colorspace_settings.name = "Non-Color"
            img.name = image_name
            node.image = img


def export(armature: bpy.types.Object, mesh: bpy.types.Object, glb: str, blend: str) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    armature.select_set(True)
    mesh.select_set(True)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", use_selection=True, export_yup=True, export_materials="EXPORT", export_image_format="JPEG", export_jpeg_quality=88,
                              export_animations=True, export_animation_mode="ACTIONS", export_force_sampling=True, export_frame_step=1, export_anim_slide_to_zero=True,
                              export_def_bones=False, export_skins=True, export_all_influences=False, export_morph=True, export_morph_normal=False, export_morph_animation=False,
                              export_vertex_color="ACTIVE", export_all_vertex_colors=False)
    room_paint.take_out_textures(glb, os.path.dirname(glb))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(blend))
    tris = sum(len(p.vertices) - 2 for p in mesh.data.polygons)
    print("PEOPLE %s tris=%d bones=%d bytes=%d" % (os.path.basename(glb), tris, len(armature.data.bones), os.path.getsize(glb)))


def take_look(mesh: bpy.types.Object, armature: bpy.types.Object, path: str) -> None:
    """Quick pictures in Workbench, posed at the idle's start: the front and the back."""
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "VERTEX"
    scene.render.resolution_x, scene.render.resolution_y = 520, 900
    armature.animation_data.action = bpy.data.actions["idle"]
    scene.frame_set(0)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    bpy.context.collection.objects.link(camera)
    camera.data.lens = 70
    scene.camera = camera
    for shot, eye, at in (("front", (1.4, 4.4, 1.5), (0, 0, 0.86)), ("back", (-1.6, -4.4, 1.7), (0, 0, 0.86)), ("face", (0.35, 1.25, 1.52), (0, 0, 1.46))):
        camera.location = eye
        camera.rotation_euler = (Vector(at) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = "%s-%s.png" % (path, shot)
        bpy.ops.render.render(write_still=True)
    armature.animation_data.action = None
    bpy.data.objects.remove(camera)


def main() -> None:
    parser = argparse.ArgumentParser(description="Builds the game's people.")
    parser.add_argument("--only", default=",".join(PEOPLE_BUILT))
    parser.add_argument("--blend-dir", default=os.path.join(ROOT, ".blend"))
    parser.add_argument("--size", type=int, default=1024)
    parser.add_argument("--look", default="")
    a = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    os.makedirs(a.blend_dir, exist_ok=True)
    failed = []
    for name in a.only.split(","):
        try:
            build_person(name, a.blend_dir, a.size, a.look)
        except Exception:  # the others still get built; the run fails at its end
            traceback.print_exc()
            failed.append(name)
    if failed:
        raise SystemExit("PEOPLE not built: %s" % ", ".join(failed))


if __name__ == "__main__":
    main()
