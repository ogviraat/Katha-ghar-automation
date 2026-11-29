#!/usr/bin/env python3
"""Generate warm, copyright-free ambient felt-piano & pad background music for Katha Ghar reels.

Creates 3 mood tracks tuned for Hindi poetry & storytelling:
  - morning:   Calm sunrise Raag Bhupali / Cmaj7 ambient santoor-piano
  - afternoon: Nostalgic Raag Yaman / Dmaj7 lo-fi felt piano (viral poetry vibe)
  - evening:   Deep intimate Am9 storytelling piano + warm cello pad
"""

from __future__ import annotations

import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path

SR = 22050  # Clean 22.05 kHz stereo -> upsampled cleanly to 44.1 kHz AAC by ffmpeg (fast generation)
TWO_PI = 2.0 * math.pi


def _midi_to_hz(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def _add_felt_piano_note(
    left: list[float],
    right: list[float],
    start_sec: float,
    midi: int,
    dur_sec: float,
    vel: float = 0.22,
    pan: float = 0.0,
) -> None:
    """Synthesize a warm felt-piano note with soft hammer attack and decaying overtones."""
    freq = _midi_to_hz(midi)
    s0 = max(0, int(start_sec * SR))
    n_samples = min(len(left) - s0, int(dur_sec * SR))
    if n_samples <= 0:
        return

    attack = int(0.028 * SR)
    l_gain = vel * math.sqrt(0.5 * (1.0 - pan))
    r_gain = vel * math.sqrt(0.5 * (1.0 + pan))
    w1 = TWO_PI * freq / SR
    w2 = 2.0 * w1
    w3 = 3.0 * w1
    decay1 = 1.6 / SR
    decay2 = 3.8 / SR
    decay3 = 6.5 / SR

    for i in range(n_samples):
        env_atk = 0.5 * (1.0 - math.cos(math.pi * i / attack)) if i < attack else 1.0
        # Soft release in last 8% of note
        if i > n_samples * 0.92:
            env_atk *= max(0.0, (n_samples - i) / (n_samples * 0.08))
        e1 = math.exp(-i * decay1)
        e2 = math.exp(-i * decay2)
        e3 = math.exp(-i * decay3)
        sample = env_atk * (
            0.72 * e1 * math.sin(w1 * i)
            + 0.22 * e2 * math.sin(w2 * i)
            + 0.06 * e3 * math.sin(w3 * i)
        )
        idx = s0 + i
        left[idx] += sample * l_gain
        right[idx] += sample * r_gain


def _add_warm_pad(
    left: list[float],
    right: list[float],
    start_sec: float,
    midis: list[int],
    dur_sec: float,
    vel: float = 0.08,
) -> None:
    """Synthesize a lush stereo detuned ambient pad chord with slow swell."""
    s0 = max(0, int(start_sec * SR))
    n_samples = min(len(left) - s0, int(dur_sec * SR))
    if n_samples <= 0:
        return

    fade = max(1, int(min(1.2, dur_sec * 0.25) * SR))
    per_voice = vel / max(1, len(midis))

    for idx_m, midi in enumerate(midis):
        f = _midi_to_hz(midi)
        wl = TWO_PI * (f - 0.55) / SR
        wr = TWO_PI * (f + 0.55) / SR
        phase_off = idx_m * 0.7
        for i in range(n_samples):
            if i < fade:
                env = 0.5 * (1.0 - math.cos(math.pi * i / fade))
            elif i > n_samples - fade:
                env = 0.5 * (1.0 - math.cos(math.pi * (n_samples - i) / fade))
            else:
                env = 1.0
            sl = math.sin(wl * i + phase_off) + 0.25 * math.sin(2.0 * wl * i)
            sr = math.sin(wr * i + phase_off) + 0.25 * math.sin(2.0 * wr * i)
            idx = s0 + i
            left[idx] += sl * env * per_voice
            right[idx] += sr * env * per_voice


def _apply_stereo_reverb(left: list[float], right: list[float]) -> None:
    """Apply warm studio room reverb + subtle stereo echo in-place."""
    n = len(left)
    d1 = int(0.043 * SR)
    d2 = int(0.071 * SR)
    d3 = int(0.290 * SR)
    for i in range(d3, n):
        wet_l = 0.22 * left[i - d1] + 0.16 * right[i - d2] + 0.14 * left[i - d3]
        wet_r = 0.22 * right[i - d1] + 0.16 * left[i - d2] + 0.14 * right[i - d3]
        left[i] = left[i] * 0.85 + wet_l * 0.45
        right[i] = right[i] * 0.85 + wet_r * 0.45


def _write_wav_and_mp3(left: list[float], right: list[float], out_mp3: Path) -> None:
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    wav_path = out_mp3.with_suffix(".wav")

    # Normalize safely to -3 dBFS peak
    peak = max(1e-6, max((abs(x) for x in left), default=1e-6), max((abs(x) for x in right), default=1e-6))
    scale = (0.72 * 32767.0) / peak

    buf = bytearray(len(left) * 4)
    pack_into = struct.pack_into
    for i, (l_val, r_val) in enumerate(zip(left, right)):
        li = max(-32767, min(32767, int(l_val * scale)))
        ri = max(-32767, min(32767, int(r_val * scale)))
        pack_into("<hh", buf, i * 4, li, ri)

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(bytes(buf))

    if shutil.which("ffmpeg"):
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(wav_path),
                "-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k",
                str(out_mp3),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        wav_path.unlink(missing_ok=True)


def generate_track(mood: str, out_mp3: Path) -> None:
    """Generate a 32-second seamless ambient track for the given mood."""
    if mood == "morning":
        # Peaceful Sunrise (C Major / Raag Bhupali feel)
        bar_sec = 4.0
        chords = [
            [48, 60, 64, 67, 71],  # Cmaj7
            [45, 57, 60, 64, 67],  # Am7
            [41, 53, 57, 60, 64],  # Fmaj7
            [43, 55, 59, 62, 67],  # G6
        ]
        melody = [76, 79, 84, 79, 76, 74, 72, 74]
    elif mood == "evening":
        # Deep Intimate Storytelling (A Minor / Dorian feel)
        bar_sec = 4.0
        chords = [
            [45, 57, 60, 64, 71],  # Am9
            [41, 53, 57, 60, 64],  # Fmaj7
            [38, 50, 57, 60, 64],  # Dm9
            [40, 52, 55, 59, 62],  # Em7
        ]
        melody = [72, 76, 74, 72, 69, 71, 72, 67]
    else:
        # afternoon: Nostalgic Viral Hindi Poetry (D Major / Raag Yaman feel)
        bar_sec = 4.0
        chords = [
            [38, 50, 57, 61, 66],  # Dmaj7
            [47, 54, 57, 62, 66],  # Bm7
            [43, 55, 59, 62, 66],  # Gmaj7
            [45, 57, 61, 64, 66],  # A6
        ]
        melody = [78, 76, 74, 73, 74, 78, 81, 76]

    total_bars = 8  # 32 seconds seamless loop
    total_sec = total_bars * bar_sec
    n_samples = int(total_sec * SR)
    left = [0.0] * n_samples
    right = [0.0] * n_samples

    for bar in range(total_bars):
        t0 = bar * bar_sec
        chord = chords[bar % len(chords)]

        # Warm ambient pad underneath
        _add_warm_pad(left, right, t0, chord[:4], bar_sec + 0.4, vel=0.14)

        # Gentle bass root note
        _add_felt_piano_note(left, right, t0, chord[0], 3.8, vel=0.22, pan=0.0)

        # Flowing felt-piano arpeggio (8 eighth notes per bar)
        arp_pattern = [chord[1], chord[2], chord[3], chord[4], chord[3], chord[2], chord[4], chord[3]]
        step = bar_sec / 8.0
        for j, note in enumerate(arp_pattern):
            pan = -0.35 if j % 2 == 0 else 0.35
            _add_felt_piano_note(left, right, t0 + j * step, note, 2.1, vel=0.13, pan=pan)

        # Expressive high melody note every half-bar
        m1 = melody[(bar * 2) % len(melody)]
        m2 = melody[(bar * 2 + 1) % len(melody)]
        _add_felt_piano_note(left, right, t0 + 0.5, m1, 2.6, vel=0.18, pan=-0.15)
        _add_felt_piano_note(left, right, t0 + 2.5, m2, 2.4, vel=0.16, pan=0.15)

    _apply_stereo_reverb(left, right)
    _write_wav_and_mp3(left, right, out_mp3)


def main() -> None:
    assets_dir = Path(__file__).resolve().parent / "assets"
    for mood in ("morning", "afternoon", "evening"):
        out = assets_dir / f"bgm_{mood}.mp3"
        generate_track(mood, out)
        print(f"Generated BGM for {mood}: {out.with_suffix('.mp3').name if out.exists() else out.with_suffix('.wav').name}")


if __name__ == "__main__":
    main()
