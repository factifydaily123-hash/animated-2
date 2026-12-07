"""toon/roblox.py - 'Roblox story' look: blocky avatars (R6 jaisa: cube head, box torso/arms/legs, smiley face), pseudo-3D boxes
(top + side faces), perspective baseplate + neon/gold path, glowing swords, night/day skies, chat bubbles, rarity popups.
Sirf code se draw hota hai, isliye har part mein characters aur maps bilkul same dikhte hain.

API (flat2d jaisa):  render_scene(frame_idx, fps, scene, talk_lookup=None) -> BGR uint8 (H, W, 3)

scene fields (sab optional):
  bg     : town | arena | forest | castle | cave | lava | sky | dungeon | color:<name>
  chars  : [dict(who=, x=-1..1, z=0..1 (0 door, 1 paas), action=idle|walk|run|point|raise|swing|jump|scared|fall|wave|cast|sit,
                 expr=smile|worry|shock|sad|angry|cry|smirk, face=1|-1, prop=sword|staff|shield|none, glow=gold|purple|red|blue|green|cyan, say='text')]
  shot   : close | mid | far            (avatar ka size)
  fx     : sparkle | shake | flash | boom | embers | lightning | snow
  pop    : 'LEGENDARY SWORD UNLOCKED'  (upar rarity banner)      title: 'LEVEL UP' (beech mein bada glow text)
  badge, tag, end_card, camera (push|pull|pan|none)
"""
import math
import os
import random

import cv2
import numpy as np
from PIL import Image, ImageDraw

from toon import flat2d as F
from toon.flat2d import W, H, S, P, R, font, lerp, clamp, ease, mix, vgrad, radial, vignette, rrect, circ, ell, poly, GOLD

HORIZON = 0.50                                         # horizon (H ka hissa)
LINE = (20, 18, 28)

GLOW = {"gold": (255, 200, 70), "purple": (176, 90, 255), "red": (255, 70, 70), "blue": (80, 150, 255), "green": (90, 235, 130),
        "cyan": (70, 230, 255), "white": (255, 255, 255), "pink": (255, 120, 200)}
SKINS = {"yellow": (247, 205, 60), "tan": (226, 170, 120), "pale": (240, 205, 180), "brown": (160, 108, 76), "grey": (170, 176, 188), "green": (120, 190, 110)}
WHO = {   # shirt, pants, skin, hair, hair style, hat, extra
    "hero": dict(shirt=(60, 120, 230), pants=(52, 56, 70), skin="yellow", hair=(96, 62, 40), style="block", hat=None, cape=None),
    "noob": dict(shirt=(50, 130, 230), pants=(90, 170, 70), skin="yellow", hair=None, style="none", hat=None, cape=None),
    "knight": dict(shirt=(150, 160, 175), pants=(100, 108, 122), skin="tan", hair=None, style="none", hat="helmet", cape=(150, 30, 40)),
    "mage": dict(shirt=(110, 60, 170), pants=(70, 40, 110), skin="pale", hair=(230, 230, 236), style="long", hat="wizard", cape=None),
    "redhead": dict(shirt=(110, 22, 34), pants=(40, 20, 28), skin="pale", hair=(205, 30, 38), style="long", hat=None, cape=None),
    "rogue": dict(shirt=(36, 36, 46), pants=(28, 28, 36), skin="tan", hair=None, style="none", hat="hood", cape=None),
    "king": dict(shirt=(190, 40, 56), pants=(240, 230, 210), skin="tan", hair=(90, 60, 40), style="block", hat="crown", cape=(190, 40, 56)),
    "girl": dict(shirt=(238, 120, 176), pants=(90, 90, 160), skin="pale", hair=(255, 160, 200), style="long", hat=None, cape=None),
    "guard": dict(shirt=(60, 90, 70), pants=(50, 60, 54), skin="brown", hair=None, style="none", hat="helmet", cape=None),
    "ghost": dict(shirt=(190, 210, 230), pants=(170, 190, 215), skin="grey", hair=None, style="none", hat=None, cape=None),
    "villain": dict(shirt=(60, 20, 70), pants=(26, 16, 34), skin="green", hair=None, style="none", hat="hood", cape=(60, 20, 70)),
    "kid": dict(shirt=(250, 170, 40), pants=(60, 140, 220), skin="tan", hair=(60, 40, 30), style="block", hat="beanie", cape=None),
}
COLORS = {"purple": ((70, 40, 120), (20, 12, 40)), "red": ((120, 40, 50), (36, 12, 20)), "teal": ((40, 120, 130), (12, 40, 50)),
          "blue": ((60, 100, 190), (18, 26, 60)), "night": ((34, 38, 90), (8, 10, 28)), "gold": ((190, 140, 50), (70, 40, 20)),
          "green": ((60, 140, 80), (16, 48, 30)), "slate": ((80, 88, 110), (22, 24, 36))}
BGS = ("town", "arena", "forest", "castle", "cave", "lava", "sky", "dungeon")
ACTIONS = ("idle", "walk", "run", "point", "raise", "swing", "jump", "scared", "fall", "wave", "cast", "sit")
EXPRS = ("smile", "worry", "shock", "sad", "angry", "cry", "smirk")
PROPS = ("sword", "staff", "shield", "none")
FXS = ("sparkle", "shake", "flash", "boom", "embers", "lightning", "snow")
_cache = {}


def _blur(a, sigma):
    """Tez blur: chhote resolution par blur, phir wapas bada (full-frame GaussianBlur bohat dheema tha)."""
    f = 4 if sigma >= 8 else 2 if sigma >= 4 else 1
    if f == 1:
        return cv2.GaussianBlur(a, (0, 0), max(0.5, sigma))
    h, w = a.shape[:2]
    sm = cv2.resize(a, (max(1, w // f), max(1, h // f)), interpolation=cv2.INTER_AREA)
    sm = cv2.GaussianBlur(sm, (0, 0), max(0.5, sigma / f))
    return cv2.resize(sm, (w, h), interpolation=cv2.INTER_LINEAR)


def _glow(img, draw, bbox, sigma, gain=1.0):
    """bbox (x0,y0,x1,y1) ke ROI mein draw(canvas, ox, oy) se glow banao, blur karo aur img par add karo."""
    x0, y0, x1, y1 = [int(v) for v in bbox]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(img.shape[1], x1), min(img.shape[0], y1)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return
    gl = np.zeros((y1 - y0, x1 - x0, 3), np.uint8)
    draw(gl, x0, y0)
    gl = _blur(gl, sigma)
    roi = img[y0:y1, x0:x1]
    roi[:] = cv2.add(roi, (gl * gain).astype(np.uint8) if gain != 1.0 else gl)


# ============================================================================================ pseudo-3D box helpers
def _sh(c, k):                                           # rang ko roshan (k>1) / gehra (k<1)
    return tuple(int(max(0, min(255, v * k))) for v in c)


def _obox(img, joint, w, h, ang, col, dep=(0.0, 0.0), ow=2, top=True):
    """joint par latka hua box (upar se neeche h lamba, w chaura), ang radians (0 = seedha neeche), dep = (dx, dy) pixel depth."""
    ca, sa = math.cos(ang), math.sin(ang)
    loc = [(-w / 2, 0), (w / 2, 0), (w / 2, h), (-w / 2, h)]
    pts = [(joint[0] + x * ca - y * sa, joint[1] + x * sa + y * ca) for x, y in loc]
    back = [(x + dep[0], y - dep[1]) for x, y in pts]
    dark = _sh(col, 0.62)
    for i in range(4):
        j = (i + 1) % 4
        if i == 0 and not top:
            continue
        q = [pts[i], pts[j], back[j], back[i]]
        poly(img, q, _sh(col, 1.18) if i == 0 else dark, ow, LINE)
    poly(img, pts, col, ow, LINE)
    return pts


def _cube(img, x0, y0, x1, y1, col, dep, ow=2):
    dx, dy = dep
    poly(img, [(x0, y0), (x1, y0), (x1 + dx, y0 - dy), (x0 + dx, y0 - dy)], _sh(col, 1.2), ow, LINE)
    poly(img, [(x1, y0), (x1, y1), (x1 + dx, y1 - dy), (x1 + dx, y0 - dy)], _sh(col, 0.62), ow, LINE)
    cv2.rectangle(img, (int(x0), int(y0)), (int(x1), int(y1)), col, -1, cv2.LINE_AA)
    cv2.rectangle(img, (int(x0), int(y0)), (int(x1), int(y1)), LINE, max(1, int(ow)), cv2.LINE_AA)


def _arm(img, joint, ang, u, shirt, skin, dep):
    """Roblox jaisa baazu: aasteen (shirt ka rang) + neeche haath (skin)."""
    _obox(img, joint, 0.98 * u, 1.45 * u, ang, shirt, dep)
    hp = (joint[0] - math.sin(ang) * 1.45 * u, joint[1] + math.cos(ang) * 1.45 * u)
    _obox(img, hp, 0.98 * u, 0.55 * u, ang, skin, dep, top=False)


# ============================================================================================ avatar
def _pose(action, t, seed):
    """returns dict: la, ra (arm angles, 0 = neeche), ll, rl (leg), dy (body upar/neeche, avatar units), rot (poora jism), sway"""
    p = dict(la=0.0, ra=0.0, ll=0.0, rl=0.0, dy=0.0, rot=0.0, sw=0.0)
    ph = t * 2 * math.pi + seed
    br = math.sin(t * 2.6 + seed) * 0.03
    if action in ("walk", "run"):
        f = 2.2 if action == "walk" else 3.4
        a = math.sin(t * f * math.pi * 2 / 2 + seed) * (0.55 if action == "walk" else 0.95)
        p.update(la=a, ra=-a, ll=-a * 0.8, rl=a * 0.8, dy=abs(math.sin(t * f * math.pi)) * 0.07)
    elif action == "point":
        p.update(ra=-1.55 + math.sin(ph * 0.6) * 0.04, la=0.15, dy=br)
    elif action == "raise":
        p.update(ra=-2.9 + math.sin(ph * 0.8) * 0.06, la=0.2, dy=br)
    elif action == "swing":
        k = (t * 1.6 + seed) % 1.0
        p.update(ra=-2.6 + 3.9 * ease(clamp(k * 1.5)), la=-0.6, rot=-0.08 + 0.16 * ease(clamp(k * 1.5)), dy=br)
    elif action == "jump":
        k = (t * 1.1 + seed) % 1.0
        h = math.sin(k * math.pi)
        p.update(ra=-2.4 * h, la=-2.4 * h, ll=0.4 * h, rl=-0.4 * h, dy=h * 0.55)
    elif action == "scared":
        p.update(ra=-2.5 + math.sin(t * 24) * 0.12, la=-2.5 - math.sin(t * 24) * 0.12, sw=math.sin(t * 30) * 0.015, dy=br)
    elif action == "fall":
        k = clamp(t * 0.9)
        p.update(rot=-1.5 * ease(k), ra=-1.0, la=1.0, dy=-0.1 * k)
    elif action == "wave":
        p.update(ra=-2.6 + math.sin(t * 9) * 0.35, la=0.1, dy=br)
    elif action == "cast":
        p.update(ra=-1.45, la=-1.45, dy=br + math.sin(t * 8) * 0.02)
    elif action == "sit":
        p.update(ll=-1.5, rl=-1.5, la=-0.4, ra=-0.4, dy=-0.4)
    else:
        p.update(la=math.sin(ph * 0.5) * 0.06, ra=-math.sin(ph * 0.5) * 0.06, dy=br)
    return p


CTX = {"age": 9.0, "talk": 0.0, "look": 0.0, "beat": 0.0, "status": None}     # cinema.py har character se pehle bharta hai


def _face(img, cx, cy, hw, hh, expr, d, t, seed):
    """Zinda chehra: aankhon mein chamak + idhar-udhar nazar, alag brows (beat par upar), muh hilna (say wale), blush / paseena / gussa."""
    age, beat, talk = CTX["age"], CTX["beat"], CTX["talk"]
    pop = math.exp(-age * 6.0)                                   # scene shuru hote hi 1 -> 0 (aankhein achanak chaudi)
    ey, ex = cy - hh * 0.08, hw * 0.33
    blink = 0.12 if (t * 0.8 + seed * 0.37) % 3.2 < 0.13 else 1.0
    er = max(2, hw * 0.1)
    sx = (CTX["look"] * 0.9 + math.sin(t * 0.7 + seed) * 0.35) * er
    sy = math.sin(t * 0.5 + seed * 2.0) * er * 0.2
    lw = max(2, int(hw * 0.07))
    big = 1.0 + 0.35 * pop + 0.2 * beat
    for s_ in (-1, 1):
        x = cx + s_ * ex + d * hw * 0.06
        if expr == "shock":
            circ(img, (x, ey), er * 1.6 * big, (255, 255, 255), 2, LINE)
            circ(img, (x + sx * 0.6, ey + sy), er * 0.7, LINE)
        else:
            ry = er * 1.5 * blink * (0.65 if expr == "angry" else (0.8 if (expr == "smirk" and s_ == 1) else 1.0))
            rx = er * (1.0 + 0.25 * pop if expr in ("worry", "sad", "cry") else 1.0)
            cv2.ellipse(img, (int(x + sx), int(ey + sy)), (int(rx), max(1, int(ry))), 0, 0, 360, LINE, -1, cv2.LINE_AA)
            if blink > 0.5:                                      # aankh ki chamak
                circ(img, (x + sx + er * 0.35, ey + sy - er * 0.5), er * 0.28, (255, 255, 255))
    by = ey - hh * 0.30 - hh * 0.08 * beat - hh * 0.06 * pop
    for s_ in (-1, 1):
        xo, xi = cx + s_ * ex + s_ * er * 2.2, cx + s_ * ex - s_ * er * 2.2         # baahar / andar ke sire
        yo, yi = by, by
        if expr in ("worry", "sad", "cry"):
            yo, yi = by + hh * 0.03, by - hh * 0.10
        elif expr == "angry":
            yo, yi = by - hh * 0.05, by + hh * 0.10
        elif expr == "shock":
            yo = yi = by - hh * 0.12
        elif expr == "smirk":
            yo = yi = by - hh * 0.10 if s_ == -1 else by + hh * 0.02
        elif expr == "smile":
            yo, yi = by + hh * 0.02, by - hh * 0.02
        cv2.line(img, (int(xo), int(yo)), (int(xi), int(yi)), LINE, lw + (1 if expr == "angry" else 0), cv2.LINE_AA)
    my = cy + hh * 0.33
    if expr in ("smile", "smirk"):
        for s_ in (-1, 1):
            ell(img, (cx + s_ * hw * 0.58, my - hh * 0.08), (hw * 0.12, hh * 0.07), (255, 165, 150), 0)    # blush
    if talk > 0.05 and expr != "shock":
        ell(img, (cx, my - hh * 0.02), (hw * 0.22, hh * (0.06 + 0.20 * talk)), (70, 30, 40), 2, 0, LINE)
    elif expr in ("smile", "smirk"):
        w = hw * (0.55 if expr == "smile" else 0.4)
        cv2.ellipse(img, (int(cx + d * hw * 0.06), int(my - hh * 0.18)), (int(w), int(hh * 0.3)), 0, 15, 165, LINE, lw, cv2.LINE_AA)
    elif expr in ("sad", "cry", "worry"):
        cv2.ellipse(img, (int(cx), int(my + hh * 0.2)), (int(hw * 0.4), int(hh * 0.22)), 0, 200, 340, LINE, lw, cv2.LINE_AA)
    elif expr == "shock":
        ell(img, (cx, my + hh * 0.05), (hw * 0.17 * (1 + 0.3 * pop), hh * 0.22 * (1 + 0.3 * pop)), (70, 30, 40), 2, 0, LINE)
    elif expr == "angry":
        cv2.line(img, (int(cx - hw * 0.35), int(my + hh * 0.06)), (int(cx + hw * 0.35), int(my + hh * 0.06 + math.sin(t * 30) * hh * 0.02)), LINE, lw, cv2.LINE_AA)
    if expr == "worry":                                          # paseena ki boond
        circ(img, (cx + hw * 0.85, cy - hh * 0.55 + ((t * 0.9) % 1.0) * hh * 0.5), max(2, hw * 0.08), (150, 210, 255))
    if expr == "angry":                                          # gusse ka nishan
        for a_, b_ in (((-0.8, -0.8), (-0.55, -0.6)), ((-0.55, -0.8), (-0.8, -0.6))):
            cv2.line(img, (int(cx + hw * a_[0]), int(cy + hh * a_[1])), (int(cx + hw * b_[0]), int(cy + hh * b_[1])), (220, 50, 50), lw, cv2.LINE_AA)
    if expr == "cry":
        for s_ in (-1, 1):
            y0 = ey + hh * 0.12 + ((t * 2.4 + s_) % 1.0) * hh * 0.7
            circ(img, (cx + s_ * ex, y0), er * 0.9, (120, 190, 255), 0)


def _prop(img, hand, ang, prop, glow, u, t):
    g = GLOW.get(glow, GLOW["gold"])
    ca, sa = math.sin(ang), -math.cos(ang)                  # arm ki direction (arm ke saath ghoomta hai)
    if prop == "sword":
        L = u * 3.6
        base = (hand[0] - ca * u * 0.2, hand[1] - sa * u * 0.2)
        tip = (base[0] - ca * L, base[1] - sa * L)
        nx, ny = -sa, ca
        pad = u * 2.0
        _glow(img, lambda gl, ox, oy: cv2.line(gl, (int(base[0] - ox), int(base[1] - oy)), (int(tip[0] - ox), int(tip[1] - oy)), g, max(3, int(u * 0.9)), cv2.LINE_AA),
              (min(base[0], tip[0]) - pad, min(base[1], tip[1]) - pad, max(base[0], tip[0]) + pad, max(base[1], tip[1]) + pad), max(3, u * 0.5), 0.75 + 0.25 * math.sin(t * 6))
        w = u * 0.34
        blade = [(base[0] + nx * w, base[1] + ny * w), (tip[0] + nx * w * 0.2, tip[1] + ny * w * 0.2), (tip[0] - nx * w * 0.2, tip[1] - ny * w * 0.2), (base[0] - nx * w, base[1] - ny * w)]
        poly(img, blade, _sh(g, 1.0), 2, LINE)
        cv2.line(img, (int(base[0]), int(base[1])), (int(tip[0]), int(tip[1])), (255, 255, 255), max(1, int(u * 0.1)), cv2.LINE_AA)
        gp = (hand[0] + ca * u * 0.1, hand[1] + sa * u * 0.1)
        cv2.line(img, (int(gp[0] + nx * u * 0.7), int(gp[1] + ny * u * 0.7)), (int(gp[0] - nx * u * 0.7), int(gp[1] - ny * u * 0.7)), (70, 50, 40), max(3, int(u * 0.26)), cv2.LINE_AA)
    elif prop == "staff":
        L = u * 4.2
        tip = (hand[0] - ca * L, hand[1] - sa * L)
        base = (hand[0] + ca * u * 1.2, hand[1] + sa * u * 1.2)
        cv2.line(img, (int(base[0]), int(base[1])), (int(tip[0]), int(tip[1])), (110, 76, 52), max(3, int(u * 0.28)), cv2.LINE_AA)
        pad = u * 2.5
        _glow(img, lambda gl, ox, oy: circ(gl, (tip[0] - ox, tip[1] - oy), u * 0.9, g), (tip[0] - pad, tip[1] - pad, tip[0] + pad, tip[1] + pad), max(3, u * 0.6))
        circ(img, tip, u * 0.42, g, 2, LINE)
        circ(img, (tip[0] - u * 0.12, tip[1] - u * 0.12), u * 0.12, (255, 255, 255))
    elif prop == "shield":
        c = (hand[0] - ca * u * 0.1, hand[1] - sa * u * 0.1)
        rrect(img, c[0] - u * 0.8, c[1] - u * 1.0, c[0] + u * 0.8, c[1] + u * 1.0, u * 0.3, (140, 150, 170), 3, LINE)
        circ(img, c, u * 0.3, g, 2, LINE)


def draw_avatar(img, cx, foot_y, height, who, t, action="idle", expr="smile", face=1, prop="none", glow="gold", seed=0, back=False):
    spec = WHO.get(who) or WHO["hero"]
    u = height / 5.2                                        # 1 unit = R6 ka ek stud
    p = _pose(action, t, seed)
    skin = SKINS.get(spec["skin"], SKINS["yellow"])
    dep = (u * 0.34 * face, u * 0.26)
    cx = cx + p["sw"] * height
    fy = foot_y - p["dy"] * height
    hipy = fy - 2.0 * u
    # poore jism ko hip par ghumao (fall / swing): hum sirf kuch joints ko rotate karte hain
    rot = p["rot"]
    # shadow
    sx0, sx1, sy0, sy1 = int(max(0, cx - u * 3)), int(min(img.shape[1], cx + u * 3)), int(max(0, foot_y - u * 1.5)), int(min(img.shape[0], foot_y + u * 1.5))
    if sx1 > sx0 and sy1 > sy0:
        sh = np.zeros((sy1 - sy0, sx1 - sx0), np.uint8)
        cv2.ellipse(sh, (int(cx - sx0), int(foot_y - sy0)), (int(u * 1.9), int(u * 0.45)), 0, 0, 360, 255, -1, cv2.LINE_AA)
        sh = cv2.GaussianBlur(sh, (0, 0), max(2, u * 0.25)).astype(np.float32) / 255 * 0.45
        roi = img[sy0:sy1, sx0:sx1]
        roi[:] = (roi * (1 - sh[..., None])).astype(np.uint8)

    def Rt(pt):                                              # hip ke gird rotation
        if not rot:
            return pt
        dx, dy = pt[0] - cx, pt[1] - hipy
        return (cx + dx * math.cos(rot) - dy * math.sin(rot), hipy + dx * math.sin(rot) + dy * math.cos(rot))

    legc = _sh(spec["pants"], 1.0)
    for s, a in ((-1, p["ll"]), (1, p["rl"])):
        jt = Rt((cx + s * 0.5 * u, hipy))
        _obox(img, jt, u * 0.98, 2.0 * u, a + rot, legc, dep)
    if spec.get("cape") and not back:
        cc = spec["cape"]
        pts = [Rt((cx - 1.0 * u, hipy - 2.0 * u)), Rt((cx + 1.0 * u, hipy - 2.0 * u)), Rt((cx + 1.5 * u + math.sin(t * 3) * u * 0.15, hipy + 0.5 * u)), Rt((cx - 1.5 * u - math.sin(t * 3) * u * 0.15, hipy + 0.5 * u))]
        poly(img, [(x - dep[0] * 0.7, y) for x, y in pts], _sh(cc, 0.6), 2, LINE)
    # torso
    tj = Rt((cx, hipy - 2.0 * u))
    shirt = spec["shirt"]
    _obox(img, tj, 2.0 * u, 2.0 * u, rot, shirt, dep)
    # left arm (peeche wali), phir right arm (aage)
    la_j = Rt((cx - 1.5 * u, hipy - 2.0 * u + 0.05 * u))
    _arm(img, la_j, p["la"] + rot, u, shirt, skin, dep)
    if not back:
        pass
    # chest detail
    if spec.get("cape") and spec.get("hat") in ("helmet",):
        pass
    # head
    hj = Rt((cx, hipy - 2.0 * u))
    hc = (hj[0] + math.sin(rot) * 0.0, hj[1] - 0.62 * u * math.cos(rot) - 0.0)
    hh, hw = 0.64 * u, 0.7 * u
    hcx, hcy = hj[0] - math.sin(rot) * 0.7 * u, hj[1] - math.cos(rot) * 0.7 * u - 0.06 * u
    _cube(img, hcx - hw, hcy - hh, hcx + hw, hcy + hh, skin, (dep[0] * 0.8, dep[1] * 0.8))
    if not back:
        _face(img, hcx, hcy, hw, hh, expr, face, t, seed)
    hair, st, hat = spec.get("hair"), spec.get("style"), spec.get("hat")
    if hair and st in ("block", "long"):
        _cube(img, hcx - hw * 1.04, hcy - hh * 1.35, hcx + hw * 1.04, hcy - hh * 0.55, hair, (dep[0] * 0.8, dep[1] * 0.8))
        if st == "long":
            cv2.rectangle(img, (int(hcx - hw * 1.04), int(hcy - hh * 0.55)), (int(hcx - hw * 0.8), int(hcy + hh * 2.2)), hair, -1)
            cv2.rectangle(img, (int(hcx + hw * 0.8), int(hcy - hh * 0.55)), (int(hcx + hw * 1.04), int(hcy + hh * 2.2)), hair, -1)
            cv2.rectangle(img, (int(hcx - hw * 1.04), int(hcy - hh * 0.55)), (int(hcx - hw * 0.8), int(hcy + hh * 2.2)), LINE, 2)
            cv2.rectangle(img, (int(hcx + hw * 0.8), int(hcy - hh * 0.55)), (int(hcx + hw * 1.04), int(hcy + hh * 2.2)), LINE, 2)
    if hat == "wizard":
        poly(img, [(hcx - hw * 1.5, hcy - hh * 1.0), (hcx + hw * 1.5, hcy - hh * 1.0), (hcx + hw * 0.2, hcy - hh * 4.2), (hcx - hw * 0.2, hcy - hh * 4.2)], (96, 52, 160), 2, LINE)
        poly(img, [(hcx - hw * 1.5, hcy - hh * 1.0), (hcx + hw * 1.5, hcy - hh * 1.0), (hcx + hw * 1.35, hcy - hh * 1.35), (hcx - hw * 1.35, hcy - hh * 1.35)], (250, 200, 70), 2, LINE)
    elif hat == "crown":
        cr = [(hcx - hw, hcy - hh * 1.0), (hcx - hw, hcy - hh * 1.9), (hcx - hw * 0.5, hcy - hh * 1.4), (hcx, hcy - hh * 2.1), (hcx + hw * 0.5, hcy - hh * 1.4), (hcx + hw, hcy - hh * 1.9), (hcx + hw, hcy - hh * 1.0)]
        poly(img, cr, (250, 205, 60), 2, LINE)
    elif hat == "helmet":
        rrect(img, hcx - hw * 1.15, hcy - hh * 1.5, hcx + hw * 1.15, hcy - hh * 0.1, u * 0.2, (150, 158, 172), 2, LINE)
        cv2.line(img, (int(hcx), int(hcy - hh * 1.5)), (int(hcx), int(hcy - hh * 0.1)), (110, 116, 130), max(2, int(u * 0.1)))
    elif hat == "hood":
        poly(img, [(hcx - hw * 1.2, hcy + hh * 0.9), (hcx - hw * 1.2, hcy - hh * 1.2), (hcx, hcy - hh * 1.7), (hcx + hw * 1.2, hcy - hh * 1.2), (hcx + hw * 1.2, hcy + hh * 0.9), (hcx + hw * 0.85, hcy + hh * 0.9), (hcx + hw * 0.85, hcy - hh * 0.7), (hcx - hw * 0.85, hcy - hh * 0.7), (hcx - hw * 0.85, hcy + hh * 0.9)], _sh(shirt, 0.9), 2, LINE)
    elif hat == "beanie":
        rrect(img, hcx - hw * 1.08, hcy - hh * 1.55, hcx + hw * 1.08, hcy - hh * 0.5, u * 0.22, (230, 70, 60), 2, LINE)
        circ(img, (hcx, hcy - hh * 1.7), u * 0.2, (250, 240, 230), 2, LINE)
    if CTX.get("status") == "hurt" and not back:                   # zakhmi: sar par patti + gaal par plaster
        poly(img, [(hcx - hw * 1.02, hcy - hh * 0.55), (hcx + hw * 1.02, hcy - hh * 0.80), (hcx + hw * 1.02, hcy - hh * 0.50), (hcx - hw * 1.02, hcy - hh * 0.25)], (244, 240, 230), 2, LINE)
        cv2.line(img, (int(hcx + hw * 0.2), int(hcy - hh * 0.72)), (int(hcx + hw * 0.2), int(hcy - hh * 0.42)), (210, 60, 60), max(2, int(hw * 0.08)), cv2.LINE_AA)
        poly(img, [(hcx + hw * 0.5, hcy + hh * 0.30), (hcx + hw * 0.85, hcy + hh * 0.18), (hcx + hw * 0.9, hcy + hh * 0.36), (hcx + hw * 0.55, hcy + hh * 0.48)], (240, 200, 160), 2, LINE)
    # right arm (aage), prop haath mein
    ra_j = Rt((cx + 1.5 * u, hipy - 2.0 * u + 0.05 * u))
    _arm(img, ra_j, p["ra"] + rot, u, shirt, skin, dep)
    if prop and prop != "none":
        ang = p["ra"] + rot
        hand = (ra_j[0] - math.sin(ang) * 1.8 * u, ra_j[1] + math.cos(ang) * 1.8 * u)
        _prop(img, hand, ang, prop, glow, u, t)
    return (hcx, hcy - hh * 1.9)


def _bubble(img, x, y, text, sz):
    pil = Image.fromarray(img)
    d = ImageDraw.Draw(pil)
    f = font(sz)
    tw = d.textlength(text, font=f)
    w, h = tw + sz * 1.0, sz * 1.5
    x0, y0 = x - w / 2, y - h - sz * 0.5
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=int(sz * 0.4), fill=(255, 255, 255), outline=(30, 30, 40), width=3)
    d.polygon([(x - sz * 0.25, y0 + h - 1), (x + sz * 0.25, y0 + h - 1), (x, y0 + h + sz * 0.35)], fill=(255, 255, 255), outline=(30, 30, 40))
    d.rectangle([x - sz * 0.22, y0 + h - 3, x + sz * 0.22, y0 + h + 1], fill=(255, 255, 255))
    d.text((x, y0 + h / 2), text, font=f, fill=(30, 30, 40), anchor="mm")
    img[:] = np.asarray(pil)


# ============================================================================================ backgrounds
def _sky(kind):
    if kind == "night":
        img = vgrad(H, W, [(0, (14, 10, 42)), (HORIZON * 0.9, (76, 40, 130)), (HORIZON, (150, 80, 170)), (1, (20, 14, 40))])
    elif kind == "day":
        img = vgrad(H, W, [(0, (70, 150, 240)), (HORIZON, (190, 225, 255)), (1, (120, 190, 110))])
    elif kind == "dusk":
        img = vgrad(H, W, [(0, (60, 40, 110)), (HORIZON * 0.8, (240, 120, 100)), (HORIZON, (255, 190, 110)), (1, (50, 40, 50))])
    elif kind == "lava":
        img = vgrad(H, W, [(0, (40, 8, 14)), (HORIZON * 0.9, (160, 40, 30)), (HORIZON, (255, 140, 50)), (1, (40, 10, 10))])
    else:
        img = vgrad(H, W, [(0, (10, 20, 30)), (1, (8, 30, 40))])
    return img


def _stars(img, seed, n=70):
    r = random.Random(seed)
    for _ in range(n):
        x, y = r.randint(0, W - 1), r.randint(0, int(H * HORIZON * 0.9))
        cv2.circle(img, (x, y), r.choice((1, 1, 2)) * max(1, int(S)), (255, 255, 235), -1, cv2.LINE_AA)


def _moon(img, x, y, r):
    gl = radial(H, W, x, y, r * 4, (170, 190, 255), 0.5, img)
    img[:] = gl
    circ(img, (x, y), r, (225, 232, 255), 0)
    circ(img, (x - r * 0.25, y - r * 0.2), r * 0.18, (200, 210, 240), 0)
    circ(img, (x + r * 0.3, y + r * 0.25), r * 0.12, (200, 210, 240), 0)


def _floor(img, base, line, hz=HORIZON):
    y0 = int(H * hz)
    fl = vgrad(H - y0, W, [(0, _sh(base, 0.8)), (1, _sh(base, 1.15))])
    img[y0:] = fl
    vx = W * 0.5
    for i in range(-14, 15):                                 # baseplate studs/tiles: perspective lines
        xb = vx + i * W * 0.22
        cv2.line(img, (int(vx + (xb - vx) * 0.02), y0), (int(xb), H), line, max(1, int(S)), cv2.LINE_AA)
    k = 1.0
    y = y0
    for _ in range(14):
        k *= 1.28
        y = y0 + (H - y0) * (k - 1.0) / (1.28 ** 14 - 1.0) * 1.0
        yy = int(y0 + (H - y0) * ((1.28 ** (_ + 1) - 1) / (1.28 ** 14 - 1)))
        cv2.line(img, (0, yy), (W, yy), line, max(1, int(S)), cv2.LINE_AA)


def _path(img, col, edge, w0=0.05, w1=0.55, cx=0.5, hz=HORIZON):
    y0 = int(H * hz)
    pts = [(W * (cx - w0 / 2), y0), (W * (cx + w0 / 2), y0), (W * (cx + w1 / 2), H), (W * (cx - w1 / 2), H)]
    poly(img, pts, col, 0)
    for s in (-1, 1):
        cv2.line(img, (int(W * (cx + s * w0 / 2)), y0), (int(W * (cx + s * w1 / 2)), H), edge, max(2, int(10 * S)), cv2.LINE_AA)


def _bldg(img, x, base_y, w, h, col, win=(255, 210, 110), roof=(150, 50, 50), seed=0, lit=0.5):
    r = random.Random(seed)
    dx, dy = w * 0.28, w * 0.16
    _cube(img, x, base_y - h, x + w, base_y, col, (dx, dy))
    poly(img, [(x - w * 0.06, base_y - h), (x + w * 1.06, base_y - h), (x + w * 1.06 + dx, base_y - h - dy), (x + w * 0.5 + dx * 0.5, base_y - h - w * 0.5), (x - w * 0.06 + dx * 0.0, base_y - h - dy * 0.0)], roof, 2, LINE)
    cols = max(2, int(w / (34 * S)))
    rows = max(2, int(h / (50 * S)))
    for i in range(cols):
        for j in range(rows):
            if r.random() < lit:
                wx = x + w * (0.12 + 0.76 * (i + 0.5) / cols) - 9 * S
                wy = base_y - h * (0.9 - 0.8 * (j + 0.5) / rows)
                cv2.rectangle(img, (int(wx), int(wy)), (int(wx + 18 * S), int(wy + 24 * S)), win, -1)
                cv2.rectangle(img, (int(wx), int(wy)), (int(wx + 18 * S), int(wy + 24 * S)), LINE, 2)


def _tree(img, x, base_y, h, seed=0, leaf=(70, 170, 80)):
    tw = h * 0.12
    _cube(img, x - tw, base_y - h * 0.45, x + tw, base_y, (110, 76, 52), (tw * 0.8, tw * 0.5))
    for k, (dy, sz) in enumerate(((0.45, 0.46), (0.68, 0.36), (0.88, 0.24))):
        s = h * sz
        _cube(img, x - s, base_y - h * dy - s * 0.9, x + s, base_y - h * dy + s * 0.1, _sh(leaf, 1.0 - 0.08 * k), (s * 0.5, s * 0.3))


def _banner(img, x, y, w, h, col=(200, 40, 50), gem=(255, 200, 60)):
    cv2.line(img, (int(x + w / 2), int(y - h * 0.15)), (int(x + w / 2), int(y)), (70, 56, 50), max(3, int(8 * S)))
    poly(img, [(x, y), (x + w, y), (x + w, y + h), (x + w / 2, y + h * 0.88), (x, y + h)], col, 3, LINE)
    cx, cy, r = x + w / 2, y + h * 0.4, w * 0.2
    poly(img, [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], None, max(3, int(w * 0.07)), gem)


def _giant_sword(img, x, base_y, h, col=(176, 90, 255)):
    pw = h * 0.5
    _cube(img, x - pw * 0.5, base_y - h * 0.12, x + pw * 0.5, base_y, (140, 140, 156), (pw * 0.18, pw * 0.1))
    bw = h * 0.1
    gl = np.zeros_like(img)
    cv2.rectangle(gl, (int(x - bw), int(base_y - h)), (int(x + bw), int(base_y - h * 0.12)), col, -1)
    gl = _blur(gl, max(6, h * 0.05))
    img[:] = cv2.add(img, (gl * 0.8).astype(np.uint8))
    _cube(img, x - bw, base_y - h * 0.9, x + bw, base_y - h * 0.12, (150, 150, 170), (bw * 0.5, bw * 0.3))
    cv2.rectangle(img, (int(x - bw * 0.16), int(base_y - h * 0.86)), (int(x + bw * 0.16), int(base_y - h * 0.16)), col, -1)
    poly(img, [(x - bw, base_y - h * 0.9), (x + bw, base_y - h * 0.9), (x, base_y - h)], (150, 150, 170), 2, LINE)
    _cube(img, x - bw * 3.2, base_y - h * 0.9 - bw * 0.9, x + bw * 3.2, base_y - h * 0.9, (240, 170, 50), (bw * 0.5, bw * 0.3))


def _neon_ring(img, cx, cy, rx, ry, col):
    gl = np.zeros_like(img)
    cv2.ellipse(gl, (int(cx), int(cy)), (int(rx), int(ry)), 0, 0, 360, col, max(4, int(14 * S)), cv2.LINE_AA)
    gl = _blur(gl, max(4, 12 * S))
    img[:] = cv2.add(img, gl)
    cv2.ellipse(img, (int(cx), int(cy)), (int(rx), int(ry)), 0, 0, 360, tuple(min(255, int(c * 0.5 + 130)) for c in col), max(2, int(6 * S)), cv2.LINE_AA)


def _crystal(img, x, y, h, col):
    poly(img, [(x - h * 0.16, y), (x, y - h), (x + h * 0.16, y), (x + h * 0.08, y + h * 0.06), (x - h * 0.08, y + h * 0.06)], col, 2, LINE)
    poly(img, [(x, y - h), (x + h * 0.16, y), (x + h * 0.04, y)], _sh(col, 1.4), 0)
    gl = radial(H, W, x, y - h * 0.4, h * 1.2, col, 0.35, img)
    img[:] = gl


def make_bg(name):
    if name in _cache:
        return _cache[name]
    seed = sum(map(ord, name))
    r = random.Random(seed)
    hz = H * HORIZON
    if name.startswith("color:"):
        c = COLORS.get(name.split(":", 1)[1], COLORS["slate"])
        img = vgrad(H, W, [(0, c[0]), (1, c[1])])
        img = radial(H, W, W * 0.5, H * 0.4, W * 0.9, _sh(c[0], 1.5), 0.4, img)
    elif name == "town":
        img = _sky("night")
        _stars(img, seed)
        _moon(img, W * 0.26, H * 0.12, 70 * S)
        for i in range(7):                                    # door ke ghar
            _bldg(img, W * (-0.05 + i * 0.17), hz + 6 * S, W * 0.17, H * r.uniform(0.09, 0.16), (90, 74, 110), roof=(120, 50, 60), seed=seed + i)
        _floor(img, (74, 66, 96), (50, 44, 70))
        _path(img, (120, 60, 70), (250, 190, 60), 0.05, 0.62)
        _giant_sword(img, W * 0.58, hz + 20 * S, H * 0.30)
        _banner(img, W * 0.2, hz - H * 0.18, 70 * S, 190 * S)
        _banner(img, W * 0.86, hz - H * 0.16, 70 * S, 180 * S)
        _neon_ring(img, W * 0.5, H * 0.84, W * 0.47, H * 0.055, (110, 80, 255))
    elif name == "arena":
        img = _sky("dusk")
        for i in range(14):
            _cube(img, W * (i / 14.0), hz - H * (0.07 + 0.03 * (i % 3)), W * (i / 14.0 + 0.075), hz + 4 * S, (150, 120, 120), (W * 0.02, W * 0.012))
        _floor(img, (170, 140, 100), (130, 104, 76))
        _neon_ring(img, W * 0.5, H * 0.78, W * 0.42, H * 0.09, (255, 170, 60))
        _neon_ring(img, W * 0.5, H * 0.78, W * 0.26, H * 0.055, (255, 90, 60))
        for x in (0.12, 0.88):
            _banner(img, W * x - 35 * S, hz - H * 0.22, 70 * S, 200 * S, (60, 90, 200))
    elif name == "forest":
        img = _sky("dusk")
        _floor(img, (80, 150, 76), (60, 120, 60))
        _path(img, (200, 170, 110), (150, 120, 80), 0.04, 0.5)
        xs = sorted([r.uniform(0.02, 0.98) for _ in range(12)])
        for i, x in enumerate(xs):
            if 0.35 < x < 0.65:
                continue
            _tree(img, W * x, hz + (10 + 60 * r.random()) * S, H * r.uniform(0.12, 0.2), seed + i)
        for x in (0.1, 0.9, 0.0, 1.0):
            _tree(img, W * x, H * 0.82, H * 0.34, seed, (60, 150, 70))
    elif name == "castle":
        img = _sky("night")
        _stars(img, seed, 50)
        _moon(img, W * 0.8, H * 0.1, 56 * S)
        cw = W * 0.7
        _cube(img, W * 0.15, hz - H * 0.20, W * 0.15 + cw, hz + 6 * S, (110, 112, 130), (W * 0.05, W * 0.03))
        for tx in (0.1, 0.45, 0.8):
            _cube(img, W * tx, hz - H * 0.3, W * (tx + 0.1), hz + 6 * S, (130, 132, 150), (W * 0.025, W * 0.015))
            poly(img, [(W * tx - 10 * S, hz - H * 0.3), (W * (tx + 0.1) + 10 * S, hz - H * 0.3), (W * (tx + 0.05), hz - H * 0.4)], (170, 50, 70), 2, LINE)
        cv2.rectangle(img, (int(W * 0.44), int(hz - H * 0.09)), (int(W * 0.56), int(hz + 6 * S)), (30, 20, 24), -1)
        _floor(img, (90, 96, 110), (60, 66, 80))
        _path(img, (170, 40, 56), (240, 190, 60), 0.12, 0.6)
    elif name == "cave":
        img = _sky("cave")
        for i in range(10):
            x = W * (i + 0.5) / 10
            poly(img, [(x - 40 * S, 0), (x + 40 * S, 0), (x, H * r.uniform(0.08, 0.2))], (40, 70, 84), 2, LINE)
        _floor(img, (40, 70, 84), (26, 50, 62))
        for i in range(9):
            _crystal(img, W * r.uniform(0.03, 0.97), hz + r.uniform(0, 250) * S, H * r.uniform(0.05, 0.13), r.choice(((90, 220, 255), (190, 110, 255), (120, 255, 190))))
        _path(img, (60, 90, 100), (90, 170, 180), 0.05, 0.4)
    elif name == "lava":
        img = _sky("lava")
        for i in range(6):
            poly(img, [(W * (i / 6 - 0.05), hz), (W * (i / 6 + 0.08), hz - H * r.uniform(0.08, 0.2)), (W * (i / 6 + 0.2), hz)], (60, 24, 24), 2, LINE)
        _floor(img, (220, 80, 30), (255, 150, 50))
        for k in range(3):                                    # patthar ke platforms
            px = W * (0.18 + 0.32 * k)
            _cube(img, px, H * (0.82 - 0.04 * k), px + W * 0.24, H * (0.9 - 0.04 * k), (70, 56, 60), (W * 0.05, W * 0.03))
        gl = radial(H, W, W * 0.5, H * 0.8, W * 0.8, (255, 120, 40), 0.35, img)
        img = gl
    elif name == "sky":
        img = _sky("day")
        for i in range(7):
            cx, cy = W * r.uniform(0, 1), H * r.uniform(0.04, 0.4)
            for k in range(3):
                _cube(img, cx + k * 60 * S, cy, cx + k * 60 * S + 120 * S, cy + 46 * S, (255, 255, 255), (16 * S, 10 * S), 1)
        for i, (x, y, w) in enumerate(((0.12, 0.62, 0.34), (0.62, 0.72, 0.36), (0.38, 0.5, 0.2))):
            _cube(img, W * x, H * y, W * (x + w), H * (y + 0.05), (100, 190, 90), (W * 0.05, W * 0.03))
            poly(img, [(W * x, H * (y + 0.05)), (W * (x + w), H * (y + 0.05)), (W * (x + w * 0.8), H * (y + 0.18)), (W * (x + w * 0.2), H * (y + 0.18))], (130, 100, 76), 2, LINE)
        _tree(img, W * 0.3, H * 0.62, H * 0.12, seed)
    else:   # dungeon
        img = vgrad(H, W, [(0, (22, 20, 30)), (HORIZON, (54, 50, 66)), (1, (26, 24, 34))])
        for i in range(8):
            for j in range(7):
                col = (70 + (i + j) % 2 * 8, 66, 80)
                cv2.rectangle(img, (int(W * i / 8), int(hz * j / 7)), (int(W * (i + 1) / 8), int(hz * (j + 1) / 7)), col, -1)
                cv2.rectangle(img, (int(W * i / 8), int(hz * j / 7)), (int(W * (i + 1) / 8), int(hz * (j + 1) / 7)), (30, 28, 38), 2)
        _floor(img, (66, 62, 78), (40, 38, 50))
        for x in (0.15, 0.85):
            img = radial(H, W, W * x, H * 0.3, W * 0.4, (255, 150, 60), 0.5, img)
            _banner(img, W * x - 30 * S, H * 0.16, 60 * S, 150 * S, (110, 30, 140))
    _cache[name] = img
    return img


# ============================================================================================ effects
def _particles(img, kind, t, seed):
    r = random.Random(seed)
    n = 46 if kind in ("embers", "snow") else 30
    for i in range(n):
        x0, y0, sp, sz = r.random(), r.random(), r.uniform(0.04, 0.16), r.uniform(2, 6)
        if kind == "snow":
            x, y = (x0 + math.sin(t + i) * 0.02) % 1.0, (y0 + sp * t) % 1.0
            col = (255, 255, 255)
        else:
            x, y = (x0 + math.sin(t * 1.3 + i) * 0.03) % 1.0, (y0 - sp * t * 1.6) % 1.0
            col = (255, int(120 + 90 * r.random()), 50)
        circ(img, (x * W, y * H), sz * S, col, 0)


def _sparkles(img, cx, cy, t, col, spread):
    for i in range(14):
        a = i * 2.4 + t * 1.4
        d = (0.4 + 0.6 * ((t * 0.9 + i * 0.13) % 1.0)) * spread
        x, y = cx + math.cos(a) * d, cy + math.sin(a * 1.3) * d * 0.8 - ((t * 60 + i * 9) % 60) * S
        s = (5 + (i % 3) * 3) * S * (0.5 + 0.5 * math.sin(t * 8 + i))
        poly(img, [(x, y - s * 1.6), (x + s * 0.5, y), (x, y + s * 1.6), (x - s * 0.5, y)], col, 0)
        poly(img, [(x - s * 1.6, y), (x, y - s * 0.5), (x + s * 1.6, y), (x, y + s * 0.5)], col, 0)


def _lightning(img, t, seed):
    if int(t * 10 + seed) % 7 not in (0, 1):
        return
    r = random.Random(int(t * 10) + seed)
    x, y = W * r.uniform(0.2, 0.8), 0
    pts = [(x, y)]
    while y < H * 0.62:
        x += r.uniform(-60, 60) * S
        y += r.uniform(60, 120) * S
        pts.append((x, y))
    gl = np.zeros_like(img)
    cv2.polylines(gl, [np.array(pts, np.int32)], False, (190, 200, 255), int(14 * S), cv2.LINE_AA)
    gl = _blur(gl, 10 * S)
    img[:] = cv2.add(img, gl)
    cv2.polylines(img, [np.array(pts, np.int32)], False, (255, 255, 255), max(2, int(5 * S)), cv2.LINE_AA)


def _title(img, text, t, col=GOLD):
    k = ease(t / 0.3)
    pil = Image.fromarray(img)
    d = ImageDraw.Draw(pil)
    d.text((W / 2, H * 0.27), text, font=font(int(R(84) * (0.7 + 0.3 * k))), fill=col, anchor="mm", stroke_width=5, stroke_fill=(40, 20, 50))
    img[:] = np.asarray(pil)


# ============================================================================================ layout + render
SHOT = {"close": 0.64, "mid": 0.40, "far": 0.27}
DEFAULT_X = {1: [0.0], 2: [-0.42, 0.42], 3: [-0.62, 0.0, 0.62], 4: [-0.72, -0.24, 0.24, 0.72]}


def render_scene(frame_idx, fps, scene, talk_lookup=None, t_offset=0.0):
    fps = max(1, int(fps))
    dur = max(0.1, float(scene.get("duration", 3.0)))
    t = frame_idx / float(fps) + t_offset
    u = clamp(t / dur)
    bg = scene.get("bg", "town")
    base = make_bg(bg).copy()
    cam = scene.get("camera", "push")
    z = 1.0 + (0.08 * u if cam == "push" else (0.08 * (1 - u) if cam == "pull" else (0.04 if cam == "pan" else 0.0)))
    px = (-0.05 * W * (u - 0.5)) if cam == "pan" else 0.0
    fx = scene.get("fx")
    if fx == "shake" or scene.get("camera_move") == "closeup_shake":
        px += math.sin(t * 60) * 12 * S
    M = np.array([[z, 0, W * 0.5 - W * 0.5 * z + px], [0, z, H * 0.62 - H * 0.62 * z]], np.float32)
    base = cv2.warpAffine(base, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if fx in ("embers", "snow"):
        _particles(base, fx, t, 5)
    elif bg in ("lava", "cave") or bg == "town" and fx == "sparkle":
        _particles(base, "embers" if bg == "lava" else "snow", t, 9)
    if fx == "lightning":
        _lightning(base, t, 3)
    chars = [c for c in (scene.get("chars") or []) if isinstance(c, dict)]
    n = min(len(chars), 4)
    xs = DEFAULT_X.get(n, [0.0])
    hfrac = SHOT.get(scene.get("shot", "mid"), 0.40) * (0.85 if n >= 3 else 1.0)
    order = sorted(range(n), key=lambda i: float(chars[i].get("z", 0.5)))
    tops = {}
    for i in order:
        c = chars[i]
        zc = clamp(float(c.get("z", 0.5)))
        x = float(c.get("x", xs[i] if i < len(xs) else 0.0))
        hh = H * hfrac * (0.78 + 0.34 * zc) * (1.0 + 0.05 * u if cam == "push" else 1.0)
        fy = H * (0.585 + 0.10 * zc) if scene.get("shot") != "close" else H * 0.80      # caption (H ka ~0.77) ke upar rakho; close shot mein caption kamar par aata hai
        cx = W * (0.5 + x * 0.36)
        seed = i * 1.7
        act = c.get("action") if c.get("action") in ACTIONS else "idle"
        if act in ("walk", "run") and c.get("move"):
            cx += (u - 0.5) * W * 0.3 * float(c["move"])
        tops[i] = draw_avatar(base, cx, fy, hh, c.get("who", "hero"), t + i * 0.37, act, c.get("expr", "smile"), -1 if int(c.get("face", 1)) < 0 else 1,
                              c.get("prop") if c.get("prop") in PROPS else "none", c.get("glow", "gold"), seed)
        if fx == "sparkle" or c.get("sparkle"):
            _sparkles(base, cx, fy - hh * 0.55, t, GLOW.get(c.get("glow", "gold"), GLOW["gold"]), hh * 0.5)
    for i in order:
        if chars[i].get("say"):
            tx, ty = tops[i]
            _bubble(base, min(max(tx, W * 0.22), W * 0.78), max(ty, H * 0.12), str(chars[i]["say"])[:22], R(34))
    if fx == "boom" and 0 <= t < 0.7:
        k = ease(t / 0.7)
        cv2.circle(base, (int(W * 0.5), int(H * 0.55)), int(k * W * 0.7), (255, 230, 160), max(2, int(26 * (1 - k) * S)), cv2.LINE_AA)
    if fx == "flash" and t < 0.35:
        base = cv2.addWeighted(base, 1 - 0.7 * (1 - t / 0.35), np.full_like(base, 255), 0.7 * (1 - t / 0.35), 0)
    if scene.get("title") and t > 0.15:
        _title(base, str(scene["title"]).upper()[:22], t - 0.15)
    if scene.get("pop"):
        F._pill(base, str(scene["pop"]).upper()[:30], W / 2, H * 0.115, font(R(30)), (40, 24, 70, 235), (255, 214, 90), R(26), R(12), alpha=clamp(t / 0.25))
    if scene.get("end_card"):
        base = (base * 0.35).astype(np.uint8)
        F.render_end_card(base, scene["end_card"], t)
    if scene.get("badge") and t >= 0.6:
        F._pill(base, scene["badge"], W / 2, H * 0.052, font(R(24)), GOLD + (255,), (60, 40, 30), 24, 9, alpha=clamp((t - 0.6) / 0.25))
    if scene.get("tag"):
        F._pill(base, scene["tag"], W / 2, H * 0.845, font(R(26)), GOLD + (255,), (44, 32, 30), R(26), R(9))
    base = vignette(base, 0.32, (10, 8, 22)) if not scene.get("end_card") else base
    return np.ascontiguousarray(cv2.cvtColor(base, cv2.COLOR_RGB2BGR))
