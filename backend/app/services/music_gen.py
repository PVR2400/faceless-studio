"""Local generative background-music synthesis (no external API/cost).

Produces a loopable WAV underscore: soft pad chords + gentle arpeggio +
sub bass, with a baked crossfade loop point so assemble.py's stream_loop
repeats it seamlessly. Mood keyword selects progression/tempo:
  calm/documentary (default), tense/dark, uplifting/hopeful, sad, happy.
"""
from __future__ import annotations

import io
import math
import struct
import wave

SR = 22050
_TABLE_N = 1024
_SINE = [math.sin(2 * math.pi * i / _TABLE_N) for i in range(_TABLE_N)]


def _midi_freq(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


# chord: (root midi, [pad midi notes], [arp midi notes])
_MOODS: dict[str, dict] = {
    "tense": {
        "beat": 1.6,
        "chords": [
            (38, [50, 53, 57], [62, 65, 69, 65]),   # Dm
            (34, [46, 50, 53], [58, 62, 65, 62]),   # Bb
            (43, [55, 58, 62], [67, 70, 74, 70]),   # Gm
            (45, [57, 61, 64], [69, 73, 76, 73]),   # A
        ],
    },
    "uplifting": {
        "beat": 0.9,
        "chords": [
            (36, [48, 52, 55], [60, 64, 67, 72]),
            (43, [55, 59, 62], [67, 71, 74, 79]),
            (45, [57, 60, 64], [69, 72, 76, 81]),
            (41, [53, 57, 60], [65, 69, 72, 77]),
        ],
    },
    "happy": {
        "beat": 0.85,
        "chords": [
            (36, [48, 52, 55], [60, 64, 67, 72]),
            (41, [53, 57, 60], [65, 69, 72, 77]),
            (43, [55, 59, 62], [67, 71, 74, 79]),
            (36, [48, 52, 55], [60, 64, 67, 72]),
        ],
    },
    "sad": {
        "beat": 1.8,
        "chords": [
            (45, [57, 60, 64], [69, 72, 76, 72]),
            (40, [52, 55, 59], [64, 67, 71, 67]),
            (41, [53, 57, 60], [65, 69, 72, 69]),
            (43, [55, 59, 62], [67, 71, 74, 71]),
        ],
    },
    "calm": {
        "beat": 1.4,
        "chords": [
            (45, [57, 60, 64], [69, 72, 76, 81]),
            (41, [53, 57, 60], [65, 69, 72, 77]),
            (36, [48, 52, 55], [60, 64, 67, 72]),
            (43, [55, 59, 62], [67, 71, 74, 79]),
        ],
    },
}
_DEFAULT = _MOODS["calm"]


def _pick_mood(mood: str) -> dict:
    m = (mood or "").lower()
    for key in ("tense", "dark", "thriller", "uplift", "hope", "inspir", "happy", "bright", "sad", "melancholy", "calm", "documentary", "peaceful", "ambient"):
        if key in m:
            if key in ("uplift", "hope", "inspir"):
                return _MOODS["uplifting"]
            if key in ("dark", "thriller"):
                return _MOODS["tense"]
            if key in ("sad", "melancholy"):
                return _MOODS["sad"]
            if key in ("happy", "bright"):
                return _MOODS["happy"]
            return _MOODS["calm"]
    return _DEFAULT


def generate_track(mood: str = "", seconds: int = 60) -> bytes:
    """Synthesize a loopable WAV underscore; returns WAV bytes."""
    seconds = max(10, min(int(seconds or 60), 180))
    spec = _pick_mood(mood)
    chords = spec["chords"]
    beat = spec["beat"]
    total = seconds * SR
    seg_len = total // len(chords)
    sine = _SINE
    tn = _TABLE_N

    def tone(freq: float, phase: float):
        # phase is time in seconds -> table index = cycles * table size
        idx = (phase * freq * tn) % tn
        i0 = int(idx)
        frac = idx - i0
        return sine[i0] * (1 - frac) + sine[(i0 + 1) % tn] * frac

    samples = [0.0] * total
    for ci, (root_midi, pad_notes, arp_notes) in enumerate(chords):
        start = ci * seg_len
        end = total if ci == len(chords) - 1 else start + seg_len
        pad_freqs = [_midi_freq(n) for n in pad_notes]
        bass_freq = _midi_freq(root_midi)
        arp_freqs = [_midi_freq(n) for n in arp_notes]
        fade = int(SR * 0.8)
        for i in range(start, end):
            lt = (i - start) / SR
            # chord envelope: soft attack/release per segment
            env = 1.0
            idx_local = i - start
            if idx_local < fade:
                env = 0.5 - 0.5 * math.cos(math.pi * idx_local / fade)
            elif end - i < fade:
                env = 0.5 - 0.5 * math.cos(math.pi * (end - i) / fade)
            val = 0.0
            for f in pad_freqs:
                val += 0.16 * (tone(f, lt) + 0.35 * tone(f * 2, lt) + 0.12 * tone(f * 3, lt))
            val += 0.22 * tone(bass_freq, lt)
            # arpeggio pluck
            step = int(lt / beat)
            frac_t = lt - step * beat
            if step < len(arp_freqs) * 4:
                f = arp_freqs[step % len(arp_freqs)]
                val += 0.20 * math.exp(-frac_t * 2.2) * tone(f, frac_t)
            samples[i] = val * env

    # Bake a seamless loop: crossfade the tail into the head
    fade_len = int(SR * 1.5)
    if total > fade_len * 2:
        for i in range(fade_len):
            a = i / fade_len
            samples[total - fade_len + i] = samples[total - fade_len + i] * (1 - a) + samples[i] * a

    peak = max(0.01, max(abs(s) for s in samples))
    gain = 0.65 / peak
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        frames = bytearray()
        for s in samples:
            v = int(max(-1.0, min(1.0, s * gain)) * 32767)
            frames += struct.pack("<h", v)
        w.writeframes(bytes(frames))
    return buf.getvalue()
