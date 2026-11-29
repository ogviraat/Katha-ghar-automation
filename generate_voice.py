#!/usr/bin/env python3
"""Zero-cost Hindi voiceover generator using Coqui XTTS-v2 voice cloning (or manual voice override).

Priority:
  1. Manual recording override: assets/voice/<item_id>.mp3 or .wav
  2. XTTS-v2 voice clone using assets/my_voice.wav (or .mp3)
  3. None (music-only reel if no voice sample is present yet)
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
ASSETS_DIR = ROOT / "assets"
VOICE_OVERRIDE_DIR = ASSETS_DIR / "voice"


def _find_manual_voice(item_id: str) -> Path | None:
    for ext in (".mp3", ".wav", ".m4a"):
        p = VOICE_OVERRIDE_DIR / f"{item_id}{ext}"
        if p.exists():
            return p
    return None


def _find_clone_sample() -> Path | None:
    for ext in (".wav", ".mp3", ".m4a"):
        p = ASSETS_DIR / f"my_voice{ext}"
        if p.exists():
            return p
    return None


def _ensure_wav(src: Path, dst_wav: Path) -> Path:
    if src.suffix.lower() == ".wav":
        return src
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is required to convert voice sample to WAV")
    # Use 25s clean speech slice for fast, crisp XTTS-v2 speaker embedding
    subprocess.run(
        ["ffmpeg", "-y", "-ss", "1", "-t", "25", "-i", str(src), "-ar", "22050", "-ac", "1", str(dst_wav)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return dst_wav


def _build_recitation_text(item: dict[str, Any]) -> str:
    title = item["title"].strip()
    cards = [c.strip() for c in item.get("cards", []) if c.strip()]
    body = " ... ".join(cards)
    return f"{title} ... {body} ... रचना, विराट गुप्ता।"


def generate_voiceover(item: dict[str, Any], work_dir: Path) -> Path | None:
    """Return path to generated/override voiceover audio, or None if unavailable."""
    item_id = item["id"]
    manual = _find_manual_voice(item_id)
    if manual:
        return manual

    sample = _find_clone_sample()
    if not sample:
        return None

    work_dir.mkdir(parents=True, exist_ok=True)
    ref_wav = _ensure_wav(sample, work_dir / "ref_voice.wav")
    out_wav = work_dir / f"{item_id}_voice.wav"

    # Non-interactive Coqui CPML license agreement + PyTorch 2.6+ checkpoint compat
    os.environ["COQUI_TOS_AGREED"] = "1"
    os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"
    from TTS.api import TTS  # imported lazily so music-only mode needs no heavy import

    tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2", gpu=False)
    text = _build_recitation_text(item)
    tts.tts_to_file(
        text=text,
        speaker_wav=str(ref_wav),
        language="hi",
        file_path=str(out_wav),
    )
    return out_wav
