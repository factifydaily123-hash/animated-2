"""toon/suburb.py - video jaisa suburban set dressing: detailed ghar (siding, gable, porch, glowing windows, shutters, chimney), fluffy darakht clusters,
picket fence, power lines, mailbox, bushes + phool. Sab flat-vector, patli outline (lw=1). Rang BGR."""
import math
import numpy as np

LEAF = (70, 188, 150)          # roshan peela-hara (RGB 150,188,70)
LEAF_D = (55, 140, 78)
LEAF_L = (95, 215, 175)
AUTUMN = (62, 92, 205)
AUTUMN_L = (80, 130, 232)
TRUNK = (45, 75, 110)
WHITE = (245, 245, 245)
GLOW = (150, 218, 255)         # garam khidki ki roshni


def _d(c, k):
    return tuple(int(max(0, min(255, v * k))) for v in c)


def _l(c, k):
    return tuple(int(min(255, v + (255 - v) * k)) for v in c)


def _tools():
    from . import scenery as S
    return S._P, S._quad_v, S._blob3


def window(r, x, y, z, w, h, shutter=None, glow=True, lw=1):
    _P, quad, blob = _tools()
    quad(r, x - w / 2 - .05 * w, x + w / 2 + .05 * w, y - .05 * h, y + h + .05 * h, z - .002, WHITE, lw)        # frame
    quad(r, x - w / 2, x + w / 2, y, y + h, z - .004, GLOW if glow else (190, 170, 130), 0)
    quad(r, x - w / 2, x + w / 2, y + h * .55, y + h, z - .005, _d(GLOW, .93) if glow else (170, 150, 120), 0)
    for k in (-1, 1):                                                                              # muntins
        pass
    r.segs(np.array([[x, y, z - .006], [x - w / 2, y + h / 2, z - .006]]), np.array([[x, y + h, z - .006], [x + w / 2, y + h / 2, z - .006]]), WHITE, 1)
    r.segs(np.array([[x, y, z - .006], [x - w / 2, y + h / 2, z - .006]]), np.array([[x, y + h, z - .006], [x + w / 2, y + h / 2, z - .006]]), WHITE, 1)
    quad(r, x - .02 * w, x + .02 * w, y, y + h, z - .006, WHITE, 0)
    quad(r, x - w / 2, x + w / 2, y + h * .49, y + h * .51, z - .006, WHITE, 0)
    quad(r, x - w / 2 - .12 * w, x + w / 2 + .12 * w, y - .09 * h, y - .02 * h, z - .006, _d(WHITE, .85), lw)   # sill
    if shutter:
        for sd in (-1, 1):
            x0 = x + sd * (w / 2 + .06 * w)
            quad(r, min(x0, x0 + sd * .28 * w), max(x0, x0 + sd * .28 * w), y - .02 * h, y + h * 1.02, z - .003, shutter, lw)


def house(r, x, z, s, wall=(215, 205, 190), roof=(90, 80, 95), door=(55, 55, 190), shutter=(95, 110, 60), variant=0, lw=1):
    """Ek ghar (facade z par). s = size (1.0 = ~4 unit chaura)."""
    _P, quad, blob = _tools()
    W, Hw = 2.7 * s, 1.55 * s
    zf = z - .85 * s
    xl, xr = x - W / 2, x + W / 2
    # peechhe ki chhat + deewar
    quad(r, xl, xr, 0, Hw, zf, wall, lw)
    # clapboard siding
    ys = np.arange(.14 * s, Hw, .14 * s)
    A = np.array([[xl, y, zf - .004] for y in ys])
    B = np.array([[xr, y, zf - .004] for y in ys])
    r.segs(A, B, _d(wall, .88), 1)
    # hip roof + shingles
    _P(r, [[xl - .22 * s, Hw, zf - .01], [xr + .22 * s, Hw, zf - .01], [xr - .35 * s, Hw + .95 * s, zf + .1 * s], [xl + .35 * s, Hw + .95 * s, zf + .1 * s]], roof, lw)
    ys = np.arange(Hw + .12 * s, Hw + .95 * s, .13 * s)
    A = np.array([[xl - .2 * s + (y - Hw) * .55, y, zf - .012] for y in ys])
    B = np.array([[xr + .2 * s - (y - Hw) * .55, y, zf - .012] for y in ys])
    r.segs(A, B, _d(roof, .8), 1)
    quad(r, xl - .24 * s, xr + .24 * s, Hw - .06 * s, Hw + .01 * s, zf - .015, WHITE, lw)               # fascia
    # chimney
    cx = xr - .55 * s
    quad(r, cx - .13 * s, cx + .13 * s, Hw + .45 * s, Hw + 1.2 * s, zf + .05 * s, (70, 80, 160), lw)
    quad(r, cx - .16 * s, cx + .16 * s, Hw + 1.15 * s, Hw + 1.25 * s, zf + .04 * s, (85, 95, 175), lw)
    # front gable (variant 0) ya dormer
    gx = x - W * .22
    _P(r, [[gx - .62 * s, Hw, zf - .02], [gx + .62 * s, Hw, zf - .02], [gx, Hw + .78 * s, zf - .02]], wall, lw)
    _P(r, [[gx - .68 * s, Hw - .02 * s, zf - .03], [gx, Hw + .84 * s, zf - .03], [gx + .68 * s, Hw - .02 * s, zf - .03], [gx + .62 * s, Hw - .04 * s, zf - .03], [gx, Hw + .74 * s, zf - .03],
         [gx - .62 * s, Hw - .04 * s, zf - .03]], roof, lw)
    window(r, gx, Hw + .12 * s, zf - .04, .34 * s, .38 * s, None, True, lw)
    # khidkiyan (neeche)
    window(r, x - W * .36, .55 * s, zf - .02, .42 * s, .62 * s, shutter, True, lw)
    window(r, x + W * .36, .55 * s, zf - .02, .42 * s, .62 * s, shutter, True, lw)
    # darwaza + porch
    dx = x - W * .06
    quad(r, dx - .30 * s, dx + .30 * s, 0, 1.08 * s, zf - .02, WHITE, lw)
    quad(r, dx - .24 * s, dx + .24 * s, 0, 1.02 * s, zf - .025, door, lw)
    quad(r, dx - .17 * s, dx - .02 * s, .55 * s, .95 * s, zf - .03, _d(door, .82), 0)
    quad(r, dx + .02 * s, dx + .17 * s, .55 * s, .95 * s, zf - .03, _d(door, .82), 0)
    r.disc((dx + .17 * s, .5 * s, zf - .04), .018 * s, (60, 205, 245), 0)
    # porch roof + sutoon + railing
    _P(r, [[dx - .85 * s, 1.22 * s, zf - .05 * s], [dx + .85 * s, 1.22 * s, zf - .05 * s], [dx + .7 * s, 1.42 * s, zf + .02 * s], [dx - .7 * s, 1.42 * s, zf + .02 * s]], _d(roof, 1.08), lw)
    for sd in (-1, 1):
        quad(r, dx + sd * .74 * s - .04 * s, dx + sd * .74 * s + .04 * s, .12 * s, 1.22 * s, zf - .06 * s, WHITE, lw)
    quad(r, dx - .9 * s, dx + .9 * s, 0, .12 * s, zf - .08 * s, (200, 198, 195), lw)                                    # seedhi
    quad(r, dx - .8 * s, dx + .8 * s, .12 * s, .18 * s, zf - .10 * s, (190, 188, 185), lw)
    for k in range(-5, 6):
        if abs(k * .13) > .26:
            quad(r, dx + k * .13 * s - .008 * s, dx + k * .13 * s + .008 * s, .2 * s, .58 * s, zf - .075 * s, WHITE, 0)
    quad(r, dx - .74 * s, dx - .26 * s, .56 * s, .60 * s, zf - .075 * s, WHITE, 0)
    quad(r, dx + .26 * s, dx + .74 * s, .56 * s, .60 * s, zf - .075 * s, WHITE, 0)
    # hanging planter
    r.disc((dx + .62 * s, 1.1 * s, zf - .07 * s), .07 * s, (80, 150, 220), 1)
    # jhaadiyan
    for bx, br in ((x - W * .50, .25), (x + W * .50, .28), (x - W * .22, .16), (x + W * .26, .17)):
        blob(r, bx, br * s * .8, zf - .09 * s, br * s * 1.25, br * s, LEAF_D, lw, 18)
        blob(r, bx - .04 * s, br * s * .95, zf - .1 * s, br * s * .75, br * s * .6, LEAF, 0, 14)
    for bx in (x - W * .50 + .05 * s, x + W * .26):
        for k in range(4):
            r.disc((bx + (k - 1.5) * .06 * s, .32 * s + (k % 2) * .05 * s, zf - .11 * s), .018 * s, (190, 120, 235) if k % 2 else (70, 190, 250), 0)


def tree(r, x, z, s=1.0, autumn=False, lw=1):
    """Fluffy clustered darakht (video jaisa): patli tanna + 5-7 blobs, andhera neeche, roshan upar."""
    _P, quad, blob = _tools()
    L, Dk, Lt = (AUTUMN, _d(AUTUMN, .78), AUTUMN_L) if autumn else (LEAF, LEAF_D, LEAF_L)
    quad(r, x - .09 * s, x + .09 * s, 0, 1.6 * s, z, TRUNK, lw)
    quad(r, x + .02 * s, x + .09 * s, 0, 1.6 * s, z - .002, _d(TRUNK, .75), 0)
    quad(r, x - .02 * s, x + .02 * s, 1.1 * s, 1.9 * s, z - .002, TRUNK, 0)
    blobs = [(0, 2.45, 1.0, .85), (-.78, 2.1, .72, .62), (.8, 2.15, .75, .65), (-.35, 2.9, .6, .5), (.4, 2.85, .6, .5), (0, 1.95, .7, .5)]
    for bx, by, rx, ry in blobs:
        blob(r, x + bx * s, by * s, z - .02 * s, rx * s, ry * s, Dk, lw, 22)
    for bx, by, rx, ry in blobs:
        blob(r, x + bx * s - .04 * s, by * s + .08 * s, z - .03 * s, rx * s * .88, ry * s * .82, L, 0, 22)
    for bx, by, rx, ry in blobs[:5]:
        blob(r, x + bx * s - .14 * s, by * s + .2 * s, z - .04 * s, rx * s * .45, ry * s * .38, Lt, 0, 16)


def picket_fence(r, x0, x1, z, s=1.0, lw=1):
    _P, quad, blob = _tools()
    n = max(2, int((x1 - x0) / (.16 * s)))
    quad(r, x0, x1, .22 * s, .28 * s, z + .012, _d(WHITE, .85), lw)
    quad(r, x0, x1, .5 * s, .56 * s, z + .012, _d(WHITE, .85), lw)
    for i in range(n + 1):
        xx = x0 + (x1 - x0) * i / n
        _P(r, [[xx - .05 * s, 0, z], [xx + .05 * s, 0, z], [xx + .05 * s, .72 * s, z], [xx, .8 * s, z], [xx - .05 * s, .72 * s, z]], WHITE, lw)


def power_lines(r, z, xs=(-14, 14)):
    """Aasman mein patli taarein (thoda jhukti hui)."""
    x0, x1 = xs
    for k, (y0, sag) in enumerate(((6.4, .55), (6.0, .5), (5.6, .45))):
        t = np.linspace(0, 1, 22)
        X = x0 + (x1 - x0) * t
        Y = y0 - sag * 4 * t * (1 - t) + .15 * k * np.sin(t * 6)
        P = np.stack([X, Y, np.full_like(X, z)], 1)
        r.segs(P[:-1], P[1:], (60, 45, 55), 1)
    # khamba
    _P, quad, blob = _tools()
    quad(r, x1 * .72 - .06, x1 * .72 + .06, 0, 6.8, z, (45, 55, 80), 1)
    quad(r, x1 * .72 - .5, x1 * .72 + .5, 6.3, 6.42, z, (45, 55, 80), 1)


def mailbox(r, x, z, s=1.0, lw=1):
    _P, quad, blob = _tools()
    quad(r, x - .03 * s, x + .03 * s, 0, .75 * s, z, (60, 60, 75), lw)
    quad(r, x - .13 * s, x + .13 * s, .72 * s, .92 * s, z - .01, (45, 60, 190), lw)
    quad(r, x + .1 * s, x + .16 * s, .72 * s, .98 * s, z - .02, (55, 200, 245), 0)


def bush_row(r, xs, z, s=1.0, lw=1):
    _P, quad, blob = _tools()
    for i, bx in enumerate(xs):
        blob(r, bx, .28 * s, z, .42 * s, .32 * s, LEAF_D, lw, 16)
        blob(r, bx - .04 * s, .33 * s, z - .01, .34 * s, .25 * s, LEAF, 0, 14)
        if i % 2 == 0:
            for k in range(3):
                r.disc((bx + (k - 1) * .12 * s, .3 * s + k % 2 * .08 * s, z - .02), .022 * s, (200, 130, 240), 0)


def suburb_items(r, theme, zc, t, car_fn=None, lamp_fn=None):
    """(z, fn) list - scenery.draw_set_pieces ke liye (peechhe se aage draw hota hai)."""
    it = []
    it.append((zc + 20, lambda: power_lines(r, zc + 20)))
    if theme == "suburb_street":
        it += [(zc + 13, lambda: house(r, -5.6, zc + 13, 1.75, (215, 205, 188), (95, 80, 92), (55, 55, 190), (92, 105, 60))),
               (zc + 14, lambda: house(r, 0.6, zc + 14, 1.8, (232, 228, 225), (100, 92, 105), (60, 70, 195), (110, 90, 60))),
               (zc + 13, lambda: house(r, 6.8, zc + 13, 1.7, (205, 165, 135), (85, 78, 98), (50, 60, 170), (80, 110, 70))),
               (zc + 9, lambda: tree(r, -3.0, zc + 9, 1.45)), (zc + 10, lambda: tree(r, 3.6, zc + 10, 1.3, True)),
               (zc + 7.2, lambda: picket_fence(r, -9, -1.2, zc + 7.2, 1.0)), (zc + 7.2, lambda: picket_fence(r, 2.2, 9, zc + 7.2, 1.0)),
               (zc + 4.2, lambda: mailbox(r, -2.9, zc + 4.2, 1.0)), (zc + 8, lambda: bush_row(r, (-4.5, -2.0, 4.6, 6.4), zc + 8, 1.1))]
    elif theme == "front_porch":
        it += [(zc + 9, lambda: house(r, 0.0, zc + 9, 2.7, (232, 228, 225), (100, 92, 105), (55, 55, 190), (92, 105, 60))),
               (zc + 10, lambda: tree(r, -5.2, zc + 10, 1.6)), (zc + 10, lambda: tree(r, 5.4, zc + 10.5, 1.5, True)),
               (zc + 4.5, lambda: picket_fence(r, -9, -3.4, zc + 4.5, 1.0)), (zc + 4.5, lambda: picket_fence(r, 3.4, 9, zc + 4.5, 1.0)),
               (zc + 3.2, lambda: mailbox(r, 4.1, zc + 3.2, 1.0)), (zc + 5, lambda: bush_row(r, (-3.2, -2.2, 2.4, 3.3), zc + 5, 1.1))]
    else:  # street_crowd
        it += [(zc + 14, lambda: house(r, -5.8, zc + 14, 1.75, (215, 205, 188), (95, 80, 92), (55, 55, 190), (92, 105, 60))),
               (zc + 14.5, lambda: house(r, 6.0, zc + 14.5, 1.75, (205, 165, 135), (85, 78, 98), (50, 60, 170), (80, 110, 70))),
               (zc + 10, lambda: tree(r, -2.2, zc + 10, 1.5)), (zc + 11, lambda: tree(r, 2.6, zc + 11, 1.4, True)),
               (zc + 8, lambda: picket_fence(r, -9, 9, zc + 8, 1.0))]
        if car_fn:
            it += [(zc + 5.2, lambda: car_fn(-3.4, zc + 5.2, 1.2, (240, 240, 245), True)), (zc + 5.6, lambda: car_fn(3.8, zc + 5.6, 1.3, (35, 32, 38), False))]
    if lamp_fn:
        it.append((zc + 3.4, lambda: lamp_fn(2.9, zc + 3.4, 1.0, False)))
    return it
