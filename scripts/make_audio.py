"""Procedural chiptune soundtrack + SFX for the main sequence.

Reads render/timeline.json (written by render/capture.mjs) so every sound effect
lands on the frame where the matching on-screen event happens.
Output: out/main_audio.wav (44.1 kHz stereo, 16-bit).
"""
import json, wave
import numpy as np

SR = 44100
tl = json.load(open("render/timeline.json"))
N = int(tl["total"] * SR) + SR
music = np.zeros(N)
sfx = np.zeros(N)
rng = np.random.default_rng(2026)


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def square(f, dur, duty=0.5, vol=0.2):
    t = np.arange(int(dur * SR)) / SR
    w = np.where((t * f) % 1 < duty, 1.0, -1.0)
    env = np.minimum(1, t / 0.004) * np.exp(-t * 3.0)
    return w * env * vol


def tri(f, dur, vol=0.3):
    t = np.arange(int(dur * SR)) / SR
    w = 2 * np.abs(2 * ((t * f) % 1) - 1) - 1
    env = np.minimum(1, t / 0.004) * np.minimum(1, (dur - t) / 0.01)
    return w * env * vol


def noise(dur, vol=0.08, decay=40):
    t = np.arange(int(dur * SR)) / SR
    return rng.uniform(-1, 1, len(t)) * np.exp(-t * decay) * vol


def put(buf, t0, sig):
    i = int(t0 * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(sig))
    buf[i:j] += sig[: j - i]


# ---- music: Am F C G at 128 bpm, arpeggiated square lead, triangle bass ----
BPM = 128
beat = 60 / BPM
step = beat / 4  # 16th notes
chords = [(57, [0, 3, 7, 12]), (53, [0, 4, 7, 12]), (48, [0, 4, 7, 12]), (55, [0, 4, 7, 12])]
scene_at = lambda t: next((s for s in tl["scenes"] if s["start"] <= t < s["start"] + s["dur"]), tl["scenes"][-1])

t = 0.0
k = 0
while t < tl["total"]:
    bar = int(k // 16)
    root, iv = chords[bar % 4]
    sc = scene_at(t)["type"]
    lift = 12 if sc in ("level", "rapid") and bar % 8 >= 4 else 0
    # lead arpeggio (quieter on caption-heavy scenes)
    lead_vol = 0.055 if sc in ("world", "side", "title") else 0.075
    put(music, t, square(hz(root + 24 + iv[k % 4] + lift), step * 0.9, duty=0.25, vol=lead_vol))
    # bass on 8ths
    if k % 2 == 0:
        put(music, t, tri(hz(root - 12 + (7 if k % 8 == 6 else 0)), step * 1.8, vol=0.22))
    # drums
    if k % 4 == 0:
        put(music, t, noise(0.12, 0.12, 25) * np.linspace(1, 0.2, int(0.12 * SR)))
    if sc in ("rapid", "level") and k % 2 == 1:
        put(music, t, noise(0.03, 0.04, 120))
    t += step
    k += 1

# ---- SFX keyed to timeline cues ----
def blip(f0, f1, dur, vol=0.15, duty=0.5):
    n = int(dur * SR); tt = np.arange(n) / SR
    f = np.linspace(f0, f1, n)
    ph = np.cumsum(f) / SR
    return np.where(ph % 1 < duty, 1.0, -1.0) * np.exp(-tt * 6) * vol


def arp(notes, d=0.07, vol=0.13):
    out = np.concatenate([square(hz(n), d, 0.5, vol) for n in notes])
    return out


for c in tl["cues"]:
    ty, t0 = c["type"], c["t"]
    if ty == "coin":
        put(sfx, t0, np.concatenate([square(988, 0.08, 0.5, 0.16), square(1319, 0.35, 0.5, 0.16)]))
    elif ty == "world":
        put(sfx, t0, blip(1200, 200, 0.45, 0.10) + noise(0.45, 0.05, 6))
    elif ty == "level":
        put(sfx, t0, blip(300, 900, 0.18, 0.10))
    elif ty == "boss":
        for i in range(3):
            put(sfx, t0 + i * 0.22, blip(220, 180, 0.2, 0.14, 0.25))
    elif ty == "clear":
        if c.get("small"):
            put(sfx, t0, arp([84, 88], 0.045, 0.09))
        else:
            put(sfx, t0, arp([72, 76, 79, 84, 88], 0.06, 0.12))
    elif ty == "best":
        put(sfx, t0, arp([76, 79, 84, 88, 91, 96], 0.07, 0.12))
    elif ty == "fanfare":
        put(sfx, t0, arp([67, 72, 76, 79, 84, 79, 84, 88], 0.11, 0.13))
    elif ty == "continue":
        for i in range(8):
            put(sfx, t0 + i / 3, square(660 if i < 7 else 1320, 0.08, 0.5, 0.12))

mix = music * 0.8 + sfx
fade = int(0.6 * SR)
mix[:fade] *= np.linspace(0, 1, fade)
end = int(tl["total"] * SR)
mix[end - fade:end] *= np.linspace(1, 0, fade)
mix = mix[:end]
mix = mix / max(1e-9, np.abs(mix).max()) * 0.85
# tiny stereo widening: delay right channel by 9 ms on the music bus
right = np.concatenate([np.zeros(int(0.009 * SR)), mix])[: len(mix)]
st = np.stack([mix, 0.7 * mix + 0.3 * right], axis=1)
pcm = (st * 32767).astype(np.int16)
with wave.open("out/main_audio.wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
print("wrote out/main_audio.wav", round(len(mix) / SR, 2), "s")
