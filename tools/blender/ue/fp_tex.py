"""First-person prop textures (HX-7 receiver, flashlight), composed in numpy from Cycles bakes in each prop's UVs.

Bakes in (H, W, ...), top row first:
    P    object-space position (cm)           N    object-space shading normal
    E    R: bevel-normal deviation (edges), G: local AO (0.6 cm), B: AO (3 cm)
    ID   material slot ((i + 0.5) / n), 0 outside the UV islands
Out: BaseColor (linear RGB), ORM (AO, roughness, metallic), Normal (OpenGL tangent space, 0..1), Emissive (linear).

Decals (nameplate, LCD, button symbols, dial ticks, etched torch text) are drawn in object space and looked up
through the position bake, so they land on the right faces whatever the UV layout is. Fine surface relief (paint
stipple, rubber texture, dents, scratches, diamond knurl) is a height field in object space turned into a
tangent-space normal map inside each UV island.
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import texgen as T

FONTS = "/usr/share/fonts/truetype/dejavu"     # DejaVu fonts (Bitstream Vera licence): text rendered into textures
lin = T.srgb_to_lin
ss = T.smoothstep


def font(px, bold=True, mono=False):
    name = ("DejaVuSansMono" if mono else "DejaVuSansCondensed") + ("-Bold" if bold else "") + ".ttf"
    try:
        return ImageFont.truetype(os.path.join(FONTS, name), max(6, int(px)))
    except OSError:
        return ImageFont.load_default()


# ------------------------------------------------------------------------------------------------ UV-space helpers


def pair_valid(P, cov, tex):
    """Neighbour pairs (x, y) that lie in the same UV island: both covered and adjacent on the surface."""
    okx = cov[:, 1:] & cov[:, :-1] & (np.linalg.norm(P[:, 1:] - P[:, :-1], axis=-1) < 3.0 * tex)
    oky = cov[1:] & cov[:-1] & (np.linalg.norm(P[1:] - P[:-1], axis=-1) < 3.0 * tex)
    return okx, oky


def texel_size(P, cov):
    d = np.linalg.norm(P[:, 1:] - P[:, :-1], axis=-1)[cov[:, 1:] & cov[:, :-1]]
    return float(np.median(d[d > 0]))


def _pairs_to_texels(vals_x, okx, vals_y, oky, shape):
    acc = np.zeros(shape, np.float32)
    cnt = np.zeros(shape, np.float32)
    acc[:, 1:] += vals_x
    acc[:, :-1] += vals_x
    cnt[:, 1:] += okx
    cnt[:, :-1] += okx
    acc[1:] += vals_y
    acc[:-1] += vals_y
    cnt[1:] += oky
    cnt[:-1] += oky
    return acc / np.maximum(cnt, 1.0)


def curvature(P, N, okx, oky):
    """Signed normal curvature (1/cm), convex positive, averaged over the texel's in-island neighbours."""
    out = []
    for a, b, ok in (((slice(None), slice(1, None)), (slice(None), slice(None, -1)), okx),
                     ((slice(1, None), slice(None)), (slice(None, -1), slice(None)), oky)):
        dP = P[a] - P[b]
        dN = N[a] - N[b]
        k = (dN * dP).sum(-1) / np.maximum((dP * dP).sum(-1), 1e-10)
        out.append(np.where(ok, np.clip(k, -20, 20), 0.0).astype(np.float32))
    return _pairs_to_texels(out[0], okx, out[1], oky, P.shape[:2])


def height_to_normal(H, P, okx, oky):
    """OpenGL tangent-space normal (0..1) from a height field (cm) sampled in UV space (row 0 = top = high V)."""
    du = np.linalg.norm(P[:, 1:] - P[:, :-1], axis=-1)
    su = np.where(okx, (H[:, 1:] - H[:, :-1]) / np.maximum(du, 1e-6), 0.0)
    dv = np.linalg.norm(P[1:] - P[:-1], axis=-1)
    sv = np.where(oky, (H[:-1] - H[1:]) / np.maximum(dv, 1e-6), 0.0)
    shape = H.shape
    gu = np.zeros(shape, np.float32)
    cu = np.zeros(shape, np.float32)
    gu[:, 1:] += su
    gu[:, :-1] += su
    cu[:, 1:] += okx
    cu[:, :-1] += okx
    gv = np.zeros(shape, np.float32)
    cv = np.zeros(shape, np.float32)
    gv[1:] += sv
    gv[:-1] += sv
    cv[1:] += oky
    cv[:-1] += oky
    gu /= np.maximum(cu, 1.0)
    gv /= np.maximum(cv, 1.0)
    n = np.stack([-gu, -gv, np.ones(shape, np.float32)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


def dilate(img, cov, iters=16):
    """Grow the islands' texels outward into the gutter (mip-safe padding); the rest gets the mean."""
    sq = img.ndim == 2
    img = (img[..., None] if sq else img).astype(np.float32).copy()
    m = cov.copy()
    for _ in range(iters):
        acc = np.zeros_like(img)
        cnt = np.zeros(m.shape, np.float32)
        for sh in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            sm = np.roll(m, sh, (0, 1))
            acc += np.roll(img, sh, (0, 1)) * sm[..., None]
            cnt += sm
        new = (~m) & (cnt > 0)
        img[new] = acc[new] / cnt[new][:, None]
        m |= new
    if (~m).any():
        img[~m] = img[m].mean(axis=0)
    return img[..., 0] if sq else img


def sample(img, u, v):
    """Bilinear lookup of img (h, w, c) at u (0..1, left to right), v (0..1, top to bottom)."""
    h, w = img.shape[:2]
    x = np.clip(u * w - 0.5, 0, w - 1.001)
    y = np.clip(v * h - 0.5, 0, h - 1.001)
    x0 = np.floor(x).astype(np.int64)
    y0 = np.floor(y).astype(np.int64)
    fx = (x - x0)[:, None]
    fy = (y - y0)[:, None]
    a, b = img[y0, x0], img[y0, x0 + 1]
    c, d = img[y0 + 1, x0], img[y0 + 1, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def planar_decal(img, P, N, sel, origin, uax, vax, size, facing, min_dot=0.7):
    """Project img (h, w, c) onto the texels in sel whose normal faces `facing`. vax points to the image top."""
    rel = P - np.asarray(origin, np.float32)
    u = (rel @ np.asarray(uax, np.float32)) / size[0] + 0.5
    v = 0.5 - (rel @ np.asarray(vax, np.float32)) / size[1]
    inside = sel & (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1) & ((N @ np.asarray(facing, np.float32)) > min_dot)
    out = np.zeros(P.shape[:2] + (img.shape[2],), np.float32)
    out[inside] = sample(img, u[inside], v[inside])
    return inside, out


def scratches(P, seed, across=22.0, along=1.2, thresh=0.9, dirs=3):
    """Thin random scratches: value noise stretched along a few random directions, thresholded."""
    rng = np.random.default_rng(seed)
    out = np.zeros(P.shape[:2], np.float32)
    for i in range(dirs):
        d = rng.normal(size=3).astype(np.float32)
        d /= np.linalg.norm(d)
        a = (P @ d)[..., None] * d
        Q = (P - a) * across + a * along
        n = T.value_noise3(Q, 1.0, seed=seed * 10 + i, octaves=1)
        out = np.maximum(out, ss(thresh, thresh + 0.035, n))
    cluster = ss(0.35, 0.7, T.value_noise3(P, 0.45, seed=seed + 99, octaves=2))
    return out * cluster


def to_img(arr):
    """PIL image (L or RGB, 0..255) -> float array (h, w, c) in 0..1."""
    a = np.asarray(arr, np.float32) / 255.0
    return a[..., None] if a.ndim == 2 else a


# ------------------------------------------------------------------------------------------------ decal artwork

SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc",
            "7": "abc", "8": "abcdefg", "9": "abcdfg", " ": ""}


def _seg_poly(cx, cy, L, t, vertical):
    h = t / 2
    if vertical:
        pts = [(cx, cy - L / 2), (cx + h, cy - L / 2 + h), (cx + h, cy + L / 2 - h), (cx, cy + L / 2),
               (cx - h, cy + L / 2 - h), (cx - h, cy - L / 2 + h)]
    else:
        pts = [(cx - L / 2, cy), (cx - L / 2 + h, cy - h), (cx + L / 2 - h, cy - h), (cx + L / 2, cy),
               (cx + L / 2 - h, cy + h), (cx - L / 2 + h, cy + h)]
    return pts


def seven_seg(draw, x, y, w, h, t, segs, fill, slant=0.09):
    x0, x1 = x + t / 2, x + w - t / 2
    y0, ym, y1 = y + t / 2, y + h / 2, y + h - t / 2
    gap = t * 0.35
    geo = {"a": ((x0 + x1) / 2, y0, x1 - x0 - gap, False), "g": ((x0 + x1) / 2, ym, x1 - x0 - gap, False),
           "d": ((x0 + x1) / 2, y1, x1 - x0 - gap, False), "f": (x0, (y0 + ym) / 2, ym - y0 - gap, True),
           "b": (x1, (y0 + ym) / 2, ym - y0 - gap, True), "e": (x0, (ym + y1) / 2, y1 - ym - gap, True),
           "c": (x1, (ym + y1) / 2, y1 - ym - gap, True)}
    for s in segs:
        cx, cy, L, v = geo[s]
        pts = [(px + (y + h - py) * slant, py) for px, py in _seg_poly(cx, cy, L, t, v)]
        draw.polygon(pts, fill=fill)


def lcd_art(px_per_cm, freq="88.0"):
    """HX-7 display, 5.6 x 2.3 cm: returns (BaseColor, Emissive) float images. Lit segments glow; the unlit ones
    stay faintly visible, as on a real backlit LCD."""
    W, H = int(5.6 * px_per_cm), int(2.3 * px_per_cm)
    s = px_per_cm
    lit = Image.new("L", (W, H), 0)
    ghost = Image.new("L", (W, H), 0)
    dl, dg = ImageDraw.Draw(lit), ImageDraw.Draw(ghost)
    cw, chh, t = 0.82 * s, 1.36 * s, 0.17 * s
    x, y = 0.55 * s, 0.48 * s
    text = freq.rjust(5)
    for k, ch in enumerate(text.replace(".", "")):
        cx = x + k * (cw + 0.2 * s)
        seven_seg(dg, cx, y, cw, chh, t, "abcdefg", 255)
        seven_seg(dl, cx, y, cw, chh, t, SEGMENTS.get(ch, ""), 255)
        if k == 2:                                                       # decimal point after the third cell
            dpx, dpy = cx + cw + 0.04 * s, y + chh - t * 0.9
            dg.rectangle([dpx, dpy, dpx + t, dpy + t], fill=255)
            if "." in freq:
                dl.rectangle([dpx, dpy, dpx + t, dpy + t], fill=255)
    f = font(0.3 * s)
    dl.text((4.55 * s, 1.5 * s), "MHz", font=f, fill=255)
    dl.text((0.18 * s, 0.1 * s), "FM", font=font(0.22 * s), fill=255)
    for k in range(5):                                                   # signal bars, three lit
        bx = 4.55 * s + k * 0.17 * s
        bh = (0.18 + 0.1 * k) * s
        box = [bx, 1.0 * s - bh, bx + 0.11 * s, 1.0 * s]
        dg.rectangle(box, fill=255)
        if k < 3:
            dl.rectangle(box, fill=255)
    dg.rectangle([4.6 * s, 0.14 * s, 5.2 * s, 0.4 * s], outline=255, width=max(1, int(0.03 * s)))   # battery
    dl.rectangle([4.65 * s, 0.19 * s, 4.95 * s, 0.35 * s], fill=255)
    dl.rectangle([5.2 * s, 0.22 * s, 5.26 * s, 0.32 * s], fill=255)
    lit_a = to_img(lit)[..., 0]
    ghost_a = to_img(ghost)[..., 0]
    bg = lin((22, 30, 20))
    seg_dark = lin((14, 20, 12))
    bc = np.broadcast_to(bg, (H, W, 3)).copy()
    bc = T.lerp(bc, seg_dark, np.maximum(ghost_a, lit_a) * 0.6)
    glow = np.array([0.42, 0.95, 0.34], np.float32)
    em = glow * (lit_a[..., None] * 1.0 + ghost_a[..., None] * 0.035 + 0.02)
    return bc.astype(np.float32), em.astype(np.float32)


def plate_art(px_per_cm):
    """Nameplate 4.2 x 1.1 cm: cream enamel, dark print. Returns a coverage-of-ink mask (h, w, 1)."""
    W, H = int(4.2 * px_per_cm), int(1.1 * px_per_cm)
    s = px_per_cm
    im = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(im)
    lw = max(1, int(0.035 * s))
    d.rectangle([0.07 * s, 0.07 * s, W - 0.07 * s, H - 0.07 * s], outline=255, width=lw)
    d.text((0.2 * s, 0.16 * s), "HX-7", font=font(0.62 * s), fill=255)
    d.line([1.75 * s, 0.22 * s, 1.75 * s, 0.88 * s], fill=255, width=lw)
    d.text((1.9 * s, 0.2 * s), "FIELD RECEIVER", font=font(0.27 * s), fill=255)
    d.text((1.9 * s, 0.56 * s), "MOD 7   SER 0419", font=font(0.2 * s, bold=False, mono=True), fill=255)
    return to_img(im)


def button_art(px_per_cm, kind):
    """1.5 x 0.7 cm button face: scan-down, squelch, scan-up symbols. Returns ink mask."""
    W, H = int(1.5 * px_per_cm), int(0.7 * px_per_cm)
    s = px_per_cm
    im = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(im)
    cx, cy, r = W / 2, H / 2, 0.17 * s
    if kind == 0:
        d.polygon([(cx + r, cy - r), (cx + r, cy + r), (cx - r, cy)], fill=255)
    elif kind == 2:
        d.polygon([(cx - r, cy - r), (cx - r, cy + r), (cx + r, cy)], fill=255)
    else:
        d.text((cx - 0.2 * s, cy - 0.15 * s), "SQ", font=font(0.26 * s), fill=255)
    return to_img(im)


def top_art(px_per_cm, knob=(1.6, 0.0), band=(-2.4, 0.0), W=8.4, D=4.4):
    """HX-7 top face (W x D cm, image top = back): tuning ticks around the knob, band labels. Ink mask."""
    s = px_per_cm
    im = Image.new("L", (int(W * s), int(D * s)), 0)
    d = ImageDraw.Draw(im)

    def xy(x, y):
        return ((x + W / 2) * s, (D / 2 - y) * s)
    lw = max(1, int(0.03 * s))
    for k, deg in enumerate(range(-170, -9, 10)):
        a = math.radians(deg)
        r0, r1 = 1.62, 1.9 if k % 4 == 0 else 1.78
        d.line([xy(knob[0] + r0 * math.cos(a), knob[1] + r0 * math.sin(a)),
                xy(knob[0] + r1 * math.cos(a), knob[1] + r1 * math.sin(a))], fill=255, width=lw)
    f = font(0.24 * s)
    for name, deg in (("FM", -150), ("AM", -90), ("SW", -30)):
        a = math.radians(deg)
        px, py = xy(band[0] + 1.25 * math.cos(a), band[1] + 1.25 * math.sin(a))
        d.text((px - 0.18 * s, py - 0.13 * s), name, font=f, fill=255)
    px, py = xy(knob[0] - 0.36, knob[1] - 2.02)
    d.text((px, py - 0.04 * s), "TUNE", font=font(0.17 * s), fill=255)
    return to_img(im)


def etch_art(px_per_cm, text="DF-20 320LM", L=1.2, Hh=0.28):
    """Laser-etched torch marking, L cm along the barrel, Hh cm around it."""
    s = px_per_cm
    im = Image.new("L", (int(L * s), int(Hh * s)), 0)
    d = ImageDraw.Draw(im)
    d.text((0.03 * s, 0.03 * s), text, font=font(0.18 * s, bold=False, mono=True), fill=255)
    return to_img(im)


# ------------------------------------------------------------------------------------------------ shared material logic


def masks(B):
    """Edge wear (convex), cavity, grime and dust masks from the bakes."""
    P, N, E, cov, okx, oky = B["P"], B["N"], B["E"], B["cov"], B["okx"], B["oky"]
    k = curvature(P, N, okx, oky)
    kp = T.blur(np.clip(k, 0, 12), 1)
    kn = T.blur(np.clip(-k, 0, 12), 1)
    bev = ss(0.004, 0.035, E[..., 0])
    convex = ss(0.8, 0.97, E[..., 1])
    edge = np.maximum(ss(0.7, 3.5, kp), bev * convex)
    cav = np.clip(np.maximum(ss(0.7, 3.5, kn), bev * (1 - convex)) + (1 - E[..., 1]) * 1.3, 0, 1)
    ao = np.clip(E[..., 2], 0, 1)
    return edge.astype(np.float32), cav.astype(np.float32), ao.astype(np.float32)


def finish(B, col, rough, metal, height, emis, ao):
    """Normal from height, AO into ORM; dilate everything past the island borders."""
    cov = B["cov"]
    n = height_to_normal(height, B["P"], B["okx"], B["oky"])
    orm = np.stack([0.35 + 0.65 * ao, np.clip(rough, 0.03, 1.0), np.clip(metal, 0, 1)], -1)
    out = {"BaseColor": dilate(np.clip(col, 0, 1), cov), "ORM": dilate(orm, cov), "Normal": dilate(n, cov),
           "Emissive": dilate(np.clip(emis, 0, 64), cov)}
    nn = out["Normal"] * 2 - 1
    nn /= np.maximum(np.linalg.norm(nn, axis=-1, keepdims=True), 1e-6)
    out["Normal"] = nn * 0.5 + 0.5
    return out


def prep(B):
    B["cov"] = B["ID"] > 0.0
    B["tex"] = texel_size(B["P"], B["cov"])
    B["okx"], B["oky"] = pair_valid(B["P"], B["cov"], B["tex"])
    return B


def ids(B, n):
    return np.where(B["cov"], np.clip(np.floor(B["ID"] * n), 0, n - 1), -1).astype(np.int32)


# ------------------------------------------------------------------------------------------------ HX-7

HX7_W, HX7_D, HX7_H = 8.4, 4.4, 17.5


def hx7_maps(B, mats):
    prep(B)
    P, N = B["P"], B["N"]
    mid = ids(B, len(mats))
    M = {k: mid == i for i, k in enumerate(mats)}
    edge, cav, ao = masks(B)
    shp = P.shape[:2]
    n1 = T.value_noise3(P, 0.6, seed=1, octaves=4)
    n2 = T.value_noise3(P, 4.0, seed=2, octaves=3)
    n3 = T.value_noise3(P, 1.6, seed=3, octaves=3)
    scr = scratches(P, seed=4)
    wear = ss(0.42, 0.78, edge * (0.55 + 0.9 * n2))
    grime = np.clip((1 - ao) * 1.1 + cav * 0.7, 0, 1) * (0.45 + 0.55 * n3)
    dust = np.clip(N[..., 2], 0, 1) ** 2 * ss(0.45, 0.8, n1) * 0.6
    col = np.zeros(shp + (3,), np.float32)
    rough = np.full(shp, 0.6, np.float32)
    metal = np.zeros(shp, np.float32)
    height = np.zeros(shp, np.float32)
    emis = np.zeros(shp + (3,), np.float32)
    tex = B["tex"]
    ppc = 2.0 / tex                                                     # decal resolution: two pixels per texel
    f = -HX7_D / 2

    # painted polymer shell: dark olive, worn to grey plastic on edges, grime in seams, dust on top
    m = M["body"]
    base = T.lerp(lin((42, 48, 37)), lin((55, 61, 46)), n1)
    worn = T.lerp(lin((86, 90, 80)), lin((116, 118, 108)), n2)
    c = T.lerp(base, worn, wear)
    c = T.lerp(c, lin((92, 94, 86)), scr * 0.55)
    ink_ok, ink = planar_decal(top_art(ppc), P, N, m, (0, 0, HX7_H), (1, 0, 0), (0, 1, 0), (HX7_W, HX7_D), (0, 0, 1))
    paint = ink[..., 0] * (1 - wear) * (1 - 0.7 * scr) * (0.75 + 0.25 * n2)
    c = T.lerp(c, lin((184, 180, 164)), paint)
    c = T.lerp(c, lin((26, 24, 20)), grime * 0.75)
    c = T.lerp(c, lin((112, 106, 94)), dust * 0.45)
    col[m] = c[m]
    r = 0.6 + 0.12 * (n1 - 0.5) - 0.16 * wear + 0.22 * grime + 0.18 * dust - 0.1 * scr + 0.08 * (n3 - 0.5)
    rough[m] = r[m]
    stipple = (T.value_noise3(P, 9.0, seed=5, octaves=2) - 0.5) * 0.004
    dents = -ss(0.62, 0.92, T.value_noise3(P, 0.5, seed=6, octaves=2)) * 0.025
    h = stipple + dents - 0.004 * scr - 0.005 * wear + 0.002 * paint
    height[m] = h[m]

    # rubber: grips, foot, knob
    m = M["rubber"]
    c = T.lerp(lin((22, 22, 21)), lin((30, 30, 28)), n1)
    c = T.lerp(c, lin((40, 40, 37)), wear * 0.6)
    c = T.lerp(c, lin((74, 70, 63)), np.clip(cav * 1.2 + dust, 0, 1) * 0.5 * (0.5 + 0.5 * n3))
    col[m] = c[m]
    r = 0.82 - 0.14 * wear + 0.08 * (n2 - 0.5) + 0.08 * dust
    rough[m] = r[m]
    h = (T.value_noise3(P, 6.0, seed=7, octaves=2) - 0.5) * 0.009 - 0.004 * wear
    height[m] = h[m]

    # display glass + LCD
    m = M["display"]
    smudge = ss(0.35, 0.75, T.value_noise3(P, 1.1, seed=8, octaves=3))
    col[m] = lin((10, 15, 10))
    rough[m] = (0.05 + 0.2 * smudge + 0.25 * scr)[m]
    lcd_bc, lcd_em = lcd_art(ppc)
    ok, bc = planar_decal(lcd_bc, P, N, m, (0, f - 0.3, 14.2), (1, 0, 0), (0, 0, 1), (5.6, 2.3), (0, -1, 0))
    _, em = planar_decal(lcd_em, P, N, m, (0, f - 0.3, 14.2), (1, 0, 0), (0, 0, 1), (5.6, 2.3), (0, -1, 0))
    col[ok] = bc[ok]
    emis[ok] = em[ok]

    # metal: painted gunmetal bezel and belt clip worn to steel; bare steel screws, knob base, antenna
    m = M["metal"]
    painted = m & (((P[..., 1] < f + 0.05) & (np.abs(P[..., 2] - 14.2) < 1.75)) | (P[..., 1] > HX7_D / 2 - 0.05))
    steel = T.lerp(lin((132, 133, 130)), lin((168, 168, 164)), n2)
    gun = T.lerp(lin((34, 36, 36)), lin((44, 46, 45)), n1)
    pw = np.clip(wear * 1.2 + scr * 0.8, 0, 1)
    c = np.where(painted[..., None], T.lerp(gun, steel, pw), T.lerp(steel, lin((190, 190, 186)), wear * 0.5))
    c = T.lerp(c, lin((40, 36, 30)), grime * 0.6)
    col[m] = c[m]
    r = np.where(painted, 0.5 - 0.25 * pw, 0.3 + 0.1 * n2 - 0.1 * wear) + 0.25 * grime
    rough[m] = r[m]
    metal[m] = np.where(painted, pw, 1.0)[m] * (1 - 0.6 * grime[m])
    height[m] = (-0.003 * scr - 0.004 * pw * painted)[m]

    # nameplate: cream enamel, dark print
    m = M["label"]
    ink_ok, ink = planar_decal(plate_art(ppc), P, N, m, (0, f - 0.05, 9.6), (1, 0, 0), (0, 0, 1), (4.2, 1.1), (0, -1, 0))
    c = T.lerp(lin((196, 186, 150)), lin((178, 168, 132)), n1)
    c = T.lerp(c, lin((22, 22, 20)), ink[..., 0] * (1 - 0.6 * scr))
    c = T.lerp(c, lin((60, 52, 40)), np.clip(grime + wear * 0.4, 0, 1) * 0.6)
    col[m] = c[m]
    rough[m] = (0.45 + 0.2 * grime + 0.1 * scr)[m]
    height[m] = (0.001 * ink[..., 0] - 0.003 * scr)[m]

    # buttons with printed symbols
    m = M["button"]
    c = T.lerp(lin((28, 28, 26)), lin((36, 36, 33)), n1)
    for k, x in enumerate((-2.2, 0.0, 2.2)):
        _, ink = planar_decal(button_art(ppc, k), P, N, m, (x, f - 0.15, 11.6), (1, 0, 0), (0, 0, 1), (1.5, 0.7), (0, -1, 0))
        c = T.lerp(c, lin((176, 174, 164)), ink[..., 0] * (1 - wear))
    c = T.lerp(c, lin((64, 62, 56)), wear * 0.5)
    col[m] = c[m]
    rough[m] = (0.45 + 0.15 * grime - 0.1 * wear)[m]

    # speaker grille bars
    m = M["grille"]
    col[m] = T.lerp(lin((10, 10, 10)), lin((60, 56, 50)), dust * 0.6 + cav * 0.3)[m]
    rough[m] = 0.72

    return finish(B, col, rough, metal, height, emis, ao)


# ------------------------------------------------------------------------------------------------ flashlight

KNURL = (8.2, 19.6)


def knurl_height(P, n_around=36, pitch=0.34, depth=0.045):
    a = np.arctan2(P[..., 2], P[..., 0])
    g1 = (a / (2 * np.pi) * n_around + P[..., 1] / pitch) % 1.0
    g2 = (a / (2 * np.pi) * n_around - P[..., 1] / pitch) % 1.0
    tri = lambda g: 1.0 - 2.0 * np.abs(g - 0.5)                         # noqa: E731
    h = np.minimum(tri(g1), tri(g2))
    r = np.hypot(P[..., 0], P[..., 2])
    zone = ss(KNURL[0], KNURL[0] + 0.15, P[..., 1]) * (1 - ss(KNURL[1] - 0.15, KNURL[1], P[..., 1])) * (r > 1.6)
    return (h - 0.5) * depth * zone, h * zone


def torch_maps(B, mats):
    prep(B)
    P, N = B["P"], B["N"]
    mid = ids(B, len(mats))
    M = {k: mid == i for i, k in enumerate(mats)}
    edge, cav, ao = masks(B)
    shp = P.shape[:2]
    n1 = T.value_noise3(P, 0.6, seed=11, octaves=4)
    n2 = T.value_noise3(P, 4.0, seed=12, octaves=3)
    n3 = T.value_noise3(P, 1.6, seed=13, octaves=3)
    scr = scratches(P, seed=14, across=26.0)
    col = np.zeros(shp + (3,), np.float32)
    rough = np.full(shp, 0.5, np.float32)
    metal = np.zeros(shp, np.float32)
    height = np.zeros(shp, np.float32)
    emis = np.zeros(shp + (3,), np.float32)
    ppc = 2.0 / B["tex"]
    grime = np.clip((1 - ao) * 1.1 + cav * 0.7, 0, 1) * (0.45 + 0.55 * n3)

    # black anodised aluminium: knurl peaks and edges polished back to bare metal
    m = M["alu"]
    kh, kpk = knurl_height(P)
    a = np.arctan2(P[..., 2], P[..., 0])
    r = np.hypot(P[..., 0], P[..., 2])
    tail = (P[..., 1] > 0.4) & (P[..., 1] < 5.6) & (r > 1.95)
    groove = (1.0 - np.abs(((a / (2 * np.pi) * 30) % 1.0) - 0.5) * 2.0) * tail
    peaks = ss(0.72, 0.95, kpk) * (0.4 + 0.8 * n2)
    wear = np.clip(ss(0.4, 0.75, edge * (0.55 + 0.9 * n2)) + peaks + ss(0.8, 0.95, groove) * 0.5 * n2, 0, 1)
    # etched marking on top of the barrel between the knurl and the head
    s_arc = r * np.arctan2(P[..., 0], P[..., 2])
    u = (P[..., 1] - 6.25) / 1.2
    v = 0.5 - s_arc / 0.28
    sel = m & (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1) & (N[..., 2] > 0.5)
    ink = np.zeros(shp, np.float32)
    if sel.any():
        ink[sel] = sample(etch_art(ppc), u[sel], v[sel])[:, 0]
    ano = T.lerp(lin((14, 14, 15)), lin((20, 20, 22)), n1)
    bare = T.lerp(lin((178, 178, 182)), lin((214, 214, 218)), n2)
    c = T.lerp(ano, bare, np.clip(wear + scr * 0.7, 0, 1))
    c = T.lerp(c, lin((120, 120, 124)), ink * 0.85)
    c = T.lerp(c, lin((30, 27, 22)), grime * 0.55)
    col[m] = c[m]
    bw = np.clip(wear + scr * 0.7, 0, 1)
    rough[m] = (0.36 + 0.08 * (n1 - 0.5) - 0.1 * bw + 0.2 * grime + 0.15 * ink)[m]
    metal[m] = (bw * (1 - 0.5 * grime))[m]
    h = kh + 0.012 * (groove - 0.5) * tail - 0.003 * scr - 0.0025 * ink - 0.004 * wear \
        - ss(0.65, 0.92, T.value_noise3(P, 0.5, seed=16, octaves=2)) * 0.02
    height[m] = h[m]

    m = M["chrome"]
    col[m] = lin((236, 236, 236))
    rough[m] = (0.04 + 0.12 * ss(0.4, 0.8, n3))[m]
    metal[m] = 1.0

    m = M["lens"]
    col[m] = lin((232, 232, 232))
    rough[m] = (0.02 + 0.2 * ss(0.4, 0.8, T.value_noise3(P, 1.2, seed=17, octaves=3)) + 0.3 * scr)[m]

    m = M["rubber"]
    col[m] = T.lerp(lin((20, 20, 20)), lin((60, 56, 50)), np.clip(cav + 0.3 * grime, 0, 1) * 0.5)[m]
    rough[m] = 0.78
    height[m] = ((T.value_noise3(P, 6.0, seed=18, octaves=2) - 0.5) * 0.008)[m]

    m = M["bulb"]
    col[m] = lin((255, 246, 222))
    rough[m] = 0.2
    emis[m] = np.array([1.0, 0.94, 0.82], np.float32)

    m = M["metal"]
    c = T.lerp(lin((140, 140, 136)), lin((176, 176, 172)), n2)
    c = T.lerp(c, lin((40, 36, 30)), grime * 0.6)
    col[m] = c[m]
    rough[m] = (0.3 + 0.1 * n2 + 0.2 * grime)[m]
    metal[m] = 1.0
    height[m] = (-0.003 * scr)[m]

    return finish(B, col, rough, metal, height, emis, ao)


# ------------------------------------------------------------------------------------------------ first-person arms


def whiteout(base, detail):
    """Blend two tangent-space normal maps (0..1 encoded): base forms + detail relief."""
    a = base * 2 - 1
    b = detail * 2 - 1
    n = np.stack([a[..., 0] + b[..., 0], a[..., 1] + b[..., 1], a[..., 2] * b[..., 2]], -1)
    n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-6)
    return n * 0.5 + 0.5


def _unit(v):
    v = np.asarray(v, np.float32)
    return v / np.linalg.norm(v)


def _seg_frame(P, p, q):
    """Distance along and to the axis of segment p->q, and the radial unit vector."""
    ax = q - p
    L = float(np.linalg.norm(ax))
    ax = ax / L
    rel = P - p
    s = rel @ ax
    rad = rel - s[:, None] * ax
    r = np.linalg.norm(rad, axis=1)
    return s, L, rad / np.maximum(r, 1e-6)[:, None], r


def _dash(x, period, duty=0.55):
    return ((x / period) % 1.0) < duty


def arms_detail(P, part, J, fingers=("index", "middle", "ring", "pinky")):
    """Glove sub-regions, stitching, nails, knuckle skin and jacket stripes from the joint layout (object space)."""
    import fp_arms as A
    shp = part.shape
    keys = ("stitch", "pad", "palm", "strap", "hemwear", "nail", "nail_edge", "knuckle", "stripe", "cuff_edge")
    out = {k: np.zeros(shp, np.float32) for k in keys}
    for side in "lr":
        a, t, n = (np.asarray(v, np.float32) for v in J["hand_axes_" + side])
        d = -n
        wr = np.asarray(J["hand_" + side], np.float32)
        el = np.asarray(J["lowerarm_" + side], np.float32)
        fwd = _unit(wr - el)
        sx = 1 if side == "l" else -1
        sel = np.sign(P[..., 0]) == sx
        # ---- glove
        idx = np.nonzero(sel & (part == 1))
        Q = P[idx]
        rel = Q - wr
        ua, ut, ud, un, uf = rel @ a, rel @ t, rel @ d, rel @ n, rel @ fwd
        e1 = np.min([((ut - o) / 0.85) ** 2 + ((ua - 9.1) / 0.95) ** 2 for o in (2.35, 0.8, -0.8, -2.3)], axis=0)
        e2 = ((ut / 2.25) ** 2 + ((ua - 5.4) / 2.15) ** 2)
        back = ud > 0.6
        pad = np.where(back, np.maximum(1 - ss(0.82, 1.0, e1), 1 - ss(0.82, 1.0, e2)), 0.0)
        ring = back & ((np.abs(np.sqrt(e1) - 0.86) < 0.035) | (np.abs(np.sqrt(e2) - 0.86) < 0.035))
        st = ring & _dash(np.arctan2(ut, ua - 7.5) * 3.2, 0.25)
        qa, qt = np.abs(ua - 5.0) - 3.6, np.abs(ut) - 2.8
        sd = np.hypot(np.maximum(qa, 0), np.maximum(qt, 0)) + np.minimum(np.maximum(qa, qt), 0) - 0.8
        palm = (un > 0.8) * (1 - ss(-0.05, 0.05, sd))
        st |= (un > 0.8) & (np.abs(sd + 0.22) < 0.035) & _dash(ua + ut, 0.24)
        strap = (ud > 1.2) * (1 - ss(1.9, 2.15, np.abs(ut))) * ss(A.GLOVE_U - 0.1, A.GLOVE_U + 0.1, uf) * (1 - ss(-0.6, -0.4, uf))
        st |= (ud > 1.2) & (np.abs(np.abs(ut) - 1.75) < 0.035) & (uf > A.GLOVE_U) & (uf < -0.5) & _dash(uf, 0.22)
        st |= (np.abs(uf - (A.GLOVE_U + 0.75)) < 0.035) & _dash(np.arctan2(ut, ud) * 4.1, 0.24)
        hem = np.zeros(len(Q), np.float32)
        hem = np.maximum(hem, 1 - ss(0.0, 0.5, uf - A.GLOVE_U))                         # cuff hem
        for pts, hm in A._chains(J, side):
            pts = [np.asarray(p_, np.float32) for p_ in pts]
            s0 = 0.0
            for k, (p0, p1) in enumerate(zip(pts[:-1], pts[1:])):
                sg, L, ru, r = _seg_frame(Q, p0, p1)
                near = (sg > -0.2) & (sg < L) & (r < 1.6)
                lat = _unit(np.cross(p1 - p0, n))
                c = ru @ lat
                along = s0 + sg
                st |= near & (along < hm - 0.35) & (along > 0.4) & (np.abs(np.abs(c) - 0.97) < 0.03) & _dash(sg, 0.2)
                hem = np.maximum(hem, np.where(near, 1 - ss(0.0, 0.45, np.abs(along - hm)), 0.0))
                s0 += L
        out["stitch"][idx] = st.astype(np.float32)
        out["pad"][idx] = pad
        out["palm"][idx] = palm
        out["strap"][idx] = strap
        out["hemwear"][idx] = hem
        # ---- bare fingers: nails, knuckle skin
        idx = np.nonzero(sel & (part == 2))
        Q = P[idx]
        nl = np.zeros(len(Q), np.float32)
        ne = np.zeros(len(Q), np.float32)
        kn = np.zeros(len(Q), np.float32)
        for f in list(fingers) + ["thumb"]:
            tip = np.asarray(J["%s_tip_%s" % (f, side)], np.float32)
            j3 = np.asarray(J["%s_03_%s" % (f, side)], np.float32)
            j2 = np.asarray(J["%s_02_%s" % (f, side)], np.float32)
            fd = _unit(tip - j3)
            lat = _unit(np.cross(fd, n))
            dd = _unit(A._dorsal(fd, lat, d))
            r = 0.76 if f == "thumb" else 0.7 * {"index": 1.0, "middle": 1.03, "ring": 0.98, "pinky": 0.9}[f]
            c = tip - fd * (r * 0.62) + dd * (r * 0.8)
            rel = Q - c
            e = (rel @ lat / (r * 0.62)) ** 2 + (rel @ fd / (r * 0.78)) ** 2
            on = (rel @ dd) > -0.25
            nl = np.maximum(nl, np.where(on, 1 - ss(0.85, 1.0, e), 0))
            ne = np.maximum(ne, np.where(on & (e < 1.0), ss(0.25, 0.75, (rel @ fd) / (r * 0.78)), 0))
            for jt in (j2, j3):                                         # reddened knuckles (dorsal side)
                dist = np.linalg.norm(Q - jt, axis=1)
                kn = np.maximum(kn, (1 - ss(0.4, 1.1, dist)) * ((Q - jt) @ dd > 0.0))
        out["nail"][idx] = nl
        out["nail_edge"][idx] = ne
        out["knuckle"][idx] = kn
        # ---- jacket: reflective stripe band behind the cuff; worn cuff edge
        idx = np.nonzero(sel & (part == 0))
        uf = (P[idx] - wr) @ fwd
        out["stripe"][idx] = ss(-11.7, -11.55, uf) * (1 - ss(-9.15, -9.0, uf))
        out["cuff_edge"][idx] = 1 - ss(0.0, 1.2, np.abs(uf - (A.JACKET_U - 0.6)))
    return out


def arms_maps(nrm, ao, P, part, J):
    """Daniel's first-person arms, per the character bible: weathered orange Northline work jacket with reflective
    stripes over a charcoal hoodie (rib cuffs), fingerless work gloves (oiled leather palm, synthetic knuckle guard,
    strap, tan stitching, frayed hems), cold bare fingertips with nails."""
    cov = np.linalg.norm(nrm, axis=-1) > 0.1
    tex = texel_size(P, cov)
    okx, oky = pair_valid(P, cov, tex)
    glove, skin, hood, jacket = (part == 1), (part == 2), (part == 3), (part == 0)
    D = arms_detail(P, part, J)
    n1 = T.value_noise3(P, 0.35, seed=21, octaves=4)
    n2 = T.value_noise3(P, 2.2, seed=22, octaves=3)
    n3 = T.value_noise3(P, 0.9, seed=23, octaves=3)
    curv = T.blur(T.curvature_from_normal(nrm), 1) * 6.0
    edge = np.clip(curv, 0, 1)
    cav = np.clip(-curv, 0, 1)
    grime = np.clip((1 - ao) * 1.2 + cav * 0.8, 0, 1) * (0.4 + 0.6 * n3)
    shp = part.shape

    # glove: oiled leather palm side, dark synthetic back, webbing strap
    leather = T.lerp(lin((50, 35, 25)), lin((74, 54, 38)), n1)
    leather = T.lerp(leather, lin((62, 50, 42)), D["palm"] * 0.8)
    scuff = np.clip(ss(0.25, 0.8, edge * (0.6 + 0.8 * n2)) + D["hemwear"] * (0.4 + 0.6 * n2), 0, 1)
    leather = T.lerp(leather, lin((118, 96, 74)), scuff * 0.55)
    synth = T.lerp(lin((26, 26, 25)), lin((36, 35, 33)), n2)
    synth = T.lerp(synth, lin((74, 72, 66)), np.clip(edge * 1.5 + D["hemwear"] * 0.5, 0, 1) * 0.45)
    web = T.lerp(lin((32, 34, 27)), lin((42, 44, 35)), n2)
    g = T.lerp(leather, synth, D["pad"])
    g = T.lerp(g, web, D["strap"])
    g = T.lerp(g, lin((150, 128, 96)), D["stitch"] * 0.9)
    g = T.lerp(g, lin((30, 24, 18)), grime * 0.6)
    g_rough = 0.5 + 0.12 * (n2 - 0.5) + 0.18 * scuff - 0.12 * D["palm"] + 0.2 * D["pad"] + 0.28 * D["strap"] + 0.15 * grime

    # skin: cold, pale, red at the knuckles, dirt in the creases and under the nails
    sk = T.lerp(lin((186, 150, 132)), lin((198, 162, 142)), n1)
    sk = T.lerp(sk, lin((178, 112, 100)), D["knuckle"] * (0.45 + 0.35 * n2))
    sk = T.lerp(sk, lin((150, 120, 108)), np.clip(cav * 1.5, 0, 1) * 0.6)
    nailc = T.lerp(lin((206, 172, 160)), lin((222, 200, 188)), ss(0.0, 0.6, 1 - D["nail_edge"]) * 0.3)
    nailc = T.lerp(nailc, lin((116, 98, 80)), ss(0.7, 0.95, D["nail_edge"]))
    sk = T.lerp(sk, nailc, D["nail"])
    dirt = np.clip(grime * 0.9 + ss(0.6, 0.85, T.value_noise3(P, 1.8, seed=25, octaves=3)) * 0.4, 0, 1)
    sk = T.lerp(sk, lin((88, 72, 60)), dirt * 0.55)
    sk_rough = 0.52 + 0.1 * (n2 - 0.5) - 0.2 * D["nail"] + 0.15 * dirt

    # jacket: weathered Northline orange, faded on the fold ridges, grimy cuffs; reflective stripe
    orange = T.lerp(lin((178, 82, 30)), lin((200, 98, 38)), n1)
    orange = T.lerp(orange, lin((206, 138, 92)), np.clip(edge * 1.4, 0, 1) * 0.45 * (0.5 + 0.5 * n2))
    stain = ss(0.66, 0.8, T.value_noise3(P, 0.25, seed=24, octaves=3))
    orange = T.lerp(orange, lin((96, 62, 40)), np.clip(grime * 0.65 + stain * 0.3 + D["cuff_edge"] * 0.35, 0, 1))
    refl = T.lerp(lin((148, 148, 144)), lin((170, 170, 166)), n2)
    crack = ss(0.72, 0.8, T.value_noise3(P * np.array([1.0, 1.0, 1.0], np.float32), 3.5, seed=26, octaves=2))
    refl = T.lerp(refl, lin((70, 68, 62)), np.clip(crack * 0.5 + grime * 0.5, 0, 1))
    jk = T.lerp(orange, refl, D["stripe"])
    jk_rough = 0.62 + 0.06 * (n2 - 0.5) - 0.12 * stain - 0.25 * D["stripe"] + 0.1 * grime

    # hoodie rib cuff: charcoal knit with pilling
    hd = T.lerp(lin((40, 40, 42)), lin((52, 52, 54)), n2)
    hd = T.lerp(hd, lin((70, 68, 66)), ss(0.7, 0.9, T.value_noise3(P, 6.0, seed=27, octaves=2)) * 0.4)
    hd = T.lerp(hd, lin((28, 27, 26)), grime * 0.5)

    col = np.zeros(shp + (3,), np.float32)
    rough = np.zeros(shp, np.float32)
    for m, c, r in ((glove, g, g_rough), (skin, sk, sk_rough), (jacket, jk, jk_rough), (hood, hd, 0.9 + 0 * n2)):
        col[m] = c[m]
        rough[m] = r[m]
    col *= (0.55 + 0.45 * ao[..., None])

    # relief: ripstop weave on the jacket, knit on the hoodie, webbing, raised stitches, leather grain wear
    along = np.zeros(shp, np.float32)
    around = np.zeros(shp, np.float32)
    for side, sx in (("l", 1), ("r", -1)):
        el = np.asarray(J["lowerarm_" + side], np.float32)
        ax = _unit(np.asarray(J["hand_" + side], np.float32) - el)
        e1 = _unit(np.cross(ax, np.array([0, 0, 1], np.float32)))
        e2 = np.cross(ax, e1)
        m = np.sign(P[..., 0]) == sx
        rel = P[m] - el
        along[m] = rel @ ax
        around[m] = np.arctan2(rel @ e2, rel @ e1) * 5.0
    weave = 0.5 * np.cos(2 * np.pi * along / 0.1) * np.cos(2 * np.pi * around / 0.1)
    grid = np.maximum(1 - ss(0.0, 0.03, np.abs(((along / 0.55) % 1.0) - 0.5) - 0.47 + 0.03),
                      1 - ss(0.0, 0.03, np.abs(((around / 0.55) % 1.0) - 0.5) - 0.47 + 0.03))
    knit = np.cos(2 * np.pi * around / 0.36) * 0.5 + 0.15 * np.cos(2 * np.pi * along / 0.12)
    h = np.zeros(shp, np.float32)
    h = np.where(jacket, (weave * 0.0016 + grid * 0.004) * (1 - D["stripe"]) + D["stripe"] * (T.value_noise3(P, 18.0, seed=28, octaves=1) - 0.5) * 0.002, h)
    h = np.where(hood, knit * 0.006, h)
    h = np.where(glove, D["strap"] * 0.003 * np.cos(2 * np.pi * along / 0.09) + D["stitch"] * 0.012
                 + scuff * (n2 - 0.5) * 0.006, h)
    h = np.where(skin, -D["nail_edge"] * D["nail"] * 0.0 + (T.value_noise3(P, 12.0, seed=29, octaves=2) - 0.5) * 0.0015 * (1 - D["nail"]), h)
    det = height_to_normal(h.astype(np.float32), P, okx, oky)
    N = whiteout(nrm, det)
    sss = np.where(skin, 0.85 - 0.55 * D["nail"], 0.0).astype(np.float32)
    return {"BaseColor": np.clip(col, 0, 1), "Normal": N, "SSS": sss,
            "ORM": np.stack([ao, np.clip(rough, 0.05, 1), np.zeros_like(ao)], -1), "tex": tex}
