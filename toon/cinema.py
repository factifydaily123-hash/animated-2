"""toon/cinema.py - Roblox look ka CINEMATIC renderer (sirf cv2 + numpy + PIL, koi nayi dependency nahi).

roblox.render_scene ki jagah render_story.py isi ko chalata hai (rbx scenes). Kya naya hai:
  * Camera rig   : push_in / pull_out / pan / tilt / orbit / handheld / crash_in / punch_out + dutch tilt. Bg, characters aur foreground
                   ALAG speed se hilte hain (parallax) -> asli 3D-jaisa depth.
  * Beats        : awaaz ke lafzon se emotional beats (render_story.py -> plan()) -> har beat par camera kick, brows upar, chromatic split, spark burst, thud.
  * Lighting     : har map ki apni roshniyan (chaand, mashal, crystal, lava), light shafts, ground fog, character halo (talwar ke rang ki), mood grade.
  * Atmosphere   : fireflies / dust / spores / embers / bokeh particles 3 depth layers mein, foreground silhouettes (ghaas, pillar, ped, patthar, stalagmite).
  * Characters   : pop-in spring, weight shift, nazar doosre character ki taraf, muh hilna ('say' wale), status aura (cursed / powered).
  * Look         : bloom, colour grade (cool / warm / neon / ember / toxic), vignette, recap scene = flashback (sepia + grain + letterbox).
CINEMA_LEVEL (env): 3 = sab kuch (default) | 2 = bina bloom/rays/dof/saturation (tez) | 1 = sirf camera + grade + halo (sabse tez).
"""
import math
import os
import random
import re
import traceback

import cv2
import numpy as np

from toon import flat2d as F
from toon import roblox as RB
from toon.flat2d import W, H, S, R, clamp, ease, font, GOLD

LEVEL = int(os.environ.get("CINEMA_LEVEL", "3"))
CX0, CY0 = W * 0.5, H * 0.62                               # camera zoom ka kendra
SW, SH = W // 4, H // 4                                    # light buffer chhote size par (tez), phir ek baar bada
CAMS = ("push_in", "pull_out", "pan_left", "pan_right", "orbit", "handheld", "crash_in", "punch_out", "tilt_up", "tilt_down", "float")
MOODS = ("calm", "tense", "shock", "epic", "sad")


# ============================================================================================ camera
def _eo(x):
    return 1 - (1 - clamp(x)) ** 3


def camera_state(cam, t, dur, beats, seed, shot="mid", shake=False):
    """-> (zoom, pan_x, pan_y, rot_deg). pan W/H ka hissa. zoom baseline 1.06 (pan/rot ke liye jagah)."""
    u = clamp(t / dur)
    e = ease(u)
    z, px, py, rot = 0.06, 0.0, 0.0, 0.0
    if cam == "push_in":
        z += 0.015 + 0.13 * e
    elif cam == "pull_out":
        z += 0.15 - 0.13 * e
    elif cam == "pan_left":
        z += 0.04
        px = 0.05 * (e - 0.5)
    elif cam == "pan_right":
        z += 0.04
        px = -0.05 * (e - 0.5)
    elif cam == "orbit":
        z += 0.05 + 0.05 * e
        px = 0.045 * math.sin((u - 0.5) * math.pi)
        rot = 1.5 * math.sin((u - 0.5) * math.pi)
    elif cam == "handheld":
        z += 0.04 + 0.06 * e
        px = 0.006 * math.sin(t * 5.3 + seed) + 0.004 * math.sin(t * 11.7)
        py = 0.005 * math.sin(t * 6.1 + seed * 2) + 0.003 * math.sin(t * 13.1)
        rot = 0.5 * math.sin(t * 3.7 + seed)
    elif cam == "crash_in":
        z += 0.02 + 0.20 * _eo(t / 0.40) + 0.04 * u
    elif cam == "punch_out":
        z += 0.22 * (1 - _eo(t / 0.55)) + 0.02 + 0.04 * u
    elif cam == "tilt_up":
        z += 0.05
        py = 0.045 * (0.5 - e)
    elif cam == "tilt_down":
        z += 0.05
        py = -0.045 * (0.5 - e)
    else:                                                  # float
        z += 0.03 + 0.02 * math.sin(t * 0.9 + seed)
        px = 0.008 * math.sin(t * 0.8 + seed)
    for b in beats:                                        # beat kick: halka zoom punch + tilt
        dt = t - b
        if dt >= 0:
            k = math.exp(-dt / 0.16)
            z += 0.04 * k
            rot += (1 if int(b * 10) % 2 else -1) * 0.9 * k
    px += 0.0035 * math.sin(t * 1.3 + seed)               # saans leta camera
    py += 0.003 * math.sin(t * 1.7 + seed * 2)
    if shake:
        px += 0.010 * math.sin(t * 47) + 0.006 * math.sin(t * 83)
        py += 0.008 * math.sin(t * 61)
    damp = 0.55 if shot == "close" else (0.8 if shot == "mid" else 1.0)     # close shot mein sar frame se na kate
    return 1 + z * damp, px, py, rot


def _pt(x, y, cam, kz, kp):
    z, px, py, _ = cam
    zz = 1 + (z - 1) * kz
    return CX0 + (x - CX0) * zz + px * kp * W, CY0 + (y - CY0) * zz + py * kp * H, zz


def _bg_matrix(cam):
    z, px, py, _ = cam
    zz = 1 + (z - 1) * 0.8
    return np.float32([[zz, 0, CX0 - CX0 * zz + px * 0.4 * W], [0, zz, CY0 - CY0 * zz + py * 0.4 * H]])


# ============================================================================================ light buffer (additive, chhote size par)
_FS = {}


def _fspr(r):
    s = _FS.get(r)
    if s is None:
        if len(_FS) > 300:
            _FS.clear()
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
        s = np.clip(1 - np.sqrt(xx * xx + yy * yy) / r, 0, 1) ** 2.0
        _FS[r] = s
    return s


class LB:
    """Additive roshni buffer (SW x SH float). add() roshni jodta hai, flush() ek baar bada karke frame par add karta hai."""

    def __init__(self):
        self.b = np.zeros((SH, SW, 3), np.float32)

    def add(self, cx, cy, r, col, gain=1.0):
        if gain <= 0.01:
            return
        r = max(3, int(r / 4))
        cx, cy = int(cx / 4), int(cy / 4)
        spr = _fspr(r)
        x0, y0 = cx - r, cy - r
        xa, ya, xb, yb = max(0, x0), max(0, y0), min(SW, x0 + 2 * r + 1), min(SH, y0 + 2 * r + 1)
        if xb <= xa or yb <= ya:
            return
        s = spr[ya - y0:yb - y0, xa - x0:xb - x0]
        self.b[ya:yb, xa:xb] += s[..., None] * (np.array(col, np.float32) * gain)

    def add_map(self, m, col, gain):
        self.b += m[..., None] * (np.array(col, np.float32) * gain)

    def flush(self, img):
        up = cv2.resize(np.clip(self.b, 0, 255).astype(np.uint8), (W, H), interpolation=cv2.INTER_LINEAR)
        cv2.add(img, up, dst=img)


_LC = {}


def _lspr(r, col):
    k = (r, col)
    s = _LC.get(k)
    if s is None:
        if len(_LC) > 400:
            _LC.clear()
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
        a = np.clip(1 - np.sqrt(xx * xx + yy * yy) / r, 0, 1) ** 2.0
        s = (a[..., None] * np.array(col, np.float32)).astype(np.uint8)
        _LC[k] = s
    return s


def add_light(img, cx, cy, r, col, gain=1.0):
    """Chhoti roshni seedhe frame par (particles, sparks)."""
    if gain <= 0.01:
        return
    r = max(4, int(r) // 3 * 3)
    s = _lspr(r, tuple(int(c) for c in col))
    x0, y0 = int(cx) - r, int(cy) - r
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + 2 * r + 1), min(H, y0 + 2 * r + 1)
    if xb <= xa or yb <= ya:
        return
    sp = s[ya - y0:yb - y0, xa - x0:xb - x0]
    if abs(gain - 1.0) > 0.02:
        sp = cv2.convertScaleAbs(sp, alpha=gain)
    roi = img[ya:yb, xa:xb]
    roi[:] = cv2.add(roi, sp)


def over(img, spr, x0, y0):
    """RGBA sprite ko ROI mein alpha-blend."""
    h, w = spr.shape[:2]
    x0, y0 = int(x0), int(y0)
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if xb <= xa or yb <= ya:
        return
    s = spr[ya - y0:yb - y0, xa - x0:xb - x0]
    a = s[..., 3:4].astype(np.float32) * (1 / 255.0)
    roi = img[ya:yb, xa:xb]
    roi[:] = (roi * (1 - a) + s[..., :3] * a).astype(np.uint8)


# ============================================================================================ map ki roshniyan / fog / rays / grade
# (x, y, radius W ka hissa, rang, flicker, gain) - bg-space (camera parallax ke saath hilti hain)
LIGHTS = {
    "town": [(0.26, 0.12, 0.40, (170, 190, 255), 0.0, 0.55), (0.58, 0.36, 0.34, (176, 90, 255), 0.35, 0.70), (0.2, 0.40, 0.16, (255, 190, 90), 0.30, 0.35), (0.86, 0.41, 0.16, (255, 190, 90), 0.30, 0.35)],
    "arena": [(0.5, 0.50, 0.70, (255, 170, 90), 0.05, 0.50), (0.5, 0.78, 0.45, (255, 150, 60), 0.15, 0.30)],
    "forest": [(0.72, 0.47, 0.55, (255, 190, 110), 0.05, 0.55), (0.3, 0.7, 0.30, (140, 255, 140), 0.1, 0.12)],
    "castle": [(0.5, 0.46, 0.16, (255, 170, 70), 0.40, 0.55), (0.8, 0.10, 0.30, (170, 190, 255), 0.0, 0.45), (0.1, 0.5, 0.18, (255, 160, 70), 0.45, 0.35)],
    "cave": [(0.2, 0.55, 0.26, (90, 220, 255), 0.30, 0.50), (0.8, 0.60, 0.28, (190, 110, 255), 0.30, 0.50), (0.5, 0.40, 0.30, (120, 255, 190), 0.20, 0.25)],
    "lava": [(0.5, 0.80, 0.80, (255, 120, 40), 0.25, 0.65), (0.5, 0.50, 0.55, (255, 140, 50), 0.12, 0.40)],
    "sky": [(0.8, 0.10, 0.60, (255, 240, 200), 0.0, 0.55)],
    "dungeon": [(0.15, 0.30, 0.30, (255, 150, 60), 0.50, 0.65), (0.85, 0.30, 0.30, (255, 150, 60), 0.50, 0.65), (0.5, 0.7, 0.4, (120, 100, 200), 0.1, 0.12)],
}
FOG = {"town": ((90, 70, 140), 0.40), "arena": ((230, 170, 120), 0.18), "forest": ((190, 130, 110), 0.24), "castle": ((70, 70, 110), 0.36),
       "cave": ((30, 80, 90), 0.42), "lava": ((130, 40, 30), 0.38), "sky": ((235, 242, 255), 0.12), "dungeon": ((60, 54, 80), 0.36)}
RAYS = {"town": ((0.26, 0.12), (170, 190, 255)), "castle": ((0.8, 0.10), (170, 190, 255)), "forest": ((0.72, 0.30), (255, 200, 130)),
        "cave": ((0.5, -0.05), (120, 230, 255)), "sky": ((0.8, 0.05), (255, 245, 210)), "arena": ((0.5, -0.05), (255, 200, 130)), "dungeon": ((0.85, 0.2), (255, 170, 90))}
PARTS = {"town": ("firefly", (255, 230, 140)), "forest": ("firefly", (255, 235, 150)), "castle": ("dust", (255, 210, 150)), "cave": ("spore", (120, 230, 255)),
         "lava": ("ember", (255, 140, 50)), "sky": ("sparkle", (255, 255, 230)), "dungeon": ("dust", (255, 200, 140)), "arena": ("dust", (255, 220, 170))}
GRADE_BG = {"town": "cool", "arena": "warm", "forest": "warm", "castle": "cool", "cave": "neon", "lava": "ember", "sky": "warm", "dungeon": "cool"}
GRADES = {   # lift RGB (0-255), gain RGB, gamma
    "neutral": ((0, 0, 0), (1, 1, 1), 1.0), "cool": ((-2, 2, 10), (0.95, 1.0, 1.08), 1.0), "warm": ((6, 2, -4), (1.08, 1.0, 0.92), 1.0),
    "neon": ((6, -2, 10), (1.06, 0.96, 1.10), 0.97), "ember": ((8, 0, -6), (1.10, 0.95, 0.85), 1.02), "toxic": ((-4, 6, -2), (0.95, 1.08, 0.95), 1.0),
    "recap": ((14, 6, -10), (1.10, 0.98, 0.78), 1.05),
}
MOOD = {   # vignette, saturation, gamma, bloom, fog
    "calm": (0.30, 1.00, 1.00, 0.35, 1.0), "tense": (0.50, 0.86, 1.10, 0.30, 1.4), "shock": (0.42, 1.05, 1.00, 0.50, 1.0),
    "epic": (0.34, 1.12, 0.92, 0.70, 0.8), "sad": (0.46, 0.68, 1.06, 0.25, 1.2),
}
_LUT, _VG, _TEX, _RAYM, _FGC = {}, {}, {}, {}, {}


def _lut(grade, mood):
    key = (grade, mood)
    if key not in _LUT:
        lift, gain, gam = GRADES.get(grade, GRADES["neutral"])
        mg = MOOD.get(mood, MOOD["calm"])[2]
        x = np.arange(256) / 255.0
        out = np.zeros((256, 1, 3), np.uint8)
        for c in range(3):
            v = np.clip(x ** (gam * mg) * gain[c] + lift[c] / 255.0, 0, 1)
            v = v * 0.78 + (v * v * (3 - 2 * v)) * 0.22          # halka S-curve (cinematic contrast)
            out[:, 0, c] = (v * 255).astype(np.uint8)
        _LUT[key] = out
    return _LUT[key]


def _sat(img, k):
    g = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
    return cv2.addWeighted(img, k, g, 1 - k, 0)


def _vig(strength):
    k = round(strength, 2)
    if k not in _VG:
        yy, xx = np.mgrid[0:SH, 0:SW].astype(np.float32)
        d = np.sqrt(((xx / SW - 0.5) / 0.72) ** 2 + ((yy / SH - 0.46) / 0.70) ** 2)
        a = np.clip(np.clip(d - 0.55, 0, 1) ** 1.5 * k * 1.9, 0, k)
        m = cv2.resize((255 * (1 - a)).astype(np.uint8), (W, H), interpolation=cv2.INTER_LINEAR)
        _VG[k] = cv2.merge([m, m, m])
    return _VG[k]


def _bloom(img, gain, thr=168):
    sm = cv2.resize(img, (W // 6, H // 6), interpolation=cv2.INTER_AREA)
    sm = cv2.subtract(sm, np.full_like(sm, thr))
    sm = cv2.convertScaleAbs(sm, alpha=3.2)
    sm = cv2.GaussianBlur(sm, (0, 0), 5)
    up = cv2.resize(sm, (W, H), interpolation=cv2.INTER_LINEAR)
    cv2.add(img, cv2.convertScaleAbs(up, alpha=gain), dst=img)


def _dof(img, sigma):
    """Peeche ka bg halka dhundhla (shallow focus) - aadhe size par blur (tez)."""
    sm = cv2.resize(img, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
    sm = cv2.GaussianBlur(sm, (0, 0), sigma)
    return cv2.resize(sm, (W, H), interpolation=cv2.INTER_LINEAR)


def _tex(seed):
    if seed not in _TEX:
        rs = np.random.RandomState(seed)
        a = cv2.resize(rs.rand(SH // 7 + 2, SW // 7 + 2).astype(np.float32), (SW, SH), interpolation=cv2.INTER_CUBIC)
        a = cv2.GaussianBlur(a, (0, 0), 5)
        a = (a - a.min()) / max(1e-6, a.max() - a.min())
        _TEX[seed] = a ** 1.6
    return _TEX[seed]


def _band():
    if "band" not in _TEX:
        y = np.linspace(0, 1, SH, dtype=np.float32)
        _TEX["band"] = np.repeat(np.exp(-((y - 0.62) / 0.13) ** 2)[:, None], SW, axis=1)
    return _TEX["band"]


def _ray_mask(bg):
    if bg not in _RAYM:
        (ox, oy), _ = RAYS[bg]
        m = np.zeros((SH, SW), np.float32)
        r = random.Random(sum(map(ord, bg)))
        for k in range(6):
            a = math.radians(r.uniform(58, 122)) if oy < 0.2 else math.radians(r.uniform(35, 145))
            wdt = math.radians(r.uniform(2.0, 5.0))
            L = SH * 1.6
            p0 = (ox * SW, oy * SH)
            pts = np.int32([p0, (p0[0] + math.cos(a - wdt) * L, p0[1] + math.sin(a - wdt) * L), (p0[0] + math.cos(a + wdt) * L, p0[1] + math.sin(a + wdt) * L)])
            cv2.fillConvexPoly(m, pts, r.uniform(0.5, 1.0))
        m = cv2.GaussianBlur(m, (0, 0), 3)
        yy = np.linspace(1.0, 0.0, SH, dtype=np.float32)[:, None]
        _RAYM[bg] = m * (0.35 + 0.65 * yy)                        # neeche jaate hue halki
    return _RAYM[bg]


# ============================================================================================ foreground silhouettes
def _cv(w, h):
    return np.zeros((h, w, 4), np.uint8)


def _grass(w, h, col, seed):
    c, r, x = _cv(w, h), random.Random(seed), 0.0
    while x < w:
        bh, bw = r.uniform(0.3, 1.0) * h, r.uniform(10, 22) * S
        lean = r.uniform(-0.7, 0.7) * bw
        cv2.fillPoly(c, [np.int32([(x, h), (x + bw, h), (x + bw / 2 + lean, h - bh)])], col + (255,), cv2.LINE_AA)
        x += bw * r.uniform(0.35, 0.7)
    return c


def _rocks(w, h, col, seed, rim=None):
    c, r, x = _cv(w, h), random.Random(seed), -20.0
    while x < w:
        rw, rh = r.uniform(80, 220) * S, r.uniform(0.35, 1.0) * h
        pts = np.int32([(x, h), (x + rw * 0.1, h - rh * 0.6), (x + rw * 0.35, h - rh), (x + rw * 0.7, h - rh * 0.8), (x + rw, h)])
        cv2.fillPoly(c, [pts], col + (255,), cv2.LINE_AA)
        if rim:
            cv2.polylines(c, [pts[1:4]], False, rim + (255,), max(2, int(4 * S)), cv2.LINE_AA)
        x += rw * r.uniform(0.5, 0.9)
    return c


def _spikes(w, h, col, seed, top=False):
    c, r, x = _cv(w, h), random.Random(seed), 0.0
    while x < w:
        sw, sh = r.uniform(40, 110) * S, r.uniform(0.3, 1.0) * h
        y0, y1 = (0, sh) if top else (h, h - sh)
        cv2.fillPoly(c, [np.int32([(x, y0), (x + sw, y0), (x + sw * 0.5, y1)])], col + (255,), cv2.LINE_AA)
        x += sw * r.uniform(0.5, 0.95)
    return c


def _pillar(w, h, col):
    c = _cv(w, h)
    cv2.fillPoly(c, [np.int32([(w * 0.12, h), (w * 0.2, 0), (w * 0.8, 0), (w * 0.88, h)])], col + (255,), cv2.LINE_AA)
    cv2.rectangle(c, (0, 0), (w, int(h * 0.05)), col + (255,), -1)
    return c


def _tree(w, h, col):
    c = _cv(w, h)
    cv2.fillPoly(c, [np.int32([(w * 0.30, h), (w * 0.40, h * 0.3), (w * 0.62, h * 0.3), (w * 0.78, h)])], col + (255,), cv2.LINE_AA)
    for (x0, y0, x1, y1) in ((0.5, 0.45, 0.05, 0.28), (0.5, 0.38, 0.98, 0.2), (0.5, 0.3, 0.3, 0.08)):
        cv2.line(c, (int(w * x0), int(h * y0)), (int(w * x1), int(h * y1)), col + (255,), max(6, int(26 * S)), cv2.LINE_AA)
    return c


def _lamp(w, h, col):
    c = _cv(w, h)
    cv2.rectangle(c, (int(w * 0.46), int(h * 0.12)), (int(w * 0.54), h), col + (255,), -1)
    cv2.rectangle(c, (int(w * 0.30), int(h * 0.02)), (int(w * 0.70), int(h * 0.14)), col + (255,), -1)
    cv2.rectangle(c, (int(w * 0.36), int(h * 0.04)), (int(w * 0.64), int(h * 0.12)), (255, 214, 120, 255), -1)
    return c


def _clouds(w, h):
    c, r = _cv(w, h), random.Random(3)
    for _ in range(9):
        cv2.ellipse(c, (int(r.uniform(0, w)), int(h * r.uniform(0.6, 1.0))), (int(r.uniform(90, 200) * S), int(r.uniform(40, 80) * S)), 0, 0, 360, (255, 255, 255, 200), -1, cv2.LINE_AA)
    return cv2.GaussianBlur(c, (0, 0), 4 * S)


FGCOL = {"town": (10, 8, 26), "arena": (22, 12, 12), "forest": (6, 22, 12), "castle": (10, 10, 20), "cave": (6, 16, 24), "lava": (20, 6, 6), "dungeon": (10, 8, 16)}


def _fg(bg):
    """-> [(sprite RGBA, x-kendra W ka hissa, anchor 'b'/'t', y-hissa, light(x,y,rang) ya None)] (cache)."""
    if bg in _FGC:
        return _FGC[bg]
    col, k, out = FGCOL.get(bg, (10, 10, 18)), sum(map(ord, bg)), []
    if bg == "town":
        out = [(_grass(W, int(H * 0.15), col, k), 0.5, "b", 1.0, None), (_lamp(int(W * 0.12), int(H * 0.62), col), 0.07, "b", 1.0, (0.5, 0.06, (255, 200, 110)))]
    elif bg == "forest":
        out = [(_tree(int(W * 0.30), int(H * 0.95), col), 0.06, "b", 1.04, None), (_tree(int(W * 0.26), int(H * 0.85), col), 0.97, "b", 1.04, None), (_grass(W, int(H * 0.13), col, k), 0.5, "b", 1.0, None)]
    elif bg in ("arena", "dungeon"):
        out = [(_pillar(int(W * 0.13), int(H * 0.80), col), 0.03, "b", 1.02, None), (_pillar(int(W * 0.13), int(H * 0.80), col), 0.97, "b", 1.02, None)]
    elif bg == "castle":
        out = [(_pillar(int(W * 0.13), int(H * 0.80), col), 0.03, "b", 1.02, None), (_lamp(int(W * 0.10), int(H * 0.55), col), 0.95, "b", 1.0, (0.5, 0.06, (255, 160, 70))), (_rocks(W, int(H * 0.10), col, k), 0.5, "b", 1.0, None)]
    elif bg == "cave":
        out = [(_spikes(W, int(H * 0.16), col, k), 0.5, "b", 1.0, None), (_spikes(W, int(H * 0.14), col, k + 1, True), 0.5, "t", 0.0, None)]
    elif bg == "lava":
        out = [(_rocks(W, int(H * 0.15), col, k, rim=(255, 120, 40)), 0.5, "b", 1.0, None)]
    elif bg == "sky":
        out = [(_clouds(W, int(H * 0.16)), 0.5, "b", 1.02, None)]
    _FGC[bg] = out
    return out


def _draw_fg(img, bg, cam, t, lb):
    for spr, xf, anc, yf, lamp in _fg(bg):
        x, y, zz = _pt(W * xf, H * yf, cam, 1.5, 1.8)
        h0, w0 = spr.shape[:2]
        sw, sh = max(4, int(w0 * zz)), max(4, int(h0 * zz))
        s2 = cv2.resize(spr, (sw, sh), interpolation=cv2.INTER_LINEAR) if abs(zz - 1) > 0.004 else spr
        y0 = y - sh if anc == "b" else y
        over(img, s2, x - sw / 2, y0)
        if lamp is not None:                               # lamp / mashal ki roshni
            lx, ly, lc = lamp
            fl = 0.8 + 0.2 * math.sin(t * 13 + xf * 9) + 0.1 * math.sin(t * 7.3)
            lb.add(x - sw / 2 + sw * lx, y0 + sh * ly, 0.20 * W * zz, lc, 0.55 * fl)


# ============================================================================================ particles
def _particles(img, kind, col, t, cam, seed, n=30):
    r = random.Random(seed)
    z, px, py, _ = cam
    for i in range(n):
        depth = r.choice((0.5, 1.0, 1.7))
        x0, y0, sp, ph = r.random(), r.random(), r.uniform(0.02, 0.09), r.uniform(0, 6.28)
        g = 0.55
        rad = (3 + 5 * depth * r.random()) * S
        if kind == "ember":
            x, y = x0 + math.sin(t * 1.1 + ph) * 0.03, (y0 - sp * 1.9 * t) % 1.0
            g = 0.9
        elif kind == "snow":
            x, y = x0 + math.sin(t * 0.8 + ph) * 0.04, (y0 + sp * 1.3 * t) % 1.0
            g = 0.8
        elif kind == "firefly":
            x, y = x0 + math.sin(t * 0.5 + ph) * 0.06, 0.35 + y0 * 0.5 + math.cos(t * 0.4 + ph) * 0.04
            g = 0.15 + 0.85 * max(0.0, math.sin(t * 2.6 + ph)) ** 2
        elif kind == "spore":
            x, y = x0 + math.sin(t * 0.6 + ph) * 0.03, (y0 - sp * 0.5 * t) % 1.0
            g = 0.35 + 0.35 * math.sin(t * 2 + ph)
        elif kind == "sparkle":
            x, y = x0, y0 * 0.7
            g = max(0.0, math.sin(t * 3 + ph)) ** 3
        elif kind == "bokeh":
            x, y = x0 + math.sin(t * 0.3 + ph) * 0.05, (y0 - sp * 0.4 * t) % 1.0
            rad *= 2.0
            g = 0.22
        else:                                              # dust
            x, y = (x0 + sp * 0.5 * t) % 1.0, (y0 + math.sin(t * 0.4 + ph) * 0.03 - sp * 0.2 * t) % 1.0
            g = 0.22 + 0.2 * math.sin(t * 1.5 + ph)
        if depth > 1.2:
            rad *= 1.9                                     # paas ke bokeh: bade + halke
            g *= 0.45
        zz = 1 + (z - 1) * (0.6 + 0.5 * depth)
        sx = CX0 + (x * W - CX0) * zz + px * W * (0.5 + 0.6 * depth)
        sy = CY0 + (y * H - CY0) * zz + py * H * (0.5 + 0.6 * depth)
        add_light(img, sx, sy, rad * zz, col, g)


def _burst(img, lb, cx, cy, k, col):
    """Beat par ring + spark lines (k: 1 -> 0)."""
    rr = (1 - k) * W * 0.30 + 20 * S
    cv2.circle(img, (int(cx), int(cy)), int(rr), tuple(min(255, int(c * 0.6 + 100)) for c in col), max(1, int(14 * k * S)), cv2.LINE_AA)
    for i in range(12):
        a = i * math.pi / 6 + 0.3
        r0, r1 = rr * 0.8, rr * (1.0 + 0.5 * (1 - k))
        cv2.line(img, (int(cx + math.cos(a) * r0), int(cy + math.sin(a) * r0)), (int(cx + math.cos(a) * r1), int(cy + math.sin(a) * r1)), (255, 245, 210), max(1, int(5 * k * S)), cv2.LINE_AA)
    lb.add(cx, cy, W * 0.5, col, 0.45 * k)


# ============================================================================================ mood / camera / transition / beats planning
def auto_mood(scene):
    if scene.get("end_card"):
        return "calm"
    ex = {c.get("expr") for c in (scene.get("chars") or []) if isinstance(c, dict)}
    fx = scene.get("fx")
    if fx in ("boom", "lightning") or "shock" in ex:
        return "shock"
    if "sad" in ex or "cry" in ex:
        return "sad"
    if "angry" in ex or "worry" in ex or scene.get("bg") in ("cave", "dungeon") or str(scene.get("bg", "")).startswith("color:"):
        return "tense"
    if fx == "sparkle" or scene.get("pop"):
        return "epic"
    return "calm"


def pick_camera(s, i, prev):
    if s.get("end_card"):
        return "float"
    if s.get("cam") in CAMS:                               # Gemini ne khud chuna
        return s["cam"]
    if i == 0:
        return "punch_out"
    acts = {c.get("action") for c in (s.get("chars") or []) if isinstance(c, dict)}
    if s.get("fx") in ("shake", "boom"):
        return "handheld"
    if s.get("fx") == "lightning":
        return "crash_in"
    if acts & {"run", "swing", "fall", "jump"}:
        return "handheld"
    pool = {"close": ["push_in", "orbit", "crash_in", "push_in"], "mid": ["orbit", "pan_right", "push_in", "pan_left", "tilt_up"],
            "far": ["pull_out", "pan_left", "pan_right", "tilt_down", "pull_out"]}.get(s.get("shot", "mid"), ["push_in"])
    c = pool[(i * 3 + len(str(s.get("narration", "")))) % len(pool)]
    return pool[(pool.index(c) + 1) % len(pool)] if c == prev else c


IMPACT = {"then", "suddenly", "but", "except", "now", "wait", "boom", "gone", "run", "look", "nobody", "silence", "knock", "stop", "no", "never", "alone",
          "behind", "scream", "crack", "shakes", "wrong", "name", "sword", "boss", "door", "dark", "hum", "hums", "glows", "freeze", "frozen"}


def beats_from(words, dur):
    """Awaaz ke lafzon se emotional beats (scene-local second): impact lafz, chhote 'punchy' jumle ka shuru, '!'/'?' par aakhri lafz. Max 3, kam se kam 0.45s ka fasla."""
    sents, cur = [], []
    for w, a, b in words:
        cur.append((w, a, b))
        if re.search(r"[.!?]$", str(w).strip()):
            sents.append(cur)
            cur = []
    if cur:
        sents.append(cur)
    cand = []
    for si, st in enumerate(sents):
        for k, (w, a, b) in enumerate(st):
            lw = re.sub(r"[^a-z]", "", str(w).lower())
            if lw in IMPACT and a > 0.25:
                cand.append(a)
        if si > 0 and len(st) <= 3 and st[0][1] > 0.25:
            cand.append(st[0][1])
    if words and re.search(r"[!?]$", str(words[-1][0]).strip()):
        cand.append(max(0.3, words[-1][1]))
    out = []
    for b in sorted(cand):
        if b < dur - 0.15 and (not out or b - out[-1] >= 0.45):
            out.append(round(b, 2))
    return out[:3]


def plan(scenes, infos, theme=None):
    """Har scene ke liye camera, mood, beats, transition, theme tay karo (awaaz ki timing ke hisaab se)."""
    prev_cam, prev_bg = None, None
    for i, (s, nf) in enumerate(zip(scenes, infos)):
        words = [(w, a, b) for ln in nf.get("lines", []) for (w, a, b) in ln.get("words", [])]
        s["theme"] = theme or s.get("theme") or {}
        if s.get("mood") not in MOODS:
            s["mood"] = auto_mood(s)
        if not s.get("end_card"):
            s["beats"] = beats_from(words, nf.get("hold", 3.0)) if words else []
        s["cam"] = pick_camera(s, i, prev_cam)
        prev_cam = s["cam"]
        bg = s.get("bg")
        if i == 0 or s.get("recap"):
            tr = "cut"
        elif s.get("end_card"):
            tr = "dip"
        elif prev_bg and bg != prev_bg:
            tr = "whip"
        elif s.get("fx") in ("boom", "flash", "lightning"):
            tr = "flash"
        elif s["mood"] == "shock":
            tr = "punch"
        else:
            tr = "cut" if i % 2 else "punch"
        s["trans"], s["trans_dir"] = tr, 1 if i % 2 else -1
        prev_bg = bg
    return scenes


def sfx_events(scenes, infos):
    ev = []
    for s, nf in zip(scenes, infos):
        if s.get("trans") in ("whip", "punch", "flash"):
            ev.append((nf["start"] + 0.02, "whoosh", 0.20))
        if s.get("beats") and s.get("mood") in ("tense", "shock", "epic"):
            ev.append((nf["start"] + s["beats"][0], "thud", 0.45))
    return ev


# ============================================================================================ render
def _vec(col):
    return tuple(int(c) for c in col)


def render_scene(frame_idx, fps, scene, talk_lookup=None, t_offset=0.0):
    try:
        return _render(frame_idx, fps, scene, talk_lookup, t_offset)
    except Exception:
        if not getattr(render_scene, "_warned", False):
            render_scene._warned = True
            traceback.print_exc()
            print("[cinema] error -> roblox.render_scene fallback", flush=True)
        return RB.render_scene(frame_idx, fps, scene, talk_lookup, t_offset)


def _render(frame_idx, fps, scene, talk_lookup, t_offset):
    fps = max(1, int(fps))
    dur = max(0.1, float(scene.get("duration", 3.0)))
    t = frame_idx / float(fps) + t_offset
    u = clamp(t / dur)
    bg = scene.get("bg", "town")
    theme = scene.get("theme") or {}
    recap = bool(scene.get("recap"))
    mood = "sad" if recap else (scene.get("mood") if scene.get("mood") in MOODS else auto_mood(scene))
    vig_s, sat_k, _g, bloom_k, fog_k = MOOD[mood]
    grade = "recap" if recap else (theme.get("grade") or GRADE_BG.get(bg, "cool"))
    beats = [float(b) for b in (scene.get("beats") or [])]
    bk = max([math.exp(-(t - b) / 0.18) for b in beats if t >= b] or [0.0])        # beat ka asar (1 -> 0)
    fx = scene.get("fx")
    shot = scene.get("shot", "mid")
    cam = camera_state(scene.get("cam") or "float", t, dur, beats, sum(map(ord, bg)) % 7, shot, shake=(fx == "shake" or scene.get("camera_move") == "closeup_shake"))
    # ---- 1. background (parallax: sab se dheema)
    base = cv2.warpAffine(RB.make_bg(bg), _bg_matrix(cam), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if LEVEL >= 3 and shot in ("close", "mid") and not bg.startswith("color:"):
        base = _dof(base, 3.2 if shot == "close" else 1.6)
    gcol = RB.GLOW.get(theme.get("glow"), RB.GLOW["gold"])
    # ---- 2. roshni (bg ki, rays, fog, character halo) - characters se PEHLE taake peeche se aaye
    lb = LB()
    bz, bpx, bpy = 1 + (cam[0] - 1) * 0.8, cam[1] * 0.4, cam[2] * 0.4
    for k, (lx, ly, lr, lc, fl, lg) in enumerate(LIGHTS.get(bg, [(0.5, 0.45, 0.7, tuple(min(255, int(c * 1.5)) for c in RB.COLORS.get(bg.split(":")[-1], RB.COLORS["slate"])[0]), 0.15, 0.45)])):
        flick = 1.0 + fl * (0.5 * math.sin(t * 13 + k * 3) + 0.5 * math.sin(t * 7.3 + k))
        x = CX0 + (lx * W - CX0) * bz + bpx * W
        y = CY0 + (ly * H - CY0) * bz + bpy * H
        lb.add(x, y, lr * W * bz, lc, lg * flick * (0.9 + 0.3 * bk))
    if LEVEL >= 2 and bg in FOG:
        fc, fs = FOG[bg]
        sh = int(t * 6 + cam[1] * W * 0.1)
        tex = _tex(11) * 0.6 + np.roll(_tex(23), -int(t * 4) + sh, axis=1) * 0.4
        lb.add_map(np.roll(tex, int(t * 3), axis=1) * _band(), fc, fs * fog_k * (1.2 if theme.get("grade") == "toxic" else 1.0))
    if LEVEL >= 3 and bg in RAYS:
        (rx, ry), rc = RAYS[bg]
        Ms = _bg_matrix(cam)
        Ms[:, 2] /= 4.0
        m = cv2.warpAffine(_ray_mask(bg), Ms, (SW, SH), borderMode=cv2.BORDER_CONSTANT)
        lb.add_map(m, rc, (0.20 + 0.06 * math.sin(t * 0.8)) * (1.4 if mood == "epic" else 1.0))
    # ---- 3. characters ka layout (camera ke saath) + halo
    chars = [c for c in (scene.get("chars") or []) if isinstance(c, dict)]
    n = min(len(chars), 4)
    xs = RB.DEFAULT_X.get(n, [0.0])
    hfrac = RB.SHOT.get(shot, 0.40) * (0.85 if n >= 3 else 1.0)
    order = sorted(range(n), key=lambda i: float(chars[i].get("z", 0.5)))
    lay = {}
    for i in range(n):
        c = chars[i]
        zc = clamp(float(c.get("z", 0.5)))
        x = float(c.get("x", xs[i] if i < len(xs) else 0.0))
        hh = H * hfrac * (0.78 + 0.34 * zc)
        fy = H * (0.585 + 0.10 * zc) if shot != "close" else H * 0.80
        cx = W * (0.5 + x * 0.36)
        act = c.get("action") if c.get("action") in RB.ACTIONS else "idle"
        if act in ("walk", "run") and c.get("move"):
            cx += (u - 0.5) * W * 0.3 * float(c["move"])
        seed = i * 1.7
        cx += math.sin(t * 0.9 + seed) * hh * 0.006                       # weight shift
        age = t - 0.05 * i
        spring = 1 - 0.14 * math.exp(-7 * max(age, 0)) * math.cos(15 * max(age, 0)) if age >= 0 else 0.86      # pop-in spring
        spring += 0.025 * bk
        cx, fy, zz = _pt(cx, fy, cam, 1.0, 1.0)
        lay[i] = (cx, fy, hh * zz * spring, act, seed)
        st = c.get("status")
        col = RB.GLOW.get(c.get("glow"), gcol) if c.get("prop") not in (None, "none") else gcol
        if LEVEL >= 1:
            lb.add(cx, fy - lay[i][2] * 0.5, lay[i][2] * 0.80, col, 0.30 if c.get("prop") not in (None, "none") else 0.13)
            if st == "cursed":
                lb.add(cx, fy - lay[i][2] * 0.5, lay[i][2] * 1.15, (150, 60, 220), 0.55 * (0.8 + 0.2 * math.sin(t * 4)))
            elif st == "powered":
                lb.add(cx, fy - lay[i][2] * 0.5, lay[i][2] * 1.10, (255, 200, 80), 0.60 * (0.8 + 0.2 * math.sin(t * 5)))
    lb.flush(base)
    # ---- 4. particles (door wale) + fx
    kind, pcol = PARTS.get(bg, ("bokeh", gcol))
    if fx in ("embers", "snow"):
        kind, pcol = fx, ((255, 150, 60) if fx == "embers" else (255, 255, 255))
    if LEVEL >= 2:
        _particles(base, kind, pcol, t, cam, 5 + sum(map(ord, bg)) % 13, n=26 if LEVEL >= 3 else 14)
    if fx == "lightning":
        RB._lightning(base, t, 3)
    # ---- 5. characters
    tops = {}
    for i in order:
        c = chars[i]
        cx, fy, hh, act, seed = lay[i]
        others = [lay[j][0] for j in lay if j != i]
        look = clamp((others[0] - cx) / (0.3 * W), -1, 1) if others else 0.0
        talk = (0.5 + 0.5 * math.sin(t * 16 + seed)) if (c.get("say") and t < 1.5) else 0.0
        RB.CTX.update(age=t, talk=talk, look=look, beat=bk, status=c.get("status"))
        tops[i] = RB.draw_avatar(base, cx, fy, hh, c.get("who", "hero"), t + i * 0.37, act, c.get("expr", "smile"), -1 if int(c.get("face", 1)) < 0 else 1,
                                 c.get("prop") if c.get("prop") in RB.PROPS else "none", c.get("glow", "gold"), seed)
        if fx == "sparkle" or c.get("sparkle"):
            RB._sparkles(base, cx, fy - hh * 0.55, t, RB.GLOW.get(c.get("glow", "gold"), RB.GLOW["gold"]), hh * 0.5)
        if c.get("status") == "powered" and LEVEL >= 2:
            for k in range(8):                              # upar uthte sparks
                add_light(base, cx + hh * 0.35 * math.sin(t * 2 + k * 2.1), fy - ((t * 0.45 + k * 0.125) % 1.0) * hh * 1.1, 7 * S, (255, 210, 90), 1.2)
    RB.CTX.update(age=9.0, talk=0.0, look=0.0, beat=0.0, status=None)
    for i in order:
        if chars[i].get("say"):
            tx, ty = tops[i]
            RB._bubble(base, min(max(tx, W * 0.22), W * 0.78), max(ty, H * 0.12), str(chars[i]["say"])[:22], R(34))
    # ---- 6. foreground (sab se tez parallax) + paas ke bokeh + beat burst
    lb2 = LB()
    if LEVEL >= 2:
        _draw_fg(base, bg, cam, t, lb2)
        _particles(base, "bokeh" if kind not in ("ember", "snow") else kind, pcol, t, cam, 77, n=6)
    if bk > 0.12 and lay:
        i0 = order[-1]
        _burst(base, lb2, lay[i0][0], lay[i0][1] - lay[i0][2] * 0.6, bk, gcol)
    lb2.flush(base)
    if fx == "boom" and 0 <= t < 0.7:
        k = ease(t / 0.7)
        cv2.circle(base, (int(W * 0.5), int(H * 0.55)), int(k * W * 0.7), (255, 230, 160), max(2, int(26 * (1 - k) * S)), cv2.LINE_AA)
    if fx == "flash" and t < 0.35:
        base = cv2.addWeighted(base, 1 - 0.7 * (1 - t / 0.35), np.full_like(base, 255), 0.7 * (1 - t / 0.35), 0)
    # ---- 7. look: bloom -> grade -> saturation -> vignette -> chroma -> dutch tilt
    if LEVEL >= 3 and bloom_k > 0:
        _bloom(base, bloom_k * (1 + 0.5 * bk))
    base = cv2.LUT(base, _lut(grade, mood))
    if LEVEL >= 3 and abs(sat_k - 1) > 0.03:
        base = _sat(base, sat_k)
    cv2.multiply(base, _vig(min(0.75, vig_s + (0.12 if recap else 0.0))), dst=base, scale=1 / 255.0)
    if bk > 0.15:                                           # beat par chromatic split
        sft = max(1, int(9 * S * bk))
        base[..., 0] = np.roll(base[..., 0], sft, axis=1)
        base[..., 2] = np.roll(base[..., 2], -sft, axis=1)
    if recap:                                               # flashback: grain + letterbox
        g = cv2.resize(np.random.randint(0, 40, (H // 3, W // 3), np.uint8), (W, H), interpolation=cv2.INTER_NEAREST)
        base = cv2.add(base, cv2.merge([g, g, g]) // 2)
        bar = int(H * 0.07 * ease(t / 0.4))
        base[:bar] = 0
        base[H - bar:] = 0
    rot = cam[3]
    if abs(rot) > 0.04:
        base = cv2.warpAffine(base, cv2.getRotationMatrix2D((W / 2, H / 2), rot, 1 + abs(rot) * 0.02), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    # ---- 8. UI (grade ke baad: text saaf rahe)
    if scene.get("title") and t > 0.15:
        RB._title(base, str(scene["title"]).upper()[:22], t - 0.15)
    if scene.get("pop"):
        F._pill(base, str(scene["pop"]).upper()[:30], W / 2, H * 0.115, font(R(30)), (40, 24, 70, 235), (255, 214, 90), R(26), R(12), alpha=clamp(t / 0.25))
    if scene.get("end_card"):
        base = (base * 0.35).astype(np.uint8)
        F.render_end_card(base, scene["end_card"], t)
    if scene.get("badge") and t >= 0.6:
        F._pill(base, scene["badge"], W / 2, H * 0.052, font(R(24)), GOLD + (255,), (60, 40, 30), 24, 9, alpha=clamp((t - 0.6) / 0.25))
    if scene.get("tag"):
        F._pill(base, scene["tag"], W / 2, H * 0.845, font(R(26)), GOLD + (255,), (44, 32, 30), R(26), R(9))
    return np.ascontiguousarray(cv2.cvtColor(base, cv2.COLOR_RGB2BGR))
