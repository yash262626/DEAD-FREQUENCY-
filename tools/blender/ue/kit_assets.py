"""DEAD FREQUENCY modular kit: Sublevel 3 service corridors and the communications room (1990s Soviet-era
research-station industrial). Every piece is an original model built from bevelled primitives.

Each builder fills a bmesh with geometry whose material indices refer to its `mats` list, and returns its
collision boxes [(size, centre), ...]. Grid: 100 cm. Corridor interior 300 cm wide x 320 cm high, walls 30 cm.
"""
import math

import bmesh
import numpy as np
from mathutils import Matrix, Vector

from kit import bm_bolt, bm_box, bm_cyl, fillet_path, ring_sweep

ASSETS = {}


def asset(name, mats, category, uv="box", uv_scale=200.0, height=320.0):
    def deco(fn):
        ASSETS[name] = {"fn": fn, "mats": mats, "cat": category, "uv": uv, "uv_scale": uv_scale, "height": height}
        return fn
    return deco


RNG = np.random.default_rng(2043)

# ------------------------------------------------------------------------------------------------ architecture


def _wall(bm, L, H=320.0, T=30.0, paint_h=118.0):
    """Wall slab, inner face on y=0 (toward -Y is the corridor), with a painted dado, formwork lines, tie plugs."""
    bm_box(bm, (L, T, H - paint_h), (L / 2, T / 2, paint_h + (H - paint_h) / 2), bevel=0.8, mat=0)
    bm_box(bm, (L, T, paint_h), (L / 2, T / 2, paint_h / 2), bevel=0.8, mat=1)
    bm_box(bm, (L, 3.0, 14.0), (L / 2, -1.5, 7.0), bevel=1.0, mat=1)                  # plinth
    bm_box(bm, (L, 0.5, 3.0), (L / 2, -0.25, paint_h), bevel=0.15, mat=4)              # painted line on the dado
    for z in (paint_h + 70.0, paint_h + 145.0):                                        # pour lines
        bm_box(bm, (L, 0.35, 1.2), (L / 2, -0.17, z), bevel=0.15, mat=0)
    for x in np.arange(30.0, L, 60.0):                                                 # formwork ties
        for z in (paint_h + 35.0, paint_h + 110.0, paint_h + 180.0):
            bm_cyl(bm, 1.5, 0.5, (x, -0.1, z), (0, 1, 0), seg=10, mat=0)
    return [((L, T, H), (L / 2, T / 2, H / 2))]


@asset("SM_Wall_400", ["concrete", "paint_wall", "metal_rust", "rubber", "paint_yellow"], "Architecture")
def wall_400(bm):
    return _wall(bm, 400.0)


@asset("SM_Wall_200", ["concrete", "paint_wall", "metal_rust", "rubber", "paint_yellow"], "Architecture")
def wall_200(bm):
    return _wall(bm, 200.0)


@asset("SM_Wall_Doorway_400", ["concrete", "paint_wall", "metal_rust", "rubber", "paint_yellow"], "Architecture")
def wall_doorway(bm):
    L, H, T, paint_h = 400.0, 320.0, 30.0, 118.0
    w, h = 140.0, 230.0
    x0, x1 = (L - w) / 2, (L + w) / 2
    for a, b in ((0.0, x0), (x1, L)):                                                   # jambs
        Lw = b - a
        bm_box(bm, (Lw, T, H - paint_h), (a + Lw / 2, T / 2, paint_h + (H - paint_h) / 2), bevel=0.8, mat=0)
        bm_box(bm, (Lw, T, paint_h), (a + Lw / 2, T / 2, paint_h / 2), bevel=0.8, mat=1)
        bm_box(bm, (Lw, 3.0, 14.0), (a + Lw / 2, -1.5, 7.0), bevel=1.0, mat=1)
        bm_box(bm, (Lw, 0.5, 3.0), (a + Lw / 2, -0.25, paint_h), bevel=0.15, mat=4)
    bm_box(bm, (w, T, H - h), (L / 2, T / 2, h + (H - h) / 2), bevel=0.8, mat=0)          # header
    bm_box(bm, (w + 30.0, 2.0, 20.0), (L / 2, -1.0, h + 10.0), bevel=0.6, mat=4)           # hazard lintel plate
    return [((x0, T, H), (x0 / 2, T / 2, H / 2)), ((L - x1, T, H), ((L + x1) / 2, T / 2, H / 2)),
            ((w, T, H - h), (L / 2, T / 2, h + (H - h) / 2))]


HOLES = {}   # asset -> [(centre, radii)] rough cutters subtracted after building (spalled concrete)


@asset("SM_Wall_Damaged_400", ["concrete", "paint_wall", "metal_rust", "rubber", "paint_yellow"], "Architecture")
def wall_damaged(bm):
    """Spalled wall: holes broken back to the rebar (cut by env4 with rough cutters), rubble at its foot."""
    cols = _wall(bm, 400.0)
    holes = [((95.0, 0.0, 70.0), (36.0, 9.0, 26.0)), ((270.0, 0.0, 205.0), (50.0, 11.0, 32.0)),
             ((335.0, 0.0, 38.0), (28.0, 7.0, 20.0))]
    HOLES["SM_Wall_Damaged_400"] = holes
    for (cx, _, cz), (rx, ry, rz) in holes:                                              # exposed rebar grid
        for k in range(-1, 2):
            bm_cyl(bm, 0.8, rx * 2.1, (cx, 5.0, cz + k * rz * 0.55), (1, 0, 0), seg=8, mat=2)
            bm_cyl(bm, 0.8, rz * 2.1, (cx + k * rx * 0.55, 6.6, cz), (0, 0, 1), seg=8, mat=2)
    rng = np.random.default_rng(7)
    for i in range(9):                                                                   # fallen pieces at the base
        s = rng.uniform(4.0, 11.0)
        bm_box(bm, (s, s * 0.8, s * 0.6), (rng.uniform(60, 360), -rng.uniform(4, 30), s * 0.3), bevel=0.5, seg=1, mat=0,
               rot=Matrix.Rotation(rng.uniform(0, 6.3), 3, "Z") @ Matrix.Rotation(rng.uniform(-0.5, 0.5), 3, "X"))
    return cols


@asset("SM_Pillar_40", ["concrete", "paint_wall", "paint_yellow"], "Architecture")
def pillar(bm):
    bm_box(bm, (40, 40, 320), (0, 0, 160), bevel=3.0, mat=0)
    bm_box(bm, (44, 44, 118), (0, 0, 59), bevel=2.0, mat=1)
    for k in range(6):                                                                  # hazard bands on the corner
        bm_box(bm, (44.6, 44.6, 4.0), (0, 0, 20.0 + k * 9.0), bevel=0.4, mat=2 if k % 2 == 0 else 1)
    return [((44, 44, 320), (0, 0, 160))]


def _floor(bm, L=400.0, W=400.0, drain=False):
    th = 20.0
    for ix in range(int(L // 200)):
        for iy in range(int(W // 200)):
            if drain and iy == 0:
                bm_box(bm, (199.0, 85.0, th), (ix * 200 + 100, 42.5, -th / 2), bevel=0.8, mat=0)
                bm_box(bm, (199.0, 85.0, th), (ix * 200 + 100, 200 - 42.5, -th / 2), bevel=0.8, mat=0)
                continue
            bm_box(bm, (199.0, 199.0, th), (ix * 200 + 100, iy * 200 + 100, -th / 2), bevel=0.8, mat=0)
    bm_box(bm, (L, W, 4.0), (L / 2, W / 2, -th + 2.0), mat=0)                               # sub-slab under the joints
    return [((L, W, th), (L / 2, W / 2, -th / 2))]


@asset("SM_Floor_400", ["floor", "metal_rust"], "Architecture", uv_scale=300.0)
def floor_400(bm):
    return _floor(bm)


@asset("SM_Floor_Drain_400", ["floor", "metal_rust", "grate"], "Architecture", uv_scale=300.0)
def floor_drain(bm):
    cols = _floor(bm, drain=True)
    # channel (30 cm wide, 16 deep) along X at y = 100, lined with steel angle, covered by a bar grate
    bm_box(bm, (400.0, 30.0, 4.0), (200.0, 100.0, -16.0), mat=0)
    for y in (85.0, 115.0):
        bm_box(bm, (400.0, 1.0, 16.0), (200.0, y, -8.0), mat=1)
        bm_box(bm, (400.0, 4.0, 0.8), (200.0, y + (2.0 if y < 100 else -2.0), -0.4), mat=1)
    for x in np.arange(4.0, 400.0, 3.2):                                                # bearing bars
        bm_box(bm, (0.6, 29.0, 3.0), (x, 100.0, -1.8), mat=2)
    for y in (88.0, 100.0, 112.0):
        bm_box(bm, (400.0, 0.5, 1.0), (200.0, y, -0.9), mat=2)
    return cols


@asset("SM_Ceiling_400", ["concrete", "metal_rust", "ceiling"], "Architecture", uv_scale=300.0)
def ceiling(bm):
    """Ceiling slab (underside at z = 0, built upward) with a downstand beam and a strut rail."""
    bm_box(bm, (400.0, 400.0, 25.0), (200.0, 200.0, 12.5), bevel=0.8, mat=0)
    bm_box(bm, (30.0, 400.0, 38.0), (200.0, 200.0, -19.0), bevel=1.5, mat=0)           # beam across the corridor
    for y in (60.0, 340.0):                                                             # strut channels along X
        bm_box(bm, (400.0, 4.1, 4.1), (200.0, y, -2.05), bevel=0.3, mat=1)
        for x in np.arange(10.0, 400.0, 40.0):
            bm_bolt(bm, (x, y, -4.3), (0, 0, 1), r=0.8, h=0.6, mat=1)
    return [((400.0, 400.0, 25.0), (200.0, 200.0, 12.5)), ((30.0, 400.0, 38.0), (200.0, 200.0, -19.0))]


# ------------------------------------------------------------------------------------------------ pipes and cables

PIPE_R = 8.0


def _flange(bm, center, axis, r=PIPE_R, mat=0, bolts=8):
    ax = Vector(axis).normalized()
    bm_cyl(bm, r + 4.0, 2.4, center, ax, seg=28, bevel=0.3, mat=mat)
    side = ax.orthogonal().normalized()
    up = ax.cross(side)
    for k in range(bolts):
        a = 2 * math.pi * (k + 0.5) / bolts
        p = Vector(center) + (side * math.cos(a) + up * math.sin(a)) * (r + 2.4)
        for s in (-1, 1):
            bm_bolt(bm, p + ax * s * 1.5, ax, r=0.75, h=0.9, mat=mat)


@asset("SM_Pipe_Straight_200", ["metal_paint", "metal_rust"], "Pipes", uv="cyl", uv_scale=100.0)
def pipe_200(bm):
    bm_cyl(bm, PIPE_R, 200.0, (100.0, 0, 0), (1, 0, 0), seg=28, mat=0)
    for x in (1.2, 198.8):
        _flange(bm, (x, 0, 0), (1, 0, 0), mat=1)
    return [((200.0, 2 * PIPE_R + 8, 2 * PIPE_R + 8), (100.0, 0, 0))]


@asset("SM_Pipe_Straight_400", ["metal_paint", "metal_rust"], "Pipes", uv="cyl", uv_scale=100.0)
def pipe_400(bm):
    bm_cyl(bm, PIPE_R, 400.0, (200.0, 0, 0), (1, 0, 0), seg=28, mat=0)
    bm_cyl(bm, PIPE_R + 0.5, 2.0, (200.0, 0, 0), (1, 0, 0), seg=28, mat=1)              # weld seam
    for x in (1.2, 398.8):
        _flange(bm, (x, 0, 0), (1, 0, 0), mat=1)
    return [((400.0, 2 * PIPE_R + 8, 2 * PIPE_R + 8), (200.0, 0, 0))]


@asset("SM_Pipe_Elbow90", ["metal_paint", "metal_rust"], "Pipes", uv="cyl", uv_scale=100.0)
def pipe_elbow(bm):
    path = fillet_path([(0, 0, 0), (40.0, 0, 0), (40.0, 0, 40.0)], bend=24.0, steps=14)
    ring_sweep(bm, path, PIPE_R, seg=28, mat=0)
    _flange(bm, (1.2, 0, 0), (1, 0, 0), mat=1)
    _flange(bm, (40.0, 0, 38.8), (0, 0, 1), mat=1)
    return [((48.0, 24.0, 24.0), (24.0, 0, 0)), ((24.0, 24.0, 48.0), (40.0, 0, 24.0))]


@asset("SM_Pipe_Valve", ["metal_paint", "metal_rust", "paint_red", "brass"], "Pipes", uv="box", uv_scale=60.0)
def pipe_valve(bm):
    bm_cyl(bm, PIPE_R, 80.0, (40.0, 0, 0), (1, 0, 0), seg=28, mat=0)
    for x in (1.2, 78.8, 28.0, 52.0):
        _flange(bm, (x, 0, 0), (1, 0, 0), mat=1)
    bm_box(bm, (22.0, 20.0, 22.0), (40.0, 0, 0), bevel=3.0, mat=0)                       # valve body
    bm_cyl(bm, 6.5, 26.0, (40.0, 0, 22.0), (0, 0, 1), seg=20, bevel=0.8, mat=0)          # bonnet
    bm_cyl(bm, 1.4, 22.0, (40.0, 0, 42.0), (0, 0, 1), seg=12, mat=3)                      # stem
    wheel = []
    for k in range(48):                                                                  # handwheel rim
        a = 2 * math.pi * k / 48
        wheel.append((40.0 + 16.0 * math.cos(a), 16.0 * math.sin(a), 48.0))
    wheel.append(wheel[0])
    ring_sweep(bm, wheel, 1.3, seg=10, mat=2, caps=False)
    for k in range(5):
        a = 2 * math.pi * k / 5
        ring_sweep(bm, [(40.0, 0, 48.0), (40.0 + 15.0 * math.cos(a), 15.0 * math.sin(a), 48.0)], 0.9, seg=8, mat=2)
    bm_cyl(bm, 2.6, 3.0, (40.0, 0, 48.0), (0, 0, 1), seg=16, mat=2)
    return [((80.0, 32.0, 32.0), (40.0, 0, 0)), ((34.0, 34.0, 40.0), (40.0, 0, 32.0))]


@asset("SM_Pipe_Bracket", ["metal_rust", "metal_paint"], "Pipes")
def pipe_bracket(bm):
    """Wall standoff holding a pipe 25 cm off the wall (wall at y=0, pipe centre at y=-25, z=0)."""
    bm_box(bm, (14.0, 1.2, 20.0), (0, -0.6, 0), bevel=0.4, mat=0)
    for z in (-6.0, 6.0):
        bm_box(bm, (4.1, 17.0, 4.1), (0, -9.5, z), bevel=0.3, mat=0)
        for x in (-4.5, 4.5):
            bm_bolt(bm, (x, -1.4, z * 1.4), (0, -1, 0), mat=0)
    u = [(0, -25.0 + 8.6 * math.sin(a), 8.6 * math.cos(a)) for a in np.linspace(-math.pi * 0.5, math.pi * 1.5, 40)]
    ring_sweep(bm, u, 0.8, seg=8, mat=1)
    return [((14.0, 30.0, 20.0), (0, -14.0, 0))]


@asset("SM_Pipe_Bundle_400", ["metal_paint", "metal_rust", "paint_yellow", "rubber"], "Pipes", uv="cyl", uv_scale=100.0)
def pipe_bundle(bm):
    """Three service pipes on strut brackets every 200 cm (wall at y=0)."""
    for k, (r, y, z, m) in enumerate(((3.2, -9.0, 0.0, 0), (2.4, -9.0, 10.0, 2), (4.0, -10.0, -12.0, 0))):
        bm_cyl(bm, r, 400.0, (200.0, y, z), (1, 0, 0), seg=18, mat=m)
    for x in (10.0, 210.0):
        bm_box(bm, (4.1, 14.0, 40.0), (x, -7.0, -2.0), bevel=0.3, mat=1)
        for z, r in ((0.0, 3.2), (10.0, 2.4), (-12.0, 4.0)):
            clamp = [(x + 2.3, -9.0 + (r + 0.4) * math.sin(a), z + (r + 0.4) * math.cos(a)) for a in np.linspace(0, 2 * math.pi, 28)]
            ring_sweep(bm, clamp, 0.4, seg=6, mat=1, caps=False)
    return [((400.0, 16.0, 36.0), (200.0, -8.0, -2.0))]


def _cable_paths(rng, L, y0, z0, n, width, sag=0.0):
    paths = []
    for i in range(n):
        y = y0 + rng.uniform(-width / 2, width / 2)
        z = z0 + rng.uniform(0, 3.0)
        pts = []
        for x in np.linspace(0, L, 24):
            pts.append((x, y + 1.2 * math.sin(x / 37.0 + i), z - sag * math.sin(math.pi * x / L) + 0.4 * math.sin(x / 23.0 + i * 2)))
        paths.append((pts, rng.uniform(0.6, 1.6)))
    return paths


@asset("SM_CableTray_400", ["metal_plate", "rubber", "plastic", "metal_rust"], "Cables")
def cable_tray(bm):
    """Ladder tray 40 cm wide hung under the ceiling (top at z=0), loaded with cables, two strays drooping out."""
    for y in (-20.0, 20.0):
        bm_box(bm, (400.0, 1.0, 8.0), (200.0, y, -4.0), bevel=0.2, mat=0)
        bm_box(bm, (400.0, 3.0, 0.8), (200.0, y - math.copysign(1.5, y), -0.4), mat=0)
    for x in np.arange(12.5, 400.0, 25.0):
        bm_box(bm, (3.0, 39.0, 1.0), (x, 0, -7.5), mat=0)
    rng = np.random.default_rng(3)
    for pts, r in _cable_paths(rng, 400.0, 0.0, -6.0, 14, 34.0):
        ring_sweep(bm, pts, r, seg=8, mat=1 if r > 1.0 else 2)
    for x0 in (90.0, 310.0):                                                            # strays
        pts = [(x0 + 30.0 * t, 18.0 + 6.0 * t, -6.0 - 38.0 * math.sin(math.pi * t) ** 1.2) for t in np.linspace(0, 1, 18)]
        ring_sweep(bm, pts, 0.9, seg=8, mat=1)
    for x in (40.0, 360.0):                                                             # threaded rod hangers
        for y in (-22.0, 22.0):
            bm_cyl(bm, 0.5, 40.0, (x, y, 12.0), (0, 0, 1), seg=8, mat=3)
    return [((400.0, 42.0, 9.0), (200.0, 0, -4.5))]


@asset("SM_Cable_Hanging_400", ["rubber", "plastic", "metal_rust"], "Cables")
def cable_hanging(bm):
    """Loose cables sagging between ceiling hooks (hooks at x=0 and x=400, z=0)."""
    rng = np.random.default_rng(11)
    for i in range(4):
        sag = rng.uniform(28.0, 55.0)
        y = rng.uniform(-3.0, 3.0)
        pts = [(x, y + 0.6 * math.sin(x / 30.0 + i), -2.0 - sag * math.sin(math.pi * x / 400.0) - i * 1.4) for x in np.linspace(0, 400, 40)]
        ring_sweep(bm, pts, rng.uniform(0.7, 1.4), seg=8, mat=0 if i % 2 == 0 else 1)
    for x in (0.0, 400.0):
        hook = [(x, 2.0 * math.sin(a), -4.0 + 2.0 * math.cos(a)) for a in np.linspace(-0.5, math.pi * 1.3, 16)]
        ring_sweep(bm, hook, 0.35, seg=6, mat=2)
        bm_box(bm, (6.0, 6.0, 1.0), (x, 0, 0), bevel=0.2, mat=2)
    return [((400.0, 8.0, 60.0), (200.0, 0, -30.0))]


# ------------------------------------------------------------------------------------------------ electrical


@asset("SM_BreakerPanel", ["metal_paint", "metal_rust", "plastic", "paint_yellow", "brass"], "Electrical", uv_scale=120.0)
def breaker_panel(bm):
    """Distribution cabinet against the wall (back on y=0, front toward -Y), base at z=90 (wall mounted)."""
    W, D, Hh = 80.0, 25.0, 140.0
    z0 = 90.0
    bm_box(bm, (W, D, Hh), (0, -D / 2, z0 + Hh / 2), bevel=1.2, mat=0)
    bm_box(bm, (W - 6.0, 2.0, Hh - 6.0), (0, -D - 1.0, z0 + Hh / 2), bevel=0.8, mat=0)  # door
    bm_box(bm, (W - 16.0, 0.6, Hh - 22.0), (0, -D - 2.2, z0 + Hh / 2 + 4.0), bevel=0.3, mat=0)  # pressed panel
    for k in range(7):                                                                    # louvres
        bm_box(bm, (30.0, 1.6, 1.0), (0, -D - 2.4, z0 + 10.0 + k * 2.4), rot=Matrix.Rotation(0.6, 3, "X"), mat=1)
    bm_box(bm, (3.0, 4.0, 14.0), (W / 2 - 9.0, -D - 4.0, z0 + Hh / 2), bevel=0.6, mat=2)  # handle
    bm_cyl(bm, 1.8, 1.2, (W / 2 - 9.0, -D - 2.6, z0 + Hh / 2 + 12.0), (0, 1, 0), seg=16, mat=4)  # lock
    for z in (z0 + 20.0, z0 + Hh - 20.0):                                                 # hinges
        bm_cyl(bm, 1.4, 10.0, (-W / 2 + 2.0, -D - 1.0, z), (0, 0, 1), seg=12, mat=1)
    bm_box(bm, (22.0, 0.5, 14.0), (0, -D - 2.6, z0 + Hh - 22.0), bevel=0.2, mat=3)        # warning plate
    for x in (-25.0, 25.0):                                                               # conduits up to the ceiling
        bm_cyl(bm, 2.2, 320.0 - (z0 + Hh), (x, -10.0, (z0 + Hh + 320.0) / 2), (0, 0, 1), seg=14, mat=1)
    return [((W, D + 4.0, Hh), (0, -(D + 4.0) / 2, z0 + Hh / 2))]


@asset("SM_JunctionBox", ["metal_paint", "metal_rust", "rubber"], "Electrical", uv_scale=60.0)
def junction_box(bm):
    bm_box(bm, (30.0, 14.0, 30.0), (0, -7.0, 160.0), bevel=1.2, mat=0)
    bm_box(bm, (32.0, 2.0, 32.0), (0, -14.5, 160.0), bevel=0.8, mat=0)
    for x in (-13.0, 13.0):
        for z in (147.0, 173.0):
            bm_bolt(bm, (x, -15.8, z), (0, -1, 0), r=0.7, mat=1)
    bm_cyl(bm, 1.8, 6.0, (0, -7.0, 142.0), (0, 0, 1), seg=12, mat=2)                     # gland
    bm_cyl(bm, 1.4, 140.0, (0, -7.0, 70.0), (0, 0, 1), seg=12, mat=1)                    # conduit to the floor
    return [((32.0, 16.0, 32.0), (0, -8.0, 160.0))]


@asset("SM_IsolatorSwitch", ["metal_paint", "paint_red", "paint_yellow", "metal_rust"], "Electrical", uv_scale=60.0)
def isolator(bm):
    bm_box(bm, (24.0, 16.0, 34.0), (0, -8.0, 150.0), bevel=1.6, mat=0)
    bm_box(bm, (14.0, 1.0, 14.0), (0, -16.4, 152.0), bevel=0.8, mat=2)                   # yellow plate
    bm_cyl(bm, 3.6, 3.0, (0, -18.0, 152.0), (0, 1, 0), seg=20, mat=1)                     # rotary hub
    bm_box(bm, (3.4, 3.0, 16.0), (0, -20.0, 152.0), bevel=1.0, mat=1,
           rot=Matrix.Rotation(math.radians(35), 3, "Y"))                                 # handle
    bm_cyl(bm, 1.6, 150.0, (0, -8.0, 150.0 - 17.0 - 75.0), (0, 0, 1), seg=12, mat=3)
    return [((24.0, 22.0, 34.0), (0, -11.0, 150.0))]


@asset("SM_Transformer", ["metal_paint", "metal_rust", "paint_yellow", "rubber"], "Electrical", uv_scale=150.0)
def transformer(bm):
    W, D, H = 120.0, 70.0, 180.0
    bm_box(bm, (W, D, H), (0, 0, H / 2 + 8.0), bevel=2.0, mat=0)
    bm_box(bm, (W + 8.0, D + 8.0, 8.0), (0, 0, 4.0), bevel=1.0, mat=1)                    # plinth
    for side in (-1, 1):                                                                  # cooling fins
        for k in range(14):
            bm_box(bm, (1.2, 18.0, H - 50.0), (side * (W / 2 + 9.0), -D / 2 + 8.0 + k * 4.0, H / 2 + 8.0), mat=1)
    bm_box(bm, (30.0, 0.6, 20.0), (0, -D / 2 - 0.3, H - 30.0), bevel=0.3, mat=2)
    for x in (-30.0, 0.0, 30.0):                                                          # bushings
        bm_cyl(bm, 4.0, 18.0, (x, 0, H + 17.0), (0, 0, 1), seg=16, mat=3)
        for k in range(4):
            bm_cyl(bm, 5.5, 1.6, (x, 0, H + 11.0 + k * 3.5), (0, 0, 1), seg=16, mat=3)
    return [((W + 24.0, D + 8.0, H + 8.0), (0, 0, (H + 8.0) / 2))]


@asset("SM_Lamp_Bulkhead", ["metal_paint", "lamp", "metal_rust"], "Lighting", uv_scale=40.0)
def lamp_bulkhead(bm):
    """Oval caged wall lamp (wall at y=0)."""
    base = bm_cyl(bm, 11.0, 5.0, (0, -2.5, 0), (0, 1, 0), seg=32, bevel=0.6, mat=0)
    bmesh.ops.scale(bm, vec=(1.0, 1.0, 0.7), verts=base)
    dome = bm_cyl(bm, 8.5, 6.0, (0, -8.0, 0), (0, 1, 0), seg=32, mat=1, r2=7.0)
    bmesh.ops.scale(bm, vec=(1.0, 1.0, 0.7), verts=dome)
    for k in range(3):                                                                    # cage bars
        z = (k - 1) * 4.5
        bar = [(9.5 * math.cos(a), -5.0 - 6.0 * math.sin(a), z) for a in np.linspace(0, math.pi, 14)]
        ring_sweep(bm, bar, 0.45, seg=6, mat=2)
    return [((22.0, 12.0, 16.0), (0, -6.0, 0))]


@asset("SM_Lamp_Fluorescent", ["metal_paint", "lamp", "metal_rust"], "Lighting", uv_scale=80.0)
def lamp_fluo(bm):
    """Twin-tube fitting hung from the ceiling (ceiling at z=0, fitting 30 cm below on chains)."""
    z = -30.0
    bm_box(bm, (128.0, 18.0, 7.0), (0, 0, z + 3.5), bevel=0.8, mat=0)
    for y in (-4.5, 4.5):
        bm_cyl(bm, 1.6, 120.0, (0, y, z - 2.0), (1, 0, 0), seg=14, mat=1)
    for x in np.linspace(-58.0, 58.0, 9):                                                # wire guard
        g = [(x, 9.0 * math.cos(a), z - 1.0 - 4.5 * math.sin(a)) for a in np.linspace(0, math.pi, 12)]
        ring_sweep(bm, g, 0.3, seg=6, mat=2)
    for x in (-55.0, 55.0):                                                               # chains
        for k in range(10):
            link = bm_cyl(bm, 1.2, 0.4, (x, 0, -k * 2.6 - 1.3), (1 if k % 2 else 0, 0 if k % 2 else 1, 0), seg=8, mat=2)
    return [((128.0, 18.0, 12.0), (0, 0, z + 1.0))]


@asset("SM_Lamp_Emergency_Red", ["metal_paint", "lamp_red", "metal_rust"], "Lighting", uv_scale=40.0)
def lamp_red(bm):
    bm_cyl(bm, 7.0, 4.0, (0, -2.0, 0), (0, 1, 0), seg=28, bevel=0.5, mat=0)
    bm_cyl(bm, 5.5, 8.0, (0, -8.0, 0), (0, 1, 0), seg=28, mat=1, r2=4.8)
    prof = [(6.6 - 0.2 * u, -4.0 - 7.0 * u) for u in np.linspace(0, 1, 6)] + \
           [(6.4 * math.cos(p_), -11.0 - 3.0 * math.sin(p_)) for p_ in np.linspace(0, math.pi / 2, 8)[1:]]
    for k in range(2):                                                                     # guard: two crossing hoops
        a = math.pi / 4 + math.pi / 2 * k
        ca, sa = math.cos(a), math.sin(a)
        half = [(r * ca, y, r * sa) for r, y in prof]
        hoop = half + [(-x, y, -z) for x, y, z in reversed(half[:-1])]
        ring_sweep(bm, hoop, 0.35, seg=6, mat=2)
    ring = [(6.55 * math.cos(t), -8.0, 6.55 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 33)]
    ring_sweep(bm, ring, 0.35, seg=6, mat=2, caps=False)
    return [((14.0, 13.0, 14.0), (0, -6.5, 0))]


# ------------------------------------------------------------------------------------------------ doors, vents, maintenance


def cut_box(bm, size, center):
    """Boolean-subtract a box from everything built so far in bm (exact solver; cut faces keep material 0)."""
    import bpy
    me = bpy.data.meshes.new("tmp_cut_src")
    bm.to_mesh(me)
    ob = bpy.data.objects.new("tmp_cut_src", me)
    bpy.context.scene.collection.objects.link(ob)
    cb = bmesh.new()
    bm_box(cb, size, center)
    cme = bpy.data.meshes.new("tmp_cutter")
    cb.to_mesh(cme)
    cb.free()
    cutter = bpy.data.objects.new("tmp_cutter", cme)
    bpy.context.scene.collection.objects.link(cutter)
    mod = ob.modifiers.new("cut", "BOOLEAN")
    mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", cutter
    dg = bpy.context.evaluated_depsgraph_get()
    res = ob.evaluated_get(dg).to_mesh()
    bm.clear()
    bm.from_mesh(res)
    ob.evaluated_get(dg).to_mesh_clear()
    for o in (ob, cutter):
        m_ = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.meshes.remove(m_)


@asset("SM_DoorFrame_140x230", ["metal_paint", "metal_rust", "paint_yellow"], "Doors", uv_scale=120.0)
def door_frame(bm):
    """Steel frame for SM_Wall_Doorway_400: origin at the opening's bottom centre, inner wall face on y=0."""
    w, h, T = 140.0, 230.0, 30.0
    for s in (-1, 1):
        bm_box(bm, (8.0, T + 4.0, h + 8.0), (s * (w / 2 + 4.0) - s * 8.0 + s * 4.0, T / 2 - 2.0, (h + 8.0) / 2), bevel=0.6, mat=0)
        bm_box(bm, (2.5, 6.0, h), (s * (w / 2 - 1.25), -1.0, h / 2), bevel=0.3, mat=0)   # stop
    bm_box(bm, (w + 16.0, T + 4.0, 8.0), (0, T / 2 - 2.0, h + 4.0), bevel=0.6, mat=0)
    bm_box(bm, (w + 16.0, 0.6, 6.0), (0, -2.3, h + 4.0), bevel=0.2, mat=2)              # hazard edge on the head
    return [((8.0, T + 4.0, h + 8.0), (-(w / 2), T / 2 - 2.0, (h + 8.0) / 2)),
            ((8.0, T + 4.0, h + 8.0), ((w / 2), T / 2 - 2.0, (h + 8.0) / 2)),
            ((w + 16.0, T + 4.0, 8.0), (0, T / 2 - 2.0, h + 4.0))]


@asset("SM_Door_Steel", ["metal_paint", "metal_rust", "glass", "rubber", "paint_yellow"], "Doors", uv_scale=120.0)
def door_leaf(bm):
    """Door leaf 135 x 225, pivot on the hinge axis at floor level (hinges at x=0), closed along +X."""
    W, H, T = 135.0, 225.0, 5.0
    wx, wz, ww, wh = W * 0.62, 165.0, 28.0, 38.0                                          # vision panel
    bm_box(bm, (W, T, H), (W / 2, 0, H / 2 + 1.0), bevel=0.8, mat=0)
    for z0, z1 in ((20.0, 95.0), (125.0, 210.0)):                                         # pressed panels
        bm_box(bm, (W - 28.0, 0.8, z1 - z0), (W / 2, -T / 2 - 0.3, (z0 + z1) / 2), bevel=0.4, mat=0)
    cut_box(bm, (ww, T + 6.0, wh), (wx, 0, wz))                                           # the opening, through
    for s_ in (-1, 1):                                                                    # frame bars, both faces
        for y in (-T / 2 - 0.5, T / 2 + 0.5):
            bm_box(bm, (ww + 6.0, 1.0, 3.0), (wx, y, wz + s_ * (wh / 2 + 1.5)), bevel=0.3, mat=0)
            bm_box(bm, (3.0, 1.0, wh), (wx + s_ * (ww / 2 + 1.5), y, wz), bevel=0.3, mat=0)
    bm_box(bm, (ww + 0.2, 0.6, wh + 0.2), (wx, 0, wz), mat=2)                             # wired glass
    for k in range(1, 5):                                                                 # the wire mesh
        bm_box(bm, (ww, 0.7, 0.12), (wx, 0, wz - wh / 2 + k * wh / 5), mat=1)
        bm_box(bm, (0.12, 0.7, wh), (wx - ww / 2 + k * ww / 5, 0, wz), mat=1)
    bm_box(bm, (W - 6.0, 0.8, 22.0), (W / 2, -T / 2 - 0.4, 13.0), bevel=0.3, mat=1)    # kick plate
    bm_cyl(bm, 1.4, 6.0, (W - 12.0, -T / 2 - 3.0, 105.0), (0, 1, 0), seg=12, mat=1)     # lever handle
    bm_box(bm, (14.0, 2.0, 2.4), (W - 18.0, -T / 2 - 6.0, 105.0), bevel=0.8, mat=1)
    bm_box(bm, (6.0, 1.2, 18.0), (W - 12.0, -T / 2 - 0.8, 105.0), bevel=0.4, mat=1)
    for z in (25.0, 110.0, 195.0):                                                        # hinges
        bm_cyl(bm, 1.6, 14.0, (0, -T / 2, z), (0, 0, 1), seg=12, mat=1)
    bm_box(bm, (W, T + 0.4, 0.8), (W / 2, 0, H - 2.0), mat=3)                             # seal
    return [((W, T, H), (W / 2, 0, H / 2 + 1.0))]


@asset("SM_Vent_Grille_60x40", ["metal_paint", "metal_rust"], "Vents", uv_scale=60.0)
def vent_grille(bm):
    W, H = 60.0, 40.0
    for s in (-1, 1):
        bm_box(bm, (3.0, 4.0, H), (s * (W / 2 - 1.5), -2.0, 0), bevel=0.4, mat=0)
        bm_box(bm, (W, 4.0, 3.0), (0, -2.0, s * (H / 2 - 1.5)), bevel=0.4, mat=0)
    for k in range(9):
        bm_box(bm, (W - 6.0, 4.6, 0.6), (0, -2.0, -H / 2 + 5.0 + k * 3.8), rot=Matrix.Rotation(-0.75, 3, "X"), mat=0)
    bm_box(bm, (W - 6.0, 0.4, H - 6.0), (0, 0.5, 0), mat=1)                               # dark duct behind
    for x in (-W / 2 + 4.0, W / 2 - 4.0):
        for z in (-H / 2 + 4.0, H / 2 - 4.0):
            bm_bolt(bm, (x, -4.3, z), (0, -1, 0), r=0.7, h=0.5, mat=1)
    return [((W, 5.0, H), (0, -2.0, 0))]


@asset("SM_Duct_200", ["shutter", "metal_rust", "metal_paint"], "Vents", uv_scale=120.0)
def duct(bm):
    """Rectangular duct 50 x 30 along X, hung under the ceiling (top at z=0)."""
    bm_box(bm, (200.0, 50.0, 30.0), (100.0, 0, -15.0), bevel=0.6, mat=0)
    for x in (1.5, 198.5):
        bm_box(bm, (3.0, 56.0, 36.0), (x, 0, -15.0), bevel=0.5, mat=1)
    for x in (60.0, 140.0):                                                               # trapeze hangers
        bm_box(bm, (4.1, 58.0, 4.1), (x, 0, -32.0), bevel=0.3, mat=2)
        for y in (-27.0, 27.0):
            bm_cyl(bm, 0.5, 34.0, (x, y, -15.0), (0, 0, 1), seg=8, mat=1)
    return [((200.0, 56.0, 34.0), (100.0, 0, -17.0))]


@asset("SM_Catwalk_200", ["grate", "metal_rust", "metal_paint", "paint_yellow"], "Maintenance", uv_scale=100.0)
def catwalk(bm):
    """Grating deck 200 x 90 on channel stringers; top at z=0; with toe boards."""
    L, W = 200.0, 90.0
    for y in (-W / 2, W / 2):
        bm_box(bm, (L, 1.0, 16.0), (L / 2, y, -8.0), mat=2)
        bm_box(bm, (L, 5.0, 1.0), (L / 2, y - math.copysign(2.5, y), -0.5), mat=2)
        bm_box(bm, (L, 0.5, 10.0), (L / 2, y, 5.0), mat=3)                                # toe board
    for y in np.arange(-W / 2 + 3.0, W / 2, 3.2):                                         # bearing bars
        bm_box(bm, (L, 0.5, 3.0), (L / 2, y, -1.5), mat=0)
    for x in np.arange(5.0, L, 10.0):                                                     # cross rods
        bm_cyl(bm, 0.35, W, (x, 0, -0.5), (0, 1, 0), seg=6, mat=0)
    return [((L, W + 2.0, 4.0), (L / 2, 0, -2.0))]


@asset("SM_Railing_200", ["metal_paint", "paint_yellow", "metal_rust"], "Maintenance", uv="cyl", uv_scale=100.0)
def railing(bm):
    for x in (2.0, 100.0, 198.0):
        bm_cyl(bm, 2.4, 105.0, (x, 0, 52.5), (0, 0, 1), seg=16, mat=0)
        bm_box(bm, (10.0, 10.0, 1.0), (x, 0, 0.5), bevel=0.3, mat=2)
    path = fillet_path([(0, 0, 105.0), (200.0, 0, 105.0)], 6.0)
    ring_sweep(bm, path, 2.4, seg=16, mat=1)
    ring_sweep(bm, [(0, 0, 55.0), (200.0, 0, 55.0)], 2.0, seg=14, mat=0)
    return [((200.0, 6.0, 108.0), (100.0, 0, 54.0))]


@asset("SM_Ladder_300", ["metal_paint", "metal_rust"], "Maintenance", uv="cyl", uv_scale=100.0)
def ladder(bm):
    """Fixed wall ladder (wall at y=0), 300 high, rungs every 28 cm, standoff brackets."""
    for x in (-22.0, 22.0):
        bm_box(bm, (6.0, 1.2, 300.0), (x, -18.0, 150.0), bevel=0.3, mat=0)
        for z in (40.0, 150.0, 260.0):
            bm_box(bm, (5.0, 18.0, 5.0), (x, -9.0, z), bevel=0.4, mat=1)
    for z in np.arange(28.0, 300.0, 28.0):
        bm_cyl(bm, 1.3, 44.0, (0, -18.0, z), (1, 0, 0), seg=12, mat=0)
    return [((50.0, 20.0, 300.0), (0, -10.0, 150.0))]


# ------------------------------------------------------------------------------------------------ communications room


def _knob(bm, p, n, r=1.6, mat=0, skirt_mat=None):
    bm_cyl(bm, r * 1.35, 0.5, p + n * 0.25, n, seg=20, mat=skirt_mat if skirt_mat is not None else mat)
    bm_cyl(bm, r, r * 1.2, p + n * (0.5 + r * 0.6), n, seg=20, bevel=0.15, mat=mat)


def _meter(bm, p, n, up, w=7.0, h=5.0, mats=(0, 1, 2)):
    side = up.cross(n)
    bm_box(bm, (w, 0.8, h), p + n * 0.4, rot=Matrix((side, -n, up)).transposed(), bevel=0.3, mat=mats[0])   # bezel
    bm_box(bm, (w - 1.2, 0.3, h - 1.2), p + n * 0.75, rot=Matrix((side, -n, up)).transposed(), mat=mats[1])  # glass
    a = math.radians(RNG.uniform(-35, 35))
    tip = p + n * 0.9 + (up * math.cos(a) + side * math.sin(a)) * (h * 0.45) - up * h * 0.3
    ring_sweep(bm, [p + n * 0.9 - up * h * 0.3, tip], 0.07, seg=4, mat=mats[2])


@asset("SM_Console_Operator_200", ["metal_paint", "plastic", "glass", "brass", "rubber", "lamp", "lamp_red", "paint_yellow"],
       "CommsRoom", uv_scale=120.0)
def console(bm):
    """Operator console: desk cabinet with an angled instrument panel; the operator stands at -Y."""
    W = 200.0
    bm_box(bm, (W, 80.0, 72.0), (0, 0, 36.0), bevel=1.0, mat=0)                          # base cabinet
    bm_box(bm, (W - 60.0, 2.0, 60.0), (0, -40.5, 40.0), bevel=0.6, mat=0)                 # front doors
    bm_box(bm, (W + 4.0, 86.0, 3.0), (0, -2.0, 73.5), bevel=0.8, mat=4)                   # rubber-matted desktop
    bm_box(bm, (W + 4.0, 86.0, 1.6), (0, -2.0, 71.2), bevel=0.4, mat=0)
    bm_box(bm, (W - 30.0, 30.0, 12.0), (0, -18.0, 60.0), mat=1)                           # knee recess (dark)
    # angled panel: rises from the desk at y=-5 to y=+35 at z=120
    a = math.radians(55.0)
    n = Vector((0, -math.sin(math.radians(90) - a), math.cos(math.radians(90) - a))).normalized()
    n = Vector((0, -math.sin(a), math.cos(a)))
    up = Vector((0, math.cos(a), math.sin(a)))
    c = Vector((0, 15.0, 98.0))
    R = Matrix((Vector((1, 0, 0)), -n, up)).transposed()
    bm_box(bm, (W, 6.0, 56.0), c - n * 3.0, rot=R, bevel=0.8, mat=0)
    bm_box(bm, (W, 38.0, 8.0), (0, 30.0, 126.0), bevel=0.8, mat=0)                       # top shelf
    for side in (-1, 1):
        bm_box(bm, (4.0, 46.0, 56.0), (side * (W / 2 - 2.0), 14.0, 100.0), bevel=0.6, mat=0)
    # panel modules: meters, knob rows, toggles, buttons, indicator lamps
    side = Vector((1, 0, 0))
    for i, x in enumerate(np.linspace(-80.0, 80.0, 6)):
        p = c + side * x + up * 16.0
        _meter(bm, p, n, up, mats=(3, 2, 1))
        for k in range(3):
            _knob(bm, c + side * (x - 10.0 + k * 10.0) + up * 3.0, n, r=1.5 + 0.3 * (k == 1), mat=1, skirt_mat=3)
        for k in range(4):
            q = c + side * (x - 9.0 + k * 6.0) - up * 9.0
            bm_cyl(bm, 0.9, 0.8, q + n * 0.4, n, seg=12, mat=3)
            bm_cyl(bm, 0.35, 3.2, q + n * 2.0 + up * 0.6, n + up * 0.3, seg=8, mat=3)    # toggle bat
        for k in range(3):
            q = c + side * (x - 6.0 + k * 6.0) - up * 18.0
            bm_cyl(bm, 1.1, 1.2, q + n * 0.6, n, seg=14, mat=[5, 6, 1][k])               # lamps / buttons
    bm_box(bm, (36.0, 1.0, 10.0), c + up * 26.0 + n * 0.5, rot=R, mat=7)                  # label strip
    return [((W + 4.0, 86.0, 75.0), (0, -2.0, 37.5)), ((W, 46.0, 60.0), (0, 14.0, 100.0))]


@asset("SM_CRT_Monitor", ["plastic", "screen", "metal_paint", "glass"], "CommsRoom", uv_scale=40.0)
def crt(bm):
    """14-inch CRT: screen faces -Y; base centre at the origin."""
    bm_box(bm, (36.0, 6.0, 32.0), (0, -18.0, 20.0), bevel=2.0, mat=0)                      # bezel
    back = bm_cyl(bm, 15.0, 26.0, (0, -2.0, 20.0), (0, 1, 0), seg=4, mat=0, r2=8.0)       # tapered tube housing
    bmesh.ops.rotate(bm, cent=Vector((0, -2.0, 20.0)), matrix=Matrix.Rotation(math.pi / 4, 3, "Y"), verts=back)
    # slightly domed screen
    for i in range(6):
        t = i / 5.0
        bm_box(bm, (29.0 - 2.4 * t, 0.5, 24.0 - 2.2 * t), (0, -21.0 - 0.18 * (1 - (2 * t - 1) ** 2) - 0.2 * i, 20.0),
               bevel=1.0 - 0.1 * i, seg=2, mat=1)
    for k, x in enumerate((-12.0, -8.0, 12.0)):
        bm_cyl(bm, 1.0, 1.2, (x, -21.6, 6.0), (0, 1, 0), seg=12, mat=2)
    bm_box(bm, (24.0, 22.0, 3.0), (0, -6.0, 1.5), bevel=1.0, mat=0)                       # foot
    for k in range(7):                                                                     # vents on the sloping top
        y = -12.0 + k * 2.6
        ztop = 20.0 + (10.6 - (y + 15.0) / 26.0 * (10.6 - 5.66))
        bm_box(bm, (14.0, 0.9, 0.5), (0, y, ztop + 0.05), rot=Matrix.Rotation(math.atan2(10.6 - 5.66, 26.0), 3, "X"), mat=2)
    return [((36.0, 30.0, 36.0), (0, -9.0, 18.0))]


@asset("SM_RadioRack", ["metal_paint", "plastic", "glass", "brass", "lamp", "screen", "rubber"], "CommsRoom", uv_scale=120.0)
def radio_rack(bm):
    """19-inch rack (front toward -Y), 200 high, filled with receivers, a patch bay and an oscilloscope."""
    W, D, H = 60.0, 70.0, 200.0
    for s in (-1, 1):
        bm_box(bm, (2.0, D, H), (s * (W / 2 - 1.0), 0, H / 2 + 6.0), bevel=0.4, mat=0)
        bm_box(bm, (3.0, 2.0, H - 10.0), (s * 24.0, -D / 2 + 3.0, H / 2 + 6.0), mat=0)   # front rails
    bm_box(bm, (W, D, 3.0), (0, 0, H + 6.0), bevel=0.6, mat=0)
    bm_box(bm, (W + 4.0, D + 4.0, 6.0), (0, 0, 3.0), bevel=0.8, mat=1)                    # plinth
    bm_box(bm, (W - 4.0, 2.0, H), (0, D / 2 - 1.0, H / 2 + 6.0), mat=0)                    # back panel
    z = 20.0
    units = [("rx", 22.0), ("rx", 22.0), ("scope", 30.0), ("patch", 13.0), ("rx", 22.0), ("blank", 9.0),
             ("psu", 18.0), ("vent", 9.0), ("rx", 22.0)]
    for kind, uh in units:
        if z + uh > H:
            break
        zc = z + uh / 2
        bm_box(bm, (48.0, 1.2, uh - 0.6), (0, -D / 2 + 1.0, zc), bevel=0.3, mat=0 if kind != "blank" else 1)
        bm_box(bm, (44.0, D - 12.0, uh - 2.0), (0, 2.0, zc), mat=1)
        for x in (-22.5, 22.5):                                                           # rack screws
            for dz in (-uh / 2 + 2.5, uh / 2 - 2.5):
                bm_bolt(bm, (x, -D / 2, zc + dz), (0, -1, 0), r=0.6, h=0.4, mat=3)
        f = -D / 2 - 0.2
        if kind == "rx":
            bm_box(bm, (14.0, 0.6, 8.0), (-10.0, f - 0.2, zc + 3.0), bevel=0.3, mat=2)     # dial window
            bm_box(bm, (12.0, 0.4, 0.4), (-10.0, f - 0.5, zc + 3.0), mat=4)               # dial pointer glow
            _knob(bm, Vector((8.0, f, zc + 3.0)), Vector((0, -1, 0)), r=2.6, mat=1, skirt_mat=3)
            for k in range(4):
                _knob(bm, Vector((-16.0 + k * 6.0, f, zc - 6.0)), Vector((0, -1, 0)), r=1.1, mat=1, skirt_mat=3)
            _meter(bm, Vector((16.0, f, zc - 4.0)), Vector((0, -1, 0)), Vector((0, 0, 1)), w=6.0, h=5.0, mats=(3, 2, 1))
        elif kind == "scope":
            bm_cyl(bm, 8.0, 1.6, (-10.0, f - 0.4, zc), (0, 1, 0), seg=32, mat=3)
            bm_cyl(bm, 6.8, 1.0, (-10.0, f - 0.8, zc), (0, 1, 0), seg=32, mat=5)
            for k in range(6):
                _knob(bm, Vector((6.0 + (k % 3) * 6.0, f, zc + 6.0 - (k // 3) * 10.0)), Vector((0, -1, 0)), r=1.2, mat=1)
        elif kind == "patch":
            for r_ in range(2):
                for k in range(16):
                    bm_cyl(bm, 0.55, 1.0, (-19.0 + k * 2.55, f - 0.3, zc - 2.4 + r_ * 4.8), (0, 1, 0), seg=8, mat=6)
            for k in range(5):                                                            # patch cords
                x0, x1 = -18.0 + k * 7.0, -12.0 + k * 6.0
                pts = [(x0 + (x1 - x0) * t, f - 1.0 - 9.0 * math.sin(math.pi * t), zc - 2.4 + 4.8 * t - 10.0 * math.sin(math.pi * t)) for t in np.linspace(0, 1, 12)]
                ring_sweep(bm, pts, 0.32, seg=6, mat=6)
        elif kind == "psu":
            for k in range(2):
                _meter(bm, Vector((-14.0 + k * 12.0, f, zc + 1.0)), Vector((0, -1, 0)), Vector((0, 0, 1)), w=8.0, h=7.0, mats=(3, 2, 1))
            bm_box(bm, (3.0, 2.0, 5.0), (14.0, f - 1.0, zc), bevel=0.5, mat=1)
            bm_cyl(bm, 0.9, 1.0, (19.0, f - 0.5, zc), (0, 1, 0), seg=12, mat=4)
        elif kind == "vent":
            for k in range(10):
                bm_box(bm, (2.0, 0.6, uh - 3.0), (-18.0 + k * 4.0, f - 0.3, zc), mat=1)
        z += uh + 0.4
    return [((W + 4.0, D + 4.0, H + 9.0), (0, 0, (H + 9.0) / 2))]


@asset("SM_Receiver_Main", ["metal_paint", "plastic", "glass", "brass", "lamp", "paint_yellow"], "CommsRoom", uv_scale=60.0)
def receiver(bm):
    """The station's main receiver (desktop unit), front toward -Y, base on z=0."""
    W, D, H = 62.0, 40.0, 26.0
    bm_box(bm, (W, D, H), (0, 0, H / 2), bevel=1.6, mat=0)
    bm_box(bm, (W + 4.0, 3.0, H + 4.0), (0, -D / 2 - 1.5, H / 2), bevel=1.2, mat=0)       # front panel
    bm_box(bm, (36.0, 0.8, 9.0), (-6.0, -D / 2 - 3.4, H - 9.0), bevel=0.5, mat=2)          # dial window
    for k in range(13):                                                                    # dial scale ticks
        bm_box(bm, (0.25, 0.2, 2.2 if k % 2 == 0 else 1.2), (-22.0 + k * 2.7, -D / 2 - 3.9, H - 9.0), mat=5)
    bm_box(bm, (0.5, 0.3, 7.0), (2.0, -D / 2 - 4.0, H - 9.0), mat=4)                       # pointer
    _knob(bm, Vector((22.0, -D / 2 - 3.0, H - 9.0)), Vector((0, -1, 0)), r=4.2, mat=1, skirt_mat=3)  # tuning knob
    for k in range(5):
        _knob(bm, Vector((-24.0 + k * 9.0, -D / 2 - 3.0, 6.0)), Vector((0, -1, 0)), r=1.6, mat=1, skirt_mat=3)
    for k in range(2):
        _meter(bm, Vector((20.0 + k * 0.0, -D / 2 - 3.0, 7.0 + k * 0.0)) if k == 0 else Vector((14.0, -D / 2 - 3.0, 7.0)),
               Vector((0, -1, 0)), Vector((0, 0, 1)), w=8.0, h=6.0, mats=(3, 2, 1))
    for x in (-W / 2 + 2.0, W / 2 - 2.0):                                                  # handles
        h = [(x, -D / 2 - 3.0 - 4.0 * math.sin(t), H / 2 + 8.0 * math.cos(t)) for t in np.linspace(0, math.pi, 12)]
        ring_sweep(bm, h, 0.8, seg=8, mat=3)
    return [((W + 6.0, D + 8.0, H + 4.0), (0, -3.0, H / 2))]


# ------------------------------------------------------------------------------------------------ debris


def _chunk(bm, center, size, rng, mat=0, rebar_mat=None, ground=False):
    """A broken concrete lump: a cube cut by random planes (fractured faces), slightly bevelled."""
    vs = bm_box(bm, size, (0, 0, 0), mat=mat)
    geom = list({f for v in vs for f in v.link_faces}) + list({e for v in vs for e in v.link_edges}) + vs
    for k in range(5):
        n = Vector(rng.normal(0, 1, 3)).normalized()
        d = rng.uniform(0.25, 0.42) * min(size)
        res = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=n * d, plane_no=n, clear_outer=True)
        geom = [g for g in res["geom"] if g.is_valid]
        edges = [g for g in geom if isinstance(g, bmesh.types.BMEdge)]
        if edges:
            try:
                bmesh.ops.holes_fill(bm, edges=edges, sides=0)
            except Exception:
                pass
        geom = list({x for x in bm.verts} | {x for x in bm.edges} | {x for x in bm.faces})
    verts = [v for v in bm.verts if v.is_valid]
    rot = Matrix.Rotation(rng.uniform(0, 6.28), 3, "Z") @ Matrix.Rotation(rng.uniform(-0.4, 0.4), 3, "X")
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=rot, verts=verts)
    bmesh.ops.translate(bm, vec=Vector(center), verts=verts)
    if ground:                                                    # rest on the floor, sunk 0.6 cm into the dust
        dz = -min(v.co.z for v in verts) - 0.6
        bmesh.ops.translate(bm, vec=Vector((0, 0, dz)), verts=verts)
        center = Vector(center) + Vector((0, 0, dz))
    for f in bm.faces:
        f.material_index = mat
    if rebar_mat is not None and rng.random() < 0.5:
        bm_cyl(bm, 0.6, max(size) * 1.6, Vector(center) + Vector((0, 0, size[2] * 0.2)), rng.normal(0, 1, 3), seg=8, mat=rebar_mat)


@asset("SM_Debris_Chunks", ["concrete", "metal_rust"], "Debris", uv_scale=80.0)
def debris_chunks(bm):
    """Five loose concrete chunks of different sizes, spread around the origin (scatter as one piece)."""
    rng = np.random.default_rng(5)
    parts = []
    for k, (x, y, s) in enumerate(((0, 0, 22.0), (28.0, 10.0, 14.0), (-24.0, 16.0, 11.0), (12.0, -26.0, 9.0), (-14.0, -18.0, 7.0))):
        sub = bmesh.new()
        _chunk(sub, (x, y, s * 0.32), (s, s * rng.uniform(0.7, 1.0), s * rng.uniform(0.5, 0.8)), rng, mat=0, rebar_mat=1 if k == 0 else None,
               ground=True)
        me = __import__("bpy").data.meshes.new("tmp_chunk")
        sub.to_mesh(me)
        sub.free()
        bm.from_mesh(me)
        __import__("bpy").data.meshes.remove(me)
    return [((60.0, 60.0, 14.0), (0, 0, 7.0))]


@asset("SM_Debris_Pile", ["concrete", "metal_rust", "floor"], "Debris", uv_scale=120.0)
def debris_pile(bm):
    """A collapsed heap: a dusty mound with chunks on and around it (against a wall at y=0)."""
    rng = np.random.default_rng(9)
    rings, segs = 10, 36
    grid = []
    for i in range(rings + 1):
        r = 62.0 * i / rings
        row = []
        for j in range(segs if i else 1):
            th = 2 * math.pi * j / segs
            lump = 1.0 + 0.18 * math.sin(3 * th + 1.3) + 0.1 * math.sin(7 * th) if i else 1.0
            h = 30.0 * max(0.0, 1.0 - (r / (62.0 * lump)) ** 2) ** 1.6 + (rng.uniform(-1.5, 1.5) if 0 < i < rings else 0.0)
            row.append(bm.verts.new((r * math.cos(th), -45.0 + r * math.sin(th) * 0.72, max(h, 0.0) if i < rings else -0.2)))
        grid.append(row)
    for i in range(rings):
        for j in range(segs):
            if i == 0:
                f = bm.faces.new((grid[0][0], grid[1][j], grid[1][(j + 1) % segs]))
            else:
                f = bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][(j + 1) % segs], grid[i][(j + 1) % segs]))
            f.material_index = 2
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    for k in range(16):
        s = rng.uniform(6.0, 20.0)
        ang = rng.uniform(0, 2 * math.pi)
        rr = rng.uniform(0, 55.0)
        x, y = rr * math.cos(ang), -45.0 + rr * math.sin(ang) * 0.7
        z = max(0.0, 15.0 * (1 - rr / 60.0)) + s * 0.3
        sub = bmesh.new()
        _chunk(sub, (x, y, z), (s, s * rng.uniform(0.6, 1.0), s * rng.uniform(0.4, 0.7)), rng, mat=0, rebar_mat=1)
        bpy_ = __import__("bpy")
        me = bpy_.data.meshes.new("tmp_chunk")
        sub.to_mesh(me)
        sub.free()
        bm.from_mesh(me)
        bpy_.data.meshes.remove(me)
    for v in bm.verts:                                                                     # nothing below the floor
        if v.co.z < 0:
            v.co.z = 0.0
    return [((130.0, 100.0, 30.0), (0, -45.0, 15.0))]
