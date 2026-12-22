#!/usr/bin/env python3
"""Render Design D (किताब का पन्ना) 1080x1920 Hindi text-card reels via Playwright + ffmpeg."""

from __future__ import annotations

import hashlib
import html
import json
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


def _find_fonts() -> tuple[str, str]:
    """Return file:// URLs for Eczar Devanagari 400 and 700 woff2 fonts."""
    if not FONT_400.exists() or not FONT_700.exists():
        raise FileNotFoundError(
            f"Eczar fonts missing in {FONT_DIR}. Run `npm install` first."
        )
    return FONT_400.as_uri(), FONT_700.as_uri()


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


def _pick_theme(item: dict[str, Any]) -> dict[str, str]:
    """Select visual palette & mood dynamically based on topic (theme_tag / type / is_serial)."""
    tag = item.get("theme_tag", "")
    is_serial = bool(item.get("is_serial", False))
    itype = item.get("type", "")

    if is_serial or itype in ("upanyaas_chapter", "laghukatha", "story_part"):
        # Theme 5: Warm Vintage Book Parchment for stories & novel chapters
        return {
            "name": "story_parchment",
            "bg": "radial-gradient(circle at 50% 35%, #f7f1e6 0%, #ede3d2 65%, #e2d4be 100%)",
            "text": "#1f1a17",
            "accent": "#9e2a2b",
            "muted": "rgba(31, 26, 23, 0.55)",
            "vignette": "radial-gradient(ellipse at center, rgba(247,241,230,0) 55%, rgba(160,138,108,0.28) 100%)",
            "shadow": "none",
            "photo_opacity": "0.10",
            "align": "center",
        }
    if any(k in tag for k in ("चाँद", "प्रेम", "यादें", "जुदाई", "इंतज़ार", "सितारे")):
        # Theme 1: Midnight Indigo & Silver-Champagne
        return {
            "name": "love_moon",
            "bg": "radial-gradient(circle at 50% 38%, #1a243b 0%, #0e1422 55%, #060910 100%)",
            "text": "#f4f6fb",
            "accent": "#d8c7a3",
            "muted": "rgba(216, 199, 163, 0.60)",
            "vignette": "radial-gradient(ellipse at center, rgba(10,14,24,0.28) 25%, rgba(4,6,12,0.84) 100%)",
            "shadow": "0 3px 18px rgba(0, 0, 0, 0.75)",
            "photo_opacity": "0.24",
            "align": "center",
        }
    if any(k in tag for k in ("बारिश", "मिट्टी", "प्रकृति", "गाँव", "चाय", "माँ")):
        # Theme 2: Monsoon Forest Teal & Warm Amber
        return {
            "name": "rain_nature",
            "bg": "radial-gradient(circle at 50% 40%, #152b26 0%, #0c1a17 55%, #050c0a 100%)",
            "text": "#f3f5f0",
            "accent": "#e0a96d",
            "muted": "rgba(224, 169, 109, 0.62)",
            "vignette": "radial-gradient(ellipse at center, rgba(8,18,15,0.28) 25%, rgba(3,8,6,0.85) 100%)",
            "shadow": "0 3px 18px rgba(0, 0, 0, 0.75)",
            "photo_opacity": "0.24",
            "align": "center",
        }
    if any(k in tag for k in ("हिम्मत", "सपने", "संघर्ष", "ताक़त", "उम्मीद", "बदलाव")):
        # Theme 4: Dawn Espresso-Crimson & Coral Gold
        return {
            "name": "strength_dawn",
            "bg": "radial-gradient(circle at 50% 40%, #301715 0%, #1a0c0b 55%, #0b0505 100%)",
            "text": "#faf4ef",
            "accent": "#e39774",
            "muted": "rgba(227, 151, 116, 0.62)",
            "vignette": "radial-gradient(ellipse at center, rgba(20,10,9,0.28) 25%, rgba(8,4,4,0.85) 100%)",
            "shadow": "0 3px 18px rgba(0, 0, 0, 0.75)",
            "photo_opacity": "0.24",
            "align": "center",
        }
    # Theme 3 (Default): Mumbai Night Charcoal & Warm Gold
    return {
        "name": "city_night",
        "bg": "radial-gradient(circle at 50% 42%, #2c241e 0%, #181310 52%, #0c0a08 100%)",
        "text": "#f5f0e8",
        "accent": "#c9a87c",
        "muted": "rgba(229, 221, 210, 0.55)",
        "vignette": "radial-gradient(ellipse at center, rgba(12,10,8,0.35) 25%, rgba(8,6,5,0.82) 100%)",
        "shadow": "0 3px 16px rgba(0, 0, 0, 0.7)",
        "photo_opacity": "0.24",
        "align": "center",
    }


def _base_css(
    font400_uri: str,
    font700_uri: str,
    theme: dict[str, str],
    transparent_bg: bool = False,
) -> str:
    body_bg = "background: transparent;" if transparent_bg else f"background: {theme['bg']};"
    text_col = "#f5f0e8" if transparent_bg else theme["text"]
    accent_col = "#c9a87c" if transparent_bg else theme["accent"]
    muted_col = "rgba(229, 221, 210, 0.65)" if transparent_bg else theme["muted"]
    vignette_bg = "radial-gradient(ellipse at center, rgba(12,10,8,0.30) 25%, rgba(8,6,5,0.78) 100%)" if transparent_bg else theme["vignette"]
    shadow_css = "0 3px 18px rgba(0, 0, 0, 0.8)" if transparent_bg else theme["shadow"]
    return f"""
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
      {body_bg}
      color: {text_col};
      font-family: 'Eczar', 'Noto Sans Devanagari', sans-serif;
      overflow: hidden;
      position: relative;
    }}
    .bg-photo {{
      position: absolute;
      inset: 0;
      width: 1080px;
      height: 1920px;
      object-fit: cover;
      opacity: {theme['photo_opacity']};
      filter: blur(8px) saturate(0.85);
      transform: scale(1.06);
      pointer-events: none;
    }}
    .vignette {{
      position: absolute;
      inset: 0;
      background: {vignette_bg};
      pointer-events: none;
    }}
    .top-title {{
      position: absolute;
      top: 120px;
      left: 110px;
      right: 110px;
      text-align: center;
      font-size: 36px;
      font-weight: 400;
      letter-spacing: 0.5px;
      color: {accent_col};
    }}
    .content-box {{
      position: absolute;
      left: 110px;
      right: 110px;
      top: 180px;
      bottom: 240px;
      display: flex;
      flex-direction: column;
      justify-content: center;
      align-items: center;
      text-align: center;
      overflow: hidden;
    }}
    .title-main {{
      font-size: 124px;
      font-weight: 700;
      line-height: 1.18;
      color: {text_col};
      text-shadow: {shadow_css};
    }}
    .subtitle {{
      margin-top: 22px;
      font-size: 42px;
      font-weight: 400;
      color: {accent_col};
    }}
    .rule {{
      width: 96px;
      height: 2px;
      background: {accent_col};
      margin: 32px auto 24px auto;
    }}
    .avatar {{
      width: 96px;
      height: 96px;
      border-radius: 50%;
      border: 2.5px solid {accent_col};
      object-fit: cover;
      box-shadow: 0 4px 18px rgba(0, 0, 0, 0.45);
      margin-bottom: 12px;
    }}
    .author {{
      font-size: 38px;
      font-weight: 400;
      color: {accent_col};
    }}
    .story-text {{
      font-size: 56px;
      font-weight: 400;
      line-height: 1.62;
      color: {text_col};
      text-shadow: {shadow_css};
      white-space: pre-line;
    }}
    .end-heading {{
      font-size: 88px;
      font-weight: 700;
      line-height: 1.2;
      color: {accent_col};
    }}
    .end-sub {{
      margin-top: 30px;
      font-size: 46px;
      font-weight: 400;
      line-height: 1.5;
      color: {text_col};
    }}
    .end-handle {{
      margin-top: 40px;
      font-size: 54px;
      font-weight: 700;
      color: {accent_col};
    }}
    .handle {{
      position: absolute;
      bottom: 96px;
      left: 0;
      right: 0;
      text-align: center;
      font-size: 30px;
      font-weight: 400;
      color: {muted_col};
    }}
    """


def _wrap_html(css: str, body_inner: str, bg_photo: Path | None = None, transparent_bg: bool = False) -> str:
    photo_tag = (
        f"<img class='bg-photo' src='{bg_photo.as_uri()}' alt=''/>"
        if (not transparent_bg and bg_photo and bg_photo.exists())
        else ""
    )
    return (
        "<!DOCTYPE html><html lang='hi'><head><meta charset='utf-8'>"
        f"<style>{css}</style></head><body>"
        f"{photo_tag}"
        "<div class='vignette'></div>"
        f"{body_inner}"
        "<div class='handle'>@og_viraatgupta</div>"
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

    # Card 0: Title card (ONLY for serial stories/novels; standalone poems skip title card)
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

    # Story / Poem cards
    total_cards = len(cards_text)
    for idx, card_text in enumerate(cards_text):
        is_last_content = idx == total_cards - 1
        show_credit = is_last_content and (not is_serial or is_final)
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
            duration = round(max(11.0, min(20.0, words / 3.2 + 3.5)), 2)
        else:
            duration = round(max(5.5, min(8.5, words / 5.5 + 1.8)), 2)
        specs.append({
            "kind": "content",
            "html": body_html,
            "expected_text": card_text,
            "duration": duration,
        })

    # End card
    if is_serial and not is_final:
        end_html = (
            f"<div class='top-title'>{html.escape(title)}</div>"
            "<div class='content-box' id='box'>"
            "<div class='end-heading'>क्रमशः...</div>"
            "<div class='end-sub'>अगला भाग कल।<br>आगे की कहानी के लिए फ़ॉलो कीजिए</div>"
            "<div class='end-handle'>@kathaaghar</div>"
            "<div class='rule'></div>"
            "<div class='author'>विराट गुप्ता</div>"
            "</div>"
        )
    else:
        end_html = (
            "<div class='content-box' id='box'>"
            "<div class='end-heading'>कल फिर मिलेंगे</div>"
            "<div class='end-sub'>एक नई रचना के साथ।<br>ऐसी और रचनाओं के लिए फ़ॉलो कीजिए</div>"
            "<div class='end-handle'>@kathaaghar</div>"
            "<div class='rule'></div>"
            "<div class='author'>कथाघर</div>"
            "</div>"
        )
    specs.append({
        "kind": "end",
        "html": end_html,
        "expected_text": "@kathaaghar",
        "duration": 4.5,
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


def render_item(
    item: dict[str, Any],
    out_dir: Path,
    output_mp4: Path,
    slot: str = "afternoon",
    voice_path: Path | None = None,
) -> dict[str, Any]:
    """Render card PNGs, self-check text/overflow, assemble MP4, and validate with ffprobe."""
    from playwright.sync_api import sync_playwright

    out_dir.mkdir(parents=True, exist_ok=True)
    font400_uri, font700_uri = _find_fonts()
    seed = item.get("id", item.get("title", "reel"))
    bg_video, bg_photo = _pick_bg_media(seed)
    transparent_bg = bg_video is not None

    theme = _pick_theme(item)
    css = _base_css(font400_uri, font700_uri, theme=theme, transparent_bg=transparent_bg)
    specs = _build_cards_spec(item)

    png_paths: list[Path] = []
    with sync_playwright() as pw:
        browser = _launch_chromium(pw)
        page = browser.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        for i, spec in enumerate(specs):
            html_file = out_dir / f"card_{i:02d}.html"
            png_file = out_dir / f"card_{i:02d}.png"
            html_file.write_text(_wrap_html(css, spec["html"], bg_photo=bg_photo, transparent_bg=transparent_bg), encoding="utf-8")
            page.goto(html_file.as_uri(), wait_until="load")
            page.evaluate("() => document.fonts.ready")

            # Fit title font if title overflows horizontally/vertically
            if spec["kind"] == "title":
                page.evaluate("""() => {
                    const box = document.getElementById('box');
                    const el = document.getElementById('main-title');
                    let fs = 130;
                    while (fs > 76 && (box.scrollHeight > box.clientHeight || el.scrollWidth > box.clientWidth)) {
                        fs -= 6;
                        el.style.fontSize = fs + 'px';
                    }
                }""")

            # Fit story text safely (down to 42px for longer 15-line poems)
            if spec["kind"] == "content":
                overflow = page.evaluate("""() => {
                    const box = document.getElementById('box');
                    const el = document.getElementById('story');
                    let fs = 56;
                    while (fs > 42 && box.scrollHeight > box.clientHeight) {
                        fs -= 2;
                        el.style.fontSize = fs + 'px';
                    }
                    return { scrollHeight: box.scrollHeight, clientHeight: box.clientHeight, fontSize: fs };
                }""")
                if overflow["scrollHeight"] > overflow["clientHeight"]:
                    raise ValueError(
                        f"Card {i} overflows even at 42px ({overflow}). Shorten card text."
                    )

                dom_text = page.locator("#story").inner_text()
                if _normalize_ws(dom_text) != _normalize_ws(spec["expected_text"]):
                    raise ValueError(
                        f"Card {i} DOM text mismatch:\nEXPECTED:\n{spec['expected_text']}\nGOT:\n{dom_text}"
                    )

            # Verify general box fit and required brand markers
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

    # Build contact sheet for visual QA
    contact_sheet = output_mp4.with_suffix(".contact.png")
    _build_contact_sheet(png_paths, contact_sheet)

    # Assemble MP4 with ffmpeg xfade (0.5s fade between cards)
    durations = [s["duration"] for s in specs]
    _assemble_video(png_paths, durations, output_mp4, slot=slot, voice_path=voice_path, bg_video=bg_video)

    # ffprobe verification
    probe = _ffprobe_check(output_mp4)
    return {
        "mp4_path": str(output_mp4),
        "contact_sheet": str(contact_sheet),
        "cards_count": len(png_paths),
        "probe": probe,
    }


def _build_contact_sheet(pngs: list[Path], out_png: Path) -> None:
    cmd = ["ffmpeg", "-y"]
    for p in pngs:
        cmd += ["-i", str(p)]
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
) -> None:
    fade = 0.5
    n = len(pngs)
    total_dur = sum(durations) - fade * max(0, n - 1)
    if total_dur > 43.0 and n > 2:
        # Proportionally scale content cards so total stays <= 43.0s (safe for IG/FB/YT 45s cap)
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
        fc_parts.append(
            f"[{bg_idx}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,fps=30,eq=brightness=-0.35:saturation=0.85,gblur=sigma=2.5[bgv]"
        )
        fc_parts.append(f"[bgv]{v_map}overlay=0:0:shortest=1,format=yuv420p[vfinal]")
        v_map = "[vfinal]"
    else:
        # Subtle smooth cinematic drift on photo-based reels so slides feel alive
        fc_parts.append(
            f"{v_map}scale=1134:2016:flags=lanczos,"
            f"crop=1080:1920:x='(iw-1080)/2 + 18*sin(t/3.5)':y='(ih-1920)/2 + 12*cos(t/4.5)'[vmove]"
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
        # Warm studio voice chain: de-rumble + compression + poetic hall reverb + 0.6s intro delay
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
