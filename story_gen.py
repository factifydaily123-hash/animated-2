"""Gemini se naya PARABLE-EXPLAINER short (paisa / psychology / society / history ka ek idea, chhoti allegory duniya mein) ka scene JSON banata hai -> script.json.
Office-comedy nahi. Sirf catalog ke naam allowed hain; galat naam validation mein fallback se theek hote hain."""
import datetime
import json
import zlib
import os
import random
import re
import sys
import time

import requests

import series as ser
if os.environ.get("STORY_STYLE", "pov").strip().lower() == "roblox":     # roblox = blocky Roblox-jaisa look; baaqi sab (series, A/B card, upload) pov jaisa
    import story_roblox as pov
else:
    import story_pov as pov

from toon.characters import CHARS
from toon.props import PROP_NAMES
from toon.world_builder import validate_world_spec, nearest_fixed_room
from toon.rig import EXPRS as RIG_EXPRS

API_KEY = os.environ.get("GEMINI_API_KEY")
MODELS = [m for m in [os.environ.get("GEMINI_MODEL"), "gemini-2.5-flash", "gemini-flash-latest", "gemini-2.5-flash-lite"] if m]
HISTORY, OUT = "history.json", "script.json"

# ---- CATALOG (CONTRACT): inke ilawa koi naam nahi chalta
ROOMS = ("office", "corridor", "break_room", "night_exterior")
MOVES = ("push_in", "pull_out", "orbit", "pan", "tilt", "through_door", "walk_through", "low_angle", "closeup_shake")
SLOTS = ("left", "center", "right", "far", "seat")
EXPRS = tuple(RIG_EXPRS)
GESTURES = ("idle", "wave", "point", "point_up", "shrug", "cheer", "clap", "facepalm", "sad", "type", "talk", "think", "cross", "hold_up", "bow", "jump")
HAND_PROPS = ("phone", "key", "mug", "paper", "laptop", "bag", "umbrella", "food", "coin", "money_bag", "bread", "fish", "apple", "briefcase")
FACING = ("front", "left", "right", "three_quarter")
LOCATIONS = tuple(ROOMS) + ("custom",)
NAMES = tuple(CHARS)
SEAT_ROOMS = {"office"}                 # parable places mein seat nahi
MOODS = ("quirky", "chill")
PHONE_KINDS = ("stat", "list", "call", "search", "text")      # phone-screen scenes (reference video jaise): followers / comments / call / search / messages
STYLE = os.environ.get("STORY_STYLE", "pov").strip().lower()    # "pov" (reference video jaisa flat-2D series, default) | "suspense" (3D + HUD) | "parable" (purana explainer)
POV = STYLE in ("pov", "roblox")
MAX_SEC, MAX_WORDS, WPS = 46.0, 108, 2.5   # short 30-45s (retention behtar); WPS = bolne ki andazan raftaar (words/sec)
MIN_SEC = 25.0                              # isse chhoti story reject (dobara generate)
if STYLE == "suspense":
    MAX_SEC, MAX_WORDS, MIN_SEC = 52.0, 128, 32.0                    # narrator tez aur lagatar bolta hai; Short phir bhi 59s se kam rehti hai
SHOT_ZOOM_NAMES = ("wide", "medium", "close")

# ======================================================================================================== PLACES (ready-made parable duniyaen)
# Gemini sirf "place" ka naam chunta hai; world_spec code banata hai (isse background hamesha valid + rangeen rehta hai). RGB colours.
def _P(env, w, d, h, time, ground, gcol, wall, wcol, props, lights=None, weather="clear", sky=None):
    spec = {"env": env, "size": {"w": w, "d": d, "h": h}, "time": time, "weather": weather, "ground": {"type": ground, "color": gcol},
            "walls": {"pattern": wall, "color": wcol}, "lights": lights or [], "slots": ["left", "center", "right", "far"], "preset": True,
            "props": [{"prop": n, "pos": [round(x * .62, 2), z], "rot": rot, "scale": sc} for n, x, z, rot, sc in props], "custom_props": []}
    if sky:
        spec["sky"] = {"gradient": sky}
    return spec


SUN = [{"kind": "sun", "pos": [6, 12, 4], "color": [255, 240, 205], "intensity": 1.0}]
PRESETS = {
    "village_market": _P("outdoor", 16, 20, 6, "day", "road", [190, 150, 105], "plain", [230, 200, 160],
                         [("shop_front", -6.5, 15, 0, 1.4), ("chai_stall", 6.0, 14, 0, 1.2), ("tree", -7, 8, 0, 1.3), ("fountain", 0, 16, 0, 1.1),
                          ("bench", 6.8, 9, 0, 1), ("street_lamp", -3, 13, 0, 1), ("fence", 7, 18, 0, 1), ("bush", -7, 12, 0, 1)], SUN),
    "island": _P("outdoor", 18, 22, 6, "day", "sand", [238, 208, 140], "plain", [200, 200, 200],
                 [("palm_tree", -7, 10, 0, 1.4), ("palm_tree", 6.5, 12, 0, 1.3), ("palm_tree", -4, 17, 0, 1.2), ("rock_large", 7, 7.5, 0, 1),
                  ("boat", 0, 19, 0, 1.3), ("campfire", -6, 6.5, 0, 1), ("rock", 3.5, 15, 0, 1)], SUN),
    "farm": _P("outdoor", 18, 22, 6, "day", "grass", [110, 190, 80], "plain", [200, 200, 200],
               [("fence", -7, 14, 0, 1.2), ("fence", 0, 17, 0, 1.2), ("fence", 7, 14, 0, 1.2), ("tree", -7.5, 8, 0, 1.4), ("water_tank", 7, 10, 0, 1.2),
                ("bush", 5, 18, 0, 1), ("flower", -3, 16, 0, 1), ("mailbox", 7.5, 6.5, 0, 1)], SUN),
    "city_street": _P("outdoor", 18, 22, 8, "day", "road", [95, 100, 110], "plain", [200, 200, 200],
                      [("building_block", -7, 17, 0, 1.6), ("building_block", 0, 19, 0, 1.8), ("building_block", 7, 17, 0, 1.5), ("bus_stop", -7, 9, 0, 1.1),
                       ("traffic_light", 7.5, 8, 0, 1), ("street_lamp", 4, 12, 0, 1), ("atm", 6.5, 13.5, 0, 1), ("car", -2, 15, 0, 1)], SUN),
    "park": _P("outdoor", 18, 22, 6, "day", "grass", [120, 200, 95], "plain", [200, 200, 200],
               [("fountain", 0, 17, 0, 1.2), ("bench", -7, 10, 0, 1), ("tree", 7, 9, 0, 1.4), ("tree", -7.5, 15, 0, 1.3), ("bush", 6, 16, 0, 1),
                ("picnic_table", 7, 13, 0, 1), ("flower", -3, 14, 0, 1)], SUN),
    "school_yard": _P("outdoor", 18, 22, 6, "day", "concrete", [170, 175, 180], "plain", [200, 200, 200],
                      [("playground", -6.5, 15, 0, 1.2), ("swing", 6.5, 14, 0, 1.2), ("slide", 0, 18, 0, 1.2), ("bench", -7, 8, 0, 1), ("tree", 7.5, 8, 0, 1.3)], SUN),
    "campfire_night": _P("outdoor", 16, 20, 6, "night", "grass", [40, 80, 60], "plain", [60, 60, 80],
                         [("campfire", 0, 14, 0, 1.3), ("tent", -6, 14, 0, 1.3), ("tree", 7, 12, 0, 1.5), ("tree", -7.5, 8, 0, 1.4), ("rock", 5, 16, 0, 1)],
                         [{"kind": "fire", "pos": [0, 1.2, 14], "color": [255, 160, 70], "intensity": 1.4}]),
    "mountain_town": _P("outdoor", 18, 22, 8, "overcast", "snow", [235, 240, 250], "plain", [200, 200, 200],
                        [("mountain", -5, 20, 0, 1.8), ("mountain", 6, 20.5, 0, 1.6), ("tree", -7, 9, 0, 1.3), ("tent", 7, 12, 0, 1.2), ("sign", 5, 7.5, 0, 1)], SUN),
    "harbor": _P("outdoor", 18, 22, 6, "sunset", "concrete", [150, 150, 160], "plain", [200, 200, 200],
                 [("boat", -5, 19, 0, 1.5), ("boat", 5, 20, 0, 1.3), ("bridge", 0, 17, 0, 1.2), ("street_lamp", 7, 9, 0, 1), ("rock_large", -7, 8, 0, 1)],
                 [{"kind": "sun", "pos": [10, 5, 6], "color": [255, 190, 120], "intensity": 1.0}]),
    "classroom": _P("indoor", 12, 14, 4, "day", "wood", [190, 140, 90], "plain", [190, 225, 195],
                    [("whiteboard", 0, 13.7, 0, 1.6), ("school_desk", -3.5, 11, 0, 1), ("school_desk", 3.5, 11, 0, 1), ("bookshelf", -5.5, 13, 0, 1.1),
                     ("clock", 3.5, 13.7, 0, 1), ("plant", 5.2, 12.5, 0, 1)], [{"kind": "panel", "pos": [0, 3.6, 6], "color": [255, 250, 240], "intensity": 1.0}]),
    "living_room": _P("indoor", 12, 14, 4, "day", "wood", [175, 120, 80], "plain", [245, 215, 160],
                      [("sofa", 0, 13, 0, 1.3), ("tv", 4.2, 13.5, 0, 1.2), ("bookshelf", -5, 13, 0, 1.1), ("lamp", -3, 12.5, 0, 1), ("rug", 0, 7.5, 0, 1.6), ("plant", 5.3, 11, 0, 1)],
                      [{"kind": "lamp", "pos": [-3, 2.2, 12], "color": [255, 200, 130], "intensity": 1.0}, {"kind": "panel", "pos": [0, 3.6, 6], "color": [255, 240, 220], "intensity": .6}]),
    "kitchen": _P("indoor", 12, 14, 4, "day", "tile", [235, 230, 215], "tile", [250, 235, 190],
                  [("fridge", -5, 13, 0, 1.2), ("kitchen_counter", 0, 13.5, 0, 1.6), ("table", 4, 9.5, 0, 1.1), ("window", 5.5, 13.7, 0, 1.2), ("mug", 4, 9.5, 0, 1)],
                  [{"kind": "panel", "pos": [0, 3.6, 6], "color": [255, 250, 240], "intensity": 1.0}]),
    "shop_inside": _P("indoor", 12, 14, 4, "day", "wood", [160, 115, 80], "wood", [200, 150, 105],
                      [("cabinet", -4.5, 13, 0, 1.4), ("cabinet", 4.5, 13, 0, 1.4), ("table", 0, 12, 0, 1.5), ("sign", 0, 13.7, 0, 1.2), ("lamp", 5.3, 8, 0, 1)],
                      [{"kind": "lamp", "pos": [0, 3, 8], "color": [255, 215, 150], "intensity": 1.0}]),
}
SUNSET = [{"kind": "sun", "pos": [10, 5, 6], "color": [255, 190, 130], "intensity": 1.0}]
SUBURB_SKY = [[120, 95, 185], [250, 175, 125]]                      # purple -> orange sunset (video jaisa)
PRESETS["suburb_street"] = _P("outdoor", 20, 24, 7, "sunset", "grass", [95, 165, 80], "plain", [200, 200, 200],
                              [("house", -7.5, 19, 0, 1.35), ("house_warm", 0, 21.5, 0, 1.45), ("house_blue", 8, 19, 0, 1.35), ("tree", -5, 12, 0, 1.5),
                               ("tree", 6.2, 13, 0, 1.4), ("mailbox", -2.5, 9, 0, 1), ("bush", 3, 15.5, 0, 1), ("flower", -3.2, 15.5, 0, 1), ("fence", -9, 12.5, 0, 1.2),
                               ("car", 8, 8, 0, 1)], SUNSET, sky=SUBURB_SKY)
PRESETS["front_porch"] = _P("outdoor", 18, 20, 6, "sunset", "grass", [90, 160, 78], "plain", [200, 200, 200],
                            [("house", 0, 14.5, 0, 2.1), ("bush", -5.5, 10.5, 0, 1.2), ("bush", 5.5, 10.5, 0, 1.2), ("flower", -3.5, 9, 0, 1), ("flower", 3.8, 9, 0, 1),
                             ("tree", -8, 12, 0, 1.6), ("mailbox", 5.8, 7.5, 0, 1)], SUNSET, sky=SUBURB_SKY)
PRESETS["street_crowd"] = _P("outdoor", 20, 24, 7, "sunset", "road", [85, 90, 100], "plain", [200, 200, 200],
                             [("house", -8, 20, 0, 1.3), ("house_blue", 8, 20, 0, 1.3), ("police_car", -4, 11, 0, 1.15), ("limo", 4.5, 12, 0, 1.15),
                              ("van", 0, 17, 0, 1.0), ("tree", -8.5, 13, 0, 1.4), ("tree", 8.5, 13.5, 0, 1.4), ("street_lamp", 6.2, 9, 0, 1)], SUNSET, sky=SUBURB_SKY)
for _k, _v in PRESETS.items():
    _v["theme"] = _k
FIXED_PLACES = {"hallway": "corridor", "night_city": "night_exterior", "break_room": "break_room"}   # purane rich fixed rooms (office jaan-boojh kar nahi)
PLACES = tuple(PRESETS) + tuple(FIXED_PLACES)
PLACE_HELP = ("village_market=busy bazaar with shops/fountain | island=sand, palm trees, boat | farm=fields and fences | city_street=buildings, bus stop, ATM | "
              "park=fountain, benches | school_yard=playground | campfire_night=night camp | mountain_town=snowy peaks | harbor=boats at sunset | "
              "classroom=whiteboard, desks | living_room=sofa, TV | kitchen=fridge, counter | shop_inside=wooden shop | hallway=long corridor | night_city=skyscraper at night | break_room=cafeteria | "
              "suburb_street=sunset neighbourhood, houses, trees | front_porch=close view of one house front door and lawn | street_crowd=street with police car, limo and van")

# ======================================================================================================== TOPIC BANK (Rick-style explainers)
ROLES = {"harlan": "the rich owner / king / landlord who holds the money or the only resource", "milo": "the ordinary hard-working villager (audience stand-in)",
         "nina": "the clever curious one who asks the key 'but why?' question", "dex": "the impulsive young one who copies others and makes the classic mistake",
         "paula": "the rule-maker / banker / judge who sets the system", "gus": "the wise old storyteller who sums up the lesson",
         "ivy": "the sharp trader / merchant who spots opportunities", "bruno": "the strong worker / guard who does the real labour",
         "sultan": "the king / landlord who owns the land and makes the big decisions", "tara": "the little child who asks innocent but sharp questions",
         "sami": "the playful little boy who copies everyone", "rosa": "the village baker who sells the bread", "otto": "the farmer who grows the food",
         "kai": "the fisherman / sailor who knows the sea", "zara": "the scientist / teacher who explains facts", "ravi": "the friendly shopkeeper who sets the prices",
         "nora": "the kind grandmother who remembers old lessons", "felix": "the cunning banker / merchant who lends money",
         "jake": "YOU - the hero camper with a green beanie and red flannel (the story is told to him as 'you')", "cole": "the mysterious man in a black suit and dark glasses",
         "sheriff": "the stern police officer", "lena": "the cheerful neighbour in a pink top", "walt": "the grumpy older neighbour",
         "mia": "the energetic neighbour in a pink hoodie who runs over with news", "ben": "the young guy in an orange tee who films everything on his phone",
         "pops": "the grumpy old neighbour in a brown blazer and round glasses", "viv": "the elderly lady with a silver bun who knows every secret", "tyler": "the curious teen on a skateboard"}

CONCEPTS = [  # (category, concept)
    ("money", "inflation: why the same coin buys less every year"), ("money", "compound interest: the tiny snowball that becomes an avalanche"),
    ("money", "opportunity cost: the price of the thing you did NOT choose"), ("money", "why the rich get richer: assets vs. paying for stuff"),
    ("money", "debt trap: borrowing to repay borrowing"), ("money", "bank run: why a healthy bank can collapse in a day"),
    ("money", "tulip mania and bubbles: when price has nothing to do with value"), ("money", "ponzi scheme: paying old investors with new investors' money"),
    ("money", "barter vs money: why coins were invented"), ("money", "scarcity and price: why water is cheap but diamonds are expensive"),
    ("money", "supply and demand: the village with one baker"), ("money", "sunk cost fallacy: throwing good money after bad"),
    ("money", "lifestyle inflation: earning more but saving the same"), ("money", "emergency fund: the rainy-day pot"), ("money", "time value of money: coin today vs coin tomorrow"),
    ("money", "monopoly: what happens when there is one seller"), ("money", "division of labour: why specializing makes everyone richer"),
    ("money", "comparative advantage: why even the best should trade"), ("money", "diversification: do not carry all eggs in one basket"),
    ("money", "taxes and public goods: who pays for the village well"), ("money", "automation and jobs: the village of infinite pots"),
    ("money", "cheap vs expensive: the true cost of buying cheap twice"), ("money", "side hustle vs. single income: one tree vs. an orchard"),
    ("society", "tragedy of the commons: the shared pasture that dies"), ("society", "network effects: why the last friend to join the app matters most"),
    ("society", "Goodhart's law: when a measure becomes a target it stops being good"), ("society", "cobra effect: a reward that made the problem bigger"),
    ("society", "free rider problem: the one who never chips in"), ("society", "broken windows and small rules that keep a town honest"),
    ("society", "information asymmetry: the seller knows what the buyer cannot see (lemons)"), ("society", "survivorship bias: the planes that never came back"),
    ("society", "prisoner's dilemma: why two sensible people choose badly"), ("society", "bystander effect: everyone watches, nobody helps"),
    ("psychology", "hedonic treadmill: why new things stop feeling new"), ("psychology", "loss aversion: losing hurts twice as much as winning feels good"),
    ("psychology", "anchoring: the first number you hear controls your decision"), ("psychology", "social proof: why we join the longest queue"),
    ("psychology", "Dunning-Kruger: why beginners feel like experts"), ("psychology", "confirmation bias: only finding what you already believe"),
    ("psychology", "procrastination: why the future self always gets the hard job"), ("psychology", "habit loop: cue, routine, reward"),
    ("psychology", "FOMO: the party you were never invited to"), ("psychology", "decision fatigue: why the 20th choice of the day is worse"),
    ("psychology", "imposter feelings: everyone is improvising"), ("psychology", "growth vs fixed mindset: 'not yet' instead of 'can't'"),
    ("psychology", "Parkinson's law: work expands to fill the time given"), ("psychology", "delayed gratification: one marshmallow now or two later"),
    ("psychology", "sunk time: why we stay in the wrong queue"), ("psychology", "paradox of choice: too many options make us unhappy"),
    ("life", "Pareto 80/20: a few things create most results"), ("life", "compounding habits: 1% better every day"), ("life", "Chesterton's fence: do not remove what you don't understand"),
    ("life", "the map is not the territory: plans vs reality"), ("life", "Murphy-proofing: why backups beat optimism"), ("life", "the two arrows: pain you cannot avoid vs the pain you add"),
    ("life", "specialist vs generalist: the fox and the hedgehog"), ("life", "the farmer and the horse: is it good luck or bad luck?"),
    ("history", "why the 24-hour clock / standard time was invented (railways)"), ("history", "how paper money began (Chinese merchants' receipts)"),
    ("history", "the real reason Q-tips carry a warning label"), ("history", "why zero took centuries to be accepted"),
]
SCENARIOS = [
    "You come home from two weeks of camping and a stranger offers to buy your house for far more than it is worth",
    "You find a sealed envelope in your mailbox addressed to you with tomorrow's date on it",
    "A stranger pays your whole restaurant bill and leaves a note saying 'you owe me one'",
    "You win a small online auction and the item arrives with a handwritten warning",
    "Your neighbour hands you the keys to his house and says 'if I don't come back by midnight, open the basement'",
    "A delivery man leaves a package at your door that has your name, your address and a ticking sound",
    "You wake up and every neighbour on your street has a for-sale sign except you",
    "A man in a suit offers you a million dollars to NOT open a door for 24 hours",
    "You find a lottery ticket in an old coat and the numbers match, but the draw closes in one hour",
    "Your car is towed, and the tow truck driver says the person who ordered it is waiting for you",
    "A stranger asks to rent your empty garage for one night and offers an absurd price",
    "You return a lost wallet and the owner offers you a reward that keeps doubling every minute",
    "The whole town suddenly wants to buy the old tree in your backyard",
    "Your phone gets a message: 'Do not go home tonight' from your own number",
    "A famous stranger knocks and asks if he can sleep on your couch tonight, no questions",
    "You inherit a house from a person you have never met, with one rule in the will",
    "A kid sells you a lemonade for $100 and says the price drops every minute you wait",
    "You find a stranger's dog with a collar tag that has YOUR phone number",
    "Your boss offers you a promotion if you can guess one secret before the clock hits zero",
    "A bank calls: someone has been paying off your mortgage secretly for years, and today they want to meet",
    "You notice the same stranger in the background of every photo on your phone",
    "A group of people line up outside your door and nobody will say why",
]
SUSPENSE_PLACES = ["suburb_street", "front_porch", "street_crowd", "living_room", "kitchen", "city_street", "park", "shop_inside"]

FORMATS = ["PARABLE: a tiny allegory world where 2-4 characters live through events that show the idea (never name the idea until the last third)",
           "RICH vs POOR (or Two Paths): two characters make different choices with the same starting resources; time reveals the gap",
           "MYTH vs REALITY: a character confidently states a popular belief, events prove it wrong",
           "ORIGIN STORY: a real invention/rule/event retold with simple characters in a toy-sized setting",
           "WHAT IF: a village adopts a strange rule and we watch it play out day by day",
           "THE TRAP: a character walks step by step into the classic mistake while the storyteller warns us"]
TONES = ["calm storyteller with a dry twist", "slightly dark but clean irony", "wholesome and thought-provoking", "fast, punchy and witty", "mysterious, like an old fable"]
HOOKS = ["a shocking one-line statement about money or people", "a weird question to the viewer", "a scene already mid-disaster", "a bold 'nobody tells you this' line",
         "a tiny paradox ('the more X, the less Y')"]
PLACE_FOR = {"money": ["village_market", "city_street", "shop_inside", "harbor", "island"], "society": ["village_market", "farm", "island", "park", "mountain_town"],
             "psychology": ["park", "classroom", "living_room", "kitchen", "city_street"], "life": ["mountain_town", "farm", "campfire_night", "park", "harbor"],
             "history": ["harbor", "village_market", "classroom", "city_street", "shop_inside"]}

RULES = f"""You write 32-45 second vertical 'parable explainer' Shorts in the style of animated money/psychology/society explainers (like "The Difference Between Rich And Poor", "The Village of Infinite Pots").
NOT office comedy. Never set the story in an office. Each video teaches ONE real idea (given in TODAY'S INGREDIENTS) by acting it out in a small allegory world with 2-4 round-headed characters.
Tell the story only through character dialogue (no separate narrator): the wise-storyteller character may speak to the audience; everyone else speaks in-world. Lines must actually EXPLAIN what is happening, with concrete numbers/objects (coins, pots, fish, apples, days), not jokes about nothing.
Structure: 1) hook in 2 seconds, 2) setup of the tiny world and the starting situation, 3) 3-4 events that escalate the idea, 4) the reveal where the real concept is named in plain words, 5) one punchy last line the viewer remembers. Real-world facts must be accurate; if the idea is a real historical fact, state it correctly.
Output ONLY JSON.
CAST (exact names; roles are suggestions, you may reassign): {'; '.join(f"{k} = {v}" for k, v in ROLES.items())}
PLACES (pick one per scene in the field 'place', exact name): {', '.join(PLACES)}. Meaning: {PLACE_HELP}. Change place only when the story really moves; 1-3 different places per video.
CAMERA MOVES: {', '.join(MOVES)}. Vary moves; outdoor scenes prefer walk_through or orbit.
EXPRESSIONS: {', '.join(EXPRS)}. GESTURES: {', '.join(GESTURES)}. FACING: {', '.join(FACING)}. Hand props (use them to show the idea visually!): {', '.join(HAND_PROPS)}.
Slots: left, center, right, far. Never put two characters in the same slot (seat is not used).
Create 8-12 scenes of 2-4 seconds. Scene 1 hooks within 2 seconds; the last scene is a short punchline. Each scene has 1-3 characters; each speaks at most one line (max 12 words). At most two silent reaction scenes. Total dialogue 75-105 words (the whole video MUST stay under 45 seconds; shorter and punchier keeps viewers watching).
Keep roles consistent for the whole video. Title 35-70 chars and curiosity-driven (e.g. 'The Village Where Everyone Got Poorer'). Description: one hook sentence + 3-5 hashtags like #money #psychology #storytime. Tags 6-10. 'fact' = the one-sentence real lesson. 'topic' must be specific so it never repeats. music_mood quirky or chill.
ACTING: change expressions between scenes (never the same expression twice in a row), use gestures (point, shrug, think, cheer, hold_up, jump) and hand props (coin, money_bag, bread, fish, apple, paper) so the idea is SHOWN, not only said. Use at least 4 different places OR 3 different camera moves.
HOOK: 'hook_text' = the on-screen hook shown in the first 2 seconds, 3-7 words, curiosity-driven, ALL real words (e.g. 'Why The Rich Get Richer', 'This Village Went Broke In 3 Days'). Scene 1's spoken line must match this hook and create a question the viewer wants answered.
TITLE: 35-70 chars, curiosity gap, no clickbait lies. DESCRIPTION: ONE strong hook sentence (max 140 chars) that makes people watch; do not add hashtags there (they are added automatically). 'fact' = the lesson in ONE punchy sentence (max 110 chars), shown on screen at the end.
LOOP ENDING: the very last line must flow back into the very first line so the Short loops seamlessly (e.g. end on an unfinished thought or a question that scene 1 answers, or repeat the opening phrase with new meaning). Never end with a plain goodbye.
PLACE MATCH: choose places that visually match the topic (money/prices -> shop_inside, village_market, city_street; sea/fishing -> harbor, island; crops/patience -> farm; learning -> classroom, school_yard; habits/home -> living_room, kitchen; fear/myths -> campfire_night, mountain_town). Do not use hallway, night_city or break_room unless the idea is truly about work or a city at night.
Scene fields: place, camera_move, duration, characters. Character fields: name, slot, expr, optional gesture, facing, props, line.
"""

RULES_SUSPENSE = f"""You write 40-52 second vertical 'escalating story' Shorts told by a NARRATOR speaking to the viewer in SECOND PERSON ("You come home...", "You laugh, because...").
Style reference: a hypothetical situation where something small turns bigger and stranger every few seconds (the offer rises, the crowd grows, a clock runs down) and the hero ("you") is the only one who does not know why. NOT a lecture, NOT office comedy.
The narrator's text goes in each scene's 'narration' field (max 20 words per scene, short punchy sentences, concrete numbers/objects). Voice: the narrator is ENERGETIC, like a hyped storyteller: short punchy sentences, vivid verbs, at most 2 exclamation marks in the whole story, questions that hook. Characters are silent actors: leave their 'line' empty. A character's quoted words can sit inside the narration ("Five hundred thousand, and I'll throw in my car!").
Structure: 1) hook in the first 2 seconds that is a complete odd situation, 2) the first small twist, 3) 4-6 escalations where the stakes, the crowd or the money rise, 4) a late reveal or a cliffhanger, 5) the last scene asks the viewer one question ("What would you do?") or promises Part 2.
HUD (important, it keeps people watching): every scene has hud_label + hud_value, a board that changes as the story escalates (e.g. label 'HIGHEST BID' values '$100,000' -> '$499,000' -> '$2,000,000'; or 'PEOPLE ON YOUR LAWN' '3' -> '10'). Keep the same label for the whole video, change the value 4-8 times, values max 14 characters. From scene 4 on, also give hud_timer as HH:MM:SS countdown (e.g. '05:58:43') with hud_timer_label like 'MIDNIGHT IN' / 'OFFER ENDS IN' (max 16 characters); the timer must go DOWN across scenes.
CAST (exact names; roles are suggestions): {'; '.join(f"{k} = {v}" for k, v in ROLES.items())}. 'jake' is YOU: put him in most scenes. Use 1-4 characters per scene; the crowd grows as the story escalates (wide shots with 3-4 characters).
PLACES (pick one per scene in 'place', exact name): {', '.join(PLACES)}. Meaning: {PLACE_HELP}. Prefer suburb_street, front_porch and street_crowd for outdoor stories; 2-3 different places per video.
CAMERA MOVES: {', '.join(MOVES)}. EXPRESSIONS: {', '.join(EXPRS)}. GESTURES: {', '.join(GESTURES)}. FACING: {', '.join(FACING)}. Hand props: {', '.join(HAND_PROPS)}. Slots: left, center, right, far (never two characters in one slot).
Create 11-15 scenes of 2-4 seconds. Scene 1 is the hook. Change expressions between scenes, use gestures and hand props so the story is SHOWN. 'hook_text' = 3-7 word on-screen hook ALL real words (e.g. 'A Stranger Wants Your House'). Title 35-70 chars, curiosity gap, no lies. Description: ONE hook sentence max 140 chars, no hashtags. 'fact' = one punchy sentence (max 110 chars) shown at the end, the hook for the comments (e.g. 'Would you sell? Comment your price.'). Tags 6-10. music_mood quirky or chill. 'topic' must be specific so it never repeats.
Scene fields: place, camera_move, duration, narration, hud_label, hud_value, hud_timer, hud_timer_label, characters. Character fields: name, slot, expr, optional gesture, facing, props, line (leave empty).
"""

def schema(strict=True):
    S = lambda **k: {"type": "STRING", **{a:b for a,b in k.items() if strict or a != "enum"}}
    ch = {"type":"OBJECT","properties":{
        "name":S(enum=list(NAMES)),"slot":S(enum=list(SLOTS)),"expr":S(enum=list(EXPRS)),
        "gesture":S(enum=list(GESTURES)),"facing":S(enum=list(FACING)),
        "props":{"type":"ARRAY","items":S(enum=list(HAND_PROPS))},"line":S()
    },"required":["name","slot","expr"] + ([] if STYLE == "suspense" else ["line"])}
    sc={"type":"OBJECT","properties":{"place":S(enum=list(PLACES)),"camera_move":S(enum=list(MOVES)),
        "duration":{"type":"NUMBER"},"narration":S(),"hud_label":S(),"hud_value":S(),"hud_timer":S(),"hud_timer_label":S(),
        "phone_kind":S(enum=list(PHONE_KINDS)),"phone_a":S(),"phone_b":S(),"phone_items":{"type":"ARRAY","items":S()},
        "characters":{"type":"ARRAY","items":ch}},
        "required":["place","camera_move","duration","characters"] + (["narration","hud_label","hud_value"] if STYLE == "suspense" else [])}
    return {"type":"OBJECT","properties":{"topic":S(),"title":S(),"hook_text":S(),"description":S(),"fact":S(),"tags":{"type":"ARRAY","items":S()},
        "music_mood":S(enum=list(MOODS)),"recap":S(),"choice_a":S(),"choice_b":S(),"scenes":{"type":"ARRAY","items":sc}},
        "required":["topic","title","hook_text","description","fact","tags","music_mood","scenes"]}



def ask(prompt, sch, max_out=8000, think=1024):
    last = None
    for model in MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        cfg = {"temperature": 1.0, "maxOutputTokens": max_out, "responseMimeType": "application/json", "responseSchema": sch}
        if "2.5-flash" in model:
            cfg["thinkingConfig"] = {"thinkingBudget": think}
            cfg["maxOutputTokens"] = max_out + think
        for attempt in range(3):
            try:
                r = requests.post(url, headers={"x-goog-api-key": API_KEY}, json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": cfg}, timeout=240)
                if r.status_code == 200:
                    cands = r.json().get("candidates") or []
                    parts = (cands[0].get("content") or {}).get("parts") or [] if cands else []
                    txt = "".join(p.get("text", "") for p in parts).strip()
                    if not txt:
                        last = f"{model}: empty answer"
                        continue
                    return json.loads(re.sub(r"^```(?:json)?|```$", "", txt, flags=re.M).strip())
                last = f"{model}: HTTP {r.status_code} {r.text[:160]}"
                if r.status_code in (400, 401, 403, 404):
                    break
                time.sleep(20 if r.status_code == 429 else 5 * (attempt + 1))
            except Exception as e:
                last = f"{model}: {e}"
                time.sleep(4)
    raise RuntimeError(last)


def _words(s):
    return {re.sub(r"(ed|s)$", "", w) for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 3}


def too_similar(topic, past, thr=0.4):
    """Same idea naye alfaaz mein dobara na aaye (exact match ke ilawa overlap bhi dekhta hai)."""
    a = _words(topic)
    for p in past:
        b = _words(p)
        if a and b and len(a & b) / len(a | b) >= thr:
            return True
    return False


def load_history():
    try:
        return json.load(open(HISTORY, encoding="utf-8"))
    except Exception:
        return []


def _pick(v, allowed, default):
    return v if v in allowed else default


def _name(n):
    """Galat/ajeeb naam -> sabse milta catalog naam (prefix/substring), warna None."""
    n = re.sub(r"[^a-z]", "", str(n or "").lower())
    if n in CHARS:
        return n
    return next((k for k in CHARS if n and (k.startswith(n) or n.startswith(k) or CHARS[k]["name"].lower() == n)), None)


def _line(s, limit=14):
    s = re.sub(r"[^\w\s.,!?'\-$%:]", " ", str(s or "").replace("\n", " "))
    s = re.sub(r"\s+", " ", s).strip()
    w = s.split()
    if len(w) > limit:
        s = " ".join(w[:limit]).rstrip(",;:-") + "."
    return s


def _hud(raw, prev):
    """Scene ka HUD board (label/value) + optional countdown (timer, timer_label). Flat hud_* fields ya 'hud' dict dono chalte hain; khali ho to pichla board jari rehta hai."""
    h = raw.get("hud") if isinstance(raw.get("hud"), dict) else {}
    pick = lambda k: str(raw.get("hud_" + k) or h.get(k) or "").strip()
    label = re.sub(r"[^\w\s$%+&'!?-]", "", pick("label")).upper()[:24]
    value = re.sub(r"[^\w\s$%+&.,'!?:/-]", "", pick("value"))[:16]
    timer = pick("timer")
    timer = timer if re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?", timer) else ""
    tlabel = re.sub(r"[^\w\s$%+&'!?-]", "", pick("timer_label")).upper()[:18]
    out = dict(prev or {})
    if label:
        out["label"] = label
    if value:
        out["value"] = value
    if timer:
        out["timer"] = timer
        out["timer_label"] = tlabel or out.get("timer_label") or "ENDS IN"
    elif "timer" in out:
        out.pop("timer")                                        # timer sirf jahan diya gaya wahan re-anchor hota hai; baaki scenes mein render usse chalata rehta hai
    if tlabel and not timer:
        out["timer_label"] = tlabel
    return out if out.get("value") else None


def est_sec(sc):
    """Scene ki andazan lambai (lipsync.py jaisi): bolne ka waqt + thoda reaction."""
    ls = [c["line"] for c in sc["characters"] if c["line"]] + ([sc["narration"]] if sc.get("narration") else [])
    if not ls:
        return min(max(sc["duration"], 1.2), 4.0)
    voiced = sum(len(l.split()) / WPS + 0.18 for l in ls) + 0.3
    return max(voiced + 0.35, min(sc["duration"], voiced + 1.2))


def clean(d):
    """Gemini response ko safe renderer contract mein normalize karo (script.json par dobara chalane par bhi same nateeja)."""
    import copy
    scenes, prev_move, prev_hud = [], None, None
    for raw in (d.get("scenes") or [])[:18]:
        place = str(raw.get("place") or raw.get("location") or raw.get("room") or "park")
        raw_spec = raw.get("world_spec")
        world_spec, location = None, "custom"
        if isinstance(raw_spec, dict) and validate_world_spec(raw_spec) is not None:
            world_spec = raw_spec                                   # pehle se bana hua (preset ya valid custom)
        elif place in PRESETS:
            world_spec = copy.deepcopy(PRESETS[place])
        elif place in FIXED_PLACES:
            location = FIXED_PLACES[place]
        elif place in ROOMS:
            location = place
        elif isinstance(raw_spec, dict):
            location = nearest_fixed_room(raw_spec)
        else:
            world_spec = copy.deepcopy(PRESETS["park"])
        room = location if location in ROOMS else nearest_fixed_room(world_spec)
        move = _pick(raw.get("camera_move"), MOVES, "push_in")
        if move == prev_move:
            move = MOVES[(MOVES.index(move) + 3) % len(MOVES)]
        prev_move = move
        try:
            dur = min(max(float(raw.get("duration", 3)), 1.5), 6.0)
        except (TypeError, ValueError):
            dur = 3.0
        chars, seen, used = [], set(), set()
        for c in (raw.get("characters") or [])[:3]:
            nm = _name(c.get("name"))
            if not nm or nm in seen:
                continue
            seen.add(nm)
            slot = _pick(c.get("slot"), SLOTS, "center")
            if slot == "seat" and (world_spec is not None or room not in SEAT_ROOMS):
                slot = "center"
            hand_props = [v for v in (c.get("props") or []) if v in HAND_PROPS][:3]
            chars.append({"name": nm, "slot": slot, "expr": _pick(c.get("expr"), EXPRS, "smile"),
                          "gesture": _pick(c.get("gesture"), GESTURES, "idle"), "facing": _pick(c.get("facing"), FACING, "front"),
                          "props": hand_props, "line": _line(c.get("line"))})
        for c in chars:
            if c["slot"] in used:
                c["slot"] = next((v for v in ("center", "left", "right", "far") if v not in used), "far")
            used.add(c["slot"])
        narr = _line(raw.get("narration"), 24)
        hud = _hud(raw, prev_hud)
        ph = raw.get("phone") if isinstance(raw.get("phone"), dict) else {}
        pk = _pick(raw.get("phone_kind") or ph.get("kind"), PHONE_KINDS, "")
        phone = None
        if pk:
            its = raw.get("phone_items") or ph.get("items") or []
            phone = {"kind": pk, "a": _line(raw.get("phone_a") or ph.get("a"), 6), "b": _line(raw.get("phone_b") or ph.get("b"), 6),
                     "items": [x for x in (_line(i, 9) for i in list(its)[:3]) if x]}
        if hud:
            prev_hud = {k: v for k, v in hud.items() if k in ("label", "value", "timer_label")}
        if chars:
            item = {"place": place if (place in PLACES or place in ROOMS) else "custom", "room": room, "location": location,
                    "camera_move": move, "duration": round(dur, 1), "characters": chars, "shot": "medium"}
            if narr:
                item["narration"] = narr
            if hud:
                item["hud"] = hud
            if phone:
                item["phone"] = phone
            if world_spec is not None:
                item["world_spec"] = world_spec
            scenes.append(item)
    assign_shots(scenes)
    assign_motion(scenes, str(d.get("topic") or "x"))
    talk = [sc for sc in scenes if sc.get("narration") or any(c["line"] for c in sc["characters"])]
    if len(talk) < 5 or len({c["name"] for sc in scenes for c in sc["characters"]}) < 2:
        raise ValueError("story too short/one character only")
    words = sum(len(c["line"].split()) for sc in scenes for c in sc["characters"]) + sum(len(sc.get("narration", "").split()) for sc in scenes)
    total = sum(est_sec(sc) for sc in scenes)
    if total > MAX_SEC + 8 or words > MAX_WORDS + 25:
        raise ValueError(f"too long: ~{total:.0f}s, {words} words (max {MAX_SEC:.0f}s / {MAX_WORDS} words)")
    if total < MIN_SEC:
        raise ValueError(f"too short: ~{total:.0f}s (min {MIN_SEC:.0f}s)")
    while total > MAX_SEC and len(scenes) > 6:
        k = max(range(1, len(scenes) - 1), key=lambda i: est_sec(scenes[i]) if not (scenes[i].get("narration") or any(c["line"] for c in scenes[i]["characters"])) else est_sec(scenes[i]) - 2)
        total -= est_sec(scenes.pop(k))
    tags = [re.sub(r"[^\w]", "", str(tag))[:30] for tag in (d.get("tags") or [])][:10]
    title = re.sub(r"\s*#shorts\s*", " ", str(d.get("title") or "The Village That Learned The Hard Way"), flags=re.I).strip()[:92]
    fact = str(d.get("fact") or "").strip()[:140]
    hook_text = re.sub(r"[^\w\s'?!,.\-]", "", str(d.get("hook_text") or "")).strip()
    if len(hook_text.split()) > 8 or not hook_text:
        hook_text = " ".join(title.split()[:7])
    out = {"topic": str(d.get("topic") or "a small parable about money")[:140], "title": title, "hook_text": hook_text[:60],
           "description": build_description(d, title, fact), "fact": fact,
           "tags": [tag for tag in tags if tag] or ["money", "psychology", "storytime", "parable", "shorts"],
           "music_mood": _pick(d.get("music_mood"), MOODS, "chill"), "scenes": scenes}
    if not fact:
        out.pop("fact")
    return out


def assign_motion(scenes, seed_txt="x"):
    """Zinda animation: naye aane wale characters side se chal kar aate hain (enter), baaqi idle characters ko halka gesture milta hai.
    Deterministic (topic se seed) taake clean() dobara chale to wahi result aaye."""
    import random
    rnd = random.Random(zlib.crc32(seed_txt.encode()))
    prev = set()
    for i, sc in enumerate(scenes):
        names = {c["name"] for c in sc["characters"]}
        for c in sc["characters"]:
            c.pop("enter", None)
            if i > 0 and c["name"] not in prev and c["slot"] != "far" and rnd.random() < .75:
                c["enter"] = "left" if c["slot"] in ("left", "center") and rnd.random() < .6 else "right"
            if c.get("gesture", "idle") == "idle" and not c.get("enter"):
                ex = c.get("expr")
                pool = {"smug": ["cross", "idle"], "confused": ["think", "shrug"], "shock": ["idle", "hold_up"], "scared": ["idle", "shrug"],
                        "angry": ["point", "cross"], "grin": ["idle", "wave"], "laugh": ["idle", "clap"], "happy": ["wave", "cheer"], "smile": ["idle", "wave", "point"]}.get(ex, ["idle", "shrug"])
                c["gesture"] = rnd.choice(pool)
        prev = names


def assign_shots(scenes):
    """Har scene ko shot size do: close/medium zyada, wide kam (9:16 par wide mein character bohot chhote lagte hain).
    Hook scene = close (chehre ka expression), naye location par establishing wide (max 2), 3 characters = wide."""
    wides, prev = 0, None
    for i, sc in enumerate(scenes):
        n = len(sc["characters"])
        if i == 0:
            shot = "close"
        elif n >= 3:
            shot = "wide"
        elif sc["place"] != prev and wides < 2 and n <= 2:
            shot = "wide"
        elif n == 2:
            shot = "medium"
        else:
            shot = "close" if i % 2 == 0 else "medium"
        wides += shot == "wide"
        sc["shot"] = shot
        prev = sc["place"]


def fact_check(d):
    """Dusri Gemini call: asli duniya ke facts galat/gumrah to nahi? (API error par rok nahi lagti). FACT_CHECK=0 se band."""
    if os.environ.get("FACT_CHECK", "1") == "0" or not API_KEY:
        return True, ""
    talk = " ".join(c["line"] for s in d["scenes"] for c in s["characters"] if c["line"])
    prompt = ("You are a strict fact checker for a short educational video. The story uses invented characters (that is fine). "
              "Judge ONLY the real-world idea and any real facts (dates, names, numbers, causes, cause-and-effect) stated or implied.\n"
              f"Topic: {d['topic']}\nLesson: {d.get('fact', '')}\nNarration: {talk}\n"
              "Return ok=false if any real-world claim is false, misleading or oversimplified into something wrong; otherwise ok=true. "
              "In 'issue' write one short sentence (empty if ok).")
    sch = {"type": "OBJECT", "properties": {"ok": {"type": "BOOLEAN"}, "issue": {"type": "STRING"}}, "required": ["ok", "issue"]}
    try:
        r = ask(prompt, sch, max_out=300, think=512)
        return bool(r.get("ok", True)), str(r.get("issue", ""))[:200]
    except Exception as e:
        print(f"[fact_check] skip ({e})")
        return True, ""


def perf_stats(hist):
    return [h for h in hist if isinstance(h.get("views"), int)]


def perf_hint(hist):
    """Pichli videos ke asli views (main.py save karta hai) -> Gemini ko hint: achhi jaisi banao, buri jaisi nahi."""
    it = sorted(perf_stats(hist), key=lambda h: h["views"], reverse=True)
    if len(it) < 6:
        return ""
    f = lambda L: "; ".join(f"{h['title']} ({h['views']} views)" for h in L)
    return f"PERFORMANCE DATA of our past Shorts. Best: {f(it[:3])}. Worst: {f(it[-3:])}. Make the new story closer in hook style and topic type to the best ones, and avoid what the worst ones did.\n"


def best_category(hist):
    it = perf_stats(hist)
    if len(it) < 6:
        return None
    cmap = {c: cat for cat, c in CONCEPTS}
    tot = {}
    for h in it:
        cat = cmap.get(h.get("seed"))
        if cat:
            tot.setdefault(cat, []).append(h["views"])
    return max(tot, key=lambda k: sum(tot[k]) / len(tot[k])) if len(tot) >= 2 else None


PLACE_KEYS = [(("inflat", "bank", "loan", "debt", "interest", "price", "tax", "coin", "money", "wage", "salary", "rent", "profit", "invest"), ["shop_inside", "village_market", "city_street"]),
              (("fish", "ocean", "sea", "commons", "resource", "shared"), ["harbor", "island"]),
              (("farm", "harvest", "seed", "crop", "compound", "patience", "grow"), ["farm", "village_market"]),
              (("learn", "school", "exam", "study", "teach", "knowledge", "skill"), ["classroom", "school_yard", "park"]),
              (("sleep", "habit", "phone", "procrastin", "focus", "routine", "home", "comfort"), ["living_room", "kitchen", "park"]),
              (("fear", "risk", "night", "survive", "myth", "story"), ["campfire_night", "mountain_town"]),
              (("history", "origin", "invent", "empire", "trade"), ["harbor", "village_market", "classroom"])]


def places_for(cat, concept, rnd):
    """Topic ke lafzon se milte places pehle, phir category ke defaults."""
    if concept == "wildcard":
        return rnd.sample(PLACE_FOR[cat], 3)
    text, hit = concept.lower(), []
    for keys, pl in PLACE_KEYS:
        if any(k in text for k in keys):
            hit += [p for p in pl if p not in hit and p in PLACES]
    return (hit + [p for p in PLACE_FOR[cat] if p not in hit])[:3]


def build_description(d, title, fact):
    """Post ki description: hook line + lesson + CTA + hashtags (YouTube Shorts ke liye). Gemini ke hashtags/duplicate lines saaf."""
    raw = str(d.get("description") or "")
    first = re.sub(r"#\w+", "", raw).strip().split("\n")[0].strip()[:200] or title
    words = [re.sub(r"[^\w]", "", str(t_)).lower() for t_ in (d.get("tags") or [])][:5]
    tags = []
    for t_ in ["shorts", "storytime", "animation", "explained", "learnsomethingnew"] + words:
        if t_ and t_ not in tags and len(t_) < 25:
            tags.append(t_)
    parts = [first]
    if fact:
        parts.append(f"The lesson: {fact}")
    if STYLE == "suspense":
        parts.append("A new animated what-would-you-do story every day. Follow so you don't miss the next one.")
        parts.append("What would YOU have done? Tell us in the comments!")
    else:
        parts.append("Follow for a new animated story every day - every one teaches an idea that changes how you see money and people.")
        parts.append("Which character was YOU in this story? Tell us in the comments!")
    parts.append(" ".join("#" + t_ for t_ in tags[:8]))
    return "\n\n".join(parts)[:900]


def _S(place, move, dur, *cs):
    return {"place": place, "camera_move": move, "duration": dur, "characters": [dict(name=n, slot=sl, expr=e, line=l) for n, sl, e, l in cs]}


FALLBACK = {"topic": "inflation: why the same coin buys less every year", "title": "The Village Where Coins Got Lighter", "hook_text": "Why Everything Costs More",
            "description": "Why does everything cost more every year? A tiny village explains. #money #inflation #storytime #Shorts",
            "fact": "When more money is created than goods, each coin buys less: that is inflation.",
            "tags": ["money", "inflation", "economics", "storytime", "parable", "shorts"], "music_mood": "chill", "scenes": [
    _S("village_market", "push_in", 3, ("gus", "center", "smile", "One day, a village noticed bread getting expensive.")),
    _S("village_market", "orbit", 3, ("milo", "left", "sad", "Yesterday bread cost one coin. Today, two.")),
    _S("village_market", "pan", 3, ("ivy", "right", "smile", "Same bread. Same baker. Same flour. Why?")),
    _S("shop_inside", "push_in", 3, ("paula", "center", "grin", "The king printed a thousand new coins.")),
    _S("village_market", "walk_through", 3, ("harlan", "left", "grin", "Now everyone is richer! Look at all this money!"), ("nina", "right", "confused", "But the bakery still makes ten loaves.")),
    _S("village_market", "closeup_shake", 2.5, ("milo", "center", "shock", "More coins chasing the same bread.")),
    _S("village_market", "pull_out", 3, ("ivy", "left", "angry", "So bakers raise the price. Everyone does.")),
    _S("village_market", "low_angle", 3, ("nina", "center", "sad", "My savings are the same number but buy less.")),
    _S("park", "orbit", 3, ("gus", "center", "smile", "That is inflation. Coins did not shrink. Their power did.")),
    _S("park", "push_in", 3, ("gus", "center", "grin", "Money is only worth what it can buy."))]}


def _N(place, move, dur, narr, hud, *cs):
    sc = _S(place, move, dur, *cs)
    sc["narration"] = narr
    sc["hud_label"], sc["hud_value"] = hud[0], hud[1]
    if len(hud) > 2:
        sc["hud_timer"], sc["hud_timer_label"] = hud[2], hud[3]
    return sc


_BID = "HIGHEST BID"
FALLBACK_SUSPENSE = {"topic": "a stranger wants to buy your house after a camping trip", "title": "You Come Home And A Stranger Wants Your House", "hook_text": "A Stranger Wants Your House",
    "description": "You come home from camping and a stranger offers to buy your house. Then it gets stranger.",
    "fact": "Would you sell? Comment your price.", "tags": ["storytime", "whatwouldyoudo", "animation", "mystery", "shorts", "suspense"], "music_mood": "quirky", "scenes": [
    _N("front_porch", "push_in", 3, "You come home from two weeks of camping, and a stranger is waiting at your door.", (_BID, "$0"), ("cole", "center", "smug", ""), ("jake", "left", "confused", "")),
    _N("front_porch", "orbit", 3, "He says he wants to buy your house. Today.", (_BID, "$100,000"), ("cole", "right", "grin", ""), ("jake", "left", "shock", "")),
    _N("suburb_street", "pan", 3, "You laugh, because your house is worth half of that.", (_BID, "$100,000"), ("jake", "center", "laugh", "")),
    _N("suburb_street", "push_in", 3, "Your neighbour leans over the fence. Five hundred thousand, and she'll throw in her car.", (_BID, "$499,000"), ("lena", "right", "grin", ""), ("jake", "left", "shock", "")),
    _N("street_crowd", "pull_out", 3, "Soon there are ten strangers on your lawn, all staring at their phones.", (_BID, "$500,000", "05:58:43", "MIDNIGHT IN"), ("walt", "left", "angry", ""), ("lena", "center", "smile", ""), ("jake", "right", "scared", "")),
    _N("street_crowd", "low_angle", 3, "A black limo rolls in, and a man in a suit steps out with a briefcase.", (_BID, "$2,000,000", "05:58:30", "MIDNIGHT IN"), ("cole", "center", "smug", ""), ("jake", "left", "shock", "")),
    _N("suburb_street", "closeup_shake", 3, "Two million dollars. And you are the only one who doesn't know why.", (_BID, "$2,000,000", "05:58:12", "MIDNIGHT IN"), ("jake", "center", "scared", "")),
    _N("street_crowd", "walk_through", 3, "Then the sheriff arrives, and the crowd goes silent.", (_BID, "HOUSE + BOAT", "05:57:50", "MIDNIGHT IN"), ("sheriff", "center", "angry", ""), ("walt", "right", "scared", "")),
    _N("front_porch", "push_in", 3, "He doesn't want your house. He wants what is buried under it.", (_BID, "HOUSE + BOAT", "05:57:30", "MIDNIGHT IN"), ("sheriff", "right", "smug", ""), ("jake", "left", "shock", "")),
    _N("street_crowd", "pull_out", 3, "Midnight is in six hours. What would you do?", (_BID, "EVERYTHING", "05:57:10", "MIDNIGHT IN"), ("jake", "center", "confused", ""))]}


def pick_suspense(used, hist=None):
    """Suspense style: ek 'what would you do' premise (ya Gemini ka apna naya) + cast + places."""
    rnd = random.SystemRandom()
    forced = os.environ.get("FORCE_SEED", "").strip()
    pool = [x for x in SCENARIOS if x not in used] or SCENARIOS
    wild = (not forced) and rnd.random() < 0.4
    seed = "wildcard" if wild else (forced or rnd.choice(pool))
    idea = ("Invent a FRESH, specific, believable 'what would you do' premise (a stranger, an offer, a package, a neighbour, a crowd, a countdown) that is NOT in this list: "
            + " | ".join(SCENARIOS[:6]) if wild else f"Premise to dramatize: {seed}.")
    cast = ["jake"] + rnd.sample([n for n in NAMES if n != "jake"], rnd.choice((3, 4)))
    return seed, (f"TODAY'S INGREDIENTS. {idea} Tone: {rnd.choice(TONES)}. Opening: {rnd.choice(HOOKS)}. Good places: {', '.join(rnd.sample(SUSPENSE_PLACES, 3))}. "
                  f"Suggested cast: {', '.join(cast)} (jake is YOU; use their roles).")


def pick_ingredients(used, hist=None):
    if STYLE == "suspense":
        return pick_suspense(used, hist)
    """Har run naya combo: concept (aaj tak use na hua) + format + tone + hook + cast + places; 20% wildcard (Gemini khud naya idea chune)."""
    rnd = random.SystemRandom()
    forced = os.environ.get("FORCE_SEED", "").strip()
    pool = [c for c in CONCEPTS if c[1] not in used] or CONCEPTS
    best = best_category(hist or [])
    if best and rnd.random() < 0.5:                          # analytics: jo category chali uski taraf jhukao
        pool = [c for c in pool if c[0] == best] or pool
    wild = (not forced) and rnd.random() < 0.2
    cat, concept = (rnd.choice(list(PLACE_FOR)), "wildcard") if wild else (rnd.choice(pool) if not forced else ("money", forced))
    seed = "wildcard" if wild else concept
    idea = (f"Idea: pick a FRESH, specific, real idea from the category '{cat}' (economics, psychology, society, life or an accurate historical fact) that is NOT a cliche."
            if wild else f"Idea to teach (explain it accurately and concretely): {concept}.")
    cast = rnd.sample(NAMES, rnd.choice((3, 4)))
    places = ", ".join(places_for(cat, concept, rnd))
    return seed, (f"TODAY'S INGREDIENTS. {idea} Story format: {rnd.choice(FORMATS)}. Tone: {rnd.choice(TONES)}. Opening: {rnd.choice(HOOKS)}. "
                  f"Good places for this idea: {places}. Suggested cast: {', '.join(cast)} (use their roles; gus can be the storyteller).")


# ======================================================================================================== SERIES (3-5 parts, roz ek part, khatam hone par nayi story)
SERIES_ON = STYLE in ("suspense", "pov", "roblox") and os.environ.get("SERIES_MODE", "1") != "0"        # SERIES_MODE=0 -> purani single-video mode
SERIES_MIN, SERIES_MAX = int(os.environ.get("SERIES_MIN", "4")), int(os.environ.get("SERIES_MAX", "5"))
LEAD = pov.LEAD if POV else "jake"                      # series ka "YOU" character

SERIES_PREMISES = [   # reference video jaise: "you" ke saath ajeeb + believable situation, har part mein stakes badhte hain
    "You had 200 followers yesterday. This morning it says 4,000,000 and nobody will tell you why",
    "Every stranger you pass smiles, says 'thank you' and walks on, and you have no idea what you did",
    "Your best friend calls to say you promised him something huge last week, and you remember nothing",
    "You search your own name online and the first result is a news article dated tomorrow",
    "You come home from two weeks of camping and a stranger offers to buy your house for far more than it is worth",
    "A man in a suit offers you a million dollars to NOT open a door for 24 hours",
    "You find a sealed envelope in your mailbox addressed to you with tomorrow's date on it",
    "Your phone gets a message from your own number: 'Do not go home tonight'",
    "You wake up and every neighbour on your street has a for-sale sign except you",
    "You notice the same stranger in the background of every photo on your phone",
    "A kid sells you a lemonade for $100 and says the price drops every minute you wait",
    "You inherit a house from a person you have never met, with one strange rule in the will",
    "Your boss offers you a promotion if you can guess one secret before the clock hits zero",
    "A group of people line up outside your door and nobody will say why",
    "You return a lost wallet and the owner offers a reward that doubles every minute",
    "Your whole town suddenly wants to buy the old tree in your backyard",
]

SUSPENSE_GENRES = {   # har nayi series ek ALAG genre se shuru hoti hai; pichle 5 genres dobara nahi aate
    "time-loop": "time slips, messages from the future or past, a day that repeats, clocks that disagree",
    "missing-person": "someone vanishes or is replaced and only YOU notice; clues pile up in ordinary places",
    "conspiracy": "everyone seems to be in on a secret about YOU; a quiet organisation, a hidden rule, a countdown",
    "uncanny-home": "your own house, car or phone slowly stops behaving normally; familiar things feel slightly wrong",
    "survival-clock": "a hard deadline and a shrinking resource (time, money, air, signal); every choice costs something",
    "stranger-deal": "a mysterious person offers a tempting deal with a hidden catch that is revealed part by part",
    "identity-twist": "someone claims to be you, knows you, or you discover you are not who you thought",
    "small-town-secret": "a normal town, a strange tradition or rule, neighbours who all know something you do not",
    "tech-gone-wrong": "an app, AI, camera or smart device knows too much and starts making decisions for you",
    "heist-or-game": "you are pulled into a secret game, contest or job where the rules change every part",
    "lost-and-found": "you find an object, key, tape or map that leads you through a chain of linked clues",
}

BIBLE_RULES = f"""You plan a MINI-SERIES of animated 'what would YOU do' Shorts told by a narrator in SECOND PERSON ("You come home...", "You open the comments..."). One part is posted per day, the series has {SERIES_MIN} to {SERIES_MAX} parts, then a brand new series starts.
Style reference: a hypothetical situation where something small turns bigger and stranger every few seconds (followers explode, an offer doubles, a crowd grows, a clock runs down) and 'you' are the only one who does not know why. Every part ends on a cliffhanger where YOU must pick between two choices (A or B); the LAST part pays off every mystery with a satisfying twist.
Return: title (series name, 3-7 words, curiosity gap), topic (ONE specific sentence logline, must be new), total_parts ({SERIES_MIN}..{SERIES_MAX}; bigger story = more parts), hud_label (ONE board label for the whole series, max 24 chars, e.g. 'FOLLOWERS', 'HIGHEST BID', 'PEOPLE ON YOUR LAWN'), hud_start (its first value, max 14 chars), cast (3-5 exact names from the catalog, 'jake' FIRST, he is YOU), arc (exactly total_parts items: beat = what happens in that part in 1-2 sentences, stakes higher than the part before, no repeats; choice_a / choice_b = the two things YOU could do at the end of that part, max 4 words each; for the last part both = 'THE END').
CAST catalog (roles are suggestions): {'; '.join(f"{k} = {v}" for k, v in ROLES.items())}.
"""

RULES_SERIES = RULES_SUSPENSE + """
SERIES MODE (this OVERRIDES anything above that conflicts):
- The video is ONE PART of a mini-series; the user prompt tells you which part, the cast, the HUD label and what happened before. Use ONLY the given cast names (same people, same roles in every part). Keep the HUD label EXACTLY as given and continue its value from where the last part stopped.
- title = a curiosity-gap title for THIS part (35-60 chars, no part number: it is added automatically). hook_text = 3-7 real words for THIS part.
- Also return: recap = ONE sentence (max 25 words) of what happened in THIS part (it feeds the next part), choice_a and choice_b = the two choices at the end of this part (max 4 words each; empty for the final part). fact = a short closing line (max 60 chars).
- The last scene must stop on the choice moment (or the closing line for the final part). The app adds the 'comment A or B' end card itself, so do not write 'Part 2' in the narration.
PHONE SCREENS (like the reference video, they make the story clear and fast): when a beat is about a phone (followers, comments, a call, a search, a message) set phone_kind + phone_a / phone_b / phone_items on that scene. stat: a='@you', b='200', items=['FOLLOWERS']. list: a='Comments · 1.2M', items=['mia_k: Thank you.', 'tom_r: Thank you.']. call: a='JAY', b='00:04'. search: a='your name', items=['result one', 'result two']. text: a='Mom', items=['Where are you?', 'Call me.']. Max 3 items, each max 8 words. A phone scene still lists 'jake' in characters. Use 2-4 phone scenes per part when the premise is phone related, none when it is not (e.g. a stranger at the door). Mix them with big-face close-ups and crowd shots.
"""


def bible_schema():
    S = lambda: {"type": "STRING"}
    arc = {"type": "OBJECT", "properties": {"beat": S(), "choice_a": S(), "choice_b": S()}, "required": ["beat", "choice_a", "choice_b"]}
    return {"type": "OBJECT", "properties": {"title": S(), "topic": S(), "total_parts": {"type": "NUMBER"}, "hud_label": S(), "hud_start": S(),
                                             "cast": {"type": "ARRAY", "items": S()}, "arc": {"type": "ARRAY", "items": arc},
                                             "theme": {"type": "OBJECT", "properties": {"glow": S(), "grade": S(), "motif": S()}}},
            "required": ["title", "topic", "total_parts", "hud_label", "hud_start", "cast", "arc"]}


def _bible(raw):
    """Gemini ke series-plan ko safe format mein (parts 3-5, cast sirf catalog se, jake pehle)."""
    arc = [a for a in (raw.get("arc") or []) if isinstance(a, dict) and str(a.get("beat", "")).strip()]
    try:
        n = int(round(float(raw.get("total_parts") or len(arc))))
    except (TypeError, ValueError):
        n = len(arc)
    n = min(max(n, SERIES_MIN), SERIES_MAX, len(arc))
    if n < SERIES_MIN:
        raise ValueError(f"arc has only {len(arc)} parts (need {SERIES_MIN}+)")
    cast = []
    for c in raw.get("cast") or []:
        nm = pov.pname(c) if POV else _name(c)
        if nm and nm != LEAD and nm not in cast:
            cast.append(nm)
    cast = ([LEAD] + cast)[:5]
    if len(cast) < 3:
        raise ValueError("cast too small (need jake + 2 more)")
    label = re.sub(r"[^\w\s$%+&'!?-]", "", str(raw.get("hud_label") or "")).upper().strip()[:24] or "NOW"
    return {"title": str(raw.get("title") or "A Strange Story").strip()[:70], "topic": str(raw.get("topic") or "").strip()[:160],
            "total_parts": n, "hud_label": label, "hud_start": str(raw.get("hud_start") or "").strip()[:14], "cast": cast, "theme": (pov.clean_theme(raw.get("theme")) if POV and hasattr(pov, "clean_theme") else {}),
            "arc": [{"beat": str(a["beat"]).strip()[:400], "choice_a": _line(a.get("choice_a"), 4), "choice_b": _line(a.get("choice_b"), 4)} for a in arc[:n]]}


def make_bible(recent, used):
    """Nayi series ka plan: pehle ALAG genre chuno (pichle 5 series ke genres chhod kar), phir us genre mein bilkul naya premise."""
    rnd = random.SystemRandom()
    forced = os.environ.get("FORCE_SEED", "").strip()
    hist = load_history()
    seen = []                                                       # series ke genres, purane se naye (har series ek baar)
    for h in hist:
        g = h.get("genre")
        if g and (not seen or seen[-1] != g):
            seen.append(g)
    avoid = set(seen[-5:])
    GEN = pov.GENRES if POV else SUSPENSE_GENRES
    genre = rnd.choice([g for g in GEN if g not in avoid] or list(GEN))
    old_huds = [h.get("hud") for h in hist[-60:] if h.get("hud")]
    seed = forced or "genre:" + genre
    if forced:
        idea = f"Premise to dramatize: {forced}. Genre feel: {genre} ({GEN[genre]})."
    else:
        idea = (f"GENRE for this series: {genre} - {GEN[genre]}. Invent a FRESH, specific, believable premise in this genre "
                f"(different setting, different twist type and a different hud_label from the past ones"
                + (f"; do NOT reuse these hud labels: {sorted(set(old_huds))[-12:]}" if old_huds else "") + "). "
                "For style only (do not copy): " + " | ".join(rnd.sample(pov.PREMISES if POV else SERIES_PREMISES, 3)))
    pool = [n for n in (pov.POV_WHO if POV else NAMES) if n != LEAD]
    cast = [LEAD] + rnd.sample(pool, rnd.choice((3, 4)))
    err = ""
    for attempt in range(5):
        prompt = (f"{pov.bible_rules(SERIES_MIN, SERIES_MAX) if POV else BIBLE_RULES}\n{idea} Tone: {rnd.choice(TONES)}. Suggested cast: {', '.join(cast)}.\n"
                  f"Do NOT repeat or resemble these past stories: {recent[-50:]}\n{('Your previous answer failed: ' + err + '. Fix it. ') if err else ''}Return JSON only.")
        try:
            b = _bible(ask(prompt, bible_schema(), max_out=3000, think=1024))
            if too_similar(b["topic"] + " " + b["title"], recent):
                err = "story too similar to a past one"
                print(f"bible attempt {attempt + 1}: {err} -> retry")
                continue
            sid = datetime.date.today().isoformat() + "-" + re.sub(r"[^a-z0-9]+", "-", b["title"].lower()).strip("-")[:30]
            S = ser.new(b, sid)
            S["seed"] = seed
            S["genre"] = genre
            S["style"] = STYLE                                           # style badalne par purani adhoori series ka cast naye look mein nahi chalta
            print(f"NEW SERIES: {b['title']} ({b['total_parts']} parts) | cast {b['cast']} | HUD {b['hud_label']}")
            return S
        except Exception as e:
            err = str(e)
            print(f"bible attempt {attempt + 1} failed: {e}")
            time.sleep(3)
    sys.exit("ERROR: Gemini se nayi series ka plan nahi mila (GEMINI_API_KEY/quota dekho).")


def part_prompt(S, n):
    N = S["total_parts"]
    done = "\n".join(f"Part {p['n']}: {p['recap']} (it ended on the choice: {p.get('choice_a', '')} OR {p.get('choice_b', '')})" for p in S["parts"]) or "(nothing yet, this is Part 1)"
    if n == 1:
        mode = "PART 1: hook hard in the first 2 seconds with a complete odd situation, build the first escalations, end on a cliffhanger and the A-or-B moment."
    elif n < N:
        mode = ("MIDDLE PART: scene 1 is a recap, ONE short sentence starting 'Last time,' (max 14 words). Scene 2 starts a NEW twist at once. Escalate harder than last part. "
                "End on a NEW cliffhanger + A-or-B moment (clearly different choices). Do NOT solve the main mystery yet.")
    else:
        mode = ("FINAL PART: scene 1 is a recap, ONE short sentence starting 'Last time,' (max 14 words). Then pay off every mystery with a satisfying twist; "
                "the last scene is a strong closing line. No cliffhanger, no 'Part 2'. choice_a / choice_b stay empty.")
    return (f"{RULES_SERIES}\n\nSERIES: \"{S['title']}\" - {S['topic']}\nTHIS IS PART {n} OF {N}. {mode}\n"
            f"CAST (use ONLY these names): {', '.join(S['cast'])}. HUD label for the whole series: '{S['hud_label']}' (current value: '{S.get('hud_value', '')}').\n"
            f"PLAN FOR THIS PART: {S['arc'][n - 1]['beat']}\nPREVIOUSLY:\n{done}\n")


def enforce_cast(scenes, cast):
    """Series ke har part mein wohi characters: cast se bahar ka naam cast ke kisi khaali member se badal do."""
    for sc in scenes:
        names = {c["name"] for c in sc["characters"]}
        keep = []
        for c in sc["characters"]:
            if c["name"] not in cast:
                free = [x for x in cast if x not in names]
                if not free:
                    continue
                names.discard(c["name"])
                c["name"] = free[0]
                names.add(free[0])
            keep.append(c)
        if keep:
            sc["characters"] = keep


def finalize_part(d, raw, S, n):
    """clean() ke baad: cast/HUD consistent, title mein part number, end card (A or B), badge, description. Returns part-info (series state ke liye)."""
    N = S["total_parts"]
    final = n == N
    enforce_cast(d["scenes"], S["cast"])
    for sc in d["scenes"]:
        if sc.get("hud"):
            sc["hud"]["label"] = S["hud_label"]
    last_hud = next((sc["hud"]["value"] for sc in reversed(d["scenes"]) if sc.get("hud")), "")
    arc = S["arc"][n - 1]
    a = _line(raw.get("choice_a"), 4) or arc.get("choice_a", "")
    b = _line(raw.get("choice_b"), 4) or arc.get("choice_b", "")
    if not final and (not a or not b or a.lower() == b.lower()):
        a, b = "Trust them", "Run"                                           # Gemini ne choices na di to default
    if final:
        card = ["THE END", "NEW STORY TOMORROW"]
    else:
        card = ["COMMENT A OR B", f"A - {a.upper()}", f"B - {b.upper()}", f"PART {n + 1} TOMORROW"]
    d["title"] = f"{d['title'][:92 - len(f' (Part {n}/{N})')].rstrip()} (Part {n}/{N})"
    d["end_card"] = card
    d["fact"] = " | ".join(card[1:])
    d["series"] = {"id": S["id"], "title": S["title"], "part": n, "total": N, "final": final, "badge": f"PART {n} OF {N}"}
    d["tags"] = (d.get("tags") or [])[:8] + ["series", f"part{n}"]
    hook = re.sub(r"#\w+", "", str(d.get("description") or "")).strip().split("\n")[0].strip()[:160] or d["title"]
    tags = []
    for t_ in ["shorts", "storytime", "animation", "whatwouldyoudo", f"part{n}", "series"] + [re.sub(r"[^\w]", "", str(x)).lower() for x in d["tags"][:4]]:
        if t_ and t_ not in tags and len(t_) < 25:
            tags.append(t_)
    lines = [hook, f"\"{S['title']}\" - Part {n} of {N}."]
    prev = ser.prev_url(S) if n > 1 else ""
    if prev:
        lines.append(f"Missed the last part? {prev}")
    lines.append("That was the final part! A brand new animated story starts tomorrow - follow so you don't miss it." if final
                 else f"What would YOU pick - A or B? Comment below and follow so you don't miss Part {n + 1} tomorrow.")
    lines.append(" ".join("#" + t_ for t_ in tags[:8]))
    d["description"] = "\n\n".join(lines)[:900]
    return {"n": n, "recap": _line(raw.get("recap"), 28) or d["topic"], "choice_a": "" if final else a, "choice_b": "" if final else b,
            "hud_value": last_hud, "date": datetime.date.today().isoformat()}


FALLBACK_BIBLE = {"title": "The Stranger Who Wanted Your House", "topic": "a stranger wants to buy your house and the whole street joins in", "total_parts": 3,
                  "hud_label": "HIGHEST BID", "hud_start": "$0", "cast": ["jake", "cole", "lena", "walt", "sheriff"],
                  "arc": [{"beat": "A stranger offers to buy your house for too much", "choice_a": "Sell it", "choice_b": "Say no"},
                          {"beat": "The whole street joins the bidding and a limo arrives", "choice_a": "Open the door", "choice_b": "Call the sheriff"},
                          {"beat": "The truth about what is buried under the house", "choice_a": "THE END", "choice_b": "THE END"}]}


def main_series():
    """Series mode: adhoori series ka agla part, ya (series khatam / pehli run) nayi series ka Part 1."""
    if os.path.exists(OUT):
        os.remove(OUT)
    if not API_KEY:
        ser.FILE = "series_test.json"                                       # offline test asli series.json ko kabhi nahi chhoota
    hist = load_history()
    recent = [h.get("topic", "") for h in hist]
    used = {h.get("seed") for h in hist if h.get("seed")}
    S, raw, d, fb = ser.active(), None, None, False
    if S and S.get("style", "pov") != STYLE and API_KEY:                          # purani (doosre style ki) adhoori series chhod do, nayi series is style mein shuru
        print(f"series '{S['title']}' style '{S.get('style', 'pov')}' ki thi, ab STORY_STYLE={STYLE} -> nayi series")
        S = None
    if API_KEY:
        if S is None:
            S = make_bible(recent, used)
        n, err = S["done_parts"] + 1, ""
        print(f"SERIES '{S['title']}': Part {n} of {S['total_parts']}")
        for attempt in range(5):
            prompt = f"{pov.part_prompt(S, n) if POV else part_prompt(S, n)}\n{('Your previous answer failed: ' + err + '. Fix it. ') if err else ''}Return JSON only."
            try:
                raw = ask(prompt, (pov.schema if POV else schema)(strict="HTTP 400" not in err), max_out=9000 if POV else 8000)
                d = pov.clean_pov(raw, S["cast"], S) if POV else clean(raw)
                break
            except Exception as e:
                err = str(e)
                print(f"attempt {attempt + 1} failed: {e}")
                time.sleep(3)
    if not d:
        if not os.environ.get("ALLOW_FALLBACK"):
            sys.exit("ERROR: Gemini se series ka part nahi mila (GEMINI_API_KEY/quota dekho). Duplicate/adhoori video upload na ho isliye ruk gaya.")
        import copy
        print("ALLOW_FALLBACK -> offline series part (series_test.json, history mein save nahi hogi)")
        fb = True
        S = S or ser.new(pov.FALLBACK_BIBLE if POV else FALLBACK_BIBLE, "fallback-" + datetime.date.today().isoformat())
        n = S["done_parts"] + 1
        if POV:
            d, raw = pov.fallback_part(n)
        else:
          raw = copy.deepcopy(FALLBACK_SUSPENSE)
          raw["scenes"][1].update({"phone_kind": "stat", "phone_a": "@you", "phone_b": "200", "phone_items": ["FOLLOWERS"]})
          raw["scenes"][5].update({"phone_kind": "list", "phone_a": "Comments · 1.2M", "phone_items": ["mia_k: Thank you.", "tom_r: Thank you."]})
          raw.update({"recap": "A stranger wants your house and the street joins in.", "choice_a": "Open the door", "choice_b": "Call the sheriff"})
          d = clean(raw)
    if POV:
        d, info = pov.finalize_pov(d, raw, S, n)
    else:
        info = finalize_part(d, raw, S, n)
    json.dump(d, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("SCRIPT:", d["title"], f"({len(d['scenes'])} scenes, ~{sum(est_sec(s) for s in d['scenes']):.0f}s, {sum(1 for s in d['scenes'] if s.get('phone'))} phone scenes)")
    ser.add_part(S, info)                                                   # series.json: git mein tabhi jati hai jab upload kamyab ho
    if not fb:
        hist.append({"topic": f"{S['topic']} - part {n}", "title": d["title"], "seed": S.get("seed") or S["id"], "series": S["id"], "part": n, "genre": S.get("genre", ""), "hud": S.get("hud_label", ""),
                     "date": datetime.date.today().isoformat()})
        json.dump(hist[-1000:], open(HISTORY, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main():
    if SERIES_ON:
        return main_series()
    if os.path.exists(OUT):
        os.remove(OUT)
    hist = load_history()
    recent = [h.get("topic", "") for h in hist]
    used = {h.get("seed") for h in hist if h.get("seed")}
    d, fb, seed_used, err = None, False, "", ""
    if API_KEY:
        for attempt in range(5):
            seed, spec = pick_ingredients(used, hist)
            prompt = (f"{RULES_SUSPENSE if STYLE == 'suspense' else RULES}\n\n{spec}\n{perf_hint(hist)}Do NOT repeat or resemble these past sketches: {recent[-50:]}\n"
                      f"{('Your previous answer failed: ' + err + '. Fix it. ') if err else ''}Return JSON only.")
            try:
                cand = clean(ask(prompt, schema(strict="HTTP 400" not in err)))
                if too_similar(cand["topic"] + " " + cand["title"], recent):
                    recent.append(cand["topic"])
                    err = "topic too similar to a past one"
                    print(f"attempt {attempt + 1}: {err} -> retry")
                    continue
                ok, issue = fact_check(cand)
                if not ok:
                    recent.append(cand["topic"])
                    err = f"fact check failed: {issue}"
                    print(f"attempt {attempt + 1}: {err} -> retry")
                    continue
                d, seed_used = cand, seed
                break
            except Exception as e:
                err = str(e)
                print(f"attempt {attempt + 1} failed: {e}")
                time.sleep(3)
    if not d:
        if not os.environ.get("ALLOW_FALLBACK"):
            sys.exit("ERROR: Gemini se nayi story nahi mili (GEMINI_API_KEY/quota dekho). Duplicate video upload na ho isliye ruk gaya.")
        print("ALLOW_FALLBACK -> offline story (history mein save nahi hogi)")
        d, fb = clean(FALLBACK_SUSPENSE if STYLE == "suspense" else FALLBACK), True
    json.dump(d, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("SCRIPT:", d["title"], f"({len(d['scenes'])} scenes, {sum(len(c['line'].split()) for s in d['scenes'] for c in s['characters']) + sum(len(s.get('narration', '').split()) for s in d['scenes'])} words, ~{sum(est_sec(s) for s in d['scenes']):.0f}s)")
    if not fb and not any(h.get("topic", "").lower() == d["topic"].lower() for h in hist):
        hist.append({"topic": d["topic"], "title": d["title"], "seed": seed_used, "date": datetime.date.today().isoformat()})
        json.dump(hist[-1000:], open(HISTORY, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
