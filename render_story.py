"""script.json (scene JSON) -> output.mp4: har scene toon.world.render_scene se (multiprocessing), voice (lipsync.py), music, captions."""
import faulthandler
import json
import multiprocessing as mp
import os
import re
import subprocess
import sys
import tempfile
import time
import zlib

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

if os.environ.get("STORY_STYLE", "pov").lower() in ("pov", "roblox"):      # flat2d / roblox seedha 1080x1920 par render (720 se upscale nahi -> saaf lines)
    os.environ.setdefault("TOON_W", "1080")
    os.environ.setdefault("TOON_H", "1920")

import music
import voice
from toon import lipsync, flat2d, roblox, cinema

if os.environ.get("STUB_WORLD") == "1":                      # PART A ka world.py na ho to test ke liye dev_stub
    from dev_stub import stub_world as world
else:
    from toon import world

HERE = os.path.dirname(os.path.abspath(__file__))
FPS, OW, OH = 30, 1080, 1920
MAX_SEC = 59.5                                               # Short 60 second se kam
YELLOW, WHITE = (40, 214, 255), (255, 255, 255)              # BGR
CAP_GOLD = (242, 186, 70, 255)                               # reference video ka caption highlight (RGBA)
CAP_Y = 0.765                                                # caption block ka centre (H ka hissa) - reference jaisa
CAP_XSCALE = 0.82                                            # Roboto Condensed ko Oswald jaisa patla karne ke liye
CAP_FONT = os.path.join(HERE, "fonts", "RobotoVar.ttf")
SUB_SECONDS = 2.2                                           # chhota end card: loop banne mein rukawat kam
TRANS = ["flash", "punch", "dip", "punch", "cut"]            # scene transitions ki variety (har scene par ek)
HOOK_SECONDS = 2.4
CAP_WORDS, CAP_CHARS = 5, 27                                  # caption chunk: max lafz / haroof
if os.environ.get("STORY_STYLE", "pov").lower() == "roblox":  # Roblox reference: ek-ek / do-do lafz bade size mein (retention behtar)
    CAP_WORDS, CAP_CHARS = int(os.environ.get("CAP_WORDS", "2")), 16
FONTS = [os.path.join(HERE, "fonts", "Poppins-Bold.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"]
_fonts, _spr = {}, {}


def font(sz):
    if sz not in _fonts:
        for f in FONTS:
            try:
                _fonts[sz] = ImageFont.truetype(f, sz)
                break
            except Exception:
                pass
        else:
            _fonts[sz] = ImageFont.load_default()
    return _fonts[sz]


_cfonts = {}


def cfont(sz):
    """Caption font: Roboto Condensed Bold (variable font) -> reference ke Oswald jaisa; na mile to purana font()."""
    if sz not in _cfonts:
        try:
            f = ImageFont.truetype(CAP_FONT, sz)
            f.set_variation_by_axes([650, 75])
            _cfonts[sz] = f
        except Exception:
            _cfonts[sz] = font(sz)
    return _cfonts[sz]


def sprite(words, active=-1, size=104, maxw=1500):
    """Caption chunk (reference jaisa): safed condensed capitals, bolta lafz gold, halka soft shadow (mota outline nahi), zyada lamba ho to 2 lines. BGRA float32 (cache)."""
    key = (tuple(words), active, size)
    if key in _spr:
        return _spr[key]
    if len(_spr) > 400:
        _spr.clear()
    f, pad = cfont(size), 40
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    space = probe.textlength(" ", font=f) + size * .06
    widths = [probe.textlength(w, font=f) for w in words]
    lines = [list(range(len(words)))]
    if sum(widths) + space * (len(words) - 1) > maxw and len(words) > 1:           # 2 lines: sab se barabar tod
        best = min(range(1, len(words)), key=lambda k: abs(sum(widths[:k]) - sum(widths[k:])))
        lines = [list(range(best)), list(range(best, len(words)))]
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * .98)
    tw = max(sum(widths[i] for i in ln) + space * (len(ln) - 1) for ln in lines)
    w, h = int(tw) + 2 * pad, lh * len(lines) + 2 * pad
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for li, ln in enumerate(lines):
        x = pad + (tw - (sum(widths[i] for i in ln) + space * (len(ln) - 1))) / 2
        y = pad + li * lh
        for i in ln:
            fill = CAP_GOLD if i == active else (246, 244, 238, 255)
            ImageDraw.Draw(sh).text((x + size * .03, y + size * .06), words[i], font=f, fill=(0, 0, 0, 175))
            ImageDraw.Draw(im).text((x, y), words[i], font=f, fill=fill)
            x += widths[i] + space
    sh = sh.filter(ImageFilter.GaussianBlur(size / 26))
    a = np.asarray(Image.alpha_composite(sh, im)).astype(np.float32)
    a = cv2.resize(a, (max(2, int(a.shape[1] * CAP_XSCALE)), a.shape[0]), interpolation=cv2.INTER_AREA)
    _spr[key] = a[..., [2, 1, 0, 3]]                         # RGBA -> BGRA
    return _spr[key]


def card(lines, size, bg, fg, w=900, pad=34, radius=44, border=(255, 255, 255)):
    """Rounded text card (hook banner / lesson card) -> BGRA float32."""
    f = font(size)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    rows = []
    for para in lines:                                       # har entry nayi line se shuru; andar word-wrap
        cur = ""
        for wd in para.split():
            t = (cur + " " + wd).strip()
            if probe.textlength(t, font=f) > w - 2 * pad and cur:
                rows.append(cur)
                cur = wd
            else:
                cur = t
        rows.append(cur)
    lh = int(size * 1.22)
    h = lh * len(rows) + 2 * pad
    im = Image.new("RGBA", (w + 20, h + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([14, 16, w + 14, h + 16], radius=radius, fill=(0, 0, 0, 120))
    d.rounded_rectangle([6, 6, w + 6, h + 6], radius=radius, fill=bg + (255,), outline=border + (255,), width=6)
    for i, row in enumerate(rows):
        d.text(((w + 12) / 2, 6 + pad + lh * i + lh / 2), row, font=f, fill=fg + (255,), anchor="mm")
    return np.asarray(im).astype(np.float32)[..., [2, 1, 0, 3]]


_phc = {}


def _wrap(d, txt, f, w, maxl=2):
    """Text ko width w mein lapet kar max maxl lines (phone screen ke andar)."""
    rows, cur = [], ""
    for wd in str(txt).split():
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=f) > w and cur:
            rows.append(cur)
            cur = wd
        else:
            cur = t
    rows.append(cur)
    return [r for r in rows if r][:maxl]


def phone_sprite(ph):
    """Phone screen scene (reference video jaisa bada phone): stat (followers) / list (comments) / call / search / text (messages) -> BGRA float32 (cache)."""
    key = json.dumps(ph, sort_keys=True)
    if key in _phc:
        return _phc[key]
    W, H = 640, 1120
    kind, a, b, items = ph.get("kind", "stat"), ph.get("a", ""), ph.get("b", ""), list(ph.get("items") or [])
    im = Image.new("RGBA", (W + 60, H + 60), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    dark = kind == "call"
    scr = (30, 36, 60, 255) if dark else (242, 240, 234, 255)
    ink = (255, 255, 255, 255) if dark else (30, 28, 36, 255)
    sub = (170, 176, 200, 255) if dark else (120, 118, 126, 255)
    d.rounded_rectangle([34, 40, W + 34, H + 40], radius=84, fill=(0, 0, 0, 110))        # parchhai
    d.rounded_rectangle([20, 20, W + 20, H + 20], radius=84, fill=(22, 24, 32, 255))      # bezel
    d.rounded_rectangle([36, 36, W + 4, H + 4], radius=70, fill=scr)                      # screen
    d.rounded_rectangle([cx0 := (W + 40) / 2 - 70, 50, cx0 + 140, 82], radius=16, fill=(22, 24, 32, 255))   # notch
    cx = (W + 40) / 2
    d.text((84, 66), "7:42", font=font(26), fill=sub, anchor="lm")
    if kind == "stat":
        d.ellipse([cx - 85, 190, cx + 85, 360], fill=(168, 168, 176, 255))
        d.text((cx, 410), a or "@you", font=font(46), fill=ink, anchor="mm")
        d.text((cx, 600), b, font=font(170 if len(b) <= 4 else 130 if len(b) <= 6 else 96 if len(b) <= 9 else 70), fill=ink, anchor="mm")
        d.text((cx, 735), (items[0] if items else "FOLLOWERS").upper()[:18], font=font(36), fill=sub, anchor="mm")
    elif kind == "call":
        d.ellipse([cx - 100, 250, cx + 100, 450], fill=(224, 164, 40, 255))
        d.text((cx, 350), (a[:1] or "?").upper(), font=font(110), fill=(255, 255, 255, 255), anchor="mm")
        d.text((cx, 525), a.upper()[:14], font=font(64), fill=ink, anchor="mm")
        d.text((cx, 605), b or "00:04", font=font(40), fill=sub, anchor="mm")
        d.ellipse([cx - 70, 900, cx + 70, 1040], fill=(224, 56, 48, 255))
        d.rounded_rectangle([cx - 30, 960, cx + 30, 980], radius=10, fill=(255, 255, 255, 255))
    else:                                                                                 # list / search / text: header + rows
        head = font(36)
        if kind == "search":
            d.rounded_rectangle([64, 150, W - 24, 240], radius=42, fill=(226, 222, 212, 255))
            d.text((100, 195), (a or "search")[:24], font=font(34), fill=sub, anchor="lm")
        else:
            d.text((84, 150), (a or ("Messages" if kind == "text" else "Comments"))[:26], font=head, fill=ink, anchor="lm")
            d.line([(60, 200), (W - 20, 200)], fill=(210, 208, 200, 255), width=3)
        cols = [(200, 80, 80), (90, 130, 180), (120, 160, 90)]
        f_row = font(36)
        for i, it in enumerate(items[:3]):
            y = 290 + i * 200
            if kind == "list":
                nm, _, tx = it.partition(":")
                nm, tx = (nm, tx) if tx else ("user", it)
                d.ellipse([70, y, 150, y + 80], fill=cols[i % 3] + (255,))
                d.text((180, y + 12), "@" + re.sub(r"\W+", "_", nm.strip().lower())[:14], font=font(28), fill=sub, anchor="lm")
                for j, ln in enumerate(_wrap(d, tx.strip(), f_row, W - 210)):
                    d.text((180, y + 58 + 44 * j), ln, font=f_row, fill=ink, anchor="lm")
            else:                                                                         # search result / message bubble
                left = kind == "search" or i % 2 == 0
                x0, x1 = (64, W - 24) if kind == "search" else ((64, W - 120) if left else (120, W - 24))
                d.rounded_rectangle([x0, y, x1, y + 150], radius=34, fill=(255, 255, 255, 255) if kind == "search" else ((226, 222, 212, 255) if left else (255, 200, 80, 255)))
                for j, ln in enumerate(_wrap(d, it, f_row, x1 - x0 - 50)):
                    d.text((x0 + 26, y + 52 + 46 * j), ln, font=f_row, fill=ink, anchor="lm")
    _phc[key] = np.asarray(im).astype(np.float32)[..., [2, 1, 0, 3]]
    return _phc[key]


_hudc = {}


def hud_board(label, value):
    """Upar-left 'HIGHEST BID $500,000' jaisa board (do rassiyon se latka hua) -> BGRA float32 (cache)."""
    key = ("b", label, value)
    if key in _hudc:
        return _hudc[key]
    pad, hh = 26, 62
    fl, fv = font(34), font(86)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    w = int(max(430, probe.textlength(value, font=fv) + 2 * pad + 20, probe.textlength(label, font=fl) + 2 * pad + 20))
    h = hh + 118
    top = 54                                                  # rassiyon ki lambai
    im = Image.new("RGBA", (w + 24, top + h + 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for x in (w * 0.2, w * 0.8):                              # rassiyan
        d.line([(x + 6, 0), (x + 6, top + 6)], fill=(50, 40, 40, 255), width=5)
    d.rounded_rectangle([14, top + 14, w + 14, top + h + 14], radius=22, fill=(0, 0, 0, 90))
    d.rounded_rectangle([6, top + 6, w + 6, top + h + 6], radius=22, fill=(252, 244, 226, 255), outline=(40, 30, 40, 255), width=6)
    d.rounded_rectangle([6, top + 6, w + 6, top + hh + 6], radius=22, fill=(205, 52, 52, 255), outline=(40, 30, 40, 255), width=6)
    d.rectangle([9, top + hh - 18, w + 3, top + hh + 3], fill=(205, 52, 52, 255))
    d.text(((w + 12) / 2, top + 6 + hh / 2), label, font=fl, fill=(255, 255, 255, 255), anchor="mm")
    d.text(((w + 12) / 2, top + hh + 6 + (h - hh) / 2), value, font=fv, fill=(30, 24, 36, 255), anchor="mm")
    _hudc[key] = np.asarray(im).astype(np.float32)[..., [2, 1, 0, 3]]
    return _hudc[key]


def hud_timer(label, txt):
    """Countdown pill ('MIDNIGHT IN 05:58:43') -> BGRA float32 (cache)."""
    key = ("t", label, txt)
    if key in _hudc:
        if len(_hudc) > 300:
            _hudc.clear()
        return _hudc[key]
    fl, fv = font(30), font(78)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    w = int(max(probe.textlength(label, font=fl), probe.textlength("00:00:00", font=fv)) + 90)
    h = 170
    im = Image.new("RGBA", (w + 24, h + 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([14, 16, w + 14, h + 16], radius=44, fill=(0, 0, 0, 90))
    d.rounded_rectangle([6, 6, w + 6, h + 6], radius=44, fill=(28, 36, 88, 255), outline=(240, 236, 226, 255), width=6)
    d.text(((w + 12) / 2, 46), label, font=fl, fill=(150, 205, 255, 255), anchor="mm")
    d.text(((w + 12) / 2, 108), txt, font=fv, fill=(255, 255, 255, 255), anchor="mm")
    _hudc[key] = np.asarray(im).astype(np.float32)[..., [2, 1, 0, 3]]
    return _hudc[key]


def _tsec(t):
    parts = [int(x) for x in str(t).split(":")]
    return parts[0] * 3600 + parts[1] * 60 + parts[2] if len(parts) == 3 else parts[0] * 60 + parts[1]


def _tfmt(sec, hours):
    sec = max(0, int(sec))
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if hours else f"{sec // 60:02d}:{sec % 60:02d}"


def timer_plan(scenes, infos):
    """Har scene ke shuru par countdown mein kitne second bache (None = timer nahi). Diya hua waqt tabhi maana jata hai jab wo pichle se chhota ho (timer hamesha neeche jaye)."""
    plan, rem = [], None
    for sc, nf in zip(scenes, infos):
        t = (sc.get("hud") or {}).get("timer")
        if t:
            g = _tsec(t)
            if rem is None or g <= rem:
                rem = g
        plan.append(rem)
        if rem is not None:
            rem = max(0, rem - nf["hold"])
    return plan


def blit(frame, spr, cx, cy, scale=1.0, alpha=1.0):
    if scale != 1.0:
        spr = cv2.resize(spr, (max(2, int(spr.shape[1] * scale)), max(2, int(spr.shape[0] * scale))), interpolation=cv2.INTER_LINEAR)
    h, w = spr.shape[:2]
    x0, y0 = int(cx - w / 2), int(cy - h / 2)
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(OW, x0 + w), min(OH, y0 + h)
    if xb <= xa or yb <= ya:
        return
    s = spr[ya - y0:yb - y0, xa - x0:xb - x0]
    a = s[..., 3:4] / 255.0 * alpha
    reg = frame[ya:yb, xa:xb].astype(np.float32)
    frame[ya:yb, xa:xb] = (reg * (1 - a) + s[..., :3] * a).astype(np.uint8)


def make_subscribe():
    im = Image.new("RGBA", (780, 230), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([10, 10, 770, 150], radius=70, fill=(215, 20, 25, 255), outline=(255, 255, 255, 255), width=6)
    d.polygon([(70, 45), (70, 115), (130, 80)], fill=(255, 255, 255, 255))
    d.text((165, 80), "SUBSCRIBE", font=font(66), fill=(255, 255, 255, 255), anchor="lm")
    d.rounded_rectangle([150, 168, 630, 220], radius=24, fill=(8, 8, 14, 215))
    d.text((390, 195), "FOLLOW FOR MORE STORIES", font=font(26), fill=(255, 214, 40, 255), anchor="mm")
    return np.asarray(im).astype(np.float32)[..., [2, 1, 0, 3]]


def caption_groups(infos):
    """Chunks of 1-3 lafz (<= 20 haroof), har lafz ka apna waqt -> [dict(start, end, words=[(txt, s, e)])] global seconds."""
    g = []
    for nf in infos:
        for ln in nf["lines"]:
            cur = []
            for w, a, b in ln["words"]:
                txt = w.upper()
                if cur and (len(cur) >= CAP_WORDS or sum(len(x[0]) for x in cur) + len(txt) > CAP_CHARS or cur[-1][0][-1:] in ".,!?;:"):
                    g.append(cur)
                    cur = []
                cur.append((txt, nf["start"] + a, nf["start"] + b))
            if cur:
                g.append(cur)
    out = [dict(start=c[0][1], end=c[-1][2], words=c) for c in g]
    for k in range(len(out) - 1):
        out[k]["end"] = min(out[k]["end"] + 0.18, out[k + 1]["start"] + 0.02) if out[k]["end"] + 0.18 > out[k + 1]["start"] else out[k]["end"] + 0.18
    return out


_S = {}


def _init(scenes, talks):
    cv2.setNumThreads(1)
    _S["s"], _S["t"] = scenes, talks


def _work(a):
    si, lf = a
    try:
        sc = _S["s"][si]
        eng = cinema if sc.get("rbx") else (flat2d if sc.get("flat") else world)      # cinema = camera rig + roshni + beats (roblox.py ke upar)
        return np.ascontiguousarray(eng.render_scene(lf, FPS, sc, _S["t"][si]))
    except Exception:
        import traceback
        traceback.print_exc()
        return None


def fix_slots(scenes):
    """Room mein agar slot na ho (PART A ke ROOMS ke hisaab se) to 'center'."""
    rooms = getattr(world, "ROOMS", None)
    if not rooms:
        return
    for sc in scenes:
        rm = rooms.get(sc.get("room", "office")) or {}
        available = rm.get("slots", {})
        for c in sc["characters"]:
            if available and c["slot"] not in available:
                c["slot"] = "center"


def fit_voice(scenes, tmp, max_sec=None, min_scenes=12):
    """Awaaz banao. Agar total max_sec se lamba ho to pehle ka code aakhri frames kaat deta tha (end card + 'What do you do?' gayab).
    Ab beech ka sabse lamba scene hata kar dobara banate hain (wav cache se, tez). Pehle 2 aur aakhri 2 scenes kabhi nahi hatte."""
    max_sec = max_sec or MAX_SEC
    vox, infos, total = lipsync.build(scenes, tmp, FPS)
    while total > max_sec and len(scenes) > min_scenes:
        k = max(range(2, len(scenes) - 2), key=lambda i: infos[i]["hold"])
        print(f"[render] {total:.1f}s > {max_sec}s -> scene {k + 1} hata raha hoon: {scenes[k].get('narration', '')!r}", flush=True)
        scenes.pop(k)
        vox, infos, total = lipsync.build(scenes, tmp, FPS)
    return vox, infos, total


def create(data, out_path):
    import story_gen
    t_start = time.time()
    global TRANS
    rbx = data.get("style") == "roblox"                         # Roblox look: toon/roblox.py avatars + maps
    pov = data.get("style") in ("pov", "roblox")                # reference-video look: koi HUD/hook/subscribe nahi
    if pov:
        scenes = data["scenes"]
        for sc in scenes:
            sc.setdefault("characters", [])
            sc.setdefault("camera_move", "push_in")
            if rbx:
                sc["rbx"] = True
            else:
                sc["flat"] = True
        TRANS = ["cut", "punch", "cut"] if rbx else ["cut"]
    else:
        try:
            scenes = story_gen.clean(data)["scenes"]             # dobara validation (galat naam -> fallback)
        except Exception as e:
            print(f"[render] validation warning: {e} (script.json jaisa hai waisa use ho raha hai)")
            scenes = data["scenes"]
    fix_slots(scenes)
    tmp = tempfile.mkdtemp()
    seed = zlib.crc32(data.get("topic", "x").encode()) % 100000
    if rbx:                                                      # Roblox: tez rhythm (scene ke baad extra khamoshi nahi) - Gemini ki 'duration' ignore
        for k, v in (("LS_LEAD", "0.12"), ("LS_TAIL", "0.16"), ("LS_EXTRA", "0.0"), ("LS_GAP", "0.10")):
            os.environ.setdefault(k, v)
        for sc in scenes:
            if not sc.get("end_card"):
                sc["duration"] = 0.0
    vox, infos, total = fit_voice(scenes, tmp)
    total = min(total, MAX_SEC)
    sc2 = [dict(s, duration=nf["hold"]) for s, nf in zip(scenes, infos)]
    if rbx:                                                      # camera / mood / beats / transition awaaz ke lafzon ke hisaab se
        cinema.plan(sc2, infos, data.get("theme"))
        print("[cinema] cams:", " ".join(s_["cam"] for s_ in sc2), "| beats:", sum(len(s_.get("beats") or []) for s_ in sc2), flush=True)
    counts = [int(round(nf["hold"] * FPS)) for nf in infos]
    starts_f = np.concatenate([[0], np.cumsum(counts)])
    n_frames = min(int(starts_f[-1]), int(total * FPS))
    groups = caption_groups(infos)
    gstart = [g["start"] for g in groups]
    # ---- audio mix
    sub_t0 = max(0.0, total - SUB_SECONDS)
    v44 = np.interp(np.linspace(0, len(vox), int(len(vox) * music.SR / voice.SR), endpoint=False), np.arange(len(vox)), vox).astype(np.float32)
    ev = []
    for i, (s, nf) in enumerate(zip(scenes, infos)):
        if not rbx and i and TRANS[i % len(TRANS)] != "cut":
            ev.append((nf["start"] + 0.02, "whoosh", 0.18))
        if s.get("camera_move") == "closeup_shake":
            ev.append((nf["start"] + 0.05, "thud", 0.8))
    if rbx:
        ev += cinema.sfx_events(sc2, infos)                      # whoosh (whip/punch) + beat par thud
    if not pov:
        ev.append((sub_t0 + 0.05, "ding", 0.6))
    mixed, credit = music.mix(v44, total, data.get("music_mood", "quirky"), seed, ev)
    audio_path = os.path.join(tmp, "mix.wav")
    music.write_wav(audio_path, mixed)
    print(f"[render] audio ok ({total:.1f}s)", flush=True)
    # ---- frames (scenes ke frames parallel processes mein)
    tasks = [(si, lf) for si, c in enumerate(counts) for lf in range(c)][:n_frames]
    procs = max(1, int(os.environ.get("RENDER_PROCS", os.cpu_count() or 2)))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-",
           "-i", audio_path, "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
           "-t", f"{n_frames / FPS:.3f}", "-movflags", "+faststart", os.path.abspath(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    sub = make_subscribe()
    hook_text = (data.get("hook_text") or "").strip()
    hook_spr = card([hook_text.upper()], 78, (40, 214, 255), (20, 14, 30), w=920) if hook_text else None
    fact = (data.get("fact") or "").strip()
    suspense = any(sc.get("narration") for sc in scenes)
    tplan = timer_plan(scenes, infos)
    thours = any(str((sc.get("hud") or {}).get("timer", "")).count(":") == 2 for sc in scenes)
    end_lines = [str(x) for x in (data.get("end_card") or [])]                  # series: 'COMMENT A OR B' ya 'THE END' card
    ser_info = data.get("series") or {}
    badge_spr = card([ser_info["badge"]], 40, (30, 24, 40), WHITE, w=340, pad=16, radius=30, border=YELLOW) if ser_info.get("badge") else None
    lesson_spr = (card(end_lines, 54, (30, 24, 40), (255, 255, 255), w=900, border=(40, 214, 255)) if end_lines else
                  (card(["YOUR TURN" if suspense else "THE LESSON", fact], 52, (30, 24, 40), (255, 255, 255), w=900, border=(40, 214, 255)) if fact else None))
    lesson_t0 = max(0.0, total - 4.4)
    faulthandler.dump_traceback_later(300, repeat=True)
    last, f = None, 0
    pool = mp.get_context("fork").Pool(procs, _init, (sc2, [nf["talk"] for nf in infos]))
    try:
        for fr in pool.imap(_work, tasks, chunksize=3):
            if fr is None:
                fr = last if last is not None else np.zeros((OH, OW, 3), np.uint8)
            last = fr
            if fr.shape[1] != OW or fr.shape[0] != OH:
                fr = cv2.resize(fr, (OW, OH), interpolation=cv2.INTER_CUBIC)
            else:
                fr = fr.copy()
            tg = f / FPS
            si = int(np.searchsorted(starts_f, f, side="right") - 1)
            lt = (f - starts_f[si]) / FPS
            if lt < 0.17 and si > 0:                             # scene badalne par transition (flash / punch-zoom / dip / cut); pehle frame par flash nahi
                q = 1 - lt / 0.17
                tr = sc2[si].get("trans") or TRANS[si % len(TRANS)]
                if tr == "whip":                                 # whip-pan: seedhi motion blur + side ki taraf phisalna
                    fr = cv2.blur(fr, (int(1 + 70 * q * q) | 1, 1))
                    fr = cv2.warpAffine(fr, np.float32([[1, 0, int(q * q * OW * 0.22) * sc2[si].get("trans_dir", 1)], [0, 1, 0]]), (OW, OH), borderMode=cv2.BORDER_REPLICATE)
                elif tr == "flash":
                    fr = cv2.addWeighted(fr, 1 - 0.45 * q * q, np.full_like(fr, 255), 0.45 * q * q, 0)
                elif tr == "dip":
                    fr = (fr * (1 - 0.75 * q * q)).astype(np.uint8)
                elif tr == "punch":
                    fr = cv2.warpAffine(fr, cv2.getRotationMatrix2D((OW / 2, OH / 2), 0, 1 + 0.10 * q), (OW, OH), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            ph = scenes[si].get("phone")
            if ph and not pov:                                      # phone screen: peeche ka scene dhundhla, phone neeche se pop-in
                fr = (fr * 0.32).astype(np.uint8)
                pp = min(1.0, lt / 0.25)
                blit(fr, phone_sprite(ph), OW / 2, 0.47 * OH + (1 - pp) ** 2 * 140, 0.92 * (0.9 + 0.1 * pp), min(1.0, pp * 3))
            if badge_spr is not None:                               # 'PART 2 OF 4' badge (upar-right, Shorts ke icons se neeche)
                blit(fr, badge_spr, OW - 40 - badge_spr.shape[1] / 2, 240, 1.0)
            hud = scenes[si].get("hud")
            if hud and hud.get("value"):
                pv = (scenes[si - 1].get("hud") or {}).get("value") if si else hud["value"]
                pop = 1.0 + 0.12 * max(0.0, 1 - lt / 0.28) if (si and hud["value"] != pv) else 1.0
                spr = hud_board(hud.get("label", "").strip() or "NOW", hud["value"])
                blit(fr, spr, 40 + spr.shape[1] / 2, spr.shape[0] / 2 + 8, pop)
                if tplan[si] is not None:
                    rem = tplan[si] - lt
                    tt = hud_timer(hud.get("timer_label") or "ENDS IN", _tfmt(rem, thours))
                    blit(fr, tt, 40 + tt.shape[1] / 2, spr.shape[0] + 8 + tt.shape[0] / 2 - 6, 1.0)
            k = bisect_right(gstart, tg) - 1
            if k >= 0 and tg < groups[k]["end"] + 0.05:
                ws = groups[k]["words"]
                act = max(i for i, (_, s0, _) in enumerate(ws) if s0 <= tg + 1e-6) if any(s0 <= tg for _, s0, _ in ws) else 0
                spr = sprite([x[0] for x in ws], act)
                pop = (1.0 + 0.14 * max(0.0, 1 - (tg - ws[act][1]) / 0.11)) * min(1.0, 980 / spr.shape[1])
                blit(fr, spr, OW / 2, CAP_Y * OH, pop)
            if tg < HOOK_SECONDS and hook_spr is not None:                 # hook banner: upar se slide-in, phir bahar
                pin = min(1.0, tg / 0.35)
                pout = min(1.0, max(0.0, (HOOK_SECONDS - tg) / 0.30))
                yy = (-0.12 + (0.2 + 0.12) * (1 - (1 - pin) ** 3)) * OH
                blit(fr, hook_spr, OW / 2, yy, 1.0 + 0.02 * np.sin(tg * 9), pout)
            if tg >= lesson_t0 and lesson_spr is not None and tg < sub_t0 + SUB_SECONDS:      # aakhri lesson card
                p = min(1.0, (tg - lesson_t0) / 0.40)
                blit(fr, lesson_spr, OW / 2, 0.40 * OH, (0.6 + 0.4 * (1 - (1 - p) ** 3)), min(1.0, p * 3))
            bar = 0 if pov else int(OW * min(1.0, tg / max(total, 1e-6)))     # progress bar (neeche)
            if bar > 0:
                fr[OH - 14:OH - 4, 0:OW] = (fr[OH - 14:OH - 4, 0:OW] * 0.55).astype(np.uint8)
                fr[OH - 14:OH - 4, 0:bar] = (40, 214, 255)
            if tg >= sub_t0 and not pov:
                p = (tg - sub_t0) / 0.45
                blit(fr, sub, OW / 2, 0.14 * OH, max(0.05, min(1.1, p)) * (1 + 0.025 * np.sin(tg * 6)), min(1.0, p * 3))
            try:
                proc.stdin.write(fr.tobytes())
            except BrokenPipeError:
                break
            f += 1
            if f % 90 == 0:
                print(f"[render] frame {f}/{n_frames} ({time.time() - t_start:.0f}s)", flush=True)
        proc.stdin.close()
    finally:
        pool.terminate()
        faulthandler.cancel_dump_traceback_later()
        try:
            proc.stdin.close()
        except Exception:
            pass
        rc = proc.wait()
    if rc != 0:
        sys.exit(f"ERROR: ffmpeg fail (code {rc})")
    print(f"Video created: {out_path} ({n_frames / FPS:.1f}s, {len(scenes)} scenes, {time.time() - t_start:.0f}s lagay)")
    return credit


def bisect_right(a, x):
    import bisect
    return bisect.bisect_right(a, x)


def main():
    if not os.path.exists("script.json"):
        sys.exit("script.json nahi mila (pehle story_gen.py chalayein)")
    data = json.load(open("script.json", encoding="utf-8"))
    credit = create(data, "output.mp4")
    if credit:
        data["description"] = (data.get("description", "") + "\n\n" + credit).strip()
        json.dump(data, open("script.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
