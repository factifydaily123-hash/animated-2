"""Roblox-style series (STORY_STYLE=roblox): narrator 'you' ko kahani sunata hai, screen par blocky Roblox-jaise avatars + 3D-jaise maps
(toon/roblox.py), har part ke end par A-or-B card. API story_pov.py jaisi hai, isliye story_gen.py is module ko seedha use karta hai:
series ka plan (bible), har part ka prompt + schema, validation (clean_pov), aakhri step (finalize_pov), offline fallback."""
import datetime
import json
import os
import re

from toon import roblox as RB

LEAD = "hero"                                                    # 'you' - har series mein hamesha pehla
POV_WHO = tuple(RB.WHO)
POV_ROLES = {
    "hero": "YOU (blue shirt, brown hair) - the viewer; the story is told to him as 'you'",
    "noob": "your clumsy best friend, the classic yellow-head noob in a blue shirt and green pants - funny, loyal",
    "knight": "a tough silver-armoured knight with a red cape - protects the town",
    "mage": "a wise mage in a purple robe and wizard hat with a glowing staff, white hair",
    "redhead": "a mysterious swordswoman with long red hair in a dark red outfit - knows the secret of the swords",
    "rogue": "a hooded rogue in black - sneaky, never says who he works for",
    "king": "the proud king with a gold crown and a red robe - wants the legendary sword",
    "girl": "a brave girl with pink hair and a pink shirt - fast, clever, always one step ahead",
    "guard": "a stern town guard in a green uniform and helmet",
    "ghost": "a pale ghost-like spirit in light blue - appears only in dark places",
    "villain": "the dark sorcerer with a green face and a purple hood - the final enemy",
    "kid": "a cheerful kid with an orange shirt and a red beanie - brings luck",
}
BGS = RB.BGS + tuple("color:" + c for c in RB.COLORS)
SHOTS = ("close", "mid", "far")
ACTIONS = RB.ACTIONS
EXPRS = RB.EXPRS
PROPS = RB.PROPS
GLOWS = tuple(RB.GLOW)
FXS = RB.FXS
CAMS = ("push_in", "pull_out", "pan_left", "pan_right", "orbit", "handheld", "crash_in", "punch_out", "tilt_up", "tilt_down", "float")
MOODS = ("calm", "tense", "shock", "epic", "sad")
STATUSES = ("normal", "hurt", "cursed", "powered")
THEME_GRADES = ("cool", "warm", "neon", "ember", "toxic")
GENRE_THEME = {   # purani series (jinki bible mein theme nahi) ke liye genre se theme
    "time-glitch": ("cyan", "neon"), "haunted-map": ("cyan", "cool"), "monster-map": ("red", "ember"), "strange-rules": ("gold", "cool"), "nameless-player": ("white", "cool"),
    "night-shift": ("blue", "cool"), "forbidden-door": ("purple", "neon"), "missing-players": ("cyan", "cool"), "lying-boss": ("red", "ember"), "mirror-map": ("cyan", "neon"),
    "silent-server": ("white", "cool"), "magic-swords": ("purple", "neon"), "boss-raid": ("red", "ember"), "lost-legendary": ("gold", "warm"), "hidden-power": ("purple", "neon"),
}
WPS = 2.7
MAX_SEC = float(__import__("os").environ.get("POV_MAX_SEC", "56"))
MIN_SEC = float(__import__("os").environ.get("POV_MIN_SEC", "38"))

GENRES = {   # har nayi series ek ALAG genre se; pichle 5 genres dobara nahi aate. Sab PG: koi gore/nafrat/asli log nahi.
    "magic-swords": "a town where every person gets one magic sword with its own power, and YOURS is the one nobody has ever seen",
    "lost-legendary": "a legendary weapon, armour or key hidden in the map; a treasure hunt with rivals and a catch",
    "boss-raid": "a giant boss appears and a small team must beat it; the real danger is hidden in the rules of the fight",
    "obby-survival": "an impossible obstacle course or tower where every stage changes the rules and someone is cheating",
    "haunted-map": "a haunted server, a glitching map or a ghost player that only YOU can see",
    "betrayal-team": "your squad has a secret traitor; clues hide in who wears what and who was where",
    "kingdom-secret": "a kingdom with a hidden law, a missing prince or a king who is not who he seems",
    "hidden-power": "you discover a secret power or item that makes everyone either love or fear you",
    "time-glitch": "a bug repeats the same day, flips the map or sends you messages from the next round",
    "tycoon-twist": "you inherit a strange tycoon or shop whose customers are not normal players",
    "friend-mystery": "your best friend starts acting strange after finding a glowing object",
    "duel-tournament": "a sword tournament where the rules, the prize and the opponent keep changing",
    # --- monster / abnormal / suspicious (Roblox horror-story style, PG: scary but no gore) ---
    "monster-map": "a tall monster that only moves when nobody is looking at it; one simple rule keeps you alive and a friend breaks it",
    "strange-rules": "a sign at spawn lists weird rules (never look at the moon, never open door 7, never answer your own name); one rule is a lie and you must find which",
    "nameless-player": "a player with no name joins the server and copies everything you do, one second late; then he starts to do it FIRST",
    "night-shift": "you take a night job in a Roblox hotel or shop; the guests are slightly wrong, the clock stops and the rules change at 3 AM",
    "forbidden-door": "a locked door that was never in the map and a key that appears in your pocket; behind it, something already knows your name",
    "missing-players": "players vanish one by one and nobody else notices; the player count never changes and you are next",
    "lying-boss": "a giant boss that only attacks players who lie; everybody in your squad has a secret",
    "mirror-map": "a map with mirrors where your reflection moves on its own and tries to swap places with you",
    "silent-server": "the chat goes quiet, every player freezes, and only you can still move; something walks through the crowd",
}
PREMISES = [   # sirf style ke liye (copy nahi)
    "You pull a sword from a stone and every player in the town freezes",
    "Everyone in town has a legendary sword, but yours looks like a plain stick that is slowly starting to glow",
    "You find a door in the map that was not there yesterday and your best friend says it is a bug, but it knocks back",
    "A hooded stranger offers you a sword for free, but only if you never use it at night",
    "The giant sword in the town square disappears and every player's inventory is suddenly empty except yours",
    "You win a tournament and the prize is a sword that whispers your name",
    "The player count says 12, but you can only see 11, and one of them is not breathing... not moving at all",
    "A sign at spawn says: Rule 1, never run at night. Rule 2, never look back. Rule 3 is scratched out",
    "Every night at 3 AM the same player stands at the edge of the map and waves at you, a little closer each time",
    "A ghost player follows you across every map and writes one word in chat each time",
    "The king announces that the strongest sword is hidden inside one of you, and you are the only one who is shaking",
]

SIMPLE_WORDS = """
LANGUAGE (very important, the audience is 8-16 year olds and many are not native English speakers):
 - Use ONLY easy everyday words a 10-year-old knows. Short words win: 'hide' not 'conceal', 'strong' not 'powerful', 'drink' not 'absorb', 'old' not 'ancient', 'show' not 'reveal', 'gone' not 'vanished', 'wake up' not 'awaken'.
 - Sentences of 3-9 words. One idea per sentence. Present tense, 'you'. No fancy or rare words, no long words (max 3 syllables), no idioms, no metaphors.
 - Sound like a friend telling a scary story out loud: 'Knock. Knock. Knock.' 'Something is wrong.' 'Nobody moves.' 'Then you see it.'
 - Never explain the magic with big words. Show it: the stick glows, the floor shakes, the player is gone.
"""
HOOK_RULES = """
HOOK (first scene, first 2 seconds): a COLD OPEN in the middle of the danger, max 9 words, a complete odd or scary fact the viewer must understand instantly.
 Good: 'Everyone in town gets a sword. You get a stick.' / 'The player count says 12. You see 11.' / 'Your reflection just blinked first.' / 'The monster only moves when you blink.'
 Bad: 'Welcome to the story', 'Today we will see', slow weather or setting description, a question as the first line.
 Part 1: the hook is the odd situation. Parts 2+: scene 1 is the recap (max 10 words, starts 'Last time,'), scene 2 is a NEW shock right away.
STORY SHAPE of every part: hook -> something is wrong -> it gets worse -> a rule or clue is shown -> a twist at about 70% -> a NEW question on the last scene. Plant 1 small clue every part (a symbol, a rule, a name) that pays off in the final part. Characters must want something and be afraid of something. The danger must be a monster, a rule, a secret or a betrayal, never just 'a fight'.
"""

BIBLE_RULES = """You plan a MINI-SERIES of animated Roblox-style story Shorts told by a narrator in SECOND PERSON ("You spawn in a town...", "You pick up the sword...").
One part is posted per day. The series has {lo} to {hi} parts, then a brand new series starts. Every part ends on a cliffhanger where YOU must choose A or B; the LAST part pays off every mystery with a satisfying twist.
Reference style (do NOT copy): a Roblox 'magic swords' animation story - a glowing sword monument in a night town, a redhead with a red sword, rival players, a giant boss; fast punchy narration, the world keeps getting stranger.
The visuals are blocky Roblox avatars in 3D-looking maps (town, arena, forest, castle, cave, lava, sky, dungeon): swords, staffs, shields, glows, sparkles, boss fights, chats bubbles, rarity banners. Keep it PG and kid-safe: no gore, no real people or brands, nothing hateful or dangerous to imitate.
The topic must feel EXCITING and impossible to scroll past: a mystery, a secret power, a betrayal or a big fight where something is clearly off and only the next part can explain it.
Return: theme (the VISUAL IDENTITY of the whole series: glow = one signature colour of the magic/danger from [gold, purple, red, blue, green, cyan, pink, white]; grade = colour mood [cool, warm, neon, ember, toxic]; motif = 1-4 words, e.g. 'clock gears'), title (series name, 3-7 words, curiosity gap), topic (ONE specific sentence logline, must be new), total_parts ({lo}..{hi}), hud_label (ONE short label for the series' running number, max 24 chars, e.g. 'SWORDS FOUND', 'LEVEL'), hud_start (its first value, max 14 chars), cast (3-5 exact names from the catalog, 'hero' FIRST, he is YOU), arc (exactly total_parts items: beat = what happens in that part in 1-2 sentences, stakes higher than the part before, no repeats; choice_a / choice_b = the two things YOU could do at the end of that part, max 4 words each; for the last part both = 'THE END').
CAST catalog: {cast}.
Write title, topic and every beat in EASY words (a 10-year-old must understand them). Series shape: Part 1 = odd situation + the first rule/clue + the first monster/danger; middle parts = the rule is broken, a friend is not who he seems, the danger gets closer; second-last part = the biggest shock (the 'wait, WHAT?' reveal); last part = the truth + a satisfying twist. Every part ends with a question the viewer needs answered tomorrow.
"""

RULES = """You write ONE PART of a mini-series of vertical animated Roblox-style story Shorts, 42-56 seconds, narrated by one energetic voice.
REFERENCE rhythm (do NOT copy words): "You spawn in the town square. A giant sword glows in the middle. Every player has one like it. Except you. Then it starts to hum. Your best friend backs away. The redhead draws her blade. She whispers, That sword is not supposed to exist. The ground shakes. A boss rises from the lava. Everyone runs. You grab the glowing sword. It fits your hand. What do you do?"
VOICE: one energetic narrator, SECOND PERSON, present tense. Very short punchy sentences (3-9 words), concrete details, a question or a reveal every 2-3 scenes, nothing explained away. Characters never speak aloud; their words sit inside the narration or in a short chat bubble (field 'say', max 3 words).
{SIMPLE_AND_HOOK}
Each scene is ONE picture with ONE narration sentence (max 14 words, ~1.2-3.5 s). 20-26 scenes in total, total narration 105-140 words.
SCENE PICTURE (every scene):
 - bg: town | arena | forest | castle | cave | lava | sky | dungeon | color:purple|red|teal|blue|night|gold|green|slate (color: only for tense close-ups).
 - shot: close (one avatar, emotional lines) | mid (1-3 avatars) | far (a crowd, 3-4 avatars, the big picture).
 - chars: 1-4 avatars, each {who (cast names only), x (-1 left .. 1 right), z (0 far .. 1 near), action (idle|walk|run|point|raise|swing|jump|scared|fall|wave|cast|sit), expr (smile|worry|shock|sad|angry|cry|smirk), face (1 looks right, -1 looks left), prop (sword|staff|shield|none), glow (gold|purple|red|blue|green|cyan|pink|white), say (optional chat bubble, max 3 words)}.
 - fx (optional): sparkle | shake | flash | boom | embers | lightning | snow. pop (optional rarity banner at the top, max 4 words, e.g. 'LEGENDARY SWORD FOUND'). title (optional big glowing word on screen, max 2 words, e.g. 'LEVEL UP'). tag (optional tiny label under the caption).
CINEMA FIELDS (every scene): mood = calm | tense | shock | epic | sad (the feeling of THIS line: it drives colour, fog, vignette and camera). cam (optional, only for key beats) = push_in (slow, emotional) | crash_in (sudden shock) | punch_out (reveal) | pull_out (loss, loneliness) | orbit (something is wrong) | handheld (action, panic) | pan_left | pan_right | tilt_up (something huge) | tilt_down. chars may also have status = normal | hurt | cursed | powered (carry the status from the CHARACTER STATE below until the story changes it).
EMOTIONAL BEAT MAP of a part: scenes 1-3 = hook (shock, crash_in/punch_out) -> 4-9 = something is wrong (tense, slow push_in) -> 10-16 = it gets worse (handheld/orbit, shock) -> about 70% = the twist (a quiet pull_out then a crash_in) -> last 2 scenes = the new question (tense, close shot, hero's face).
Alternate shots and maps: never the same picture twice in a row, use at least 4 different bg values, 'hero' is YOU, show YOU in at least a third of the scenes. Swords and glows are the star: give important items a bright glow.
SERIES RULES: use ONLY the given cast (same people every part, never a new face). Part 1: hook in the first 2 seconds with a complete odd situation, 'badge' = a short ALL-CAPS line for the top pill (e.g. 'DAY 1 · THE MAGIC SWORD'). Middle parts: scene 1 starts 'Last time,' and recaps in max 14 words, then a NEW twist at once, escalate harder, end on a NEW cliffhanger, do NOT solve the main mystery. Final part: recap, then pay off EVERY mystery with a satisfying twist, last scene = strong closing line, no cliffhanger.
The last scene you write stops right at the choice moment (the app adds the 'WHAT DO YOU DO? A / B' card by itself; do not write 'Part 2' or 'comment').
Also return: end_state (for EVERY cast member: who, prop, glow, status, note max 8 words = what he holds / how he looks at the END of this part), title (35-60 chars, curiosity gap, no part number), description (ONE hook sentence max 140 chars, no hashtags), tags (6-10), music_mood 'mysterious' or 'quirky', topic (specific, new), recap (ONE sentence max 25 words of what happened in THIS part), choice_a / choice_b (max 4 words each, empty for the final part), badge (only Part 1, else empty).
Keep it PG, exciting and believable inside the game world. No real people or brands.
"""

RULES = RULES.replace("{SIMPLE_AND_HOOK}", SIMPLE_WORDS + HOOK_RULES)


# ---------- aasaan alfaaz ka check ----------
FANCY = {   # Gemini ke pasandida 'bade' lafz -> asaan lafz se badalne ko kaho
    "absorb", "absorbs", "absorbed", "absorbing", "ancient", "ominous", "peculiar", "consume", "consumes", "consumed", "essence", "artifact", "artifacts", "entity",
    "eternal", "sinister", "ethereal", "malevolent", "perceive", "sentient", "relic", "descend", "ascend", "unleash", "unleashes", "unleashed", "vanish", "vanishes", "vanished",
    "reveal", "reveals", "revealed", "realm", "behold", "obliterate", "inevitable", "unfortunately", "apparently", "gradually",
    "mysteriously", "tremble", "trembles", "trembling", "illuminate", "illuminates", "shimmering", "grotesque", "colossal", "emerge", "emerges", "emerged", "extraordinary",
}
OK_LONG = {"everything", "everyone", "everybody", "something", "anything", "together", "tomorrow", "yesterday", "different", "important", "legendary", "dangerous", "beautiful",
           "suddenly", "forbidden", "mysterious", "remember", "another", "monster", "monsters", "midnight", "character", "inventory", "tournament", "champion", "behind", "nothing",
           "darkness", "whispers", "whispering", "silence", "silent", "strange", "stranger", "weapon", "player", "players", "server", "friends", "sword", "swords", "castle"}


def _syl(w):
    w = re.sub(r"[^a-z]", "", w.lower())
    if not w:
        return 0
    n = len(re.findall(r"[aeiouy]+", w))
    if w.endswith("e") and not w.endswith(("le", "ee")) and n > 1:
        n -= 1
    return max(1, n)


def hard_words(text):
    """Narration ke mushkil lafz: FANCY list mein hon, ya 4+ syllable / 11+ haroof (OK_LONG ke ilawa)."""
    out = []
    for w in re.findall(r"[A-Za-z']+", text):
        lw = w.lower().strip("'")
        if lw in OK_LONG and lw not in FANCY:
            continue
        if lw in FANCY - OK_LONG or len(lw) >= 11 or _syl(lw) >= 4:
            out.append(lw)
    return out


def check_simple(scenes, max_hard=3, max_long_sentences=3, hook_words=11):
    """Gemini ki story 'aasaan alfaaz + chhote jumle + zordaar hook' par poori na utre to ValueError (story_gen dobara try karta hai, ghalti Gemini ko bata kar)."""
    hard = []
    for s in scenes:
        hard += hard_words(s["narration"])
    uniq = sorted(set(hard))
    if len(hard) > max_hard:
        raise ValueError(f"too many hard words ({', '.join(uniq[:10])}): rewrite the narration with simple everyday words a 10-year-old knows")
    longs = [s["narration"] for s in scenes if len(s["narration"].split()) > 14]
    if len(longs) > max_long_sentences:
        raise ValueError(f"{len(longs)} narration lines are longer than 14 words, e.g. '{longs[0][:60]}': split them into short sentences of 3-9 words")
    first = scenes[0]["narration"]
    if not first.lower().startswith("last time") and len(first.split()) > hook_words:
        raise ValueError(f"hook too long ({len(first.split())} words): the first line must be a punchy cold open of max 9 words")
    if not first.lower().startswith("last time") and first.strip().endswith("?"):
        raise ValueError("hook must be a shocking statement, not a question")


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
    ch = {"type": "OBJECT", "properties": {"who": S(enum=list(POV_WHO)), "x": {"type": "NUMBER"}, "z": {"type": "NUMBER"}, "action": S(enum=list(ACTIONS)),
                                          "expr": S(enum=list(EXPRS)), "face": {"type": "NUMBER"}, "prop": S(enum=list(PROPS)), "glow": S(enum=list(GLOWS)), "say": S(), "status": S(enum=list(STATUSES))},
          "required": ["who"]}
    sc = {"type": "OBJECT", "properties": {"narration": S(), "duration": {"type": "NUMBER"}, "bg": S(), "shot": S(enum=list(SHOTS)), "chars": {"type": "ARRAY", "items": ch},
                                           "fx": S(enum=list(FXS)), "pop": S(), "title": S(), "tag": S(), "mood": S(enum=list(MOODS)), "cam": S(enum=list(CAMS))}, "required": ["narration", "bg", "chars", "mood"]}
    es = {"type": "OBJECT", "properties": {"who": S(enum=list(POV_WHO)), "prop": S(enum=list(PROPS)), "glow": S(enum=list(GLOWS)), "status": S(enum=list(STATUSES)), "note": S()}, "required": ["who"]}
    return {"type": "OBJECT", "properties": {
        "topic": S(), "title": S(), "description": S(), "tags": {"type": "ARRAY", "items": S()}, "music_mood": S(enum=["mysterious", "quirky"]),
        "recap": S(), "choice_a": S(), "choice_b": S(), "badge": S(), "end_state": {"type": "ARRAY", "items": es}, "scenes": {"type": "ARRAY", "items": sc}},
        "required": ["topic", "title", "description", "tags", "music_mood", "scenes"]}


def part_prompt(S, n):
    N = S["total_parts"]
    done = "\n".join(f"Part {p['n']}: {p['recap']} (it ended on the choice: {p.get('choice_a', '')} OR {p.get('choice_b', '')})" for p in S["parts"]) or "(nothing yet, this is Part 1)"
    cast = ", ".join(f"{c} ({POV_ROLES.get(c, '')})" for c in S["cast"])
    return (f"{RULES}\nSERIES: \"{S['title']}\" - {S['topic']}\nTHIS IS PART {n} OF {N}.\nCAST (use ONLY these 'who' names): {cast}.\n"
            f"Running number for the story: '{S['hud_label']}' (last value: '{S.get('hud_value', '')}') - mention it on a 'pop' banner or 'tag' where it fits.\n"
            f"{part_role(n, N)}\nSERIES LOOK (keep it in every part): signature glow '{theme_for(S)['glow']}', colour mood '{theme_for(S)['grade']}', motif '{theme_for(S).get('motif', '')}'. Use that glow for the hero's sword and the main magic.\n"
            f"CHARACTER STATE at the start of this part (keep these items, glows and statuses unless the plan changes them): {state_text(S)}\n"
            f"PLAN FOR THIS PART: {S['arc'][n - 1]['beat']}\nPREVIOUSLY:\n{done}\n")


def _txt(s, limit):
    import story_gen as G
    return G._line(s, limit)


def _num(v, lo, hi, d):
    try:
        return min(max(float(v), lo), hi)
    except (TypeError, ValueError):
        return d


def _scene(raw, cast, prev_bg=None):
    """Gemini ka ek scene -> roblox scene dict (galat cheezein safe defaults mein)."""
    narr = _txt(raw.get("narration"), 20)
    if not narr:
        return None
    bg = str(raw.get("bg") or "town").strip().lower()
    if bg.startswith("color:"):
        bg = bg if bg.split(":", 1)[1] in RB.COLORS else "color:night"
    elif bg not in RB.BGS:
        bg = "town"
    out = {"rbx": True, "bg": bg, "narration": narr, "characters": [], "camera_move": "push_in", "duration": 0.0}
    shot = raw.get("shot") if raw.get("shot") in SHOTS else "mid"
    chars = []
    for c in (raw.get("chars") or [])[:4]:
        if not isinstance(c, dict):
            continue
        who = pname(c.get("who")) or LEAD
        if who not in cast and who != LEAD:
            who = next((k for k in cast if k != LEAD), LEAD)
        d = {"who": who, "action": c.get("action") if c.get("action") in ACTIONS else "idle", "expr": c.get("expr") if c.get("expr") in EXPRS else "smile",
             "prop": c.get("prop") if c.get("prop") in PROPS else "none", "glow": c.get("glow") if c.get("glow") in GLOWS else "gold",
             "face": -1 if _num(c.get("face"), -1, 1, 1) < 0 else 1, "z": _num(c.get("z"), 0.0, 1.0, 0.5),
             "status": c.get("status") if c.get("status") in STATUSES else "normal"}
        if c.get("x") is not None:
            d["x"] = _num(c.get("x"), -1.0, 1.0, 0.0)
        say = _txt(c.get("say"), 3)
        if say:
            d["say"] = say[:22]
        if not any(k["who"] == who for k in chars):         # ek hi insaan do baar nahi
            chars.append(d)
    if not chars:
        chars = [{"who": LEAD, "action": "idle", "expr": "worry", "prop": "none", "glow": "gold", "face": 1, "z": 0.5}]
    if len(chars) == 1:
        shot = shot if shot != "far" else "mid"
    if len(chars) >= 3 and shot == "close":
        shot = "mid"
    out["shot"], out["chars"] = shot, chars
    if raw.get("fx") in FXS:
        out["fx"] = raw["fx"]
    if raw.get("mood") in MOODS:
        out["mood"] = raw["mood"]
    if raw.get("cam") in CAMS:
        out["cam"] = raw["cam"]
    pop = _txt(raw.get("pop"), 4).upper()
    if pop:
        out["pop"] = pop[:30]
    title = _txt(raw.get("title"), 2).upper()
    if title:
        out["title"] = title[:20]
    tag = _txt(raw.get("tag"), 3).upper()
    if tag:
        out["tag"] = tag[:16]
    return out


def est_sec(sc):
    w = len(str(sc.get("narration") or "").split())
    return max(w / WPS + 0.55, 1.2)


def clean_pov(d, cast, S=None):
    """Gemini response -> script.json ke liye roblox scenes. ValueError = dobara try."""
    scenes = [s for s in (_scene(r, cast) for r in (d.get("scenes") or [])[:34]) if s]
    prev = None
    for s in scenes:                                        # ek jaise do scenes lagatar: shot/maap badlo
        key = (s["bg"], s["shot"], tuple(c["who"] for c in s["chars"]))
        if key == prev:
            s["shot"] = "close" if s["shot"] != "close" and len(s["chars"]) < 3 else "far" if len(s["chars"]) > 1 else "mid"
            s["camera"] = "pan"
        prev = (s["bg"], s["shot"], tuple(c["who"] for c in s["chars"]))
    if len(scenes) < 16:
        raise ValueError(f"only {len(scenes)} scenes (need 20+)")
    words = sum(len(s["narration"].split()) for s in scenes)
    total = sum(est_sec(s) for s in scenes)
    while total > MAX_SEC and len(scenes) > 16:
        k = max(range(2, len(scenes) - 2), key=lambda i: est_sec(scenes[i]))
        total -= est_sec(scenes.pop(k))
    if total > MAX_SEC + 3:
        raise ValueError(f"too long: ~{total:.0f}s (max {MAX_SEC:.0f}s), {words} words")
    if total < MIN_SEC:
        raise ValueError(f"too short: ~{total:.0f}s (min {MIN_SEC:.0f}s)")
    if len({s["bg"] for s in scenes}) < 3:
        raise ValueError("need at least 3 different maps (bg)")
    if len({c["who"] for s in scenes for c in s["chars"]}) < 2:
        raise ValueError("need at least 2 different characters")
    if not os.environ.get("SKIP_SIMPLE_CHECK"):
        check_simple(scenes)
    if S:
        apply_state(scenes, S)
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
        a, b = "Grab the sword", "Run"
    badge = re.sub(r"[^\w\s·,.'$%+&-]", "", str(raw.get("badge") or "")).strip().upper()[:30]
    scenes = [dict(s) for s in scenes]
    if n > 1:
        scenes[0]["recap"] = True                                 # 'Last time,...' scene = flashback look (sepia + letterbox)
    if not final:                                                 # cliffhanger sting: aakhri scene par achanak zoom + shock mood
        scenes[-1]["cam"], scenes[-1]["mood"] = "crash_in", "shock"
        scenes[-1].setdefault("fx", "flash")
    else:
        scenes[-1]["cam"], scenes[-1]["mood"] = "pull_out", "epic"
    scenes[0]["badge"] = badge[:30] if (badge and n == 1) else f"PART {n} OF {N}"
    if final:
        card = {"title": "THE END", "a": "", "b": "", "footer": "NEW STORY TOMORROW · FOLLOW"}
        end_narr = "That's the end. A brand new story starts tomorrow."
    else:
        card = {"title": "WHAT DO YOU DO?", "a": a.upper(), "b": b.upper(), "footer": f"COMMENT A OR B · PART {n + 1} NEXT"}
        end_narr = "What do you do?"
    last_bg = scenes[-1]["bg"] if not scenes[-1]["bg"].startswith("color:") else "town"
    scenes.append({"rbx": True, "bg": last_bg, "narration": end_narr, "duration": 2.4, "characters": [], "chars": [{"who": LEAD, "action": "idle", "expr": "worry", "prop": "sword", "glow": "gold"}],
                   "shot": "mid", "camera_move": "push_in", "end_card": card, "camera": "none", "mood": "calm"})
    title = re.sub(r"\s*#shorts\s*", " ", str(raw.get("title") or S["title"]), flags=re.I).strip()
    title = f"{title[:92 - len(f' (Part {n}/{N})')].rstrip()} (Part {n}/{N})"
    tags = [re.sub(r"[^\w]", "", str(t)).lower() for t in (raw.get("tags") or [])][:6]
    htags = []
    for t in ["shorts", "roblox", "robloxstory", "robloxanimation", "storytime", f"part{n}"] + tags:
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
    d = {"style": "roblox", "topic": str(raw.get("topic") or S["topic"])[:140], "title": title, "hook_text": "", "description": "\n\n".join(lines)[:900],
         "tags": htags[:10], "music_mood": raw.get("music_mood") if raw.get("music_mood") in ("mysterious", "quirky") else "mysterious", "fact": "",
         "series": {"id": S["id"], "title": S["title"], "part": n, "total": N, "final": final, "badge": ""}, "theme": theme_for(S), "scenes": scenes}
    info = {"n": n, "recap": G._line(raw.get("recap"), 28) or d["topic"], "choice_a": "" if final else a, "choice_b": "" if final else b,
            "hud_value": "", "date": datetime.date.today().isoformat(), "state": new_state(S, raw, scenes[:-1])}
    return d, info


def _c(who, **k):
    return dict({"who": who}, **k)


FALLBACK_SCENES = [   # offline test (ALLOW_FALLBACK): ek poori Part-1 jaisi chhoti story
    ("You spawn in the town square at midnight.", "town", "far", [_c("hero", x=-0.3, action="idle"), _c("noob", x=0.5, z=0.3, action="wave", say="Hi!"), _c("guard", x=-0.8, z=0.2)], None, None),
    ("A giant sword glows in the middle of the map.", "town", "mid", [_c("hero", action="point", expr="shock", face=1)], "sparkle", "GIANT SWORD"),
    ("Every player here owns one magic sword.", "arena", "far", [_c("knight", x=-0.7, prop="sword", glow="red"), _c("mage", x=-0.2, prop="staff", glow="cyan"), _c("girl", x=0.3, prop="sword", glow="pink"), _c("rogue", x=0.8, prop="sword", glow="green")], "sparkle", None),
    ("Except you.", "color:night", "close", [_c("hero", expr="sad", action="idle")], None, None),
    ("Your best friend laughs and shows you his.", "forest", "mid", [_c("noob", x=0.3, action="raise", prop="sword", glow="gold", expr="smile"), _c("hero", x=-0.4, expr="worry")], "sparkle", None),
    ("Then your empty hand starts to glow.", "town", "close", [_c("hero", action="cast", expr="shock", glow="purple")], "flash", None),
    ("The giant sword hums. Louder. Louder.", "town", "mid", [_c("hero", expr="worry", face=-1), _c("noob", x=0.6, z=0.2, action="scared", expr="shock")], "shake", None),
    ("The redhead draws her blade.", "castle", "close", [_c("redhead", action="swing", prop="sword", glow="red", expr="angry")], None, "LEGENDARY"),
    ("She whispers, That sword should not exist.", "castle", "mid", [_c("redhead", x=0.4, expr="smirk", prop="sword", glow="red"), _c("hero", x=-0.4, expr="worry")], None, None),
    ("The ground cracks open.", "lava", "far", [_c("hero", x=-0.5, action="scared"), _c("knight", x=0.2, action="scared"), _c("girl", x=0.7, action="run")], "embers", None),
    ("A giant boss rises from the lava.", "lava", "mid", [_c("villain", x=0.4, action="cast", glow="red", expr="angry"), _c("hero", x=-0.5, action="scared", expr="shock")], "boom", "BOSS"),
    ("Every player runs. Except you.", "sky", "mid", [_c("hero", action="idle", expr="worry"), _c("noob", x=0.6, action="run", expr="shock", move=1)], None, None),
    ("You grab the glowing sword.", "dungeon", "close", [_c("hero", action="raise", prop="sword", glow="purple", expr="shock")], "sparkle", "NEW SWORD"),
    ("It fits your hand perfectly.", "dungeon", "mid", [_c("hero", action="swing", prop="sword", glow="purple", expr="smirk")], "lightning", None),
    ("Your friend whispers, What did you just do?", "cave", "mid", [_c("noob", x=0.4, expr="shock", action="scared"), _c("hero", x=-0.4, prop="sword", glow="purple")], None, None),
    ("The boss turns. It looks only at you.", "lava", "close", [_c("villain", action="point", expr="angry", glow="red")], "embers", None),
    ("The redhead steps beside you.", "arena", "mid", [_c("redhead", x=0.3, prop="sword", glow="red", expr="smirk"), _c("hero", x=-0.3, prop="sword", glow="purple", expr="worry")], None, None),
    ("She says, There are only two ways out.", "castle", "far", [_c("redhead", x=-0.2, action="point"), _c("hero", x=0.3, expr="worry"), _c("noob", x=0.8, z=0.2)], None, None),
]


def fallback_part(n):
    """Offline test (ALLOW_FALLBACK): chhoti roblox story, har part ke liye."""
    scenes = []
    for narr, bg, shot, chars, fx, pop in FALLBACK_SCENES:
        s = {"narration": narr, "bg": bg, "shot": shot, "chars": chars}
        if fx:
            s["fx"] = fx
        if pop:
            s["pop"] = pop
        scenes.append(s)
    raw = {"topic": "you find a sword nobody has ever seen", "title": "You Found The Sword Nobody Has Ever Seen", "description": "What if your sword was the one that was never supposed to exist?",
           "tags": ["roblox", "swords", "mystery"], "music_mood": "mysterious", "recap": "You grabbed the glowing sword and a boss noticed you.", "choice_a": "Fight the boss", "choice_b": "Run away",
           "badge": "DAY 1 · THE MAGIC SWORD"}
    cast = list(FALLBACK_BIBLE["cast"])
    sc = [_scene(s, cast) for s in scenes]
    return [s for s in sc if s], raw


FALLBACK_BIBLE = {"title": "The Sword Nobody Has Ever Seen", "topic": "you find a magic sword that was never supposed to exist", "total_parts": 4, "hud_label": "SWORDS FOUND", "hud_start": "0",
                  "cast": ["hero", "noob", "redhead", "knight", "villain"],
                  "arc": [{"beat": "You find the glowing sword", "choice_a": "Fight the boss", "choice_b": "Run away"}, {"beat": "The redhead's secret", "choice_a": "Trust her", "choice_b": "Hide"},
                          {"beat": "The king wants it", "choice_a": "Give it", "choice_b": "Keep it"}, {"beat": "The truth about the sword", "choice_a": "THE END", "choice_b": "THE END"}]}


# ---------- series ka visual theme + character state (har part mein wahi look / wahi cheezein) ----------
def clean_theme(raw):
    """Gemini ka theme -> safe dict: glow (series ki signature roshni), grade (colour mood), motif (chhota lafz)."""
    raw = raw if isinstance(raw, dict) else {}
    return {"glow": raw.get("glow") if raw.get("glow") in GLOWS else "gold", "grade": raw.get("grade") if raw.get("grade") in THEME_GRADES else "cool",
            "motif": _txt(raw.get("motif"), 5)}


def theme_for(S):
    if S.get("theme"):
        return clean_theme(S["theme"])
    g, gr = GENRE_THEME.get(S.get("genre"), ("gold", "cool"))
    return {"glow": g, "grade": gr, "motif": ""}


def state_text(S):
    st = S.get("state") or {}
    if not st:
        return "(no state yet: Part 1 - YOU start with empty hands unless the plan says otherwise)"
    rows = []
    for who in S["cast"]:
        e = st.get(who)
        if e:
            rows.append(f"{who}: holds {e.get('prop', 'none')}" + (f" (glow {e.get('glow')})" if e.get("prop", "none") != "none" else "") + f", status {e.get('status', 'normal')}" + (f", note: {e['note']}" if e.get("note") else ""))
    return "; ".join(rows)


PART_ROLES = {
    "first": "PART 1 = THE HOOK. Cold open on the strangest moment (curiosity gap). Show what YOU want, plant ONE unexplained clue (object, rule, symbol) that pays off in the last part. Open a loop: something is shown that the viewer cannot explain. End on a cliffhanger of type DANGER-ARRIVES or MYSTERY-REVEALED.",
    "mid": ["PART ROLE = ESCALATE. Flip what the last part meant (a reversal), raise the cost of failure (a friend, a prize or time is at risk), a doubt about one ally. Cliffhanger type: A TRUSTED CHARACTER LOOKS WRONG.",
            "PART ROLE = TWIST. The biggest shock so far: a secret identity, a broken rule or the real rule. Give the viewer 1 answer but 2 new questions. Cliffhanger type: A CHOICE THAT COSTS SOMETHING.",
            "PART ROLE = NO WAY BACK. Something is lost, the plan fails, the enemy is closer than ever. The clue from Part 1 shows up again with a new meaning. Cliffhanger type: THE DANGER IS ALREADY HERE."],
    "last": "FINAL PART = PAYOFF. Climax in the first half, then the truth: pay off the Part 1 clue with a satisfying twist, show how each character changed, a strong emotional closing line. No cliffhanger.",
}


def part_role(n, N):
    if n == 1:
        return PART_ROLES["first"]
    if n == N:
        return PART_ROLES["last"]
    return PART_ROLES["mid"][(n - 2) % len(PART_ROLES["mid"])]


def apply_state(scenes, S):
    """Pichle part ki state (glow, status, cheez) is part ke scenes par lagao: character wohi talwar / wohi zakhm / wohi aura ke saath dikhe."""
    st = (S or {}).get("state") or {}
    th = theme_for(S or {})
    seen = set()
    for i, s in enumerate(scenes):
        for c in s["chars"]:
            e = st.get(c["who"]) or {}
            if c["prop"] != "none":
                c["glow"] = e.get("glow") if e.get("glow") in GLOWS and c["glow"] == "gold" else c["glow"]
                if c["who"] == LEAD and c["glow"] == "gold" and not e.get("glow"):
                    c["glow"] = th["glow"]                       # hero ki talwar = series ki signature roshni
            if c["who"] not in seen:
                seen.add(c["who"])
                if i < 3 and c["prop"] == "none" and e.get("prop") in ("sword", "staff", "shield") and c["action"] not in ("run", "fall", "scared"):
                    c["prop"], c["glow"] = e["prop"], e.get("glow") if e.get("glow") in GLOWS else c["glow"]
            if e.get("status") in ("hurt", "cursed", "powered") and c.get("status") in (None, "normal") and not S.get("_state_cleared"):
                c["status"] = e["status"]


def new_state(S, raw, scenes):
    """Is part ke baad ki state: scenes mein aakhri baar jo dikha + Gemini ka end_state (wohi jeetta hai)."""
    st = {k: dict(v) for k, v in (S.get("state") or {}).items()}
    for s in scenes:
        for c in s["chars"]:
            e = st.setdefault(c["who"], {})
            e["prop"], e["glow"], e["status"] = c["prop"], c["glow"], c.get("status") or "normal"
    for it in (raw.get("end_state") or []):
        if not isinstance(it, dict):
            continue
        who = pname(it.get("who"))
        if not who:
            continue
        e = st.setdefault(who, {})
        if it.get("prop") in PROPS:
            e["prop"] = it["prop"]
        if it.get("glow") in GLOWS:
            e["glow"] = it["glow"]
        if it.get("status") in STATUSES:
            e["status"] = it["status"]
        note = _txt(it.get("note"), 10)
        if note:
            e["note"] = note
    return {k: v for k, v in st.items() if k in S["cast"]}
