"""voice_test.py - alag-alag awaazon mein ek hi chhoti story padh kar wav banata hai, taake aap sun kar chun sakein.

    python voice_test.py                 # saari edge-tts awaazein (+ Kokoro agar installed ho)
    python voice_test.py edge            # sirf edge
Output: voice_samples/*.wav  (GitHub Actions 'Voice Test' workflow inhe artifact mein deta hai)
Pasand aayi awaaz ka naam workflow env mein EDGE_VOICE (ya KOKORO_VOICE) mein likh do.
"""
import os
import sys

os.environ.setdefault("VOICE_ENERGY", "1")
import voice as V

SAMPLE = ("Everyone in town gets a glowing sword. You get a stick. Your best friend laughs. "
          "Then the stick starts to hum. Nobody moves. The giant sword in the middle cracks. "
          "Something is coming. What do you do?")
EDGE = ["en-US-AndrewNeural", "en-US-BrianNeural", "en-US-GuyNeural", "en-US-ChristopherNeural", "en-US-EricNeural",
        "en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural", "en-GB-RyanNeural"]
KOKORO = ["am_michael", "am_adam", "am_eric", "am_onyx", "am_puck"]


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    os.makedirs("voice_samples", exist_ok=True)
    ok = 0
    if which in ("all", "edge"):
        for v in EDGE:
            V.EDGE_VOICE = v
            try:
                V.synth(SAMPLE, f"voice_samples/edge_{v}.wav", "edge")
                print("OK  ", v)
                ok += 1
            except Exception as e:
                print("FAIL", v, str(e)[:100])
    if which in ("all", "kokoro"):
        for v in KOKORO:
            V.VOICE = v
            try:
                V.synth(SAMPLE, f"voice_samples/kokoro_{v}.wav", "kokoro")
                print("OK  ", v)
                ok += 1
            except Exception as e:
                print("FAIL", v, str(e)[:100])
    print(f"{ok} samples -> voice_samples/")


if __name__ == "__main__":
    main()
