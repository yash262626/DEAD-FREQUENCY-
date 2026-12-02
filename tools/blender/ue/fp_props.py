"""First-person props: the HX-7 hand-held receiver and the flashlight (original models).

Centimetres. The HX-7 stands upright: its front (display, speaker) faces -Y, top at +Z, base centre at the origin.
The flashlight lies along +Y (beam direction), tail at the origin.
Material slot keys are resolved by fp4.py.
"""
import math

import bmesh
import numpy as np
from mathutils import Matrix, Vector

from kit import bm_bolt, bm_box, bm_cyl, ring_sweep

HX7_MATS = ["body", "rubber", "display", "metal", "label", "button", "grille"]
TORCH_MATS = ["alu", "chrome", "lens", "rubber", "bulb", "metal"]


def hx7(bm):
    """Returns the parts' vertex sets for weighting: {'knob': [...], 'antenna': [...]}."""
    parts = {"knob": [], "antenna": []}
    W, D, H = 8.4, 4.4, 17.5
    bm_box(bm, (W, D, H), (0, 0, H / 2), bevel=0.55, seg=3, mat=0)                         # main shell
    for s in (-1, 1):                                                                        # rubber side grips
        bm_box(bm, (0.5, D - 0.6, H * 0.62), (s * (W / 2 + 0.1), 0, H * 0.42), bevel=0.2, mat=1)
        for k in range(7):
            bm_box(bm, (0.35, D - 1.2, 0.35), (s * (W / 2 + 0.38), 0, 2.6 + k * 1.45), bevel=0.1, seg=1, mat=1)
    bm_box(bm, (W - 0.6, D + 0.3, 1.2), (0, 0, 0.6), bevel=0.3, mat=1)                    # rubber foot
    f = -D / 2
    bm_box(bm, (6.4, 0.5, 3.0), (0, f - 0.1, 14.2), bevel=0.25, mat=3)                      # display bezel
    bm_box(bm, (5.6, 0.3, 2.3), (0, f - 0.3, 14.2), bevel=0.1, mat=2)                       # display glass
    for k, x in enumerate((-2.2, 0.0, 2.2)):                                                # buttons
        bm_box(bm, (1.5, 0.5, 0.7), (x, f - 0.15, 11.6), bevel=0.15, mat=5)
    for k in range(9):                                                                       # speaker slots
        bm_box(bm, (5.4, 0.3, 0.32), (0, f - 0.05, 3.2 + k * 0.72), bevel=0.08, seg=1, mat=6)
    bm_box(bm, (4.2, 0.2, 1.1), (0, f - 0.05, 9.6), bevel=0.1, mat=4)                       # HX-7 plate
    for x in (-3.4, 3.4):
        for z in (1.6, 16.4):
            bm_bolt(bm, (x, f - 0.05, z), (0, -1, 0), r=0.28, h=0.2, mat=3)
    bm_box(bm, (3.2, 1.1, 8.0), (0, D / 2 + 0.5, 9.0), bevel=0.3, mat=3)                    # belt clip
    # top: band selector and the tuning knob (its own bone), antenna mount
    bm_cyl(bm, 0.8, 1.0, (-2.4, 0, H + 0.5), (0, 0, 1), seg=16, mat=3)
    bm_box(bm, (0.5, 1.6, 0.8), (-2.4, 0, H + 1.2), bevel=0.15, mat=5)
    before = set(bm.verts)
    bm_cyl(bm, 1.5, 0.4, (1.6, 0, H + 0.2), (0, 0, 1), seg=28, mat=3)
    knob = bm_cyl(bm, 1.3, 1.6, (1.6, 0, H + 1.2), (0, 0, 1), seg=28, bevel=0.15, mat=1)
    for k in range(18):                                                                      # knurled grip ridges
        a = 2 * math.pi * k / 18
        bm_box(bm, (0.22, 0.3, 1.3), (1.6 + 1.32 * math.cos(a), 1.32 * math.sin(a), H + 1.2), seg=1,
               rot=Matrix.Rotation(a, 3, "Z"), mat=1)
    bm_box(bm, (0.2, 1.0, 0.25), (1.6, -0.55, H + 2.05), mat=4)                              # pointer line
    parts["knob"] = [v for v in bm.verts if v not in before]
    before = set(bm.verts)
    base = Vector((W / 2 - 1.0, 1.0, H))
    bm_cyl(bm, 0.65, 1.4, base + Vector((0, 0, 0.7)), (0, 0, 1), seg=16, mat=3)
    ax = Vector((0.18, 0.12, 1.0)).normalized()
    seg_r = (0.38, 0.3, 0.23, 0.17)
    p = base + Vector((0, 0, 1.2))
    for k, r in enumerate(seg_r):                                                            # telescopic antenna
        L = 7.2
        bm_cyl(bm, r, L, p + ax * L / 2, ax, seg=12, mat=3)
        p = p + ax * (L - 0.6)
    bm_cyl(bm, 0.32, 0.5, p + ax * 0.2, ax, seg=12, mat=3)                                    # ball tip
    parts["antenna"] = [v for v in bm.verts if v not in before]
    return parts


def flashlight(bm, switch=None):
    """Industrial torch along +Y: tail cap at y=0, head at y=26. switch = (y, angle) of the side push-switch,
    placed under the holding hand's thumb (angle measured from +X toward +Z)."""
    Lb = 17.0
    bm_cyl(bm, 1.85, Lb, (0, 6.0 + Lb / 2, 0), (0, 1, 0), seg=40, mat=0)                    # body tube
    for y in (7.85, 19.95):                                 # rings framing the diamond knurl (knurl: normal map)
        bm_cyl(bm, 1.97, 0.4, (0, y, 0), (0, 1, 0), seg=40, bevel=0.08, mat=0)
    bm_cyl(bm, 2.1, 6.0, (0, 3.0, 0), (0, 1, 0), seg=32, bevel=0.3, mat=0)                   # tail cap
    bm_cyl(bm, 1.2, 0.8, (0, -0.2, 0), (0, 1, 0), seg=24, mat=3)                             # rubber switch
    ring = [(0.9 * math.cos(t), -0.7, 2.6 + 0.9 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 20)]
    ring_sweep(bm, ring, 0.15, seg=6, mat=5, caps=False)                                     # lanyard ring
    bm_cyl(bm, 1.95, 3.0, (0, 23.0, 0), (0, 1, 0), seg=32, mat=0, r2=2.7)                    # head flare
    bm_cyl(bm, 2.75, 3.4, (0, 26.2, 0), (0, 1, 0), seg=40, bevel=0.3, mat=0)                 # head
    for k in range(12):                                                                     # bezel crenellations
        a = 2 * math.pi * k / 12
        bm_box(bm, (0.9, 0.5, 0.5), (2.55 * math.cos(a), 28.0, 2.55 * math.sin(a)),
               rot=Matrix.Rotation(-a, 3, "Y"), mat=0)
    bm_cyl(bm, 2.3, 2.6, (0, 26.4, 0), (0, 1, 0), seg=40, mat=1, r2=1.0, caps=False)         # reflector cone
    bm_cyl(bm, 2.35, 0.25, (0, 27.75, 0), (0, 1, 0), seg=40, mat=2)                          # lens
    bm_cyl(bm, 0.45, 0.6, (0, 25.4, 0), (0, 1, 0), seg=16, mat=4)                            # bulb / LED
    bm_box(bm, (0.7, 6.0, 0.25), (0, 12.0, 2.05), bevel=0.1, mat=5)                          # pocket clip
    if switch:
        y, ang = switch
        r_ = Vector((math.cos(ang), 0.0, math.sin(ang)))
        t_ = Vector((-math.sin(ang), 0.0, math.cos(ang)))
        R = Matrix((t_, r_, Vector((0, 1, 0)))).transposed()
        bm_box(bm, (1.5, 0.6, 2.4), Vector((0, y, 0)) + r_ * 2.0, rot=R, bevel=0.18, mat=0)      # switch housing
        bm_cyl(bm, 0.5, 0.35, Vector((0, y, 0)) + r_ * 2.42, r_, seg=20, bevel=0.12, mat=3)      # rubber push button
