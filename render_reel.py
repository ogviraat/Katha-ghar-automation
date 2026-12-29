#!/usr/bin/env python3
"""Render 1080x1920 Hindi poetry & story reels via Playwright + ffmpeg.

Standalone poems rotate across 4 handcrafted indie-cinema styles inspired by real human editors:
  1. upper_centered   - Warm dusk photo/video, clean white text in upper negative space
  2. left_red_bar     - Moody film grading, left-aligned text with thin crimson vertical bar (|)
  3. cinema_letterbox - Top/bottom black letterbox bars, golden-sepia frame, soft centered text
  4. editorial_left   - Desaturated street-film look, crisp left-aligned text, tiny bottom-left signature

Serial stories/novels (is_serial=True) use a clean Vintage Book Parchment chapter format.
"""

from __future__ import annotations

import hashlib
import html
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
FONT_DIR = ROOT / "node_modules" / "@fontsource" / "eczar" / "files"
FONT_400 = FONT_DIR / "eczar-devanagari-400-normal.woff2"
FONT_700 = FONT_DIR / "eczar-devanagari-700-normal.woff2"
BGM_DIR = ROOT / "assets"
AVATAR_PATH = ROOT / "assets" / "avatar.jpg"
BG_PHOTOS_DIR = ROOT / "assets" / "bg_photos"
BG_VIDEOS_DIR = ROOT / "assets" / "bg_videos"


def _find_fonts() -> tuple[str, str]:
    """Return file:// URLs for Eczar Devanagari 400 and 700 woff2 fonts."""
    if not FONT_400.exists() or not FONT_700.exists():
        raise FileNotFoundError(
            f"Eczar fonts missing in {FONT_DIR}. Run `npm install` first."
        )
    return FONT_400.as_uri(), FONT_700.as_uri()


def _resolve_bgm(slot: str) -> Path | None:
    """Return mood-specific BGM file if present, else default bgm.mp3/wav."""
    candidates = [
        BGM_DIR / f"bgm_{slot}.mp3",
        BGM_DIR / f"bgm_{slot}.wav",
        BGM_DIR / "bgm.mp3",
        BGM_DIR / "bgm.wav",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


def _pick_bg_media(seed: str) -> tuple[Path | None, Path | None]:
    """Rotate across BOTH Viraat's solo photos and solo videos; returns (bg_video, bg_photo)."""
    pool: list[tuple[str, Path]] = []
    if BG_VIDEOS_DIR.exists():
        for p in sorted(BG_VIDEOS_DIR.iterdir()):
            if p.is_file() and p.suffix.lower() in (".mp4", ".mov", ".m4v"):
                pool.append(("video", p))
    if BG_PHOTOS_DIR.exists():
        for p in sorted(BG_PHOTOS_DIR.iterdir()):
            if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                pool.append(("photo", p))
    if pool:
        idx = int(hashlib.md5(seed.encode("utf-8")).hexdigest(), 16) % len(pool)
        kind, chosen = pool[idx]
        return (chosen, None) if kind == "video" else (None, chosen)
    return (None, AVATAR_PATH if AVATAR_PATH.exists() else None)


def _clean_subtitle(subtitle: str) -> str:
    """Hide generic labels like 'एक नज़्म', 'एक क्षणिका', 'एक कविता'."""
    s = subtitle.strip()
    hidden = {"एक नज़्म", "एक क्षणिका", "एक कविता", "एक शेर", "एक लघुकथा"}
    if s in hidden:
        return ""
    for prefix in ("एक लघुकथा — ", "एक लघुकथा - ", "उपन्यास — ", "उपन्यास - "):
        if s.startswith(prefix):
            s = s[len(prefix):].strip()
    return s


def _pick_style(item: dict[str, Any]) -> str:
    """Choose visual layout style: serial stories get story_parchment; poems rotate 4 indie styles."""
    if bool(item.get("is_serial", False)) or item.get("type") in (
        "upanyaas_chapter",
        "laghukatha",
        "story_part",
    ):
        return "story_parchment"
    styles = ["upper_centered", "left_red_bar", "cinema_letterbox", "editorial_left"]
    seed = item.get("id", item.get("title", "poem"))
    idx = int(hashlib.md5(f"style:{seed}".encode("utf-8")).hexdigest(), 16) % len(styles)
    return styles[idx]


def _base_css(
    font400_uri: str,
    font700_uri: str,
    style: str,
    transparent_bg: bool = False,
) -> str:
    # Shared font-faces & reset
    common = f"""
    @font-face {{
      font-family: 'Eczar';
      font-style: normal;
      font-weight: 400;
      src: url('{font400_uri}') format('woff2');
    }}
    @font-face {{
      font-family: 'Eczar';
      font-style: normal;
      font-weight: 700;
      src: url('{font700_uri}') format('woff2');
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 1080px;
      height: 1920px;
      background: {'transparent' if transparent_bg else '#0c0a08'};
      color: #f5f2ed;
      font-family: 'Eczar', 'Noto Sans Devanagari', sans-serif;
      overflow: hidden;
      position: relative;
    }}
    """

    if style == "story_parchment":
        return common + f"""
        html, body {{
          background: {'transparent' if transparent_bg else 'radial-gradient(circle at 50% 35%, #f7f1e6 0%, #ede3d2 65%, #e2d4be 100%)'};
          color: {'#f5f2ed' if transparent_bg else '#1f1a17'};
        }}
        .bg-photo {{
          position: absolute; inset: 0; width: 1080px; height: 1920px;
          object-fit: cover; opacity: 0.10; filter: blur(6px) saturate(0.75);
          pointer-events: none;
        }}
        .scrim {{
          position: absolute; inset: 0;
          background: {'radial-gradient(ellipse at center, rgba(12,10,8,0.35) 25%, rgba(8,6,5,0.82) 100%)' if transparent_bg else 'radial-gradient(ellipse at center, rgba(247,241,230,0) 55%, rgba(160,138,108,0.28) 100%)'};
          pointer-events: none;
        }}
        .top-title {{
          position: absolute; top: 120px; left: 110px; right: 110px;
          text-align: center; font-size: 36px; font-weight: 400;
          color: {'#e0a96d' if transparent_bg else '#9e2a2b'};
        }}
        .content-box {{
          position: absolute; left: 110px; right: 110px; top: 180px; bottom: 240px;
          display: flex; flex-direction: column; justify-content: center;
          align-items: center; text-align: center; overflow: hidden;
        }}
        .title-main {{
          font-size: 118px; font-weight: 700; line-height: 1.18;
          color: {'#f5f2ed' if transparent_bg else '#1f1a17'};
        }}
        .subtitle {{
          margin-top: 22px; font-size: 42px; font-weight: 400;
          color: {'#e0a96d' if transparent_bg else '#9e2a2b'};
        }}
        .rule {{
          width: 96px; height: 2px;
          background: {'#e0a96d' if transparent_bg else '#9e2a2b'};
          margin: 32px auto 24px auto;
        }}
        .avatar {{
          width: 92px; height: 92px; border-radius: 50%;
          border: 2.5px solid {'#e0a96d' if transparent_bg else '#9e2a2b'};
          object-fit: cover; margin-bottom: 12px;
        }}
        .author {{
          font-size: 36px; font-weight: 400;
          color: {'#e0a96d' if transparent_bg else '#9e2a2b'};
        }}
        .story-text {{
          font-size: 54px; font-weight: 400; line-height: 1.62;
          color: {'#f5f2ed' if transparent_bg else '#1f1a17'};
          white-space: pre-line;
        }}
        .end-heading {{
          font-size: 86px; font-weight: 700; line-height: 1.2;
          color: {'#e0a96d' if transparent_bg else '#9e2a2b'};
        }}
        .end-sub {{
          margin-top: 28px; font-size: 44px; font-weight: 400; line-height: 1.5;
          color: {'#f5f2ed' if transparent_bg else '#1f1a17'};
        }}
        .end-handle {{
          margin-top: 38px; font-size: 50px; font-weight: 700;
          color: {'#e0a96d' if transparent_bg else '#9e2a2b'};
        }}
        .handle {{
          position: absolute; bottom: 96px; left: 0; right: 0;
          text-align: center; font-size: 28px;
          color: {'rgba(245,242,237,0.6)' if transparent_bg else 'rgba(31,26,23,0.52)'};
        }}
        """

    if style == "cinema_letterbox":
        return common + """
        .bg-photo {
          position: absolute; left: 0; right: 0; top: 360px; height: 1200px;
          width: 1080px; object-fit: cover;
          filter: sepia(0.35) contrast(1.08) brightness(0.68);
          pointer-events: none;
        }
        .bar-top {
          position: absolute; top: 0; left: 0; right: 0; height: 360px;
          background: #050505; pointer-events: none;
        }
        .bar-bottom {
          position: absolute; bottom: 0; left: 0; right: 0; height: 360px;
          background: #050505; pointer-events: none;
        }
        .scrim {
          position: absolute; left: 0; right: 0; top: 360px; height: 1200px;
          background: radial-gradient(ellipse at center, rgba(12,9,6,0.28) 20%, rgba(5,4,3,0.68) 100%);
          pointer-events: none;
        }
        .content-box {
          position: absolute; left: 100px; right: 100px; top: 400px; bottom: 400px;
          display: flex; flex-direction: column; justify-content: center;
          align-items: center; text-align: center; overflow: hidden;
        }
        .story-text {
          font-size: 44px; font-weight: 400; line-height: 1.65;
          color: rgba(247, 240, 228, 0.92);
          text-shadow: 0 2px 14px rgba(0, 0, 0, 0.75);
          white-space: pre-line;
        }
        .handle {
          position: absolute; bottom: 260px; left: 0; right: 0;
          text-align: center; font-size: 26px; letter-spacing: 0.6px;
          color: rgba(216, 199, 163, 0.55);
        }
        """

    if style == "left_red_bar":
        return common + """
        .bg-photo {
          position: absolute; inset: 0; width: 1080px; height: 1920px;
          object-fit: cover;
          filter: contrast(1.08) saturate(0.75) brightness(0.72);
          pointer-events: none;
        }
        .scrim {
          position: absolute; inset: 0;
          background: linear-gradient(to bottom, rgba(6,10,8,0.78) 0%, rgba(6,10,8,0.32) 48%, rgba(6,10,8,0.58) 100%);
          pointer-events: none;
        }
        .content-box {
          position: absolute; left: 90px; right: 130px; top: 240px; bottom: 260px;
          display: flex; flex-direction: column; justify-content: flex-start;
          align-items: flex-start; text-align: left; overflow: hidden;
        }
        .story-text {
          font-size: 42px; font-weight: 400; line-height: 1.62;
          color: #f6f6f4;
          border-left: 5px solid #c93b2b;
          padding-left: 28px;
          text-shadow: 0 2px 14px rgba(0, 0, 0, 0.75);
          white-space: pre-line;
        }
        .handle {
          position: absolute; bottom: 130px; left: 90px;
          text-align: left; font-size: 26px;
          color: rgba(246, 246, 244, 0.55);
        }
        """

    if style == "editorial_left":
        return common + """
        .bg-photo {
          position: absolute; inset: 0; width: 1080px; height: 1920px;
          object-fit: cover;
          filter: saturate(0.62) contrast(1.12) brightness(0.70);
          pointer-events: none;
        }
        .scrim {
          position: absolute; inset: 0;
          background: linear-gradient(to bottom, rgba(8,8,10,0.80) 0%, rgba(8,8,10,0.28) 50%, rgba(8,8,10,0.62) 100%);
          pointer-events: none;
        }
        .content-box {
          position: absolute; left: 90px; right: 130px; top: 240px; bottom: 260px;
          display: flex; flex-direction: column; justify-content: flex-start;
          align-items: flex-start; text-align: left; overflow: hidden;
        }
        .story-text {
          font-size: 42px; font-weight: 400; line-height: 1.62;
          color: #f4f4f2;
          text-shadow: 0 2px 12px rgba(0, 0, 0, 0.80);
          white-space: pre-line;
        }
        .handle {
          position: absolute; bottom: 130px; left: 90px;
          text-align: left; font-size: 26px; font-style: italic;
          color: rgba(244, 244, 242, 0.58);
        }
        """

    # Default indie poem style: upper_centered (@witthashu warm dusk aesthetic)
    return common + """
    .bg-photo {
      position: absolute; inset: 0; width: 1080px; height: 1920px;
      object-fit: cover;
      filter: sepia(0.28) contrast(1.06) brightness(0.75);
      pointer-events: none;
    }
    .scrim {
      position: absolute; inset: 0;
      background: linear-gradient(to bottom, rgba(16,11,7,0.76) 0%, rgba(16,11,7,0.24) 48%, rgba(16,11,7,0.52) 100%);
      pointer-events: none;
    }
    .content-box {
      position: absolute; left: 100px; right: 100px; top: 230px; bottom: 260px;
      display: flex; flex-direction: column; justify-content: flex-start;
      align-items: center; text-align: center; overflow: hidden;
    }
    .story-text {
      font-size: 44px; font-weight: 400; line-height: 1.62;
      color: #fbf7f0;
      text-shadow: 0 2px 14px rgba(0, 0, 0, 0.78);
      white-space: pre-line;
    }
    .handle {
      position: absolute; bottom: 120px; left: 0; right: 0;
      text-align: center; font-size: 26px;
      color: rgba(251, 247, 240, 0.52);
    }
    """


def _wrap_html(
    css: str,
    body_inner: str,
    style: str,
    bg_photo: Path | None = None,
    transparent_bg: bool = False,
) -> str:
    photo_tag = (
        f"<img class='bg-photo' src='{bg_photo.as_uri()}' alt=''/>"
        if (not transparent_bg and bg_photo and bg_photo.exists())
        else ""
    )
    letterbox = (
        "<div class='bar-top'></div><div class='bar-bottom'></div>"
        if (style == "cinema_letterbox" and not transparent_bg)
        else ""
    )
    sig = "- @og_viraatgupta" if style in ("left_red_bar", "editorial_left") else "@og_viraatgupta"
    return (
        "<!DOCTYPE html><html lang='hi'><head><meta charset='utf-8'>"
        f"<style>{css}</style></head><body>"
        f"{photo_tag}"
        f"{letterbox}"
        "<div class='scrim'></div>"
        f"{body_inner}"
        f"<div class='handle'>{sig}</div>"
        "</body></html>"
    )


def _format_paragraphs_html(text: str) -> str:
    paras = [p.strip() for p in text.strip().split("\n\n") if p.strip()]
    escaped = ["<br>".join(html.escape(line) for line in p.splitlines()) for p in paras]
    return "<br><br>".join(escaped)


def _author_block_html(name: str = "विराट गुप्ता") -> str:
    avatar_img = (
        f"<img class='avatar' src='{AVATAR_PATH.as_uri()}' alt='author'/>"
        if AVATAR_PATH.exists()
        else ""
    )
    return f"<div class='rule'></div>{avatar_img}<div class='author'>{html.escape(name)}</div>"


def _build_cards_spec(item: dict[str, Any]) -> list[dict[str, Any]]:
    title = item["title"].strip()
    subtitle = item["subtitle"].strip()
    cards_text: list[str] = [c.strip() for c in item["cards"] if c.strip()]
    is_serial = bool(item.get("is_serial", False))
    is_final = bool(item.get("is_final", True))

    specs: list[dict[str, Any]] = []

    if is_serial:
        clean_sub = _clean_subtitle(subtitle)
        sub_html = f"<div class='subtitle'>{html.escape(clean_sub)}</div>" if clean_sub else ""
        title_html = (
            "<div class='content-box' id='box'>"
            f"<div class='title-main' id='main-title'>{html.escape(title)}</div>"
            f"{sub_html}"
            f"{_author_block_html()}"
            "</div>"
        )
        specs.append({
            "kind": "title",
            "html": title_html,
            "expected_text": title,
            "duration": 3.5,
        })

    total_cards = len(cards_text)
    for idx, card_text in enumerate(cards_text):
        is_last_content = idx == total_cards - 1
        show_credit = is_serial and is_last_content and is_final
        credit_html = _author_block_html() if show_credit else ""
        top_title_html = f"<div class='top-title'>{html.escape(title)}</div>" if is_serial else ""
        body_html = (
            f"{top_title_html}"
            "<div class='content-box' id='box'>"
            f"<div class='story-text' id='story'>{_format_paragraphs_html(card_text)}</div>"
            f"{credit_html}"
            "</div>"
        )
        words = len(card_text.split())
        if not is_serial and total_cards == 1:
            duration = round(max(12.0, min(20.0, words / 3.0 + 4.0)), 2)
        else:
            duration = round(max(5.5, min(8.5, words / 5.5 + 1.8)), 2)
        specs.append({
            "kind": "content",
            "html": body_html,
            "expected_text": card_text,
            "duration": duration,
        })

    # End card ONLY for serial stories/novels; standalone poems end cleanly on the photo/video itself
    if is_serial:
        if not is_final:
            end_html = (
                f"<div class='top-title'>{html.escape(title)}</div>"
                "<div class='content-box' id='box'>"
                "<div class='end-heading'>क्रमशः...</div>"
                "<div class='end-sub'>अगला भाग कल।<br>आगे की कहानी के लिए फ़ॉलो कीजिए</div>"
                "<div class='end-handle'>@og_viraatgupta</div>"
                "<div class='rule'></div>"
                "<div class='author'>विराट गुप्ता</div>"
                "</div>"
            )
        else:
            end_html = (
                "<div class='content-box' id='box'>"
                "<div class='end-heading'>कल फिर मिलेंगे</div>"
                "<div class='end-sub'>एक नई रचना के साथ।<br>ऐसी और रचनाओं के लिए फ़ॉलो कीजिए</div>"
                "<div class='end-handle'>@og_viraatgupta</div>"
                "<div class='rule'></div>"
                "<div class='author'>विराट गुप्ता</div>"
                "</div>"
            )
        specs.append({
            "kind": "end",
            "html": end_html,
            "expected_text": "@og_viraatgupta",
            "duration": 4.2,
        })
    return specs


def _normalize_ws(text: str) -> str:
    return "\n".join(line.strip() for line in text.strip().splitlines() if line.strip())


def _launch_chromium(pw):
    """Launch headless Chromium using Chrome channel if present on macOS, else bundled Chromium."""
    chrome_app = Path("/Applications/Google Chrome.app")
    args = ["--allow-file-access-from-files", "--no-sandbox"]
    if sys.platform == "darwin" and chrome_app.exists():
        return pw.chromium.launch(channel="chrome", headless=True, args=args)
    return pw.chromium.launch(headless=True, args=args)


def _map_mood_v3(item: dict[str, Any]) -> str:
    tag = item.get("theme_tag", "")
    if any(k in tag for k in ("हिम्मत", "सपने", "संघर्ष", "ताक़त", "उम्मीद", "बदलाव")):
        return "hausla"
    if any(k in tag for k in ("शहर", "बारिश", "मिट्टी", "प्रकृति", "गाँव", "चाय", "माँ", "प्रेम", "ज़िंदगी", "रंग", "परिवार")):
        return "shehar"
    return "dard"


def _build_v3_pairs_and_keys(text: str) -> tuple[list[list[str]], list[str]]:
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    pairs: list[list[str]] = []
    for i in range(0, len(lines), 2):
        pairs.append(lines[i : i + 2])
    if len(pairs) > 4:
        # Merge into max 4 couplets so pacing stays crisp inside ~22s
        grouped: list[list[str]] = []
        chunk = max(2, math.ceil(len(lines) / 4))
        for i in range(0, len(lines), chunk):
            grouped.append(lines[i : i + chunk])
        pairs = grouped[:4]
    # Pick 2-4 evocative keywords (longest non-trivial Hindi words) for warm highlight
    stop = {"नहीं", "कहीं", "कभी", "तुमने", "मेरे", "मेरा", "हमने", "उनकी", "उसकी", "इसके", "लिए", "जैसे", "शायद", "बिल्कुल"}
    words = [w.strip(",।?!.'\"‘’“”–-") for w in text.split()]
    candidates = [w for w in dict.fromkeys(words) if len(w) >= 4 and w not in stop]
    return pairs, candidates[:4]


def _render_standalone_v3(
    item: dict[str, Any], out_dir: Path, output_mp4: Path, clip_path: Path
) -> dict[str, Any]:
    """Render standalone poem using Viraat's approved v3 template (reel_template_v3.py)."""
    from reel_template_v3 import render as render_v3

    text = "\n".join(c.strip() for c in item.get("cards", []) if c.strip())
    pairs, keys = _build_v3_pairs_and_keys(text)
    mood = _map_mood_v3(item)
    dur = round(max(15.0, min(24.0, len(pairs) * 4.5 + 3.0)), 1)
    spec = {
        "name": output_mp4.stem,
        "mood": mood,
        "clip": str(clip_path),
        "pairs": pairs,
        "key": keys,
        "handle": "@og_viraatgupta",
        "duration": dur,
    }
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    render_v3(spec, str(output_mp4.parent), str(out_dir), out_mp4_override=str(output_mp4))

    # Extract 3 frames (1s, mid, end-1s) as contact sheet for QA
    contact_sheet = output_mp4.with_suffix(".contact.png")
    mid = round(dur / 2.0, 2)
    end_t = round(max(1.0, dur - 1.2), 2)
    tmp_frames = []
    for idx, ts in enumerate((1.0, mid, end_t)):
        fp = out_dir / f"qa_{idx}.png"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-ss", str(ts), "-i", str(output_mp4), "-vframes", "1", str(fp)],
            check=True,
        )
        tmp_frames.append(fp)
    _build_contact_sheet(tmp_frames, contact_sheet)
    probe = _ffprobe_check(output_mp4)
    return {
        "mp4_path": str(output_mp4),
        "contact_sheet": str(contact_sheet),
        "cards_count": len(pairs),
        "style": f"v3_{mood}",
        "probe": probe,
    }


def render_item(
    item: dict[str, Any],
    out_dir: Path,
    output_mp4: Path,
    slot: str = "afternoon",
    voice_path: Path | None = None,
) -> dict[str, Any]:
    """Render card PNGs, self-check text/overflow, assemble MP4, and validate with ffprobe."""
    out_dir.mkdir(parents=True, exist_ok=True)
    is_serial = bool(item.get("is_serial", False))
    if not is_serial and BG_VIDEOS_DIR.exists():
        vids = sorted(p for p in BG_VIDEOS_DIR.iterdir() if p.is_file() and p.suffix.lower() in (".mp4", ".mov", ".m4v"))
        if vids:
            import re as _re
            seed = item.get("id", item.get("title", "reel"))
            m = _re.search(r"(\d+)", seed)
            if m:
                idx = int(m.group(1)) % len(vids)
            else:
                idx = int(hashlib.md5(seed.encode("utf-8")).hexdigest(), 16) % len(vids)
            return _render_standalone_v3(item, out_dir, output_mp4, vids[idx])

    from playwright.sync_api import sync_playwright
    font400_uri, font700_uri = _find_fonts()
    seed = item.get("id", item.get("title", "reel"))
    bg_video, bg_photo = _pick_bg_media(seed)
    transparent_bg = bg_video is not None
    style = _pick_style(item)

    css = _base_css(font400_uri, font700_uri, style=style, transparent_bg=transparent_bg)
    specs = _build_cards_spec(item)

    png_paths: list[Path] = []
    with sync_playwright() as pw:
        browser = _launch_chromium(pw)
        page = browser.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        for i, spec in enumerate(specs):
            html_file = out_dir / f"card_{i:02d}.html"
            png_file = out_dir / f"card_{i:02d}.png"
            html_file.write_text(
                _wrap_html(css, spec["html"], style=style, bg_photo=bg_photo, transparent_bg=transparent_bg),
                encoding="utf-8",
            )
            page.goto(html_file.as_uri(), wait_until="load")
            page.evaluate("() => document.fonts.ready")

            if spec["kind"] == "title":
                page.evaluate("""() => {
                    const box = document.getElementById('box');
                    const el = document.getElementById('main-title');
                    let fs = 118;
                    while (fs > 72 && (box.scrollHeight > box.clientHeight || el.scrollWidth > box.clientWidth)) {
                        fs -= 6;
                        el.style.fontSize = fs + 'px';
                    }
                }""")

            if spec["kind"] == "content":
                overflow = page.evaluate("""() => {
                    const box = document.getElementById('box');
                    const el = document.getElementById('story');
                    let fs = parseInt(getComputedStyle(el).fontSize, 10) || 44;
                    while (fs > 32 && box.scrollHeight > box.clientHeight) {
                        fs -= 2;
                        el.style.fontSize = fs + 'px';
                    }
                    return { scrollHeight: box.scrollHeight, clientHeight: box.clientHeight, fontSize: fs };
                }""")
                if overflow["scrollHeight"] > overflow["clientHeight"]:
                    raise ValueError(
                        f"Card {i} overflows even at 32px ({overflow}). Shorten card text."
                    )

                dom_text = page.locator("#story").inner_text()
                if _normalize_ws(dom_text) != _normalize_ws(spec["expected_text"]):
                    raise ValueError(
                        f"Card {i} DOM text mismatch:\nEXPECTED:\n{spec['expected_text']}\nGOT:\n{dom_text}"
                    )

            box_ok = page.evaluate("""() => {
                const box = document.getElementById('box');
                return { sh: box.scrollHeight, ch: box.clientHeight, body: document.body.innerText };
            }""")
            if box_ok["sh"] > box_ok["ch"]:
                raise ValueError(f"Card {i} content box overflow: {box_ok['sh']} > {box_ok['ch']}")
            if "@og_viraatgupta" not in box_ok["body"] and "@kathaaghar" not in box_ok["body"]:
                raise ValueError(f"Card {i} missing author/brand handle")

            page.screenshot(path=str(png_file), omit_background=transparent_bg)
            png_paths.append(png_file)
        browser.close()

    contact_sheet = output_mp4.with_suffix(".contact.png")
    _build_contact_sheet(png_paths, contact_sheet)

    durations = [s["duration"] for s in specs]
    _assemble_video(
        png_paths,
        durations,
        output_mp4,
        slot=slot,
        voice_path=voice_path,
        bg_video=bg_video,
        style=style,
    )

    probe = _ffprobe_check(output_mp4)
    return {
        "mp4_path": str(output_mp4),
        "contact_sheet": str(contact_sheet),
        "cards_count": len(png_paths),
        "style": style,
        "probe": probe,
    }


def _build_contact_sheet(pngs: list[Path], out_png: Path) -> None:
    cmd = ["ffmpeg", "-y"]
    for p in pngs:
        cmd += ["-i", str(p)]
    if len(pngs) == 1:
        cmd += ["-vf", "scale=540:960", str(out_png)]
    else:
        inputs = "".join(f"[{i}:v]scale=270:480[v{i}];" for i in range(len(pngs)))
        hstack = "".join(f"[v{i}]" for i in range(len(pngs))) + f"hstack=inputs={len(pngs)}[out]"
        cmd += ["-filter_complex", inputs + hstack, "-map", "[out]", str(out_png)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _assemble_video(
    pngs: list[Path],
    durations: list[float],
    out_mp4: Path,
    slot: str = "afternoon",
    voice_path: Path | None = None,
    bg_video: Path | None = None,
    style: str = "upper_centered",
) -> None:
    fade = 0.5
    n = len(pngs)
    total_dur = sum(durations) - fade * max(0, n - 1)
    if total_dur > 43.0 and n > 2:
        fixed = durations[0] + durations[-1] - fade * (n - 1)
        avail = max(10.0, 43.0 - fixed)
        content_sum = max(1.0, sum(durations[1:-1]))
        scale = avail / content_sum
        durations = [durations[0]] + [round(max(4.5, d * scale), 2) for d in durations[1:-1]] + [durations[-1]]
        total_dur = sum(durations) - fade * max(0, n - 1)

    bgm_file = _resolve_bgm(slot)
    has_voice = bool(voice_path and voice_path.exists())
    has_bg_video = bool(bg_video and bg_video.exists())
    cmd = ["ffmpeg", "-y"]
    for p, dur in zip(pngs, durations):
        cmd += ["-loop", "1", "-t", f"{dur:.2f}", "-i", str(p)]

    if bgm_file:
        cmd += ["-stream_loop", "-1", "-i", str(bgm_file)]
    else:
        cmd += ["-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate=44100:duration={total_dur:.2f}"]

    if has_voice:
        cmd += ["-i", str(voice_path)]
    if has_bg_video:
        cmd += ["-stream_loop", "-1", "-t", f"{total_dur:.2f}", "-i", str(bg_video)]

    fc_parts = []
    pix_fmt = "rgba" if has_bg_video else "yuv420p"
    for i in range(n):
        fc_parts.append(f"[{i}:v]fps=30,format={pix_fmt},setsar=1[v{i}]")

    if n == 1:
        v_map = "[v0]"
    else:
        offset = durations[0] - fade
        fc_parts.append(f"[v0][v1]xfade=transition=fade:duration={fade}:offset={offset:.2f}[x1]")
        for i in range(2, n):
            offset += durations[i - 1] - fade
            prev = f"x{i - 1}"
            fc_parts.append(f"[{prev}][v{i}]xfade=transition=fade:duration={fade}:offset={offset:.2f}[x{i}]")
        v_map = f"[x{n - 1}]"

    if has_bg_video:
        bg_idx = n + (2 if has_voice else 1)
        if style == "cinema_letterbox":
            fc_parts.append(
                f"[{bg_idx}:v]scale=1080:1200:force_original_aspect_ratio=increase,"
                f"crop=1080:1200,pad=1080:1920:0:360:black,fps=30,eq=brightness=-0.18:saturation=0.80[bgv]"
            )
        else:
            fc_parts.append(
                f"[{bg_idx}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
                f"crop=1080:1920,fps=30,eq=brightness=-0.16:saturation=0.85[bgv]"
            )
        fc_parts.append(f"[bgv]{v_map}overlay=0:0:shortest=1,format=yuv420p[vfinal]")
        v_map = "[vfinal]"
    else:
        fc_parts.append(
            f"{v_map}scale=1134:2016:flags=lanczos,"
            f"crop=1080:1920:x='(iw-1080)/2 + 16*sin(t/3.5)':y='(ih-1920)/2 + 10*cos(t/4.5)'[vmove]"
        )
        v_map = "[vmove]"

    audio_idx = n
    fade_out_start = max(0.0, total_dur - 2.2)
    if has_voice:
        voice_idx = n + 1
        bgm_vol = "0.18" if bgm_file else "0.0"
        fc_parts.append(
            f"[{audio_idx}:a]atrim=0:{total_dur:.2f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d=1.0,afade=t=out:st={fade_out_start:.2f}:d=2.2,volume={bgm_vol}[bgm]"
        )
        fc_parts.append(
            f"[{voice_idx}:a]highpass=f=85,"
            f"acompressor=threshold=-18dB:ratio=3:attack=10:release=120,"
            f"aecho=0.8:0.88:45|90:0.22|0.12,"
            f"adelay=600|600,apad=whole_dur={total_dur:.2f},"
            f"atrim=0:{total_dur:.2f},asetpts=PTS-STARTPTS,volume=1.25[vox]"
        )
        fc_parts.append("[bgm][vox]amix=inputs=2:duration=first:normalize=0[aout]")
    elif bgm_file:
        fc_parts.append(
            f"[{audio_idx}:a]atrim=0:{total_dur:.2f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d=1.2,afade=t=out:st={fade_out_start:.2f}:d=2.2,volume=0.75[aout]"
        )
    else:
        fc_parts.append(f"[{audio_idx}:a]atrim=0:{total_dur:.2f},asetpts=PTS-STARTPTS[aout]")

    cmd += [
        "-filter_complex",
        ";".join(fc_parts),
        "-map",
        v_map,
        "-map",
        "[aout]",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-r",
        "30",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        "-t",
        f"{total_dur:.2f}",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)


def _ffprobe_check(mp4: Path) -> dict[str, Any]:
    if not shutil.which("ffprobe"):
        raise RuntimeError("ffprobe not found")
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,size:stream=codec_type,width,height",
            "-of",
            "json",
            str(mp4),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    info = json.loads(res.stdout)
    streams = info.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v_stream or not a_stream:
        raise ValueError(f"Missing video or audio stream in {mp4}: {streams}")
    if v_stream.get("width") != 1080 or v_stream.get("height") != 1920:
        raise ValueError(f"Unexpected dimensions: {v_stream}")
    size_bytes = int(info["format"]["size"])
    duration_sec = float(info["format"]["duration"])
    if size_bytes >= 10 * 1024 * 1024:
        raise ValueError(f"File exceeds 10 MB: {size_bytes} bytes")
    if duration_sec > 45.5:
        raise ValueError(f"Duration exceeds 45s: {duration_sec:.2f}s")
    return {
        "width": v_stream["width"],
        "height": v_stream["height"],
        "duration_sec": round(duration_sec, 2),
        "size_mb": round(size_bytes / (1024 * 1024), 2),
    }


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: render_reel.py <item.json> <output.mp4>")
        sys.exit(1)
    item_data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out_mp4 = Path(sys.argv[2]).resolve()
    work_dir = out_mp4.parent / f".work_{out_mp4.stem}"
    result = render_item(item_data, work_dir, out_mp4)
    print(json.dumps(result, ensure_ascii=False, indent=2))
