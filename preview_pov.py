"""preview_pov.py -> preview_pov.png : flat2d ke saare look ek contact sheet mein (reference video se compare karne ke liye)."""
import sys
import cv2
import numpy as np
from toon import flat2d

SC = [
 dict(bg="crowd", bust=dict(who="hero", size="close", back=True, dy=.2), badge="DAY 1 · 4,000,000 FOLLOWERS", camera="none"),
 dict(bg="dark", phone=dict(kind="stat", b="200")),
 dict(bg="dark", phone=dict(kind="stat", b="4.0M", tag="OVERNIGHT")),
 dict(bg="dark", phone=dict(kind="list", a="Comments · 1.2M")),
 dict(bg="color:purple", bust=dict(who="hero", size="close", expr="shock")),
 dict(bg="street", bust=dict(who="hero", size="mid", expr="worry")),
 dict(bg="street", bust=dict(who="woman", size="close", expr="shock"), extra="coffee"),
 dict(bg="crowd", bust=dict(who="hero", size="mid", expr="worry")),
 dict(bg="dark", phone=dict(kind="call", a="Mom", b="calling...")),
 dict(bg="color:brown", bust=dict(who="mom", size="close", expr="cry")),
 dict(bg="dark", phone=dict(kind="search", a="your name")),
 dict(bg="color:green", bust=dict(who="jay", size="close", expr="worry")),
 dict(bg="spot", extra="note"),
 dict(bg="room", end_card=dict(title="WHAT DO YOU DO?")),
]
tiles = []
for s in SC:
    s = dict(s, duration=3.0)
    fr = flat2d.render_scene(60, 30, s, None)
    tiles.append(cv2.resize(fr, (360, 640), interpolation=cv2.INTER_AREA))
rows = [np.hstack(tiles[i:i + 5] + [np.zeros_like(tiles[0])] * (5 - len(tiles[i:i + 5]))) for i in range(0, len(tiles), 5)]
cv2.imwrite(sys.argv[1] if len(sys.argv) > 1 else "preview_pov.png", np.vstack(rows))
print("ok")
