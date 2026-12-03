"""preview_roblox.py -> preview_roblox.png : Roblox look ka contact sheet (bg + avatars + actions)."""
import os
os.environ.setdefault("TOON_W", "540"); os.environ.setdefault("TOON_H", "960")
import cv2, numpy as np
from toon import roblox as RB

shots = [
    dict(bg="town", shot="mid", fx="sparkle", pop="LEGENDARY SWORD UNLOCKED", chars=[dict(who="hero", action="raise", prop="sword", glow="purple", expr="shock"), dict(who="redhead", x=0.6, z=0.3, action="idle", expr="smirk")]),
    dict(bg="arena", shot="mid", chars=[dict(who="knight", x=-0.5, action="swing", prop="sword", glow="red", expr="angry"), dict(who="mage", x=0.5, action="cast", prop="staff", glow="cyan", say="Run!")]),
    dict(bg="forest", shot="far", chars=[dict(who="noob", x=-0.6, action="walk", move=1), dict(who="hero", x=0.0, action="walk", prop="sword", move=1), dict(who="girl", x=0.6, action="wave")]),
    dict(bg="castle", shot="close", chars=[dict(who="king", action="point", expr="angry", prop="sword", glow="gold")]),
    dict(bg="cave", shot="mid", chars=[dict(who="rogue", x=-0.4, action="scared", expr="shock"), dict(who="kid", x=0.4, action="jump", expr="smile")]),
    dict(bg="lava", shot="mid", fx="embers", chars=[dict(who="villain", x=0.3, action="cast", glow="red"), dict(who="hero", x=-0.4, action="fall", expr="cry")]),
    dict(bg="sky", shot="mid", chars=[dict(who="guard", x=-0.4, prop="shield"), dict(who="ghost", x=0.4, action="wave", say="Hello")]),
    dict(bg="dungeon", shot="mid", title="Level Up", chars=[dict(who="hero", prop="staff", glow="green", expr="worry")]),
]
fr = [RB.render_scene(20 + i * 3, 30, dict(s, duration=3.0), None) for i, s in enumerate(shots)]
fr = [cv2.resize(f, (270, 480)) for f in fr]
sheet = np.vstack([np.hstack(fr[:4]), np.hstack(fr[4:])])
cv2.imwrite("preview_roblox.png", sheet); print("preview_roblox.png", sheet.shape)
