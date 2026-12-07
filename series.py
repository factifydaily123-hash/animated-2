"""Multi-part series ki state: series.json.
Ek series = 3-5 parts, roz ek part. Series khatam hote hi agli run khud nayi series shuru karti hai.
State sirf upload kamyab hone par git mein commit hoti hai (workflow ka 'Save topic history' step), isliye
render/upload fail ho to part number aage nahi badhta aur agli run wohi part dobara banati hai."""
import json
import os

FILE = "series.json"


def load():
    try:
        return json.load(open(FILE, encoding="utf-8"))
    except Exception:
        return None


def save(s):
    json.dump(s, open(FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def active():
    """Adhoori series (abhi parts baqi hain) ya None."""
    s = load()
    if s and int(s.get("done_parts", 0)) < int(s.get("total_parts", 0)):
        return s
    return None


def new(bible, sid):
    """Gemini ke bible se nayi series ki state."""
    return {"id": sid, "title": bible["title"], "topic": bible["topic"], "total_parts": bible["total_parts"], "done_parts": 0,
            "hud_label": bible["hud_label"], "hud_value": bible.get("hud_start", ""), "cast": bible["cast"], "arc": bible["arc"], "theme": bible.get("theme") or {}, "state": {}, "parts": []}


def add_part(s, info):
    """Ek part complete: recap/choices/HUD ki aakhri value yaad rakho (agla part inhi se shuru hota hai)."""
    info = dict(info)
    st = info.pop("state", None)                                 # character state alag rakhi jati hai (agle part ke prompt ke liye)
    if st:
        s["state"] = st
    s["parts"].append(info)
    s["done_parts"] = len(s["parts"])
    if info.get("hud_value"):
        s["hud_value"] = info["hud_value"]
    save(s)


def set_video_id(vid):
    """Upload ke baad aakhri part ki YouTube id likho (agle part ki description mein pichle part ka link jata hai)."""
    s = load()
    if s and s.get("parts"):
        s["parts"][-1]["video_id"] = vid
        save(s)


def prev_url(s):
    """Pichle part ka Shorts link (agar upload ho chuka ho)."""
    for p in reversed(s.get("parts") or []):
        if p.get("video_id"):
            return f"https://youtube.com/shorts/{p['video_id']}"
    return ""
