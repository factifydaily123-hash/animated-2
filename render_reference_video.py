"""Reference video ko flat2d engine se dobara banata hai (1080x1920). Usage: python render_video.py OUT.mp4 [t0 t1]"""
import os, sys, subprocess, math
os.environ["TOON_W"], os.environ["TOON_H"] = "1080", "1920"
PROJ = "/tmp/claude-0/-home-claude/0a154cd2-2a03-5c93-a119-88038451a8c8/scratchpad/proj/animated-4-main"
sys.path.insert(0, PROJ)
import cv2, numpy as np
from toon import flat2d as F
import render_story as RS

FPS, OW, OH = 30, 1080, 1920
REF = "/mnt/user-data/attachments/0a154cd2-2a03-5c93-a119-88038451a8c8/a736a369-A_or_B_Drop_your_answer_below__Follow_for_part_2._famous_wakeup_whatif_animation_storytim.mp4"
TOTAL = 62.087

hero = lambda size, expr, **k: dict(who="hero", size=size, expr=expr, **k)
SCENES = [
 (0.00, 3.72, dict(bg="crowd", bust=dict(who="hero", size="close", back=True, dy=.2), badge="DAY 1 · 4,000,000 FOLLOWERS")),
 (3.72, 5.60, dict(bg="wake", camera="none", bust=hero("mid", "worry"))),
 (5.60, 11.87, dict(phone=dict(kind="stat", a="@you", b="4.0M", b0="200", flip=3.28, notif_t=3.9, tag="OVERNIGHT", tag_t=3.7))),
 (11.87, 16.55, dict(phone=dict(kind="list", a="Comments · 1.2M", t0=.0, dt=.42, cont=True))),
 (16.55, 17.67, dict(bg="color:purple", bust=hero("close", "shock"))),
 (17.67, 20.57, dict(bg="street", bust=hero("mid", "worry", dy=.02))),
 (20.57, 21.99, dict(bg="street", bust=dict(who="woman", size="close", expr="shock"), extra="coffee")),
 (21.99, 23.65, dict(phone=dict(kind="rec"))),
 (23.25, 25.85, dict(bg="crowd")),
 (25.85, 27.60, dict(bg="crowd", bust=hero("mid", "worry", dy=.02))),
 (27.10, 28.92, dict(bg="street", bust=hero("mid", "sad"))),
 (28.92, 30.68, dict(phone=dict(kind="call", a="Mom", b="calling..."))),
 (30.68, 34.15, dict(bg="color:brown", bust=dict(who="mom", size="close", expr="cry"))),
 (34.15, 36.20, dict(bg="color:red", bust=hero("close", "angry"))),
 (36.20, 41.58, dict(phone=dict(kind="search", a="your name"))),
 (41.58, 43.80, dict(phone=dict(kind="call", a="Jay", b="00:04", static=True))),
 (43.40, 47.95, dict(bg="color:green", bust=dict(who="jay", size="close", expr="smile", expr2="worry", expr2_t=1.3))),
 (47.95, 50.00, dict(phone=dict(kind="call", a="Jay", b="call ended", static=True))),
 (50.00, 52.75, dict(bg="door")),
 (52.75, 57.15, dict(bg="spot", extra="note", note_text=["Don't", "watch", "the video."], note_times=[(2.25, .5), (2.9, .45), (3.3, .6)])),
 (57.15, TOTAL + .1, dict(bg="room", end_card=dict(title="WHAT DO YOU DO?", a="WATCH IT", b="BURN IT", footer="COMMENT A OR B · PART 2 NEXT"))),
]
CAPS = [
 (0.0, .64, "WHAT IF YOU WOKE UP"), (.64, 1.65, "FAMOUS?"), (1.65, 2.95, "BUT NOBODY WOULD TELL YOU"), (2.95, 3.65, "WHY."),
 (3.72, 5.55, "YOUR PHONE WON'T STOP BUZZING."), (5.6, 6.25, "LAST NIGHT,"), (6.25, 7.95, "YOU HAD 200 FOLLOWERS."), (8.0, 8.85, "THIS MORNING,"),
 (8.85, 9.25, "4 MILLION."), (9.25, 11.85, "900 MISSED CALLS."), (11.9, 12.95, "YOU OPEN THE COMMENTS."), (12.95, 14.2, "EVERY SINGLE ONE SAYS THE"),
 (14.2, 15.25, "SAME THING."), (15.25, 16.5, "THANK YOU."), (16.55, 17.65, "FOR WHAT?"), (17.65, 18.9, "YOU STEP OUTSIDE."),
 (18.95, 20.55, "THE WHOLE STREET STOPS."), (20.6, 21.95, "A WOMAN DROPS HER COFFEE."), (22.0, 23.55, "A KID STARTS FILMING."),
 (23.65, 24.6, "SOMEONE WHISPERS,"), (24.65, 25.85, "\"IT'S REALLY HIM.\""), (26.0, 27.3, "YOU ASK WHAT YOU DID."),
 (27.33, 28.95, "THEY JUST SMILE AND WALK AWAY."), (29.0, 30.6, "YOU CALL YOUR MOM."), (30.67, 31.9, "SHE'S CRYING."),
 (32.0, 32.6, "\"SWEETHEART,"), (32.67, 33.6, "I'M NOT ALLOWED TO TELL"), (33.65, 34.2, "YOU.\""), (34.3, 35.0, "NOT ALLOWED?"),
 (35.3, 36.2, "BY WHO?"), (36.3, 37.6, "YOU SEARCH YOUR OWN NAME."), (37.65, 39.2, "EVERY RESULT SAYS THE SAME"), (39.3, 39.9, "THING."),
 (40.0, 41.55, "CONTENT UNAVAILABLE."), (41.65, 42.9, "YOUR BEST FRIEND JAY FINALLY"), (43.0, 43.85, "PICKS UP."), (44.0, 44.6, "HE LAUGHS,"),
 (44.65, 45.6, "THEN GOES QUIET."), (45.65, 46.25, "WAIT,"), (46.3, 47.9, "YOU REALLY DON'T REMEMBER?"), (48.0, 50.0, "THEN THE LINE GOES DEAD."),
 (50.0, 50.65, "THAT NIGHT,"), (50.67, 51.9, "SOMEONE SLIDES A NOTE UNDER"), (52.0, 52.95, "YOUR DOOR."), (53.0, 54.25, "FOUR WORDS IN YOUR OWN"),
 (54.3, 55.6, "HANDWRITING."),
]


def active_scenes(t):
    return [i for i, (a, b, _) in enumerate(SCENES) if a <= t < b]


def scene_frame(i, t):
    a, b, sp = SCENES[i]
    sc = dict(sp, duration=b - a)
    return F.render_scene(int(round((t - a) * FPS)), FPS, sc, None)


def caption(fr, t):
    for (a, b, txt) in CAPS:
        if a <= t < b:
            words = txt.split()
            wt = np.array([max(2, len(w)) for w in words], float)
            edges = a + (b - a) * 0.92 * np.concatenate([[0], np.cumsum(wt)]) / wt.sum()
            act = int(np.searchsorted(edges, t, side="right") - 1)
            act = max(0, min(len(words) - 1, act))
            spr = RS.sprite(words, act, 96, 1000)
            k = min(1.0, (t - a) / .09)
            RS.blit(fr, spr, OW / 2, RS.CAP_Y * OH, .94 + .06 * k, min(1.0, .3 + (t - a) / .08))
            return


def frame(n):
    t = n / FPS
    act = active_scenes(t)
    if not act:
        act = [len(SCENES) - 1]
    if len(act) == 1:
        fr = scene_frame(act[0], t)
    else:
        i, j = act[0], act[-1]
        f1, f2 = scene_frame(i, t), scene_frame(j, t)
        w = min(1.0, max(0.0, (t - SCENES[j][0]) / max(.05, SCENES[i][1] - SCENES[j][0])))
        fr = cv2.addWeighted(f1, 1 - w, f2, w, 0)
    caption(fr, t)
    return fr


def _work(n):
    return frame(n).tobytes()


def main():
    out = sys.argv[1]
    n0, n1 = 0, int(TOTAL * FPS)
    if len(sys.argv) > 3:
        n0, n1 = int(float(sys.argv[2]) * FPS), int(float(sys.argv[3]) * FPS)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-"]
    if len(sys.argv) <= 3:
        cmd += ["-i", REF, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "128k", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    import multiprocessing as mp
    with mp.Pool(2, initializer=lambda: cv2.setNumThreads(1)) as pool:
        for k, b in enumerate(pool.imap(_work, range(n0, n1), chunksize=8)):
            p.stdin.write(b)
            if k % 150 == 0:
                print("frame", n0 + k, "/", n1, flush=True)
    p.stdin.close(); p.wait()


if __name__ == "__main__":
    main()
