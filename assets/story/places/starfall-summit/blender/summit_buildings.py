"""Builds Starfall Summit's four enterable buildings' outsides in headless Blender:
the Gap Shop (shop, a log outfitter's post), the Star Dome (gym, an observatory on old stone), the Cloud Inn
(home, a white-board mountain inn) and the Ranger Post (medical, a stone-and-timber rescue hut), as
assets/story/places/starfall-summit/<name>.glb.

Run from the repo root, in headless Blender:
  blender -b --factory-startup --python-exit-code 1 -P assets/story/places/starfall-summit/blender/summit_buildings.py -- \
      --out assets/story/places/starfall-summit --blend-dir <scratch folder> [--only gap-shop,star-dome]
then `godot --headless --path . --audio-driver Dummy --import`.

Each model keeps its building's contract (summit_kit.CONTRACT, from assets/story/buildings/<b>/building.json): the
same footprint, origin at the footprint's middle on the ground, the door facing +z, a "Door" mesh of the same
width whose origin is the hinge, a dark hall behind the doorway. Windows and lanterns are "Glow". Each sign's
words are part of the model (the place's own file sets the code label off).
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from summit_kit import *  # noqa: E402,F401,F403
from summit_kit import (CONTRACT, DOOR_TALL, DOOR_THICK, Model, at, bounds, door_model, flat_star, hall,  # noqa: E402
                      lantern, log_x, log_z, plank_door, roof_ribs, run, side_window, star, window, fieldstones)

TIMBER, TIMBER_DARK, TIMBER_GREY = "aa633a", "573136", "bd8450"
BARN, BARN_DARK = "be3642", "752339"
SLATE, SLATE_DARK, SLATE_LIGHT = "667797", "394466", "b9c9db"
BRASS = "e6a344"

BUDGET = {"*": (2000, 6500)}


def around_hall(m: Model, c: dict, x: tuple, y: tuple, z: tuple, hex_code: str) -> None:
    """A box like Model.span, less the hall's space (x, z, under the hall's top), so nothing shows inside it."""
    hx0, hx1 = c["door_x"] - c["half"] - 0.03, c["door_x"] + c["half"] + 0.03
    hz0, hz1, top = c["wall"] - c["hall"] - 0.03, c["wall"] + 0.5, 2.27
    if x[1] <= hx0 or x[0] >= hx1 or z[1] <= hz0 or z[0] >= hz1 or y[0] >= top:
        m.span(x, y, z, hex_code)
        return
    if x[0] < hx0:
        m.span((x[0], hx0), y, z, hex_code)
    if x[1] > hx1:
        m.span((hx1, x[1]), y, z, hex_code)
    mx = (max(x[0], hx0), min(x[1], hx1))
    if z[0] < hz0:
        m.span(mx, y, (z[0], hz0), hex_code)
    if y[1] > top:
        m.span(mx, (top, y[1]), (max(z[0], hz0), z[1]), hex_code)


def words_board(m: Model, text: str, centre: tuple, w: float, h: float, board: str, letters: str, edge: str,
                tilt: float = 0.0) -> None:
    """A sign board facing south (tilted back `tilt` degrees, so the camera above reads it)."""
    def build() -> None:
        m.sign(text, centre, w, h, board, letters, edge=edge, depth=0.05)
    if tilt:
        m.tilted(tilt, (centre[0], centre[1] - h / 2, centre[2]), build)
    else:
        build()


# ================================================================ the Gap Shop (the shop)
def gap_shop() -> list:
    c = CONTRACT["gap-shop"]
    m = Model("GapShop", seed=21)
    hx, back, wall, front = 3.17, -2.2, c["wall"], 2.25
    d0, d1 = c["door_x"] - c["half"], c["door_x"] + c["half"]      # 0.97 .. 2.03
    r, rows = 0.13, 10
    top = rows * 2 * r                                               # 2.6
    # ---- the chinking core (pale mortar between the logs), round the hall
    around_hall(m, c, (-hx + 0.1, hx - 0.1), (0.0, top), (back + 0.1, wall - 0.1), CHINK)
    hall(m, c, top=2.22)
    # ---- the logs: front and back run east-west, the sides north-south, crossing at the corners
    for k in range(rows):
        y = r + k * 2 * r
        tone = ("985333", TIMBER, "b47140", "985436")[k % 4]
        if y < DOOR_TALL + 0.2:
            log_x(m, (-hx - 0.08, d0 - 0.05), y, wall - r, r, tone, ends=CHINK if k % 2 == 0 else None)
            log_x(m, (d1 + 0.05, hx + 0.08), y, wall - r, r, tone, ends=CHINK if k % 2 == 0 else None)
        else:
            log_x(m, (-hx - 0.08, hx + 0.08), y, wall - r, r, tone, ends=CHINK)
        log_x(m, (-hx - 0.08, hx + 0.08), y, back + r, r, tone)
        for sx in (-hx + r, hx - r):
            log_z(m, (back - 0.04, wall + 0.04), y + 0.02, sx, r * 0.96, TIMBER_GREY if k % 2 else TIMBER)
    # the door's frame: two posts and a lintel log
    for px in (d0 - 0.06, d1 + 0.06):
        m.span((px - 0.06, px + 0.06), (0.0, DOOR_TALL + 0.12), (wall - 0.08, wall + 0.03), TIMBER_DARK)
    m.span((d0 - 0.14, d1 + 0.14), (DOOR_TALL + 0.04, DOOR_TALL + 0.2), (wall - 0.08, wall + 0.05), TIMBER_DARK)
    # ---- gable ends (boards) and the steep green metal roof with standing seams
    ridge = 4.65
    for gx in (-hx + 0.02, hx - 0.26):
        m.side_plate([(back, top), (front - 0.3, top), (0.0, ridge - 0.12)], gx, gx + 0.24, TIMBER_GREY)
        for k in range(1, 7):
            zz = back + (front - 0.3 - back) * k / 7
            hgt = top + (ridge - 0.12 - top) * (1 - abs(zz - 0.0) / 2.25)
            m.span((gx - 0.01, gx + 0.25), (top, max(top + 0.05, hgt - 0.05)), (zz - 0.012, zz + 0.012), TIMBER_DARK)
    m.roof((-hx - 0.05, hx + 0.05), (back - 0.05, front), top, ridge, 0.1, SPRUCE)
    roof_ribs(m, (-hx - 0.05, hx + 0.05), (back - 0.05, front), top, ridge, 0.1, SPRUCE_LIGHT, step=0.42)
    m.span((-hx - 0.06, hx + 0.06), (ridge + 0.06, ridge + 0.16), (-0.08, 0.08), SPRUCE_LIGHT)
    # the porch: the roof runs out over the stoop on four posts, a plank deck
    for px in (-hx + 0.08, -0.2, d0 - 0.25, d1 + 0.25, hx - 0.08):
        m.span((px - 0.07, px + 0.07), (0.1, top + 0.02), (front - 0.2, front - 0.06), TIMBER)
        m.rod((px, top - 0.45, front - 0.13), (px + (0.4 if px < 0 else -0.4), top - 0.02, front - 0.13), 0.03, TIMBER_DARK, sides=4)
    m.span((-hx - 0.04, hx + 0.04), (top - 0.08, top + 0.04), (front - 0.22, front - 0.04), TIMBER_DARK)
    for k in range(14):
        x0 = -hx + k * (2 * hx) / 14
        m.span((x0 + 0.01, x0 + 2 * hx / 14 - 0.01), (0.0, 0.1), (wall, front - 0.02), TIMBER if k % 4 else TIMBER_GREY)
    # ---- windows (small, deep in the logs), the shop's name board over the porch
    for wx in ((-2.85, -2.05), (-1.28, -0.48)):
        window(m, wx, (0.95, 1.75), wall + 0.01, CHINK, sill=BRASS)
    side_window(m, (-1.2, -0.2), (1.0, 1.7), -hx - 0.01, TIMBER_DARK, -1)
    # The outfitter's high gable carries the trail's snow peaks above the lettering.
    m.gable((-1.6, 1.6), 2.74, 4.12, (0.79, 2.13), "163849")
    for side in (-1, 1):
        m.quad_slab([(0, 4.12, 0.68), (side * 1.68, 2.68, 0.68), (side * 1.68, 2.68, 2.21),
                     (0, 4.12, 2.21)], 0.09, "135361")
        m.rod((0, 4.17, 2.215), (side * 1.68, 2.73, 2.215), 0.065, CHINK, sides=4)
    for x in (-3.09, -0.2, 0.72, 2.28, 3.09):
        m.box((x, 2.3, 2.12), (0.185, 0.16, 0.18), BRASS)
    peaks(m, 0, 3.184, 2.13, 1.57)
    m.disc((-0.27, 3.67, 2.14), 0.078, 0.02, STAR, sides=12)
    m.box((0, 2.59, 2.2), (6.44, 0.14, 0.09), "e3ad62")
    words_board(m, "Gap Shop", (0, 2.86, 2.18), 2.13, 0.53, "fff1ce", "123847", BRASS, tilt=4)
    for x in (-2.45, -0.88):
        m.box((x, 0.8, wall + 0.11), (1.04, 0.23, 0.22), SPRUCE)
        for j in range(7):
            m.ball((x - 0.42 + j * 0.14, 0.96 + 0.05 * (j % 2), wall + 0.15), 0.106,
                   (RHODO, "72a248", "ffb744")[j % 3], detail=5)
    m.box((2.8, 5.46, -0.85), (0.57, 0.03, 0.62), SLATE_DARK)
    # ---- the stone chimney at the east end, rising through the roof
    m.span((2.45, 3.15), (0.0, 5.35), (-1.25, -0.45), SLATE_DARK)
    fieldstones(m, (-1.25, -0.45), (2.6, 5.3), 3.15, "east", [SLATE, SLATE_LIGHT, SLATE_DARK], size=0.28)
    fieldstones(m, (2.45, 3.15), (4.0, 5.3), -0.45, "south", [SLATE, SLATE_LIGHT, SLATE_DARK], size=0.28)
    m.span((2.38, 3.22), (5.35, 5.45), (-1.32, -0.38), SLATE_LIGHT)
    # ---- close-up details: a lantern on a hook by the door, a coil of rope, snowshoes on the east wall,
    # a little crate of fir saplings on the stoop with a price tag
    m.rod((d1 + 0.22, 2.05, wall + 0.02), (d1 + 0.22, 2.05, wall + 0.3), 0.015, IRON, sides=4)
    lantern(m, (d1 + 0.22, 2.04, wall + 0.3), 0.9)
    m.ring((d1 + 0.5, 1.45, wall + 0.06), 0.18, 0.04, ROPE, sides=10, tube_sides=4)
    m.ring((d1 + 0.5, 1.45, wall + 0.1), 0.12, 0.035, OAT, sides=10, tube_sides=4)
    for sz in (-0.9, -0.3):
        def shoe(z=sz) -> None:
            m.ball((0.0, 1.35, 0.0), 0.2, TIMBER, squash=(0.6, 1.35, 0.12), detail=8, smooth=False)
            m.ball((0.0, 1.35, 0.02), 0.16, ROPE, squash=(0.6, 1.3, 0.1), detail=8, smooth=False)
        m.moved((hx + 0.04, 0.0, sz), lambda: m.turned(90.0, (0.0, 0.0, 0.0), shoe))
    m.span((hx - 0.55, hx - 0.05), (0.1, 0.42), (front - 0.52, front - 0.12), TIMBER)
    for k in range(3):
        m.cylinder((hx - 0.45 + k * 0.17, 0.42, front - 0.32), 0.07, 0.28, SPRUCE, top=0.0, sides=6)
    m.span((hx - 0.5, hx - 0.33), (0.25, 0.37), (front - 0.115, front - 0.1), "f1e6c8")
    body = m.finish()

    def leaf(d: Model, w: float) -> None:
        plank_door(d, w, "23616a", "143846", BRASS)
        d.span((0.2, w - 0.2), (0.95, 1.12), (DOOR_THICK + 0.03, DOOR_THICK + 0.05), "f1e6c8")
        d.words("Open", (w / 2, 1.035, DOOR_THICK + 0.05), 0.1, BARN, 0.006, max_width=w - 0.5)
    return [body, door_model(c, leaf)]


# ================================================================ the Star Dome (the gym)
def star_dome() -> list:
    c = CONTRACT["star-dome"]
    m = Model("StarDome", seed=22)
    wall = c["wall"]
    d0, d1 = -c["half"], c["half"]
    cz, R = -0.85, 3.0           # the drum's middle (z) and radius
    plinth, drum_top = 1.0, 3.9
    # ---- the square stone base with a cap, block lines, a stone apron
    m.span((-4.05, 4.05), (0.0, plinth), (-3.93, 2.12), SLATE)
    m.span((-4.09, 4.09), (plinth, plinth + 0.1), (-3.96, 2.17), "374268")
    for sx in (-1, 1):
        for j in range(6):
            m.box((sx * 3.59, 1.117, -3.4 + j), (0.92, 0.035, 0.975), ("6b82a7", "788cab")[j % 2])
        for x in (2.1, 3.57):
            m.cylinder((sx * x, 1.1, 1.59), 0.38, 0.18, INDIGO, sides=8)
            m.cylinder((sx * x, 1.28, 1.59), 0.34, 0.08, BRASS, sides=8)
            m.dome((sx * x, 1.36, 1.59), 0.3, "3f7699", sides=10, rings=3)
            flat_star(m, (sx * x, 1.66, 1.59), 0.17, 0.035, STAR, points=4)
    for k in range(9):
        x = -4.05 + k * 8.1 / 8
        m.span((x - 0.012, x + 0.012), (0.0, plinth), (2.12, 2.13), SLATE_DARK)
    m.span((-4.05, 4.05), (0.49, 0.51), (2.12, 2.13), SLATE_DARK)
    for sx in (-4.05, 4.05):
        for k in range(8):
            z = -3.95 + k * 6.07 / 7
            m.span((sx - 0.01, sx + 0.01), (0.0, plinth), (z - 0.012, z + 0.012), SLATE_DARK)
    # ---- the round slate drum, an indigo band with gold stars round its top
    m.cylinder((0.0, plinth + 0.1, cz), R, drum_top - plinth - 0.1, SLATE, sides=24)
    wash(m, "344369", "819aba")
    for y in (1.16, 3.83, 4.21):
        m.cylinder((0, y, cz), 3.13, 0.067, BRASS, sides=24)
    for k in range(4):
        y = plinth + 0.5 + k * 0.7
        m.cylinder((0.0, y, cz), R + 0.012, 0.025, SLATE_DARK, sides=24, smooth=False)
    m.cylinder((0.0, drum_top, cz), R + 0.1, 0.32, INDIGO, sides=24)
    # small star windows round the drum (glow at night), and gold stars on the band
    for k in range(9):
        a = (k - 4) * 32.0
        if abs(((a + 180) % 360) - 180) < 20:      # the portal stands at the front
            continue
        def win() -> None:
            star(m, (0.0, 2.65), 0.32, cz + R - 0.02, cz + R + 0.03, STARGLOW, slot=GLOW)
            star(m, (0.0, 2.65), 0.4, cz + R - 0.03, cz + R + 0.01, INDIGO)
        m.turned(a, (0.0, 0.0, cz), win)
    for k in range(16):
        m.turned(k * 22.5 + 11.25, (0.0, 0.0, cz), lambda: star(m, (0.0, drum_top + 0.16), 0.09, cz + R + 0.1, cz + R + 0.115, STAR))
    # ---- the silver dome: seams, the slit (indigo, a brass rail each side) and the telescope's tip
    dome_c = (0.0, drum_top + 0.32, cz)
    m.dome(dome_c, R, DOME, rings=6, sides=24)
    wash(m, "5985b3", "ebf6ff")
    for k in range(12):
        a = math.radians(k * 30.0 + 15.0)
        pts = [(math.cos(a) * math.cos(t) * (R + 0.015), dome_c[1] + math.sin(t) * (R + 0.015),
                cz + math.sin(a) * math.cos(t) * (R + 0.015)) for t in [math.pi / 2 * i / 6 for i in range(6)]]
        for i in range(5):
            m.rod(pts[i], pts[i + 1], 0.046, "426895", sides=4)
    # the slit runs from the rim at the front up over the top, a band of dark panels hugging the dome
    steps = 7
    for i in range(steps):
        t0, t1 = math.pi / 2 * i / steps * 0.98, math.pi / 2 * (i + 1) / steps * 0.98
        r0, r1 = R + 0.03, R + 0.03
        p0 = (0.0, dome_c[1] + math.sin(t0) * r0, cz + math.cos(t0) * r0)
        p1 = (0.0, dome_c[1] + math.sin(t1) * r1, cz + math.cos(t1) * r1)
        m.quad_slab([(-0.36, p0[1], p0[2]), (0.36, p0[1], p0[2]), (0.36, p1[1], p1[2]), (-0.36, p1[1], p1[2])], 0.02,
                    STARGLOW if i < 2 else INDIGO, slot=GLOW if i < 2 else 0)
        for sx in (-0.42, 0.42):
            m.rod((sx, p0[1] + 0.02, p0[2] + 0.02), (sx, p1[1] + 0.02, p1[2] + 0.02), 0.035, BRASS, sides=4)
        if i % 2 == 0:
            m.rod((-0.42, p0[1] + 0.03, p0[2] + 0.03), (0.42, p0[1] + 0.03, p0[2] + 0.03), 0.02, BRASS, sides=4)
    # the telescope pokes out of the slit, tilted up to the south-east sky
    # A long blue refractor with a flared brass dew shield and a glint on the objective.
    def axis(t):
        return (0.03 + 1.45 * t, 6.04 + 1.08 * t, 1.44 + 1.25 * t)
    for a, b, r, col in ((-0.2, 0.32, 0.32, BRASS), (0.31, 0.98, 0.27, INDIGO), (0.46, 0.54, 0.293, STAR),
                         (0.85, 1.05, 0.36, BRASS), (1.04, 1.07, 0.3, "141835"), (1.066, 1.08, 0.22, "348ac1")):
        m.rod(axis(a), axis(b), r, col, sides=12)
    m.ball(tuple(v + d for v, d in zip(axis(1.08), (-0.06, 0.105, 0))), 0.048, WHITE, detail=6)
    m.ball((0.0, dome_c[1] + R + 0.02, cz), 0.16, BRASS, detail=8)
    flat_star(m, (0.0, dome_c[1] + R + 0.16, cz), 0.22, 0.04, STAR, points=8)
    # ---- the stone portal: a gabled block on the door wall, an arched doorway, a star window over it
    pz0 = 1.65
    around_hall(m, c, (-1.55, 1.55), (0.0, 3.55), (pz0, wall), SLATE_LIGHT)
    hall(m, c, top=2.24)
    m.span((-1.62, 1.62), (3.55, 3.68), (pz0 - 0.05, wall + 0.06), SLATE)
    m.gable((-1.62, 1.62), 3.68, 4.35, (pz0 - 0.05, wall + 0.06), SLATE_LIGHT)
    m.roof((-1.7, 1.7), (1.65, 3.74), 3.64, 4.39, 0.1, "284773", along="z")
    m.box((0, 4.52, 2.65), (0.124, 0.103, 2.19), BRASS)
    for j in range(1, 4):
        z = 1.65 + j * 0.51
        for s in (-1, 1):
            m.rod((0, 4.5, z), (1.7 * s, 3.75, z), 0.026, "152d57", sides=4)
    star(m, (0, 3.91), 0.29, wall + 0.05, wall + 0.11, BRASS, points=4)
    for gx, sgn in ((-1.66, -1), (1.66, 1)):
        m.rod((gx, 3.66, wall + 0.172), (0.0, 4.39, wall + 0.172), 0.055, BRASS, sides=4)
    fieldstones(m, (-1.55, 1.55), (0.0, 3.5), wall, "south", [SLATE, SLATE_LIGHT, "8c95a1"], size=0.36,
                skip=lambda a, b: (abs(a) < 1.05 and b < 3.0) or (abs(a - 1.15) < 0.33 and 1.1 < b < 1.8))
    # the arch round the doorway (springing at the door's top), its dark tympanum and star window
    spring = DOOR_TALL + 0.02
    m.span((d0 - 0.18, d0), (0.0, spring), (wall, wall + 0.06), SLATE_DARK)
    m.span((d1, d1 + 0.18), (0.0, spring), (wall, wall + 0.06), SLATE_DARK)
    m.arch(0.0, spring, c["half"], c["half"] + 0.18, wall, wall + 0.07, SLATE_DARK, sides=10)
    m.plate([(d0 + 0.001, spring)] + [(c["half"] * math.cos(math.pi * (1 - k / 10)), spring + c["half"] * math.sin(math.pi * (1 - k / 10)))
                                     for k in range(1, 10)] + [(d1 - 0.001, spring)], wall - 0.02, wall + 0.01, INDIGO)
    star(m, (0.0, spring + 0.32), 0.24, wall, wall + 0.03, STARGLOW, slot=GLOW)
    m.span((d0 - 0.04, d1 + 0.04), (spring - 0.05, spring + 0.02), (wall, wall + 0.04), SLATE_DARK)
    # the name board over the arch, two indigo banners with gold stars, a brass star-chart plate
    words_board(m, "Star Dome", (0.0, 3.17, wall + 0.12), 2.72, 0.54, INDIGO, STAR, BRASS, tilt=8)
    for bx in (-1.25, 1.25):
        m.rod((bx - 0.25, 2.95, wall + 0.12), (bx + 0.25, 2.95, wall + 0.12), 0.025, BRASS, sides=4)
        m.plate([(bx - 0.22, 2.93), (bx + 0.22, 2.93), (bx + 0.22, 1.35), (bx, 1.15), (bx - 0.22, 1.35)],
                wall + 0.08, wall + 0.11, INDIGO)
        star(m, (bx, 2.2), 0.14, wall + 0.11, wall + 0.125, STAR)
    m.disc((1.15, 1.45, wall + 0.114), 0.27, 0.03, BRASS, sides=14)
    for k in range(1, 6):
        a = k * 0.9
        m.ball((1.15 + math.cos(a) * 0.15 * (k % 3) / 2, 1.45 + math.sin(a) * 0.15 * (k % 3) / 2, wall + 0.148), 0.022, INDIGO, detail=4)
    m.ring((1.15, 1.45, wall + 0.147), 0.2, 0.012, INDIGO, sides=12, tube_sides=3)
    # a low stone step before the door (between the door wall and the footprint's front)
    m.span((d0 - 0.4, d1 + 0.4), (0.0, 0.08), (wall, wall + 0.36), SLATE_LIGHT)
    body = m.finish()

    def leaf(d: Model, w: float) -> None:
        plank_door(d, w, "3e4977", INDIGO, BRASS, window=False)
        d.disc((w / 2, 1.55, 0.095), 0.26, 0.021, INDIGO, sides=12)
        star(d, (w / 2, 1.55), 0.219, 0.116, 0.134, BRASS)
    return [body, door_model(c, leaf)]


# ================================================================ the Cloud Inn (home)
def cloud_inn() -> list:
    c = CONTRACT["cloud-inn"]
    m = Model("CloudInn", seed=23)
    hx, back, wall, front = 2.88, -2.18, c["wall"], 2.23
    d0, d1 = c["door_x"] - c["half"], c["door_x"] + c["half"]     # 0.22 .. 1.18
    eave, ridge = 4.5, 5.85
    # ---- the white-board body (two storeys) round the hall, board lines on the front and sides
    around_hall(m, c, (-hx, hx), (0.0, eave), (back, wall), WHITE)
    hall(m, c, top=2.22)
    for k in range(1, 21):
        y = k * eave / 21
        if y < DOOR_TALL + 0.1:
            for xs in ((-hx, d0 - 0.12), (d1 + 0.12, hx)):
                m.span(xs, (y - 0.012, y + 0.012), (wall, wall + 0.012), "c9c6bc")
        else:
            m.span((-hx, hx), (y - 0.012, y + 0.012), (wall, wall + 0.012), "c9c6bc")
        for sx, d in ((-hx - 0.012, 0.0), (hx, 0.012)):
            m.span((sx, sx + 0.012), (y - 0.012, y + 0.012), (back, wall), "c9c6bc")
    for cx in (-hx, hx):
        m.span((cx - 0.06, cx + 0.06), (0.0, eave), (wall - 0.06, wall + 0.04), WHITE)
    around_hall(m, c, (-hx - 0.05, hx + 0.05), (0, 0.3), (back - 0.03, wall + 0.03), SLATE)
    # ---- the red roof (ridge east-west), shingle rows, white gable trim, a round gable window
    m.roof((-hx - 0.05, hx + 0.05), (back - 0.03, wall + 0.12), eave, ridge, 0.12, BARN)
    mid = (back - 0.03 + wall + 0.12) / 2
    # Staggered slate shingles. Each row shades the heads of the tiles below it.
    for edge in (back - 0.03, wall + 0.12):
        for row in range(6):
            def tile(x, t):
                return (x, eave + 0.13 + t * (ridge - eave), edge + (mid - edge) * t)
            for k in range(11):
                left = -2.93 + (k - 0.5 * (row % 2)) * 0.586
                a, b = max(-2.93, left) + 0.006, min(2.93, left + 0.586) - 0.006
                if a >= b:
                    continue
                t, u = row / 6, (row + 0.94) / 6
                low, high = (("d45138", "963045"), ("d84235", "9e2e36"), ("be3b32", "842639"),
                             ("cf4231", "982638"))[(k * 7 + row * 3 + row * k) % 4]
                face_up(m, [tile(a, t), tile(b, t), tile(b, u), tile(a, u)], low, high)
    m.box((0, ridge + 0.15, mid), (5.9, 0.1, 0.16), BARN_DARK)
    for x in (-2.92, 2.92):
        for edge in (back - 0.03, wall + 0.12):
            m.rod((x, eave + 0.07, edge), (x, ridge + 0.09, mid), 0.073, BARN_DARK, sides=4)
        for y in (0.92, 3.03):
            side_window(m, (-1.27, -0.41), (y, y + 0.91), math.copysign(2.898, x), BARN_DARK, 1 if x > 0 else -1)
        m.box((math.copysign(2.892, x), 2.4, -0.59), (0.075, 0.15, 3.19), BARN_DARK)
    m.box((0, eave, 1.08), (5.85, 0.16, 0.1), BARN_DARK)
    for gx in (-hx + 0.01, hx - 0.13):
        m.side_plate([(back, eave), (wall, eave), (mid, ridge - 0.08)], gx, gx + 0.12, WHITE)
    side_window(m, (mid - 0.25, mid + 0.25), (eave + 0.2, eave + 0.7), hx + 0.0, WHITE, 1)
    # the lookout cupola on the ridge: four lit windows, a little red pyramid and a star weather vane
    cy = ridge - 0.25
    m.span((-0.5, 0.5), (cy, cy + 0.95), (mid - 0.5, mid + 0.5), WHITE)
    for f in range(4):
        m.turned(90.0 * f, (0.0, 0.0, mid), lambda: m.span((-0.3, 0.3), (cy + 0.35, cy + 0.82), (mid + 0.49, mid + 0.515), WINDOW, GLOW))
    m.span((-0.58, 0.58), (cy + 0.95, cy + 1.03), (mid - 0.58, mid + 0.58), BARN_DARK)
    m.turned(45, (0, 0, mid), lambda: m.cylinder((0, cy + 1.03, mid), 0.85, 0.55, BARN, top=0, sides=4, smooth=False))
    m.box((0, cy + 0.42, mid), (1.1, 0.08, 1.1), BRASS)
    for x in (-0.48, 0.48):
        for z in (mid - 0.48, mid + 0.48):
            m.box((x, cy + 0.69, z), (0.09, 0.56, 0.09), BARN_DARK)
    m.rod((0.0, cy + 1.5, mid), (0.0, cy + 2.05, mid), 0.018, IRON, sides=4)
    star(m, (0.0, cy + 1.95), 0.216, mid - 0.03, mid + 0.03, BRASS)
    # ---- windows: red shutters with a cut-out star, magenta window boxes upstairs
    def shuttered(x0: float, x1: float, y0: float, y1: float, box: bool) -> None:
        window(m, (x0, x1), (y0, y1), wall + 0.012, WHITE, sill=WHITE)
        sw = (x1 - x0) * 0.5
        for sx in ((x0 - 0.09 - sw, x0 - 0.09), (x1 + 0.09, x1 + 0.09 + sw)):
            m.span(sx, (y0, y1 + 0.04), (wall + 0.012, wall + 0.045), BARN)
            star(m, ((sx[0] + sx[1]) / 2, y1 - 0.22), 0.085, wall + 0.045, wall + 0.05, BARN_DARK)
            for k in range(3):
                ly = y0 + 0.12 + k * 0.16
                m.span((sx[0] + 0.03, sx[1] - 0.03), (ly, ly + 0.025), (wall + 0.045, wall + 0.055), BARN_DARK)
        if box:
            m.span((x0 - 0.06, x1 + 0.06), (y0 - 0.3, y0 - 0.06), (wall + 0.02, wall + 0.24), TIMBER)
            for k in range(6):
                fx = x0 + (k + 0.5) * (x1 - x0) / 6
                m.ball((fx, y0 - 0.04, wall + 0.13), 0.09, SHADE, detail=6, smooth=False)
                m.ball((fx + 0.03, y0 + 0.02, wall + 0.16), 0.084, RHODO if k % 2 else "ffae50", detail=6, smooth=False)
    shuttered(-2.3, -1.45, 0.85, 1.85, False)
    shuttered(-0.65, -0.15, 0.85, 1.85, False)
    for wx in (-1.91, -0.06, 1.89):
        shuttered(wx - 0.33, wx + 0.33, 3.14, 4.05, True)
    # ---- the stone chimney at the west end, rising past the roof
    m.span((-2.75, -2.15), (eave - 0.5, 6.55), (-1.25, -0.6), SLATE_DARK)
    fieldstones(m, (-2.75, -2.15), (eave + 0.4, 6.5), -0.6, "south", [SLATE, SLATE_LIGHT, SLATE_DARK], size=0.24)
    m.span((-2.82, -2.08), (6.55, 6.65), (-1.32, -0.53), SLATE_LIGHT)
    # ---- the porch: a plank deck, posts, a red lean-to roof, a rail with balusters (open before the door)
    for k in range(16):
        x0 = -hx + k * (2 * hx) / 16
        m.span((x0 + 0.008, x0 + 2 * hx / 16 - 0.008), (0.0, 0.1), (wall, front - 0.02), TIMBER if k % 5 else TIMBER_DARK)
    m.span((-hx, hx), (0.0, 0.09), (front - 0.08, front), TIMBER_DARK)
    posts = (-hx + 0.08, -1.0, d0 - 0.32, d1 + 0.32, hx - 0.08)
    for px in posts:
        m.span((px - 0.06, px + 0.06), (0.1, 2.62), (front - 0.18, front - 0.06), WHITE)
    m.quad_slab([(-hx - 0.06, 2.85, wall), (hx + 0.06, 2.85, wall), (hx + 0.06, 2.55, front), (-hx - 0.06, 2.55, front)],
                0.1, BARN)
    m.span((-hx - 0.06, hx + 0.06), (2.48, 2.62), (front - 0.12, front + 0.02), WHITE)
    for xs in ((-hx + 0.08, d0 - 0.32), (d1 + 0.32, hx - 0.08)):
        m.span(xs, (0.82, 0.88), (front - 0.15, front - 0.09), WHITE)
        m.span(xs, (0.16, 0.22), (front - 0.15, front - 0.09), WHITE)
        n = int((xs[1] - xs[0]) / 0.16)
        for k in range(1, n):
            bx = xs[0] + (xs[1] - xs[0]) * k / n
            m.span((bx - 0.018, bx + 0.018), (0.22, 0.82), (front - 0.135, front - 0.105), WHITE)
    for i in range(12):
        a = -2.94 + i * 0.49
        face_up(m, [(a, 2.96, wall), (a + 0.475, 2.96, wall), (a + 0.475, 2.66, front), (a, 2.66, front)],
                "ab3133" if i % 3 else "b7383c", "72283a")
    for x in (-2.3, 2.23):
        m.rod((x, 2.47, 2.12), (x + math.copysign(0.5, x), 1.98, 2.12), 0.052, WHITE, sides=4)
    for px in posts:
        m.box((px, 0.28, front - 0.12), (0.157, 0.37, 0.16), BARN_DARK)
        m.box((px, 2.39, front - 0.12), (0.18, 0.16, 0.18), BRASS)
    m.box((0.7, 2.77, 2.07), (1.92, 0.25, 0.12), BARN_DARK)
    words_board(m, "Cloud Inn", (0.7, 3.05, front - 0.1), 2.23, 0.52, "fff5da", BARN_DARK, BARN_DARK, tilt=29)
    m.box((-2.45, 6.66, -0.925), (0.55, 0.025, 0.53), SLATE_DARK)
    # a hanging porch lantern by the door, a wind chime at the east end
    m.rod((d1 + 0.15, 2.6, wall + 0.6), (d1 + 0.15, 2.4, wall + 0.6), 0.012, IRON, sides=4)
    lantern(m, (d1 + 0.15, 2.4, wall + 0.6), 0.85)
    for k in range(5):
        a = k * math.tau / 5
        m.cylinder((2.4 + math.cos(a) * 0.08, 2.0, wall + 0.75 + math.sin(a) * 0.08), 0.012, 0.3 + 0.06 * k, BRASS, sides=4)
    m.cylinder((2.4, 2.4, wall + 0.75), 0.13, 0.03, TIMBER, sides=8)
    body = m.finish()

    def leaf(d: Model, w: float) -> None:
        plank_door(d, w, BARN, BARN_DARK, BRASS)
        star(d, (w / 2, 0.75), 0.11, DOOR_THICK + 0.022, DOOR_THICK + 0.05, STAR)
    return [body, door_model(c, leaf)]


# ================================================================ the Ranger Post (medical)
def ranger_post() -> list:
    c = CONTRACT["ranger-post"]
    m = Model("RangerPost", seed=24)
    hx, back, wall = 2.55, -2.9, c["wall"]
    face = wall - 0.15     # the walls stand back from the door wall: frames and boards stay inside the footprint
    d0, d1 = -c["half"], c["half"]
    stone_top, eave, ridge = 2.4, 4.25, 5.5
    stones = ["758699", "acb2bc", "9094aa", "657490"]
    # ---- the fieldstone ground floor round the hall, stones proud of the front and sides
    around_hall(m, c, (-hx, hx), (0.0, stone_top), (back, face), SLATE_DARK)
    around_hall(m, c, (d0 - 0.25, d1 + 0.25), (0, DOOR_TALL + 0.3), (face - 0.1, wall - 0.06), SLATE_DARK)
    hall(m, c, top=2.22)
    win_lo = ((-2.15, -1.2), (1.2, 2.15))
    fieldstones(m, (-hx, hx), (0.0, stone_top), face, "south", stones, size=0.38,
                skip=lambda a, b: (abs(a) < d1 + 0.2 and b < DOOR_TALL + 0.15)
                or any(w[0] - 0.12 < a < w[1] + 0.12 and 0.78 < b < 1.82 for w in win_lo))
    for sx, side in ((-hx, "west"), (hx, "east")):
        fieldstones(m, (back, face), (0.0, stone_top), sx, side, stones, size=0.44,
                    skip=lambda a, b: -1.5 < a < -0.5 and 0.8 < b < 1.8)
    # ---- the timber top storey (a little proud), vertical boards, a beam under it
    m.span((-hx - 0.08, hx + 0.08), (stone_top, stone_top + 0.16), (back - 0.08, face + 0.06), TIMBER_DARK)
    m.span((-hx - 0.05, hx + 0.05), (stone_top + 0.16, eave), (back - 0.05, face + 0.02), TIMBER)
    wash(m, "c88247", "884336")
    for k in range(1, 22):
        x = -hx + k * 2 * hx / 22
        m.span((x - 0.012, x + 0.012), (stone_top + 0.16, eave), (face + 0.02, face + 0.032), TIMBER_DARK)
    for sx in (-hx - 0.062, hx + 0.05):
        for k in range(1, 22):
            z = back + k * (face - back) / 22
            m.span((sx, sx + 0.012), (stone_top + 0.16, eave), (z - 0.012, z + 0.012), TIMBER_DARK)
    # ---- the green metal roof, its gable to the front with the big white "+" board
    m.roof((-hx - 0.1, hx + 0.1), (back - 0.09, face + 0.12), eave, ridge, 0.1, SPRUCE, along="z")
    roof_ribs(m, (-hx - 0.1, hx + 0.1), (back - 0.09, face + 0.12), eave, ridge, 0.1, SPRUCE_LIGHT, step=0.45, along="z")
    m.span((-0.08, 0.08), (ridge + 0.06, ridge + 0.16), (back - 0.1, face + 0.13), SPRUCE_LIGHT)
    for gz in (back - 0.04, face - 0.1):
        m.gable((-hx - 0.05, hx + 0.05), eave, ridge - 0.08, (gz, gz + 0.12), TIMBER)
    # White rescue roundel and red timber truss.
    for x in (-2.55, 2.55):
        m.box((x, 3.4, 2.85), (0.19, 1.76, 0.16), TIMBER_DARK)
        m.rod((x, 4.28, 2.94), (0, 5.56, 2.94), 0.082, WHITE, sides=4)
        m.rod((x * 0.89, 4.23, 2.884), (x * 0.33, 4.82, 2.884), 0.08, TIMBER_DARK, sides=4)
        m.box((x, 4.18, -0.06), (0.26, 0.19, 5.81), TIMBER_DARK)
        for z in (-2.81, -0.35, 2.62):
            m.box((x, 3.34, z), (0.245, 1.65, 0.16), TIMBER_DARK)
    m.box((0, 4.18, 2.87), (5.27, 0.17, 0.14), TIMBER_DARK)
    m.disc((0, 4.53, 2.85), 0.677, 0.064, BARN_DARK, sides=20)
    m.disc((0, 4.53, 2.91), 0.599, 0.04, "fff4dc", sides=20)
    m.box((0, 4.53, 2.965), (0.81, 0.245, 0.04), BARN)
    m.box((0, 4.53, 2.968), (0.245, 0.81, 0.04), BARN)
    # A red and cream windsock at the weather mast.
    for i in range(5):
        def end(j):
            return (1.6 - j * 0.4, 6.59 - j * j * 0.014, -2.2 + 0.12 * j)
        m.rod(end(i), end(i + 1), 0.155 - 0.018 * i, BARN if i % 2 == 0 else WHITE, sides=8)
    for side in (-1, 1):
        side_window(m, (0.35, 1.82), (2.96, 3.75), side * 2.616, WHITE, side)
    # ---- windows, the "Medical" board over the door, a little hood over the door
    for wx in win_lo:
        window(m, wx, (0.9, 1.7), face + 0.02, TIMBER_DARK, sill=SLATE_LIGHT)
    for wx in ((-1.95, -1.05), (1.05, 1.95)):
        window(m, wx, (2.95, 3.75), face + 0.035, WHITE, sill=TIMBER_DARK)
    side_window(m, (-1.5, -0.5), (0.85, 1.7), hx + 0.034, TIMBER_DARK, 1)
    side_window(m, (-1.5, -0.5), (0.85, 1.7), -hx - 0.034, TIMBER_DARK, -1)
    side_window(m, (-2.15, -0.68), (2.95, 3.7), hx + 0.066, WHITE, 1)
    words_board(m, "Medical", (0.0, 2.52, face + 0.105), 2.2, 0.51, WHITE, BARN_DARK, BARN, tilt=6)
    m.box((0, 2.85, 2.91), (2.53, 0.095, 0.23), SPRUCE)
    for px in (d0 - 0.12, d1 + 0.12):
        m.span((px - 0.07, px + 0.07), (0.0, DOOR_TALL + 0.1), (wall - 0.06, wall + 0.02), TIMBER_DARK)
    m.span((d0 - 0.2, d1 + 0.2), (DOOR_TALL + 0.04, DOOR_TALL + 0.2), (wall - 0.06, wall + 0.03), TIMBER_DARK)
    # Slim side windows get a timber surround back to the stone and boards.
    for side in (-1, 1):
        m.box((side * 2.556, 1.275, -1), (0.054, 0.94, 1.14), TIMBER_DARK)
        m.box((side * 2.605, 3.35, 1.085), (0.023, 0.9, 1.58), TIMBER_DARK)
    m.box((2.605, 3.34, -1.415), (0.023, 0.87, 1.56), TIMBER_DARK)
    # ---- close-up details: a brass bell on a bracket, the weather board with its pictures, a radio
    # mast with turning wind cups at the back
    m.rod((d0 - 0.45, 2.15, face), (d0 - 0.45, 2.15, wall - 0.07), 0.02, IRON, sides=4)
    m.rod((d0 - 0.45, 2.15, wall - 0.07), (d0 - 0.45, 2.0, wall - 0.07), 0.012, IRON, sides=4)
    m.cylinder((d0 - 0.45, 1.78, wall - 0.07), 0.11, 0.2, BRASS, top=0.045, sides=10)
    m.span((d1 + 0.3, d1 + 0.82), (1.05, 1.62), (face + 0.04, wall - 0.04), "f1e6c8")
    m.disc((d1 + 0.43, 1.48, wall - 0.04 + 0.05), 0.06, 0.01, "f2c030", sides=10)
    m.ball((d1 + 0.67, 1.48, wall - 0.04 + 0.06), 0.05, FOG, squash=(1.6, 0.8, 0.4), detail=6)
    star(m, (d1 + 0.43, 1.2), 0.06, wall - 0.04, wall - 0.03, SKY, points=6, inner=0.3)
    m.disc((d1 + 0.67, 1.2, wall - 0.04 + 0.05), 0.05, 0.01, SLATE, sides=8)
    m.rod((d1 + 0.56, 1.34, wall - 0.03), (d1 + 0.45, 1.46, wall - 0.03), 0.01, BARN, sides=4)
    mx, mz = 1.6, -2.2
    m.rod((mx, ridge - 0.6, mz), (mx, 7.0, mz), 0.04, "8a8f96", sides=6)
    m.rod((mx - 0.35, 6.5, mz), (mx + 0.35, 6.5, mz), 0.02, "8a8f96", sides=4)
    for k in range(3):
        a = k * math.tau / 3
        tip = (mx + math.cos(a) * 0.3, 7.05, mz + math.sin(a) * 0.3)
        m.rod((mx, 7.05, mz), tip, 0.012, IRON, sides=4)
        m.ball(tip, 0.06, "e0e3e8", squash=(1.0, 1.0, 0.6), detail=6)
    body = m.finish()

    def leaf(d: Model, w: float) -> None:
        plank_door(d, w, BARN, BARN_DARK, BRASS)
        d.box((w / 2, 0.85, DOOR_THICK + 0.012), (0.36, 0.1, 0.02), WHITE)
        d.box((w / 2, 0.85, DOOR_THICK + 0.012), (0.1, 0.36, 0.02), WHITE)
    return [body, door_model(c, leaf)]


BUILDERS = {"gap-shop": gap_shop, "star-dome": star_dome, "cloud-inn": cloud_inn, "ranger-post": ranger_post}


def check(name: str, obs: list) -> list:
    c = CONTRACT[name]
    lo, hi = bounds([obs[0]])
    fx, fz = c["footprint"][0] / 2, c["footprint"][2] / 2
    out = []
    if lo[0] < -fx - 0.05 or hi[0] > fx + 0.05 or lo[2] < -fz - 0.05 or hi[2] > fz + 0.05:
        out.append("%s reaches outside its footprint (x %.2f..%.2f, z %.2f..%.2f)" % (name, lo[0], hi[0], lo[2], hi[2]))
    if lo[1] < -0.01:
        out.append("%s reaches below the ground (%.2f)" % (name, lo[1]))
    return out


run(BUILDERS, "SUMMIT", BUDGET, check)
