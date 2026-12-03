"""toon/flat2d.py - 'POV story' look (reference video jaisa): flat 2D cartoon, bade gol aankhein, cream chehra, mota gehra outline,
suburb sunset street + crowd, dark vignette phone scenes (haath mein phone), rang-barang close-up backdrops, bedroom + note.

Public API (world.render_scene jaisa):  render_scene(frame_idx, fps, scene, talk_lookup=None) -> BGR uint8 (H, W, 3)

scene fields (sab optional):
  bg      : street | crowd | dark | room | bedroom | color:<name>          (color: brown / green / purple / slate)
  bust    : dict(who=hero|mom|jay|woman, size=close|mid|far, expr=neutral|worry|shock|sad|cry, back=False, dx=0, dy=0)
  phone   : dict(kind=stat|list|call|search|rec|note, a=, b=, items=[...], tag=)         (dark vignette + haath)
  badge   : 'DAY 1 - 4,000,000 FOLLOWERS'  (upar peela pill)
  tag     : 'OVERNIGHT'                      (caption ke neeche peela chhota pill)
  end_card: dict(title, a, b, footer)        (aakhri 'WHAT DO YOU DO?' card)
  camera  : push | pull | none
"""
import math
import os
import random

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = int(os.environ.get("TOON_W", 720)), int(os.environ.get("TOON_H", 1280))
S = W / 720.0
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = (44, 36, 48)                       # outline (RGB)
CREAM = (246, 242, 234)
GOLD = (244, 190, 72)
UIFONT = os.path.join(HERE, "..", "fonts", "Poppins-Bold.ttf")
NUMFONT = "/usr/share/fonts/truetype/google-fonts/ofl/anton/Anton-Regular.ttf"
_cache, _fonts = {}, {}


def font(sz, num=False):
    k = (int(sz), num)
    if k not in _fonts:
        for p in ([NUMFONT] if num else []) + [UIFONT, "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
            try:
                _fonts[k] = ImageFont.truetype(p, int(sz))
                break
            except Exception:
                continue
        else:
            _fonts[k] = ImageFont.load_default()
    return _fonts[k]


def lerp(a, b, t): return a + (b - a) * t
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(t): t = clamp(t); return t * t * (3 - 2 * t)
def P(x, y): return (int(round(x * S)), int(round(y * S)))
def R(v): return max(1, int(round(v * S)))
def mix(a, b, t): return tuple(int(lerp(x, y, t)) for x, y in zip(a, b))


# ------------------------------------------------------------------ chhote drawing helpers (RGB canvas)
def circ(img, c, r, fill, ow=0, oc=OUT):
    c = (int(c[0]), int(c[1]))
    if fill is not None:
        cv2.circle(img, c, int(r), fill, -1, cv2.LINE_AA)
    if ow:
        cv2.circle(img, c, int(r), oc, max(1, int(ow)), cv2.LINE_AA)


def ell(img, c, ax, fill, ow=0, ang=0, oc=OUT, a0=0, a1=360):
    c = (int(c[0]), int(c[1]))
    ax = (max(1, int(ax[0])), max(1, int(ax[1])))
    if fill is not None:
        cv2.ellipse(img, c, ax, ang, a0, a1, fill, -1, cv2.LINE_AA)
    if ow:
        cv2.ellipse(img, c, ax, ang, a0, a1, oc, max(1, int(ow)), cv2.LINE_AA)


def poly(img, pts, fill, ow=0, oc=OUT):
    p = np.array([(int(x), int(y)) for x, y in pts], np.int32)
    if fill is not None:
        cv2.fillPoly(img, [p], fill, cv2.LINE_AA)
    if ow:
        cv2.polylines(img, [p], True, oc, max(1, int(ow)), cv2.LINE_AA)


def rrect(img, x0, y0, x1, y1, r, fill, ow=0, oc=OUT):
    r = int(min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    if fill is not None:
        cv2.rectangle(img, (x0 + r, y0), (x1 - r, y1), fill, -1, cv2.LINE_AA)
        cv2.rectangle(img, (x0, y0 + r), (x1, y1 - r), fill, -1, cv2.LINE_AA)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
            cv2.circle(img, (cx, cy), r, fill, -1, cv2.LINE_AA)
    if ow:
        t = max(1, int(ow))
        cv2.line(img, (x0 + r, y0), (x1 - r, y0), oc, t, cv2.LINE_AA)
        cv2.line(img, (x0 + r, y1), (x1 - r, y1), oc, t, cv2.LINE_AA)
        cv2.line(img, (x0, y0 + r), (x0, y1 - r), oc, t, cv2.LINE_AA)
        cv2.line(img, (x1, y0 + r), (x1, y1 - r), oc, t, cv2.LINE_AA)
        for (cx, cy), a in (((x0 + r, y0 + r), 180), ((x1 - r, y0 + r), 270), ((x0 + r, y1 - r), 90), ((x1 - r, y1 - r), 0)):
            cv2.ellipse(img, (cx, cy), (r, r), 0, a, a + 90, oc, t, cv2.LINE_AA)


def vgrad(h, w, stops):
    """stops = [(pos 0..1, (r,g,b)), ...] -> h x w x 3 uint8 (vertical gradient)."""
    ys = np.linspace(0, 1, h)
    out = np.zeros((h, 3), np.float32)
    for ch in range(3):
        out[:, ch] = np.interp(ys, [p for p, _ in stops], [c[ch] for _, c in stops])
    return np.repeat(out[:, None, :], w, axis=1).astype(np.uint8)


def radial(h, w, cx, cy, rad, col, strength, img=None):
    """Soft glow / vignette: col ko (strength * falloff) se img par mix karta hai."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / rad
    a = np.clip(1 - d, 0, 1) ** 1.6 * strength
    base = img.astype(np.float32)
    base = base * (1 - a[..., None]) + np.array(col, np.float32) * a[..., None]
    return base.astype(np.uint8)


def vignette(img, strength=0.55, col=(14, 10, 24)):
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx - w / 2) / (w * 0.72)) ** 2 + ((yy - h * 0.46) / (h * 0.70)) ** 2)
    a = np.clip(d - 0.55, 0, 1) ** 1.5 * strength * 1.9
    a = np.clip(a, 0, strength)
    base = img.astype(np.float32)
    return (base * (1 - a[..., None]) + np.array(col, np.float32) * a[..., None]).astype(np.uint8)


# ------------------------------------------------------------------ backgrounds
HOR = 0.372                                        # horizon (H ka hissa)


def _tree(img, x, y, r, seed=0):
    rnd = random.Random(seed)
    trunk = (112, 80, 62)
    rrect(img, x - r * .09, y - r * .2, x + r * .09, y + r * 1.25, 2, trunk, R(2))
    blobs = [(0, -.55, 1.0), (-.62, -.2, .72), (.62, -.15, .74), (-.25, -.95, .62), (.3, -1.05, .6)]
    cols = [(86, 142, 76), (104, 160, 88), (124, 176, 104)]
    for i, (dx, dy, k) in enumerate(blobs):
        circ(img, (x + dx * r, y + dy * r), r * k, cols[i % 2], R(2.4))
    for dx, dy, k in [(-.35, -.8, .30), (.28, -.55, .26), (.05, -1.1, .22)]:
        circ(img, (x + dx * r, y + dy * r), r * k, cols[2], 0)


def _house(img, x, y, w, seed=0):
    h = w * .72
    wall = (238, 232, 222)
    rrect(img, x - w / 2, y - h, x + w / 2, y, 2, wall, R(2))
    rrect(img, x - w / 2, y - h * .26, x + w / 2, y, 2, (194, 70, 58), R(2))
    poly(img, [(x - w * .58, y - h), (x + w * .58, y - h), (x + w * .38, y - h * 1.34), (x - w * .38, y - h * 1.34)], (170, 158, 160), R(2))
    for k in (-1, 1):
        rrect(img, x + k * w * .22 - w * .1, y - h * .8, x + k * w * .22 + w * .1, y - h * .46, 1, (96, 138, 196), R(1.6))


def _lamp(img, x, side):
    top = HOR * H - 70 * S
    cv2.line(img, P(x, HOR * H + 330), P(x, top), OUT, R(9), cv2.LINE_AA)
    cv2.line(img, P(x, HOR * H + 330), P(x, top), (62, 56, 70), R(5), cv2.LINE_AA)
    cv2.line(img, P(x, top), P(x + side * 46, top - 6), OUT, R(9), cv2.LINE_AA)
    cv2.line(img, P(x, top), P(x + side * 46, top - 6), (62, 56, 70), R(5), cv2.LINE_AA)
    rrect(img, x + side * 46 - 14 * S, top - 12 * S, x + side * 46 + 14 * S, top, 3, (62, 56, 70), R(2))


def bg_street(seed=3):
    img = np.zeros((H, W, 3), np.uint8)
    hz = int(HOR * H)
    img[:hz + 2] = vgrad(hz + 2, W, [(0, (150, 140, 168)), (.35, (206, 168, 164)), (.75, (246, 196, 154)), (1, (250, 214, 172))])
    img[:hz + 2] = radial(hz + 2, W, W * .18, hz * .86, W * .85, (255, 205, 140), .55, img[:hz + 2])
    rnd = random.Random(seed)
    x = -20
    while x < W + 20:                                           # skyline
        bw, bh = rnd.randint(22, 46), rnd.randint(20, 74)
        col = mix((214, 192, 186), (200, 180, 180), rnd.random())
        rrect(img, x, hz - bh * S, x + bw * S, hz + 4, 1, col, 0)
        x += int(bw * S) + rnd.randint(-2, 4)
    img[hz:] = vgrad(H - hz, W, [(0, (146, 166, 124)), (1, (128, 152, 112))])   # ghaas
    for x0, k in ((.06, 1), (.17, .8), (.93, 1), (.83, .8), (.30, .55), (.70, .55)):
        _house(img, x0 * W, hz + 8, 84 * S * k, int(x0 * 10))
    # sadak + patri (perspective)
    vx, vy = W / 2, hz
    def road(half_bottom, half_top, col, ow=0):
        poly(img, [(vx - half_top, vy), (vx + half_top, vy), (vx + half_bottom, H + 40), (vx - half_bottom, H + 40)], col, ow)
    road(W * 1.02, 22 * S, (176, 168, 152))                    # patri / curb
    road(W * .86, 16 * S, (66, 70, 82))                        # sadak
    for i in range(11):                                         # beech ki dashed line
        a, b = (i / 11) ** 2.0, ((i + .5) / 11) ** 2.0
        ya, yb = lerp(hz + 8, H, a), lerp(hz + 8, H, b)
        wa, wb = lerp(1.5, 11, a) * S, lerp(1.5, 11, b) * S
        poly(img, [(vx - wa, ya), (vx + wa, ya), (vx + wb, yb), (vx - wb, yb)], (236, 232, 222))
    for tx, ty, tr, sd in ((.07, .295, 96, 1), (.94, .285, 104, 2), (.22, .335, 46, 3), (.80, .335, 50, 4)):
        _tree(img, tx * W, ty * H + 52 * S, tr * S, sd)
    _lamp(img, 26 * S, 1)
    _lamp(img, W - 26 * S, -1)
    shade = vgrad(H, W, [(0, (255, 255, 255)), (.62, (255, 255, 255)), (1, (120, 118, 130))]).astype(np.float32) / 255.0
    return (img.astype(np.float32) * shade).astype(np.uint8)


_PEOPLE_COLS = [(150, 96, 168), (212, 72, 70), (74, 110, 168), (232, 176, 54), (226, 120, 150), (128, 132, 142), (96, 148, 98)]
_HAIR_COLS = [(196, 150, 96), (40, 34, 40), (186, 96, 56), (150, 150, 156), (90, 60, 44)]


def _person(img, x, y, s, rnd):
    col = rnd.choice(_PEOPLE_COLS)
    hair = rnd.choice(_HAIR_COLS)
    ell(img, (x, y + s * 1.15), (s * 1.0, s * 1.05), col, R(2))
    circ(img, (x, y), s * .62, CREAM, R(2))
    poly(img, [(x - s * .6, y - s * .1), (x - s * .5, y - s * .55), (x, y - s * .72), (x + s * .5, y - s * .55), (x + s * .6, y - s * .1),
               (x + s * .3, y - s * .28), (x - s * .3, y - s * .32)], hair, R(2))
    for k in (-1, 1):
        circ(img, (x + k * s * .22, y + s * .08), s * .13, (255, 255, 255), R(1.6))
        circ(img, (x + k * s * .22, y + s * .09), s * .05, OUT)
    ell(img, (x, y + s * .38), (s * .09, s * .12), (120, 36, 48), 0)
    px = x + rnd.choice((-1, 1)) * s * .42
    rrect(img, px - s * .17, y + s * .55, px + s * .17, y + s * 1.25, R(3), (26, 24, 30), R(1.6))
    circ(img, (px, y + s * 1.2), s * .15, (240, 236, 228), R(1.6))


def bg_crowd(seed=7):
    img = bg_street(seed)
    rnd = random.Random(seed)
    rows = 6
    for r in range(rows):
        t = (r / (rows - 1)) ** 1.35
        y = lerp(.405 * H, .86 * H, t)
        s = lerp(20, 78, t) * S
        step = s * 1.95
        x = -s * .5 + rnd.random() * step * .5
        lane = lerp(0.34, 0.0, t) ** 1 * W * .5
        row = []
        while x < W + s:
            if abs(x - W / 2) > lane:
                row.append((x + rnd.uniform(-.2, .2) * s, y + rnd.uniform(-.1, .1) * s))
            x += step
        for px, py in row:
            _person(img, px, py, s, rnd)
    return img


def bg_dark(top=(24, 28, 46), glow=(70, 62, 108)):
    img = np.zeros((H, W, 3), np.uint8)
    img[:] = vgrad(H, W, [(0, (22, 26, 42)), (1, (14, 16, 28))])
    img = radial(H, W, W * .5, H * .42, W * .75, glow, .38, img)
    return vignette(img, .6, (8, 8, 16))


COLORS = {"brown": ((150, 108, 84), (96, 66, 56), (206, 150, 100)), "green": ((92, 112, 62), (46, 66, 44), (214, 190, 70)),
          "purple": ((70, 56, 100), (24, 20, 40), (130, 90, 170)), "slate": ((70, 76, 92), (22, 24, 36), (100, 110, 140)),
          "dim": ((74, 80, 70), (34, 36, 34), (150, 160, 110))}


def bg_color(name):
    a, b, g = COLORS.get(name, COLORS["slate"])
    img = vgrad(H, W, [(0, a), (1, b)])
    img = radial(H, W, W * .5, H * .38, W * .9, g, .42, img)
    return vignette(img, .55, (12, 8, 16))


def bg_room(night=True):
    """Bedroom (aakhri card): neeli raat ki khidki, picture frame, lakdi ka farsh, kursi."""
    img = vgrad(H, W, [(0, (74, 76, 84)), (.62, (58, 60, 68)), (.62, (54, 40, 38)), (1, (34, 26, 26))])
    fl = int(H * .62)
    cv2.line(img, (0, fl), (W, fl), (40, 36, 42), R(10))
    rrect(img, W * .60, H * .30 - 120 * S, W * .93, H * .30 + 40 * S, 4, (16, 28, 52), R(5))              # khidki
    rrect(img, W * .60 + 8 * S, H * .30 - 112 * S, W * .93 - 8 * S, H * .30 + 32 * S, 3, (28, 52, 92), 0)
    cv2.line(img, P(W * .765 / S, H * .30 / S - 112), P(W * .765 / S, H * .30 / S + 36), (200, 200, 206), R(4))
    rrect(img, W * .07, H * .30 - 105 * S, W * .22, H * .30 - 20 * S, 3, (84, 86, 94), R(4))              # frame
    rrect(img, W * .02, fl - 135 * S, W * .12, fl + 20 * S, 4, (26, 24, 30), R(3))                          # kursi
    rrect(img, W * .30, fl - 85 * S, W * .52, fl + 10 * S, 14, (74, 34, 34), R(3))
    rrect(img, W * .86, fl - 150 * S, W * .98, fl + 20 * S, 4, (46, 38, 40), R(3))
    return vignette(img, .5, (10, 8, 14))


def bg_spot():
    img = vgrad(H, W, [(0, (22, 24, 36)), (1, (12, 12, 20))])
    img = radial(H, W, W * .5, H * .66, W * .95, (96, 96, 108), .55, img)
    img = radial(H, W, W * .5, H * .05, W * .55, (70, 66, 80), .35, img)
    return vignette(img, .55, (6, 6, 12))


def bg_wake():
    """'Your phone won't stop buzzing': garam bhoori bedroom, upar narangi bed, side table."""
    img = vgrad(H, W, [(0, (150, 104, 76)), (1, (122, 84, 62))])
    cv2.line(img, (0, int(H * .20)), (W, int(H * .20)), (104, 72, 54), R(6))
    rrect(img, W * .12, -40, W * .78, H * .17, 18, (204, 100, 70), R(5))              # bed
    rrect(img, W * .12, H * .13, W * .78, H * .17, 8, (176, 80, 56), R(4))
    rrect(img, W * .80, H * .05, W * .98, H * .19, 6, (140, 98, 70), R(5))            # side table
    rrect(img, -20, H * .02, W * .08, H * .20, 6, (150, 106, 76), R(4))
    return vignette(img, .35, (24, 14, 14))


def get_bg(name):
    if name in _cache:
        return _cache[name]
    if name == "wake":
        _cache[name] = bg_wake()
        return _cache[name]
    if name == "spot":
        _cache[name] = bg_spot()
        return _cache[name]
    if name == "street":
        im = bg_street()
    elif name == "crowd":
        im = bg_crowd()
    elif name == "room" or name == "bedroom":
        im = bg_room()
    elif str(name).startswith("color:"):
        im = bg_color(name.split(":", 1)[1])
    else:
        im = bg_dark()
    _cache[name] = im
    return im


# ------------------------------------------------------------------ characters (bust)
WHO = {
    "hero": dict(hair=(112, 74, 54), hood=(124, 128, 140), style="fringe", hoodie=True),
    "mom": dict(hair=(188, 138, 88), hood=(84, 114, 160), style="long", hoodie=False),
    "jay": dict(hair=(32, 30, 38), hood=(232, 176, 52), style="tuft", hoodie=False),
    "woman": dict(hair=(38, 30, 34), hood=(196, 70, 70), style="long", hoodie=False),
    "kid": dict(hair=(60, 46, 40), hood=(140, 82, 168), style="tuft", hoodie=False),
}
SIZES = {"close": (.31, .47), "mid": (.14, .60), "far": (.095, .62)}    # (head radius W ka hissa, head centre y H ka hissa)


def _hair_back(img, c, r, who, spec):
    if spec["style"] == "long":
        rr = r * 1.04
        poly(img, [(c[0] - rr, c[1] - r * .1), (c[0] - rr * 1.12, c[1] + r * 1.55), (c[0] - rr * .6, c[1] + r * 1.7),
                   (c[0] + rr * .6, c[1] + r * 1.7), (c[0] + rr * 1.12, c[1] + r * 1.55), (c[0] + rr, c[1] - r * .1)], spec["hair"], R(2.6))
        ell(img, c, (rr, rr), spec["hair"], R(2.6), a0=180, a1=360)


def _hair_front(img, c, r, spec):
    hair, st = spec["hair"], spec["style"]
    ow = max(2, int(r * .028))
    pts = [(c[0] + math.cos(math.radians(a)) * r * 1.01, c[1] + math.sin(math.radians(a)) * r * 1.01) for a in range(180, 361, 6)]
    if st == "tuft":
        lower = [(c[0] + r * .98, c[1] - r * .12), (c[0] + r * .55, c[1] - r * .42), (c[0] + r * .05, c[1] - r * .52),
                 (c[0] - r * .5, c[1] - r * .44), (c[0] - r * .98, c[1] - r * .1)]
    else:
        lower = [(c[0] + r * .98, c[1] - r * .02), (c[0] + r * .72, c[1] - r * .38), (c[0] + r * .30, c[1] - r * .46), (c[0] + r * .06, c[1] - r * .30),
                 (c[0] - r * .20, c[1] - r * .50), (c[0] - r * .62, c[1] - r * .40), (c[0] - r * .98, c[1] - r * .04)]
    poly(img, pts + lower, hair, ow)
    if st == "tuft":
        poly(img, [(c[0] - r * .1, c[1] - r * .98), (c[0] + r * .05, c[1] - r * 1.22), (c[0] + r * .25, c[1] - r * .96)], hair, ow)


def _body(img, c, r, spec, back, t):
    hood = spec["hood"]
    br = 1 + 0.012 * math.sin(t * 2.2)
    top = c[1] + r * .98
    lw = max(2, int(r * .028))
    ell(img, (c[0], top + r * 1.0), (r * 1.55 * br, r * 1.25 * br), hood, lw)
    bot = img.shape[0] + 10                                        # hoodie frame ke neeche tak (reference jaisa)
    cv2.rectangle(img, (int(c[0] - r * 1.55 * br), int(top + r * 1.0)), (int(c[0] + r * 1.55 * br), bot), hood, -1)
    cv2.line(img, (int(c[0] - r * 1.55 * br), int(top + r * 1.0)), (int(c[0] - r * 1.55 * br), bot), OUT, lw, cv2.LINE_AA)
    cv2.line(img, (int(c[0] + r * 1.55 * br), int(top + r * 1.0)), (int(c[0] + r * 1.55 * br), bot), OUT, lw, cv2.LINE_AA)
    rrect(img, c[0] - r * .26, c[1] + r * .72, c[0] + r * .26, top + r * .28, int(r * .1), mix(CREAM, (200, 170, 140), .1), max(2, int(r * .028)))
    if spec.get("hoodie"):
        ell(img, (c[0], top + r * .30), (r * .66, r * .42), _shade(hood, .86), max(2, int(r * .026)), a0=0, a1=180)
        for k in (-1, 1):
            cv2.line(img, (int(c[0] + k * r * .20), int(top + r * .55)), (int(c[0] + k * r * .24), int(top + r * 1.28)), OUT, max(2, int(r * .02)), cv2.LINE_AA)
        poly(img, [(c[0] - r * .55, top + r * 1.9), (c[0] + r * .55, top + r * 1.9), (c[0] + r * .46, top + r * 1.44), (c[0] - r * .46, top + r * 1.44)], _shade(hood, .93), max(2, int(r * .026)))
    elif not back:
        poly(img, [(c[0] - r * .3, top + r * .12), (c[0], top + r * .55), (c[0] + r * .3, top + r * .12)], mix(CREAM, hood, .1), max(2, int(r * .024)))


def _shade(c, k):
    return tuple(int(v * k) for v in c)


def _face(img, c, r, spec, expr, talk, t, seed, who):
    ow = max(2, int(r * .03))
    ear = r * .17
    for k in (-1, 1):
        circ(img, (c[0] + k * r * .98, c[1] + r * .12), ear, CREAM, ow)
    circ(img, c, r, CREAM, ow)
    if spec["style"] != "none":
        _hair_front(img, c, r, spec)
    # blink
    per = 3.4 + (seed % 5) * .4
    ph = (t + seed * .31) % per
    blink = 1 - (ease(ph / .05) * (1 - ease((ph - .09) / .06))) if ph < .15 else 1.0
    er = r * (.215 if expr in ("shock", "scared") else .19 if expr != "neutral" else .17)
    ey = c[1] + r * .16
    ex = r * .36
    gaze = (math.sin(t * .9 + seed) * .12, math.sin(t * .7 + seed * 2) * .06)
    for k in (-1, 1):
        ecx = c[0] + k * ex
        if blink < .98:
            cv2.line(img, (int(ecx - er), int(ey)), (int(ecx + er), int(ey)), OUT, ow + 1, cv2.LINE_AA)
            continue
        circ(img, (ecx, ey), er, (255, 255, 255), max(2, int(r * .036)))
        pr = er * (.30 if expr in ("shock", "scared") else .36)
        circ(img, (ecx + gaze[0] * er, ey + gaze[1] * er + (er * .10 if expr in ("sad", "cry") else 0)), pr, OUT)
    # bhawein
    by = c[1] - r * .12
    bw = r * .20
    for k in (-1, 1):
        bx = c[0] + k * ex
        if expr in ("worry", "sad", "cry"):
            a, b = (bx - k * bw, by + r * .02), (bx + k * bw, by - r * .09)      # andar se upar
            cv2.line(img, (int(bx + k * bw * .9), int(by + r * .02)), (int(bx - k * bw * .9), int(by - r * .075)), OUT, ow, cv2.LINE_AA) if False else \
                cv2.line(img, (int(bx - k * bw), int(by - r * .075)), (int(bx + k * bw), int(by + r * .015)), OUT, ow, cv2.LINE_AA)
        elif expr in ("shock", "scared"):
            ell(img, (bx, by - r * .10), (bw, bw * .55), None, ow, a0=200, a1=340)
        elif expr == "angry":
            cv2.line(img, (int(bx - k * bw), int(by - r * .09)), (int(bx + k * bw), int(by + r * .02)), OUT, ow + 1, cv2.LINE_AA)
        else:
            ell(img, (bx, by + r * .02), (bw, bw * .50), None, ow, a0=205, a1=335)
    # blush + aansu
    if expr in ("cry", "sad"):
        for k in (-1, 1):
            ell(img, (c[0] + k * r * .62, c[1] + r * .46), (r * .16, r * .09), (240, 172, 172), 0)
    if expr in ("cry", "sad"):
        for k in (-1, 1) if expr == "cry" else (-1,):
            f = (t * .9 + (0 if k < 0 else .5)) % 1.0
            tx, ty = c[0] + k * ex * 1.02, ey + er * 1.2 + f * r * .45
            poly(img, [(tx, ty - r * .10), (tx - r * .045, ty), (tx, ty + r * .045), (tx + r * .045, ty)], (130, 182, 236), max(1, ow // 2))
    # munh
    my = c[1] + r * .64
    tk = clamp(talk)
    if expr in ("shock", "scared") or tk > .25:
        rw = r * (.09 + .08 * (1 if expr in ("shock", "scared") else tk))
        rh = r * (.12 + .10 * (1 if expr in ("shock", "scared") else tk))
        ell(img, (c[0], my), (rw, rh), (116, 34, 46), ow)
        if rh > r * .15:
            ell(img, (c[0], my + rh * .45), (rw * .6, rh * .35), (206, 96, 100), 0)
    elif expr in ("worry", "sad", "cry"):
        ell(img, (c[0], my + r * .08), (r * .16, r * .07), None, ow, a0=200, a1=340)
    elif expr == "smile":
        ell(img, (c[0], my - r * .04), (r * .16, r * .09), None, ow, a0=20, a1=160)
    else:
        cv2.line(img, (int(c[0] - r * .12), int(my)), (int(c[0] + r * .12), int(my - r * .01)), OUT, ow, cv2.LINE_AA)


def draw_bust(canvas, spec_in, t, talk=0.0, seed=1, scale=1.0, shift=(0, 0)):
    who = spec_in.get("who", "hero")
    spec = dict(WHO.get(who, WHO["hero"]))
    size = spec_in.get("size", "mid")
    rw, cy = SIZES.get(size, SIZES["mid"])
    if spec_in.get("back"):
        rw, cy = .215, .90
    r = rw * W * scale * float(spec_in.get("k", 1.0))
    cx = W / 2 + spec_in.get("dx", 0) * W + shift[0]
    cyy = cy * H + spec_in.get("dy", 0) * H + shift[1]
    # ROI + 2x supersample
    SSF = 2
    pad = int(r * 1.8)
    x0, y0 = int(cx - r * 1.9), int(cyy - r * 1.4)
    x1, y1 = int(cx + r * 1.9), int(H + 4)
    if x1 <= 0 or x0 >= W or y1 <= 0 or y0 >= H or x1 - x0 < 4 or y1 - y0 < 4:
        return
    w2, h2 = (x1 - x0) * SSF, (y1 - y0) * SSF
    cv_img = np.zeros((h2, w2, 3), np.uint8)
    al = np.zeros((h2, w2), np.uint8)
    c = ((cx - x0) * SSF, (cyy - y0) * SSF)
    rr = r * SSF
    # draw on a sprite: pehle mask ke liye ek rang (magenta-key) nahi, balki do alag passes
    key = np.zeros((h2, w2, 3), np.uint8)
    key[:] = (1, 254, 1)
    sp = key.copy()
    if spec_in.get("back"):
        _body(sp, c, rr, spec, True, t)
        ell(sp, (c[0], c[1] + rr * .2), (rr * .22, rr * .2), None, 0)
        circ(sp, c, rr, spec["hair"], max(2, int(rr * .03)))
        for k in (-1, 1):
            circ(sp, (c[0] + k * rr * .98, c[1] + rr * .12), rr * .17, spec["hair"], max(2, int(rr * .03)))
        circ(sp, c, rr, spec["hair"], max(2, int(rr * .03)))
    else:
        _hair_back(sp, c, rr, who, spec)
        _body(sp, c, rr, spec, False, t)
        _face(sp, c, rr, spec, spec_in.get("expr", "neutral"), talk, t, seed, who)
    mask = (np.clip(np.abs(sp.astype(np.int16) - np.array((1, 254, 1), np.int16)).sum(axis=2) / 300.0, 0, 1) * 255).astype(np.uint8)   # soft alpha (outline AA ke liye)
    sp = cv2.resize(sp, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
    mask = cv2.resize(mask, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    s = sp[ya - y0:yb - y0, xa - x0:xb - x0].astype(np.float32)
    a = (mask[ya - y0:yb - y0, xa - x0:xb - x0].astype(np.float32) / 255.0)[..., None]
    s = np.clip((s - (1 - a) * np.array((1, 254, 1), np.float32)) / np.maximum(a, 0.02), 0, 255)   # key-colour fringe hatao (un-premultiply)
    reg = canvas[ya:yb, xa:xb].astype(np.float32)
    canvas[ya:yb, xa:xb] = (reg * (1 - a) + s * a).astype(np.uint8)


# ------------------------------------------------------------------ extras: woman ka coffee, kid ka phone, note paper
def draw_coffee(canvas, t):
    """Girta hua coffee cup: rotated polygons seedha canvas par (koi key-colour fringe nahi)."""
    k = clamp(t / .9)
    cx, cy = W * (.72 + .05 * k), H * (.50 + .17 * k * k)
    ang = math.radians(25 + 160 * k)
    ca, sa = math.cos(ang), math.sin(ang)

    def T(x, y):
        x, y = x * 1.3 * S, y * 1.3 * S
        return (cx + x * ca - y * sa, cy + x * sa + y * ca)
    poly(canvas, [T(-40, -45), T(40, -45), T(32, 50), T(-32, 50)], (250, 248, 242), R(3))
    poly(canvas, [T(-44, -58), T(44, -58), T(44, -40), T(-44, -40)], (210, 206, 198), R(3))
    poly(canvas, [T(-38, -22), T(38, -22), T(35, 6), T(-35, 6)], (186, 120, 84), 0)
    pts = [T(40 + 22 * math.sin(a), -10 + 28 * math.cos(a)) for a in np.linspace(0, math.pi, 12)]
    cv2.polylines(canvas, [np.array(pts, np.int32)], False, OUT, R(3), cv2.LINE_AA)
    for dx in (-14, 4, 20):                                         # girte chheente
        circ(canvas, T(dx + 70 * k, 20 + 70 * k), R(5 + 3 * k), (120, 78, 56), 0)


def draw_note(canvas, t, final=False):
    sl = ease(t / .9)
    cx, cy = W * .50, H * (lerp(1.12, .78, sl)) if not final else H * .86
    w, h = 330 * S, 290 * S
    sh = np.zeros_like(canvas)
    pts = np.array([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], np.float32)
    ang = math.radians(-6.5)
    Rm = np.array([[math.cos(ang), -math.sin(ang)], [math.sin(ang), math.cos(ang)]], np.float32)
    q = (pts @ Rm.T + np.array([cx, cy], np.float32)).astype(np.int32)
    cv2.fillPoly(canvas, [q + np.array([10, 16], np.int32)], (18, 18, 24), cv2.LINE_AA) if False else None
    over = canvas.copy()
    cv2.fillPoly(over, [q + np.array([8, 14], np.int32)], (14, 14, 20), cv2.LINE_AA)
    canvas[:] = cv2.addWeighted(canvas, .6, over, .4, 0)
    cv2.fillPoly(canvas, [q], (238, 236, 230), cv2.LINE_AA)
    cv2.polylines(canvas, [q], True, (190, 188, 182), max(1, R(2)), cv2.LINE_AA)


# ------------------------------------------------------------------ phone scenes
def _txt(d, xy, s, f, fill, anchor="mm"):
    d.text(xy, s, font=f, fill=fill, anchor=anchor)


def phone_img(ph):
    """Phone (screen + bezel) RGBA, 2x supersample -> kaam ke liye PIL se draw."""
    key = repr(sorted(ph.items()))
    if key in _cache:
        return _cache[key]
    kind, a, b, items = ph.get("kind", "stat"), ph.get("a", ""), ph.get("b", ""), list(ph.get("items") or [])
    PW, PH, k = 400, 800, 2
    im = Image.new("RGBA", (PW * k + 40, PH * k + 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    o = 20
    dark = kind in ("call", "rec")
    d.rounded_rectangle([o + 14, o + 18, o + PW * k + 14, o + PH * k + 18], radius=88 * k // 2, fill=(0, 0, 0, 100))
    d.rounded_rectangle([o, o, o + PW * k, o + PH * k], radius=84 * k // 2, fill=(28, 28, 34, 255), outline=(10, 10, 14, 255), width=5)
    scr = (30, 38, 72, 255) if kind == "call" else ((32, 36, 44, 255) if kind == "rec" else (240, 238, 230, 255))
    d.rounded_rectangle([o + 14, o + 14, o + PW * k - 14, o + PH * k - 14], radius=70 * k // 2, fill=scr)
    cx = o + PW * k / 2
    sub = (160, 168, 196, 255) if dark else (120, 118, 124, 255)
    ink = (255, 255, 255, 255) if dark else (30, 28, 34, 255)
    d.rounded_rectangle([cx - 54 * k / 1.6, o + 26, cx + 54 * k / 1.6, o + 26 + 34], radius=17, fill=(14, 14, 18, 255))      # dynamic island
    _txt(d, (o + 64, o + 44), "7:42", font(26), sub)
    d.rounded_rectangle([o + PW * k - 96, o + 36, o + PW * k - 60, o + 52], radius=6, fill=(14, 14, 18, 255))
    if kind == "stat":
        d.ellipse([cx - 78, o + 150, cx + 78, o + 306], fill=(150, 150, 156, 255))
        _txt(d, (cx, o + 352), a or "@you", font(40), ink)
        fs = 250 if len(b) <= 4 else 200
        _txt(d, (cx, o + 520), b, font(fs, True), (36, 32, 36, 255))
        _txt(d, (cx, o + 672), "FOLLOWERS", font(36), sub)
    elif kind == "list":
        _txt(d, (o + 70, o + 130), a or "Comments", font(36), ink, "lm")
        cols = [(200, 84, 84), (96, 130, 180), (150, 90, 170), (228, 168, 52), (90, 150, 100), (222, 120, 150)]
        names = ["@maria.k", "@tom_r", "@nightowl", "@jess", "@d4ve", "@grandma_lou"]
        for i in range(6):
            y = o + 215 + i * 118
            d.ellipse([o + 52, y, o + 112, y + 60], fill=cols[i] + (255,))
            _txt(d, (o + 134, y + 2), names[i], font(26), sub, "lm")
            _txt(d, (o + 134, y + 42), (items[i] if i < len(items) else "Thank you."), font(38), ink, "lm")
    elif kind == "call":
        d.ellipse([cx - 92, o + 220, cx + 92, o + 404], fill=((226, 164, 40, 255) if b != "calling..." and a.upper() != "MOM" else (88, 124, 176, 255)))
        _txt(d, (cx, o + 312), (a[:1] or "?").upper(), font(100), (255, 255, 255, 255))
        _txt(d, (cx, o + 468), a.upper()[:14], font(52), ink)
        _txt(d, (cx, o + 540), b, font(34), (230, 90, 80, 255) if "missed" in b else sub)
        d.ellipse([cx - 64, o + 960 // 1 - 330, cx + 64, o + 960 // 1 - 202], fill=(226, 60, 50, 255))
        d.rounded_rectangle([cx - 28, o + 960 // 1 - 272, cx + 28, o + 960 // 1 - 258], radius=7, fill=(255, 255, 255, 255))
    elif kind == "search":
        d.rounded_rectangle([o + 44, o + 110, o + PW * k - 44, o + 186], radius=38, fill=(224, 222, 210, 255))
        _txt(d, (o + 80, o + 148), a or "your name", font(40), ink, "lm")
        for i in range(5):
            y = o + 232 + i * 112
            d.rounded_rectangle([o + 40, y, o + PW * k - 40, y + 98], radius=18, fill=(255, 255, 255, 255), outline=(226, 224, 218, 255), width=2)
            d.rounded_rectangle([o + 58, y + 14, o + 116, y + 84], radius=8, fill=(196, 192, 182, 255))
            d.rounded_rectangle([o + 134, y + 18, o + 300, y + 32], radius=7, fill=(204, 200, 192, 255))
            d.rounded_rectangle([o + 134, y + 48, o + PW * k - 62, y + 80], radius=15, fill=(222, 56, 44, 255))
            _txt(d, ((o + 134 + o + PW * k - 62) / 2, y + 64), "CONTENT UNAVAILABLE", font(22), (255, 255, 255, 255))
    elif kind == "rec":
        vf = get_bg("crowd")
        vf = cv2.resize(vf[int(H * .12):int(H * .98)], (PW * k - 28, PH * k - 28), interpolation=cv2.INTER_AREA)
        mask = Image.new("L", (PW * k - 28, PH * k - 28), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, PW * k - 29, PH * k - 29], radius=70 * k // 2, fill=255)
        im.paste(Image.fromarray(vf), (o + 14, o + 14), mask)
        d.ellipse([o + 46, o + 112, o + 68, o + 134], fill=(226, 60, 50, 255))
        _txt(d, (o + 84, o + 123), "REC", font(26), (255, 255, 255, 255), "lm")
        d.rounded_rectangle([cx - 54 * k / 1.6, o + 26, cx + 54 * k / 1.6, o + 26 + 34], radius=17, fill=(14, 14, 18, 255))
    # haath (sleeve + thumb) neeche-dayen
    hand = Image.new("RGBA", im.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(hand)
    hd.polygon([(o + PW * k * .66, o + PH * k * 1.02), (o + PW * k * 1.20, o + PH * k * .60), (o + PW * k * 1.34, o + PH * k * 1.02)], fill=(126, 128, 138, 255), outline=(44, 36, 48, 255))
    hd.ellipse([o + PW * k * .74, o + PH * k * .72, o + PW * k * .74 + 108, o + PH * k * .72 + 108], fill=(244, 240, 232, 255), outline=(44, 36, 48, 255), width=5)
    im = Image.alpha_composite(im, hand) if False else im
    out = np.asarray(im).copy()
    _cache[key] = out
    return out


def _pill(canvas, text, cx, cy, f, bg, fg, padx=22, pady=10):
    im = Image.new("RGBA", (10, 10))
    tw = ImageDraw.Draw(im).textlength(text, font=f)
    w, h = int(tw + 2 * padx), int(f.size + 2 * pady)
    pil = Image.fromarray(canvas)
    d = ImageDraw.Draw(pil)
    d.rounded_rectangle([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], radius=h // 2, fill=bg, outline=(60, 44, 40), width=2)
    d.text((cx, cy + 1), text, font=f, fill=fg, anchor="mm")
    canvas[:] = np.asarray(pil)


def render_phone(canvas, ph, t, dur):
    """Dark vignette + haath mein phone (neeche se pop-in, halka float)."""
    kind = ph.get("kind", "stat")
    sp = phone_img(ph)
    pop = ease(t / .28)
    fl = math.sin(t * 1.4) * 4 * S
    tgt_h = 0.665 * H
    sc = tgt_h / (sp.shape[0] - 40)
    big = cv2.resize(sp, (int(sp.shape[1] * sc), int(sp.shape[0] * sc)), interpolation=cv2.INTER_AREA)
    cx, cy = W * .5, H * .365 + (1 - pop) * 90 * S + fl
    pil = Image.fromarray(canvas).convert("RGBA")
    ph_im = Image.fromarray(big)
    pil.alpha_composite(ph_im, (int(cx - big.shape[1] / 2), int(cy - big.shape[0] / 2)))
    d = ImageDraw.Draw(pil)
    # haath: aasteen (diagonal) + angootha
    tx, ty = cx + big.shape[1] * .5 - 26 * S, cy + big.shape[0] * .5 - 46 * S
    poly_pts = [(W * 1.02, H * .98), (tx + 70 * S, ty + 18 * S), (W * 1.05, ty - 40 * S)]
    ov = Image.new("RGBA", pil.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.polygon([(tx + 20 * S, ty + 40 * S), (W * 1.02, ty - 40 * S), (W * 1.02, H * 1.02), (W * .72, H * 1.02)], fill=(126, 128, 138, 255), outline=(44, 36, 48, 255))
    od.ellipse([tx - 26 * S, ty - 26 * S, tx + 26 * S, ty + 26 * S], fill=(244, 240, 232, 255), outline=(44, 36, 48, 255), width=max(2, R(3)))
    pil.alpha_composite(ov)
    canvas[:] = np.asarray(pil.convert("RGB"))
    if ph.get("tag"):
        _pill(canvas, ph["tag"], W / 2, H * .845, font(26), GOLD + (255,), (44, 32, 30), 26, 9)


def render_end_card(canvas, ec, t):
    pop = ease(t / .35)
    f1, f2 = font(R(72), True), font(R(40))
    pil = Image.fromarray(canvas)
    d = ImageDraw.Draw(pil)
    d.text((W / 2, H * .24), ec.get("title", "WHAT DO YOU DO?"), font=f1, fill=GOLD, anchor="mm", stroke_width=2, stroke_fill=(70, 50, 30))
    for i, (letter, text, col) in enumerate((("A", ec.get("a", "WATCH IT"), GOLD), ("B", ec.get("b", "BURN IT"), (222, 66, 56)))):
        y = H * (.325 + .105 * i) + (1 - pop) * 40
        d.rounded_rectangle([W * .20, y - 36 * S, W * .80, y + 36 * S], radius=18, fill=(250, 248, 244), outline=(44, 36, 48), width=3)
        d.ellipse([W * .23, y - 24 * S, W * .23 + 48 * S, y + 24 * S], fill=col, outline=(44, 36, 48), width=2)
        d.text((W * .23 + 24 * S, y), letter, font=font(R(30)), fill=(255, 255, 255) if letter == "B" else (50, 40, 30), anchor="mm")
        d.text((W * .50 + 20 * S, y), text, font=f2, fill=(44, 36, 48), anchor="mm")
        if i == 0:
            d.text((W / 2, y + 52 * S), "OR", font=font(R(24)), fill=(235, 232, 226), anchor="mm")
    d.text((W / 2, H * .905), ec.get("footer", "COMMENT A OR B · PART 2 NEXT"), font=font(R(27)), fill=(246, 244, 238), anchor="mm", stroke_width=1, stroke_fill=(0, 0, 0))
    canvas[:] = np.asarray(pil)


# ------------------------------------------------------------------ scene render
def render_scene(frame_idx, fps, scene, talk_lookup=None, t_offset=0.0):
    fps = max(1, int(fps))
    dur = max(.1, float(scene.get("duration", 3.0)))
    t = frame_idx / float(fps)
    u = clamp(t / dur)
    ph = scene.get("phone")
    bg = scene.get("bg", "street")
    if ph or scene.get("end_card") and scene.get("bg") == "dark":
        base = get_bg("dark").copy()
    else:
        base = get_bg(bg).copy()
    # camera: push / pull (bg + bust ek saath, bust ko alag scale)
    cam = scene.get("camera", "push")
    z = 1.0 + (0.07 * u if cam == "push" else (0.07 * (1 - u) if cam == "pull" else 0.0))
    if z != 1.0 and not ph:
        piv = (W * .5, H * .72)
        M = np.array([[z, 0, piv[0] - piv[0] * z], [0, z, piv[1] - piv[1] * z]], np.float32)
        base = cv2.warpAffine(base, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if ph:
        render_phone(base, ph, t, dur)
    else:
        b = scene.get("bust")
        if b:
            talk = 0.0
            if talk_lookup is not None and b.get("speaks"):
                try:
                    talk = float(talk_lookup(b["speaks"], t + t_offset))
                except Exception:
                    talk = 0.0
            shift = (0, 0)
            if scene.get("extra") == "coffee":
                pass
            draw_bust(base, b, t, talk, seed=int(b.get("seed", 3)), scale=(1.0 if cam == "none" else 1.0 + .05 * u))
        if scene.get("extra") == "coffee":
            draw_coffee(base, t)
        if scene.get("extra") == "note":
            draw_note(base, t)
    if scene.get("end_card"):
        draw_note(base, 9, final=True)
        render_end_card(base, scene["end_card"], t)
    if scene.get("badge") and t < 2.4:
        _pill(base, scene["badge"], W / 2, H * .052, font(R(24)), GOLD + (255,), (60, 40, 30), 24, 9)
    if scene.get("tag") and not ph:
        _pill(base, scene["tag"], W / 2, H * .845, font(26), GOLD + (255,), (44, 32, 30), 26, 9)
    base = vignette(base, .30, (14, 10, 22)) if not (ph or scene.get("end_card")) else base
    return np.ascontiguousarray(cv2.cvtColor(base, cv2.COLOR_RGB2BGR))
