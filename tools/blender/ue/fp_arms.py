"""First-person arms: Daniel's gloved hands and jacket sleeves, as a signed-distance sculpt (same engine as the
Listener). Camera at the origin looking along -Y (Unreal +Y after import; the arms Blueprint yaws it -90 deg).
Player's left = +X. Rest pose: forearms forward at chest height, hands in a relaxed grip.
"""
import numpy as np

import sdf
from sdf import Ellipsoid, RoundCone, Torus, frame

V = lambda *a: np.array(a, float)
unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)

OPS = []
JOINTS = {}
LAYER = ["P"]
LAYERS = {"B": (0.5, 0.35), "M": (0.45, 0.6), "C": (0.22, 0.2)}


def add(prim, k=0.8, layer=None):
    OPS.append((prim, k, layer or LAYER[0]))


class layer:
    def __init__(self, n):
        self.n = n

    def __enter__(self):
        self.p = LAYER[0]
        LAYER[0] = self.n

    def __exit__(self, *a):
        LAYER[0] = self.p


def rc(a, b, r1, r2=None, k=0.8):
    add(RoundCone(a, b, r1, r2), k)


def ell(c, r, R=None, k=0.8):
    add(Ellipsoid(c, r, R), k)


def rotate_about(v, axis, deg):
    axis = unit(axis)
    a = np.radians(deg)
    v = np.asarray(v, float)
    return v * np.cos(a) + np.cross(axis, v) * np.sin(a) + axis * np.dot(axis, v) * (1 - np.cos(a))


FINGERS = {"index": ([4.5, 2.7, 2.1], 7.0, 2.35), "middle": ([4.9, 3.0, 2.2], 1.0, 0.8),
           "ring": ([4.6, 2.85, 2.1], -5.0, -0.8), "pinky": ([3.7, 2.2, 1.9], -11.0, -2.3)}
HEM = 0.86          # fingerless gloves: the finger tube ends this far along the proximal phalanx
# along the forearm, measured from the wrist joint (cm): glove cuff starts, hoodie rib cuff, jacket cuff
GLOVE_U, HOODIE_U, JACKET_U = -3.6, -7.0, -6.6


def _dorsal(fd, lat, d):
    dd = unit(np.cross(lat, fd))
    return dd if np.dot(dd, d) > 0 else -dd


def nail(q, fd, lat, d, r):
    """Nail plate on the back of a fingertip ending at q (direction fd)."""
    dd = _dorsal(fd, lat, d)
    c = q - fd * (r * 0.62) + dd * (r * 0.8)
    with layer("B"):
        add(Ellipsoid(c, V(r * 0.66, r * 0.17, r * 0.8), np.stack([lat, dd, fd], axis=1)), 0.12)
    with layer("C"):                                                       # cuticle fold
        add(Torus(c - fd * (r * 0.72), r * 0.42, 0.06, frame(fd)), 0.05)


def arm(s):
    side = "rl"[s > 0]
    sh = V(s * 18.0, 8.0, -22.0)
    el = V(s * 21.0, -17.0, -40.0)
    wr = V(s * 12.5, -42.0, -29.0)
    a = unit(V(-s * 0.18, -0.95, 0.22))                   # along the hand
    t = unit(V(0, 0, 1) - np.dot(V(0, 0, 1), a) * a)      # thumb toward the top (vertical grip)
    n = unit(np.cross(a, t))                              # palm normal: toward the body's centre line
    if np.dot(n, V(-s, 0, 0)) < 0:
        n = -n
    d = -n
    JOINTS.update({"upperarm_" + side: sh, "lowerarm_" + side: el, "hand_" + side: wr, "hand_axes_" + side: np.stack([a, t, n])})
    fwd = unit(wr - el)
    # Northline work jacket: upper arm and forearm with folds, ending in a cuff 6.6 cm short of the wrist
    rc(sh + (el - sh) * 0.35, el, 6.6, 5.6, k=2.0)
    rc(el, wr + fwd * (JACKET_U + 0.6), 5.6, 4.7, k=2.0)
    rng = np.random.default_rng(3 + (s > 0))
    with layer("M"):
        for k in range(7):                                                              # folds
            p = el + (wr - el) * rng.uniform(0.08, 0.66)
            ax = unit(fwd + rng.normal(0, 0.35, 3))
            add(Torus(p, 5.1 + rng.uniform(-0.4, 0.4), rng.uniform(0.35, 0.6), frame(ax)), 0.6)
        for k in range(3):                                                              # elbow creases
            p = el + fwd * rng.uniform(-1.0, 2.0)
            add(Torus(p, 5.55, 0.32, frame(unit(fwd + rng.normal(0, 0.25, 3)))), 0.5)
    add(Torus(wr + fwd * JACKET_U, 4.35, 1.0, frame(fwd)), 1.0)                         # jacket cuff
    # charcoal hoodie: a rib-knit cuff pushing out of the jacket sleeve
    rc(wr + fwd * HOODIE_U, wr + fwd * (GLOVE_U + 0.4), 3.78, 3.62, k=0.6)
    e1 = unit(np.cross(fwd, V(0, 0, 1)))
    e2 = np.cross(fwd, e1)
    with layer("C"):
        for k in range(30):
            ang = 2 * np.pi * k / 30
            rd = e1 * np.cos(ang) + e2 * np.sin(ang)
            rc(wr + fwd * (HOODIE_U + 0.6) + rd * 3.74, wr + fwd * (GLOVE_U + 0.2) + rd * 3.6, 0.13, 0.13, k=0.12)
    # fingerless work glove: short cuff with a strap, palm, knuckle guard
    rc(wr + fwd * GLOVE_U, wr + a * 0.8, 3.98, 3.58, k=1.0)
    with layer("C"):
        add(Torus(wr + fwd * (GLOVE_U + 0.3), 3.95, 0.22, frame(fwd)), 0.2)            # cuff hem
        rc(wr + fwd * (GLOVE_U - 0.2) + d * 3.95, wr - fwd * 0.6 + d * 3.6, 0.35, 0.35, k=0.25)   # strap edge
    ell(wr + a * 5.3 + n * 0.5, V(4.4, 1.9, 5.0), np.stack([t, n, a], axis=1), k=1.2)   # palm block
    ell(wr + a * 2.0, V(3.7, 2.1, 2.6), np.stack([t, n, a], axis=1), k=1.2)             # wrist heel
    ell(wr + a * 5.0 + 2.4 * t + 0.9 * n, V(1.8, 1.6, 3.0), None, k=1.0)                # thenar
    with layer("B"):                                     # padded back: kept inside the hand's outline, domed
        ell(wr + a * 5.4 + d * 1.2, V(2.3, 0.45, 2.2), np.stack([t, d, a], axis=1), k=0.5)                  # back patch
        for off in (2.35, 0.8, -0.8, -2.3):                                                                  # knuckle pads
            ell(wr + a * 9.1 + t * off + d * 1.05, V(0.78, 0.42, 0.85), np.stack([t, d, a], axis=1), k=0.35)
    for name, (lens, spread, off) in FINGERS.items():
        kn = wr + a * 9.4 + off * t + (0.2 if name in ("middle", "ring") else 0.0) * d
        sgn = 1.0 if np.dot(np.cross(n, a), t) > 0 else -1.0
        fd = unit(rotate_about(a, n, sgn * spread))
        p = kn
        sc = {"index": 1.0, "middle": 1.03, "ring": 0.98, "pinky": 0.9}[name]
        lat = unit(np.cross(fd, n))
        JOINTS["%s_01_%s" % (name, side)] = kn
        for j, L in enumerate(lens):
            fd = unit(rotate_about(fd, lat, 14.0 + 6.0 * j))
            q = p + L * fd
            if j == 0:                                                   # gloved proximal phalanx + hem
                h = p + fd * (L * HEM)
                rc(p, h, 1.08 * sc, 1.0 * sc, k=0.5)
                rc(p + fd * (L * 0.5), q, 0.86 * sc, 0.84 * sc, k=0.4)
                with layer("B"):
                    add(Torus(h, 0.97 * sc, 0.15, frame(fd)), 0.12)
                with layer("C"):
                    rc(p + lat * 1.0 * sc, h + lat * 0.93 * sc, 0.12, 0.12, k=0.15)        # side seams
                    rc(p - lat * 1.0 * sc, h - lat * 0.93 * sc, 0.12, 0.12, k=0.15)
            else:                                                        # bare skin
                r1 = (0.84 if j == 1 else 0.79) * sc
                r2 = (0.79 if j == 1 else 0.7) * sc
                rc(p, q, r1, r2, k=0.35)
                with layer("C"):
                    ell(p + _dorsal(fd, lat, d) * (r1 * 0.62), V(r1 * 0.5, r1 * 0.38, r1 * 0.46),
                        np.stack([lat, _dorsal(fd, lat, d), fd], axis=1), k=0.25)                # knuckle
                if j == 2:
                    nail(q, fd, lat, d, r2)
            if j < 2:
                JOINTS["%s_%02d_%s" % (name, j + 2, side)] = q
            p = q
        JOINTS["%s_tip_%s" % (name, side)] = p
    tb = wr + a * 2.6 + t * 2.6 + n * 0.8
    td = unit(0.55 * a + 0.72 * t + 0.42 * n)
    p, r = tb, 1.25
    lat = unit(np.cross(td, n))
    for j, L in enumerate([4.0, 3.2, 2.6]):
        td = unit(rotate_about(td, lat, 10.0))
        q = p + L * td
        r2 = 1.2 - 0.12 * (j + 1)
        if j == 0:
            rc(p, q, r, r2, k=0.6)
        elif j == 1:
            h = p + td * (L * HEM)
            rc(p, h, r, r2 + 0.04, k=0.5)
            rc(p + td * (L * 0.45), q, 0.9, 0.88, k=0.4)
            with layer("B"):
                add(Torus(h, r2 + 0.02, 0.15, frame(td)), 0.12)
        else:
            rc(p, q, 0.88, 0.76, k=0.35)
            nail(q, td, lat, d, 0.76)
        JOINTS["thumb_%02d_%s" % (j + 1, side)] = p
        p, r = q, r2
    JOINTS["thumb_tip_" + side] = p


BOUNDS = (V(-40.0, -70.0, -62.0), V(40.0, 18.0, -6.0))


def build(h=0.18, log=print):
    OPS.clear()
    JOINTS.clear()
    for s in (1, -1):
        arm(s)
    grids = {n: sdf.Grid(BOUNDS[0], BOUNDS[1], h) for n in ("P", "B", "M", "C")}
    log("fp arms grid %s = %.1fM cells, %d primitives" % (tuple(grids["P"].n), np.prod(grids["P"].n) / 1e6, len(OPS)))
    for prim, k, lay in OPS:
        grids[lay].apply(prim, k)
    D = grids["P"].d
    for name in ("B", "M", "C"):
        m, kb = LAYERS[name]
        clipped = sdf.smax(grids[name].d, D - m, 0.4 * m)
        D = sdf.smin(D, clipped, kb).astype(np.float32)
    g = grids["P"]
    g.d = D
    # cut the sleeves off behind the elbows (open at the top: hidden by the camera)
    for s in (1, -1):
        el = JOINTS["lowerarm_" + "rl"[s > 0]]
        sh = JOINTS["upperarm_" + "rl"[s > 0]]
        cut = el + (sh - el) * 0.45
        nrm = unit(sh - el)
        X = g.axis(0, 0, g.n[0])[:, None, None]
        Y = g.axis(1, 0, g.n[1])[None, :, None]
        Z = g.axis(2, 0, g.n[2])[None, None, :]
        plane = (X - cut[0]) * nrm[0] + (Y - cut[1]) * nrm[1] + (Z - cut[2]) * nrm[2]
        near = (X * s > 0) & (Y > -60.0) & (Z > -70.0)                 # this arm's half only
        g.d = np.where(near, np.maximum(g.d, plane), g.d).astype(np.float32)
    return g


PARTS = {0: "jacket", 1: "glove", 2: "skin", 3: "hoodie"}


def _chains(J, side):
    out = []
    for f in list(FINGERS) + ["thumb"]:
        pts = [np.asarray(J["%s_%02d_%s" % (f, k, side)], float) for k in (1, 2, 3)] + [np.asarray(J["%s_tip_%s" % (f, side)], float)]
        L = [np.linalg.norm(b - a) for a, b in zip(pts[:-1], pts[1:])]
        hem = (L[0] * HEM) if f != "thumb" else (L[0] + L[1] * HEM)
        out.append((pts, hem))
    return out


def part_of(P, J=None):
    """Per point: 0 jacket, 1 glove, 2 bare skin (fingers past the glove hems), 3 hoodie rib cuff."""
    J = J or JOINTS
    P = np.asarray(P, float)
    out = np.zeros(len(P), np.int32)
    for side, sx in (("l", 1), ("r", -1)):
        wr = np.asarray(J["hand_" + side], float)
        el = np.asarray(J["lowerarm_" + side], float)
        fwd = unit(wr - el)
        m = np.nonzero(np.sign(P[:, 0]) == sx)[0]
        Q = P[m]
        rel = Q - wr
        uf = rel @ fwd
        rad = np.linalg.norm(rel - uf[:, None] * fwd, axis=1)
        part = np.zeros(len(Q), np.int32)
        part[uf > GLOVE_U] = 1
        part[(uf <= GLOVE_U) & (uf > HOODIE_U) & (rad < 4.12)] = 3
        # bare skin: nearest finger chain, beyond that finger's hem
        best = np.full(len(Q), 99.0)
        skin = np.zeros(len(Q), bool)
        cand = np.nonzero(uf > 6.0)[0]
        if len(cand):
            X = Q[cand]
            bd = np.full(len(X), 99.0)
            bs = np.zeros(len(X), bool)
            for pts, hem in _chains(J, side):
                s0 = 0.0
                dmin = np.full(len(X), 99.0)
                smin_ = np.zeros(len(X))
                for a_, b_ in zip(pts[:-1], pts[1:]):
                    ab = b_ - a_
                    L = np.linalg.norm(ab)
                    tt = np.clip(((X - a_) @ ab) / (L * L), 0, 1)
                    dd = np.linalg.norm(X - (a_ + tt[:, None] * ab), axis=1)
                    better = dd < dmin
                    dmin[better] = dd[better]
                    smin_[better] = s0 + tt[better] * L
                    s0 += L
                win = dmin < bd
                bd[win] = dmin[win]
                bs[win] = smin_[win] > hem + 0.05
            skin[cand] = bs & (bd < 1.6)
            best[cand] = bd
        part[skin] = 2
        out[m] = part
    return out
