"""voice_match.py - reference video ki awaaz naap kar apni TTS awaaz ko uske qareeb karta hai.

    python voice_match.py reference.mp4            # naapta hai + (Kokoro ho to) best voice/pitch/speed chunta hai
    python voice_match.py reference.mp4 --measure  # sirf naap (TTS na chalaye)

Naapta kya hai:  median pitch (F0, Hz), pitch ka spread, bolte waqt syllable-rate (peaks/sec, chup hissa nikaal kar), loudness.
Likhta kya hai:  voice_profile.json  ->  {"voice": "am_michael", "pitch": 1.11, "speed": 1.2, "target": {...}}  (voice.py khud padhta hai)

Pitch hum TEMPO badle bina shift karte hain (voice.py: asetrate + atempo), isliye speed alag se set hoti hai.
"""
import json
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np

SR = 16000
CAL = ("What if you woke up famous? Your phone won't stop buzzing. Last night, you had two hundred followers. "
       "Now four million. You open the comments, and every single one says the same thing. Thank you. For what?")
CANDIDATES = ["am_michael", "am_adam", "am_eric", "am_onyx", "am_liam", "am_fenrir", "am_puck", "bm_george", "bm_lewis"]


def load16k(path):
    """Kisi bhi audio/video se mono 16 kHz float32."""
    tmp = tempfile.mktemp(suffix=".wav")
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SR), tmp])
    with wave.open(tmp, "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    os.remove(tmp)
    return x


def measure(x, sr=SR):
    """-> dict(f0_median, f0_p10, f0_p90, rate (syllable peaks/sec, sirf bolte hisse mein), speech_frac, rms)."""
    from scipy.signal import find_peaks, medfilt
    hop, win = int(.02 * sr), int(.04 * sr)
    gate = max(0.012, 0.12 * float(np.percentile(np.abs(x), 99)))
    f0 = []
    for i in range(0, len(x) - win, hop):
        s = x[i:i + win]
        if float(np.sqrt((s ** 2).mean())) < gate:
            continue
        s = s - s.mean()
        ac = np.correlate(s, s, "full")[win - 1:]
        lo, hi = int(sr / 300), int(sr / 70)
        k = int(np.argmax(ac[lo:hi])) + lo
        if ac[0] > 0 and ac[k] / ac[0] > .5:
            f0.append(sr / k)
    env = np.array([np.sqrt((x[i:i + hop] ** 2).mean()) for i in range(0, len(x) - hop, hop)])
    act = env > gate * .6
    sm = medfilt(env, 5)
    pk, _ = find_peaks(sm, height=gate * 1.8, distance=6)
    speech_sec = max(.5, act.sum() * hop / sr)
    f0 = np.array(f0) if f0 else np.array([120.0])
    return dict(f0_median=float(np.median(f0)), f0_p10=float(np.percentile(f0, 10)), f0_p90=float(np.percentile(f0, 90)),
                rate=float(len(pk) / speech_sec), speech_frac=float(act.mean()), rms=float(np.sqrt((x ** 2).mean())))


def synth_cal(voice, speed=1.0):
    os.environ["VOICE_ENERGY"] = "0"                      # calibration par raw awaaz naapo (EQ/pitch se pehle)
    import voice as V
    V.VOICE, V.SPEED = voice, speed
    out = tempfile.mktemp(suffix=".wav")
    V.synth(CAL, out, "kokoro")
    return load16k(out)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ref = measure(load16k(sys.argv[1]))
    print("REFERENCE:", {k: round(v, 2) for k, v in ref.items()})
    prof = dict(voice="am_michael", pitch=round(float(np.clip(ref["f0_median"] / 120.0, 1.0, 1.18)), 3), speed=round(float(np.clip(ref["rate"] / 3.6, 1.0, 1.35)), 2),
                target={k: round(v, 2) for k, v in ref.items()})
    if "--measure" not in sys.argv:
        try:
            best = None
            for v in CANDIDATES:
                m = measure(synth_cal(v, 1.0))
                ratio = ref["f0_median"] / m["f0_median"]
                cost = abs(np.log(ratio))                 # kam pitch-shift = zyada natural awaaz
                print(f"  {v:11s} f0={m['f0_median']:6.1f}Hz rate={m['rate']:.2f}/s -> pitch x{ratio:.3f}")
                if best is None or cost < best[0]:
                    best = (cost, v, m, ratio)
            _, v, m, ratio = best
            prof.update(voice=v, pitch=round(float(np.clip(ratio, .85, 1.25)), 3), speed=round(float(np.clip(ref["rate"] / max(m["rate"], .5), 1.0, 1.4)), 2))
            print(f"CHUNA: {v}  pitch x{prof['pitch']}  speed x{prof['speed']}")
        except Exception as e:
            print(f"[voice_match] TTS chal nahi saka ({str(e)[:100]}); sirf reference naap wali profile likhi.")
    json.dump(prof, open("voice_profile.json", "w"), indent=1)
    print("voice_profile.json likh di ->", prof)


if __name__ == "__main__":
    main()
