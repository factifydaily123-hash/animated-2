name: Voice Test (awaazein sun kar chuno)

on:
  workflow_dispatch:

permissions:
  contents: read

jobs:
  voices:
    runs-on: ubuntu-latest
    timeout-minutes: 25
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
          cache: pip
      - name: Install
        run: |
          sudo apt-get update && sudo apt-get install -y ffmpeg espeak-ng
          pip install numpy "edge-tts>=7.0.0"
      - name: Make samples (edge-tts)
        run: python voice_test.py edge
      - name: Upload samples
        uses: actions/upload-artifact@v4
        with:
          name: voice-samples
          path: voice_samples/*.wav
          retention-days: 3
