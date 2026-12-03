"""POV-style series (reference video jaisa): "What if you woke up famous... and nobody would tell you why?"

Narrator second person mein bolta hai, screen par flat-2D scenes (phone / chehra / crowd / note), har part ke end par A-or-B card.
story_gen.py is module ko STORY_STYLE=pov par use karta hai: series ka plan (bible), har part ka prompt + schema, validation (clean_pov)
aur part ka aakhri step (finalize_pov: title, end card, description, series state)."""
import datetime
import json
import os
import re

from toon import flat2d

HERE = os.path.dirname(os.path.abspath(__file__))
LEAD = "hero"                                                    # 'you' - har series mein hamesha pehla
POV_WHO = tuple(flat2d.WHO)
POV_ROLES = {
    "hero": "YOU (hoodie, brown hair) - the viewer; the story is told to him as 'you'",
    "mom": "your worried mother, long blonde hair, blue top", "dad": "your calm father in a green jacket",
    "jay": "your best friend, black hair, yellow shirt - knows more than he says", "friend": "another friend in an orange hoodie",
    "woman": "a stranger in a red coat with long dark hair", "kid": "a kid in a purple hoodie who films everything",
    "boss": "your grey-haired boss in a navy suit", "stranger": "a mysterious person in a black hoodie who knows too much",
    "cop": "a police officer in blue", "girl": "a girl with ginger hair and a pink top", "grandpa": "an old man with white hair in a brown coat",
    "teacher": "a teacher with brown hair in a green top", "neighbor": "a neighbour with brown hair and a teal jacket",
}
BGS = ("street", "crowd", "dark", "room", "wake", "spot", "door")
COLORS = tuple(flat2d.COLORS)
SIZES = ("close", "mid", "far")
EXPRS = ("neutral", "worry", "sad", "cry", "shock", "scared", "angry", "smile")
PHONE_KINDS = ("stat", "list", "call", "search", "rec")
EXTRAS = ("coffee", "note")
WPS = 2.7                                                        # narrator ki andazan raftaar (words/sec)
MAX_SEC = float(os.environ.get("POV_MAX_SEC", "56"))             # Short < 59.9s (main.py quality gate)
MIN_SEC = float(os.environ.get("POV_MIN_SEC", "38"))

GENRES = {   # har nayi series ek ALAG genre se; pichle 5 genres dobara nahi aate. Sab PG: koi gore/nafrat/asli log nahi.
    "everyone-knows": "everyone around you suddenly knows something about YOU and nobody will say what (fame, a rumour, a date, a secret)",
    "viral-mystery": "a video, post, photo or message about you goes viral and the comments get stranger by the hour",
    "time-loop": "time slips, messages from tomorrow, a day that repeats, clocks that disagree",
    "missing-person": "someone vanishes or is replaced and only YOU notice; clues hide in ordinary places",
    "conspiracy": "a quiet organisation, a hidden rule, a countdown; people smile too much and answer with the same sentence",
    "uncanny-home": "your own house, phone or car slowly stops behaving normally; familiar things feel slightly wrong",
    "stranger-deal": "a mysterious person offers a tempting deal with a hidden catch revealed part by part",
    "identity-twist": "someone claims to be you, knows you, or you learn you are not who you thought",
    "small-town-secret": "a normal town with a strange tradition that every neighbour knows except you",
    "tech-gone-wrong": "an app, AI, camera or smart device knows too much and starts deciding for you",
    "lost-and-found": "you find an object, key, tape or note that leads through a chain of linked clues",
    "forbidden-rule": "a simple rule appears everywhere ('never answer the 3rd call') and breaking it changes everything",
}
PREMISES = [   # sirf style ke liye (copy nahi): "you" + ajeeb magar believable situation, har part mein stakes badhte hain
    "You woke up famous and nobody will tell you why",
    "Every stranger smiles, says 'thank you' and walks on, and you have no idea what you did",
    "Your best friend says you promised him something huge last week and you remember nothing",
    "You search your own name and the first result is a news story dated tomorrow",
    "Your phone gets a text from your own number: 'Do not go home tonight'",
    "You find a sealed envelope in the mailbox with tomorrow's date and your handwriting",
    "A man in a suit offers you a million dollars to NOT open a door for 24 hours",
    "Every neighbour has a for-sale sign except you",
    "You notice the same stranger in the background of every photo on your phone",
    "A group of people line up outside your door and nobody will say why",
    "Your mom calls crying and says 'I am not allowed to tell you'",
    "Your own face is on a missing-person poster, but you are standing right here",
]

BIBLE_RULES = """You plan a MINI-SERIES of animated 'what would YOU do' Shorts told by a narrator in SECOND PERSON ("What if you woke up...", "You open the comments...").
One part is posted per day. The series has {lo} to {hi} parts, then a brand new series starts. Every part ends on a cliffhanger where YOU must choose A or B; the LAST part pays off every mystery with a satisfying twist.
Reference style (do NOT copy): "What if you woke up famous? But nobody would tell you why." - followers jump from 200 to 4,000,000, 900 missed calls, every comment says 'Thank you', strangers stop and stare, mom cries 'I'm not allowed to tell you', every search result says 'Content unavailable', then a note arrives in your own handwriting.
The topic must feel SUSPICIOUS, mysterious and impossible to scroll past: something is clearly going on, everyone knows except you, the clues are ordinary (phone, comments, calls, search, neighbours, a note). Keep it PG: no gore, no real people or brands, nothing hateful or dangerous to imitate.
Return: title (series name, 3-7 words, curiosity gap), topic (ONE specific sentence logline, must be new), total_parts ({lo}..{hi}), hud_label (ONE short label for the series' running number, max 24 chars, e.g. 'FOLLOWERS', 'MISSED CALLS'), hud_start (its first value, max 14 chars), cast (3-5 exact names from the catalog, 'hero' FIRST, he is YOU), arc (exactly total_parts items: beat = what happens in that part in 1-2 sentences, stakes higher than the part before, no repeats; choice_a / choice_b = the two things YOU could do at the end of that part, max 4 words each; for the last part both = 'THE END').
CAST catalog: {cast}.
"""

RULES = """You write ONE PART of a mini-series of vertical animated 'what would YOU do' Shorts, 42-56 seconds, in the exact style of the reference below.
REFERENCE (Part 1, study the rhythm): "What if you woke up famous? But nobody would tell you why. Your phone won't stop buzzing. Last night, you had 200 followers. This morning, 4 million. 900 missed calls overnight. You open the comments. Every single one says the same thing. Thank you. For what? You step outside. The whole street stops. A woman drops her coffee. A kid starts filming. Someone whispers, It's really him. You ask what you did. They just smile and walk away. You call your mom. She's crying. Sweetheart, I'm not allowed to tell you. Not allowed? By who? You search your own name. Every result says the same thing. Content unavailable. Your best friend Jay finally picks up. He laughs, then goes quiet. You really don't remember? Then the line goes dead. That night, someone slides a note under your door. Four words in your own handwriting. What do you do?"
VOICE: one energetic narrator, SECOND PERSON, present tense. Very short punchy sentences (3-9 words), concrete numbers, a question or a reveal every 2-3 scenes, nothing explained away. Characters never speak; their words sit inside the narration.
Each scene is ONE picture with ONE narration sentence (max 14 words, ~1.2-3.5 s). 20-26 scenes in total, total narration 105-140 words.
SCENE PICTURES (pick exactly one per scene):
 - phone: phone_kind + phone_a / phone_b / phone_items, bg 'dark'. stat: a='@you', b='4.0M', from='200' (count-up), items=['FOLLOWERS']. list: a='Comments · 1.2M', items=['Thank you.', ...] (max 6, each max 4 words). call: a='MOM', b='calling...' or '00:04' or 'call ended'. search: a='your name'. rec: a camera is recording you.
 - face: who (the person's face) + size close|mid|far + expr. Use 'close' for emotional lines, 'mid' with bg 'street' or 'crowd' for public scenes; 'hero' is YOU, 'back':true shows YOU from behind at the start of a crowd scene.
 - crowd / street / wake: a background with or without a face. bg 'color:purple|brown|green|slate|red|teal|blue|night|dim' for tense close-ups; 'room' = bedroom; 'door' = door.
 - extra: 'coffee' (a dropped coffee) or 'note' (a big paper note; note_text = up to 3 handwritten words).
 - tag: optional tiny label under the caption (e.g. 'OVERNIGHT').
Alternate: phone scenes and faces/crowds, never 3 phone scenes in a row, never the same picture twice in a row. At least 5 phone scenes when the premise is phone-related, at least 4 different faces/backgrounds.
SERIES RULES: use ONLY the given cast (same people every part, never a new face). Part 1: hook in the first 2 seconds with a complete odd situation, 'badge' = a short ALL-CAPS line for the top pill (e.g. 'DAY 1 · 4,000,000 FOLLOWERS'). Middle parts: scene 1 starts 'Last time,' and recaps in max 14 words, then a NEW twist at once, escalate harder, end on a NEW cliffhanger, do NOT solve the main mystery. Final part: recap, then pay off EVERY mystery with a satisfying twist, last scene = strong closing line, no cliffhanger.
The last scene you write stops right at the choice moment (the app adds the 'WHAT DO YOU DO? A / B' card by itself; do not write 'Part 2' or 'comment').
Also return: title (35-60 chars, curiosity gap, no part number), description (ONE hook sentence max 140 chars, no hashtags), tags (6-10), music_mood 'mysterious' or 'quirky', topic (specific, new), recap (ONE sentence max 25 words of what happened in THIS part), choice_a / choice_b (max 4 words each, empty for the final part), badge (only Part 1, else empty).
Keep it PG, mysterious and believable. No real people or brands.
Fields per scene: narration, duration, bg, who, size, expr, back, dx, phone_kind, phone_a, phone_b, phone_from, phone_items, extra, note_text, tag.
"""


def cast_catalog():
    return "; ".join(f"{k} = {v}" for k, v in POV_ROLES.items())


def bible_rules(lo, hi):
    return BIBLE_RULES.format(lo=lo, hi=hi, cast=cast_catalog())


def pname(n):
    """Cast naam -> catalog naam (galat naam par None)."""
    n = re.sub(r"[^a-z]", "", str(n or "").lower())
    return n if n in POV_WHO else next((k for k in POV_WHO if n and (k.startswith(n) or n.startswith(k))), None)


def schema(strict=True):
    S = lambda **k: {"type": "STRING", **{a: b for a, b in k.items() if strict or a != "enum"}}
    sc = {"type": "OBJECT", "properties": {
        "narration": S(), "duration": {"type": "NUMBER"}, "bg": S(), "who": S(enum=list(POV_WHO)), "size": S(enum=list(SIZES)), "expr": S(enum=list(EXPRS)),
        "back": {"type": "BOOLEAN"}, "dx": {"type": "NUMBER"}, "phone_kind": S(enum=list(PHONE_KINDS)), "phone_a": S(), "phone_b": S(), "phone_from": S(),
        "phone_items": {"type": "ARRAY", "items": S()}, "extra": S(enum=list(EXTRAS)), "note_text": {"type": "ARRAY", "items": S()}, "tag": S()},
        "required": ["narration", "bg"]}
    return {"type": "OBJECT", "properties": {
        "topic": S(), "title": S(), "description": S(), "tags": {"type": "ARRAY", "items": S()}, "music_mood": S(enum=["mysterious", "quirky"]),
        "recap": S(), "choice_a": S(), "choice_b": S(), "badge": S(), "scenes": {"type": "ARRAY", "items": sc}},
        "required": ["topic", "title", "description", "tags", "music_mood", "scenes"]}


def part_prompt(S, n):
    N = S["total_parts"]
    done = "\n".join(f"Part {p['n']}: {p['recap']} (it ended on the choice: {p.get('choice_a', '')} OR {p.get('choice_b', '')})" for p in S["parts"]) or "(nothing yet, this is Part 1)"
    cast = ", ".join(f"{c} ({POV_ROLES.get(c, '')})" for c in S["cast"])
    return (f"{RULES}\nSERIES: \"{S['title']}\" - {S['topic']}\nTHIS IS PART {n} OF {N}.\nCAST (use ONLY these 'who' names): {cast}.\n"
            f"Running number for the story: '{S['hud_label']}' (last value: '{S.get('hud_value', '')}') - use it on phone screens where it fits.\n"
            f"PLAN FOR THIS PART: {S['arc'][n - 1]['beat']}\nPREVIOUSLY:\n{done}\n")


def _txt(s, limit):
    import story_gen as G
    return G._line(s, limit)


def _scene(raw, cast):
    """Gemini ka ek scene -> flat2d scene dict (galat cheezein safe defaults mein)."""
    narr = _txt(raw.get("narration"), 20)
    if not narr:
        return None
    bg = str(raw.get("bg") or "street").strip().lower()
    if bg.startswith("color:"):
        bg = bg if bg.split(":", 1)[1] in COLORS else "color:slate"
    elif bg not in BGS:
        bg = "street"
    out = {"flat": True, "bg": bg, "narration": narr, "characters": [], "camera_move": "push_in"}
    try:
        out["duration"] = min(max(float(raw.get("duration") or 2.4), 1.0), 5.0)
    except (TypeError, ValueError):
        out["duration"] = 2.4
    pk = raw.get("phone_kind")
    if pk in PHONE_KINDS:
        items = [x for x in (_txt(i, 5) for i in (raw.get("phone_items") or [])[:6]) if x]
        ph = {"kind": pk, "a": _txt(raw.get("phone_a"), 5), "b": _txt(raw.get("phone_b"), 4)}
        if pk == "stat":
            ph["a"] = ph["a"] or "@you"
            if str(raw.get("phone_from") or "").strip():
                ph["b0"], ph["flip"] = str(raw["phone_from"]).strip()[:10], 1.2
            if items:
                ph["items"] = items[:1]
        elif pk == "list":
            ph["items"] = items or ["Thank you."]
            ph.update(t0=0.0, dt=0.42)
        elif pk == "call":
            ph["a"] = ph["a"] or "Unknown"
            ph["b"] = ph["b"] or "calling..."
            if "ended" in ph["b"].lower() or "missed" in ph["b"].lower():
                ph["static"] = True
        elif pk == "search":
            ph["a"] = ph["a"] or "your name"
        out["bg"], out["phone"] = "dark", ph
    else:
        who = pname(raw.get("who")) or LEAD
        if who not in cast and who != LEAD:
            who = next((c for c in cast if c != LEAD), LEAD)
        size = raw.get("size") if raw.get("size") in SIZES else "mid"
        expr = raw.get("expr") if raw.get("expr") in EXPRS else "worry"
        face = bool(raw.get("who")) or bg in ("wake",) or bg.startswith("color:") or bool(raw.get("back"))
        extra = raw.get("extra") if raw.get("extra") in EXTRAS else None
        if extra == "note":
            out["bg"], out["extra"] = "spot", "note"
            nt = [x for x in (_txt(w, 3) for w in (raw.get("note_text") or [])[:3]) if x]
            if nt:
                out["note_text"] = nt
        elif face or bg in ("street", "crowd", "room"):
            bust = {"who": who, "size": size, "expr": expr}
            if raw.get("back"):
                bust.update(back=True, size="close")
            try:
                dx = float(raw.get("dx") or 0)
                if -0.3 <= dx <= 0.3:
                    bust["dx"] = dx
            except (TypeError, ValueError):
                pass
            if bg == "door":
                out["bg"] = "door"
            else:
                out["bust"] = bust
            if extra == "coffee":
                out["extra"] = "coffee"
        if bg == "door":
            out["bg"] = "door"
            out.pop("bust", None)
    tag = _txt(raw.get("tag"), 3).upper()
    if tag and not out.get("phone") or (tag and out.get("phone", {}).get("kind") == "stat"):
        out["tag"] = tag[:16]
    return out


def est_sec(sc):
    w = len(str(sc.get("narration") or "").split())
    return max(w / WPS + 0.55, 1.2)


def clean_pov(d, cast):
    """Gemini response -> script.json ke liye pov scenes (cast se bahar ke chehre cast mein badle). ValueError = dobara try."""
    scenes = [s for s in (_scene(r, cast) for r in (d.get("scenes") or [])[:34]) if s]
    prev = None
    for s in scenes:                                        # lagatar teen phone scenes ya ek jaise do scenes: bust ka expr badlo
        key = json.dumps({k: v for k, v in s.items() if k not in ("narration", "duration")}, sort_keys=True)
        if key == prev and s.get("bust"):
            s["bust"]["expr"] = "shock" if s["bust"].get("expr") != "shock" else "worry"
        prev = key
    if len(scenes) < 16:
        raise ValueError(f"only {len(scenes)} scenes (need 20+)")
    words = sum(len(s["narration"].split()) for s in scenes)
    total = sum(est_sec(s) for s in scenes)
    while total > MAX_SEC and len(scenes) > 16:             # lambi ho to sab se lambi, beech ki, bina-phone scene hatao
        k = max(range(2, len(scenes) - 2), key=lambda i: est_sec(scenes[i]) - (0 if not scenes[i].get("phone") else 1.0))
        total -= est_sec(scenes.pop(k))
    if total > MAX_SEC + 3:
        raise ValueError(f"too long: ~{total:.0f}s (max {MAX_SEC:.0f}s), {words} words")
    if total < MIN_SEC:
        raise ValueError(f"too short: ~{total:.0f}s (min {MIN_SEC:.0f}s)")
    if sum(1 for s in scenes if s.get("phone")) < 2:
        raise ValueError("need at least 2 phone scenes")
    return scenes


def finalize_pov(scenes, raw, S, n):
    """Part ka aakhri step: title, aakhri A/B end card scene, description, series metadata. Returns (script dict, part-info for series.json)."""
    import story_gen as G
    N = S["total_parts"]
    final = n == N
    arc = S["arc"][n - 1]
    a = G._line(raw.get("choice_a"), 4) or arc.get("choice_a", "")
    b = G._line(raw.get("choice_b"), 4) or arc.get("choice_b", "")
    if not final and (not a or not b or a.lower() == b.lower() or a.upper() == "THE END"):
        a, b = "Trust them", "Run"
    badge = re.sub(r"[^\w\s·,.'$%+&-]", "", str(raw.get("badge") or "")).strip().upper()[:30]
    scenes = [dict(s) for s in scenes]
    scenes[0]["badge"] = badge[:30] if (badge and n == 1) else f"PART {n} OF {N}"
    if final:
        card = {"title": "THE END", "a": "", "b": "", "footer": "NEW STORY TOMORROW · FOLLOW"}
        end_narr = "That's the end. A brand new story starts tomorrow."
    else:
        card = {"title": "WHAT DO YOU DO?", "a": a.upper(), "b": b.upper(), "footer": f"COMMENT A OR B · PART {n + 1} NEXT"}
        end_narr = "What do you do?"
    scenes.append({"flat": True, "bg": "room", "narration": end_narr, "duration": 2.4, "characters": [], "camera_move": "push_in", "end_card": card, "camera": "none"})
    title = re.sub(r"\s*#shorts\s*", " ", str(raw.get("title") or S["title"]), flags=re.I).strip()
    title = f"{title[:92 - len(f' (Part {n}/{N})')].rstrip()} (Part {n}/{N})"
    tags = [re.sub(r"[^\w]", "", str(t)).lower() for t in (raw.get("tags") or [])][:6]
    htags = []
    for t in ["shorts", "storytime", "whatif", "animation", "mystery", f"part{n}"] + tags:
        if t and t not in htags and len(t) < 25:
            htags.append(t)
    hook = re.sub(r"#\w+", "", str(raw.get("description") or "")).strip().split("\n")[0].strip()[:160] or title
    lines = [hook, f"\"{S['title']}\" - Part {n} of {N}."]
    import series as ser
    prev = ser.prev_url(S) if n > 1 else ""
    if prev:
        lines.append(f"Missed the last part? {prev}")
    lines.append("That was the final part! A brand new story starts tomorrow - follow so you don't miss it." if final
                 else f"A or B? Comment below and follow so you don't miss Part {n + 1} tomorrow.")
    lines.append(" ".join("#" + t for t in htags[:8]))
    d = {"style": "pov", "topic": str(raw.get("topic") or S["topic"])[:140], "title": title, "hook_text": "", "description": "\n\n".join(lines)[:900],
         "tags": htags[:10], "music_mood": raw.get("music_mood") if raw.get("music_mood") in ("mysterious", "quirky") else "mysterious", "fact": "",
         "series": {"id": S["id"], "title": S["title"], "part": n, "total": N, "final": final, "badge": ""}, "scenes": scenes}
    info = {"n": n, "recap": G._line(raw.get("recap"), 28) or d["topic"], "choice_a": "" if final else a, "choice_b": "" if final else b,
            "hud_value": "", "date": datetime.date.today().isoformat()}
    return d, info


def fallback_part(n):
    """Offline test (ALLOW_FALLBACK): reference video ki poori Part-1 story, har part ke liye."""
    d = json.load(open(os.path.join(HERE, "script_pov_example.json"), encoding="utf-8"))
    sc = [s for s in d["scenes"] if not s.get("end_card")]
    raw = {"topic": d["topic"], "title": "You Woke Up Famous And Nobody Will Tell You Why", "description": "What if you woke up famous... and nobody would tell you why?",
           "tags": ["whatif", "famous", "mystery"], "music_mood": "mysterious", "recap": "You woke up famous and nobody will say why.", "choice_a": "Watch it", "choice_b": "Burn it",
           "badge": "DAY 1 · 4,000,000 FOLLOWERS"}
    return sc, raw


FALLBACK_BIBLE = {"title": "The Day You Went Famous", "topic": "you wake up famous and nobody will tell you why", "total_parts": 4, "hud_label": "FOLLOWERS", "hud_start": "200",
                  "cast": ["hero", "mom", "jay", "woman", "kid"],
                  "arc": [{"beat": "You wake up famous", "choice_a": "Watch it", "choice_b": "Burn it"}, {"beat": "The note", "choice_a": "Call Jay", "choice_b": "Hide"},
                          {"beat": "The crowd", "choice_a": "Run", "choice_b": "Face them"}, {"beat": "The truth", "choice_a": "THE END", "choice_b": "THE END"}]}
