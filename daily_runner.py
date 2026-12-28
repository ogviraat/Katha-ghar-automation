#!/usr/bin/env python3
"""Daily orchestrator: picks next item from queue by slot, renders Design D reel, and triggers Zapier broadcast.

Slots:
  morning   → 6:00 AM IST  → type: upanyaas_chapter
  afternoon → 12:00 PM IST → type: kshanika | nazm | sher
  evening   → 8:47 PM IST  → type: story_part | laghukatha
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from generate_voice import generate_voiceover
from render_reel import render_item

ROOT = Path(__file__).resolve().parent
QUEUE_PATH = ROOT / "data" / "content_queue.json"
LOG_PATH = ROOT / "logs" / "posted_log.md"
REELS_DIR = ROOT / "reels"
IST = timezone(timedelta(hours=5, minutes=30))

MAX_POSTS_PER_DAY = 2

# Slot → allowed content types
SLOT_TYPES: dict[str, list[str]] = {
    "morning":   ["upanyaas_chapter"],
    "afternoon": ["kshanika", "nazm", "sher"],
    "evening":   ["story_part", "laghukatha"],
}


def today_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def already_posted_today_slot(date_str: str, slot: str) -> bool:
    """Return True if we already posted this slot today."""
    if not LOG_PATH.exists():
        return False
    marker = f"| {date_str} | {slot} |"
    for line in LOG_PATH.read_text(encoding="utf-8").splitlines():
        if marker in line:
            return True
    return False


def count_posted_today(date_str: str) -> int:
    """Return total number of posts already logged today (IST)."""
    if not LOG_PATH.exists():
        return 0
    prefix = f"| {date_str} |"
    return sum(
        1 for line in LOG_PATH.read_text(encoding="utf-8").splitlines()
        if line.startswith(prefix)
    )


def pick_next_item(queue: list[dict[str, Any]], slot: str) -> dict[str, Any] | None:
    """Return first pending queue item whose type matches the given slot."""
    allowed = SLOT_TYPES.get(slot, [])
    for item in queue:
        if item.get("status", "pending") == "pending" and item.get("type") in allowed:
            return item
    return None


def _clean_caption_subtitle(subtitle: str) -> str:
    s = subtitle.strip()
    hidden = {"एक नज़्म", "एक क्षणिका", "एक कविता", "एक शेर", "नज़्म", "क्षणिका", "कविता", "एक लघुकथा"}
    if s in hidden:
        return ""
    for prefix in ("एक लघुकथा — ", "एक लघुकथा - ", "उपन्यास — ", "उपन्यास - "):
        if s.startswith(prefix):
            s = s[len(prefix):].strip()
    return s


def build_captions(item: dict[str, Any]) -> dict[str, Any]:
    title = item["title"].strip()
    subtitle = _clean_caption_subtitle(item["subtitle"])
    teaser = item["teaser"].strip()
    question_ig = item["question_ig"].strip()
    question_fb = item["question_fb"].strip()
    theme_tag = item.get("theme_tag", "#हिंदी_साहित्य").strip()
    is_serial = bool(item.get("is_serial", False))
    is_final = bool(item.get("is_final", True))
    part = item.get("part")

    header = f"{title} | {subtitle}" if subtitle else title
    serial_cta = (
        "\n\nअगला भाग कल, Instagram पर @kathaaghar फ़ॉलो कीजिए और YouTube पर सब्सक्राइब कीजिए।"
        if (is_serial and not is_final)
        else ""
    )

    hashtags = (
        f"#कथाघर #KathaGhar #HindiLiterature #HindiStory #हिंदी_साहित्य "
        f"#ViraatGupta {theme_tag}"
    )

    ig_caption = (
        f"{header}\n\n"
        f"{teaser}\n\n"
        f"– विराट गुप्ता\n\n"
        f"{question_ig}{serial_cta}\n\n"
        f"@og_viraatgupta @viraatgupta1111 @aanganaaii @kathaaghar\n\n"
        f"{hashtags}"
    )

    fb_description = (
        f"{header}\n\n"
        f"{teaser}\n"
        f"पूरी रचना रील में पढ़िए।\n\n"
        f"– विराट गुप्ता\n\n"
        f"{question_fb}{serial_cta}\n\n"
        f"Instagram: @kathaaghar @og_viraatgupta @viraatgupta1111 @aanganaaii\n\n"
        f"{hashtags}"
    )

    if is_serial and part:
        yt_title = f"{title} भाग {part} | Hindi Story | Viraat Gupta"
    elif subtitle:
        yt_title = f"{title} | {subtitle} | Viraat Gupta"
    else:
        yt_title = f"{title} | Viraat Gupta"
    yt_title = yt_title[:89]

    yt_description = (
        f"{header}\n\n"
        f"{teaser}\n\n"
        f"– विराट गुप्ता\n\n"
        f"{question_fb}{serial_cta}\n\n"
        f"Instagram: @kathaaghar @og_viraatgupta @viraatgupta1111 @aanganaaii\n\n"
        f"{hashtags} #Shorts"
    )

    return {
        "fb_title": header,
        "fb_description": fb_description,
        "ig_caption": ig_caption,
        "yt_title": yt_title,
        "yt_description": yt_description,
        "yt_tags": [
            "KathaGhar",
            "ViraatGupta",
            "HindiKavita",
            "HindiStory",
            "Laghukatha",
            "Shorts",
        ],
    }


def slugify_ascii(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", text.strip().lower()).strip("_")
    return cleaned or "reel"


def post_webhook(webhook_url: str, payload: dict[str, Any]) -> str:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        return resp.read().decode("utf-8", errors="replace")


def append_log(date_str: str, slot: str, item: dict[str, Any], status_note: str) -> None:
    premise = item["teaser"].replace("\n", " ").replace("|", "-")[:120]
    row = (
        f"| {date_str} | {slot} | {item['id']} | {item.get('type', 'reel')} | "
        f"{item['title']} | {premise} | {status_note} |\n"
    )
    with LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(row)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--render-only", action="store_true")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--meta", type=str, default="render_meta.json")
    parser.add_argument("--video-url", type=str, default="")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--slot",
        type=str,
        default="evening",
        choices=["morning", "afternoon", "evening"],
        help="Which daily slot to run: morning (upanyaas), afternoon (nazm/kshanika), evening (laghukatha)",
    )
    args = parser.parse_args()

    date_str = today_ist()
    slot = args.slot
    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))

    if args.render_only:
        if not args.force and count_posted_today(date_str) >= MAX_POSTS_PER_DAY:
            print(json.dumps({"rendered": False, "reason": f"daily_limit_{MAX_POSTS_PER_DAY}_reached_{date_str}"}))
            return
        if not args.force and already_posted_today_slot(date_str, slot):
            print(json.dumps({"rendered": False, "reason": f"already_posted_{date_str}_{slot}"}))
            return
        item = pick_next_item(queue, slot)
        if not item:
            print(json.dumps({"rendered": False, "reason": f"queue_empty_slot_{slot}"}))
            return

        slug = slugify_ascii(item.get("slug", item["id"]))
        mp4_name = f"{date_str}_{slot}_{slug}_kathaaghar.mp4"
        mp4_path = REELS_DIR / mp4_name
        work_dir = REELS_DIR / f".work_{date_str}_{slot}_{slug}"
        voice_path = generate_voiceover(item, work_dir)
        render_info = render_item(item, work_dir, mp4_path, slot=slot, voice_path=voice_path)
        captions = build_captions(item)
        meta = {
            "rendered": True,
            "date": date_str,
            "slot": slot,
            "item_id": item["id"],
            "title": item["title"],
            "release_tag": f"reel-{date_str}-{slot}-{slug}",
            "mp4_path": str(mp4_path),
            "render_info": render_info,
            "captions": captions,
        }
        print(json.dumps(meta, ensure_ascii=False, indent=2))
        return

    if args.publish:
        meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
        if not meta.get("rendered"):
            print("Nothing to publish.")
            return
        webhook_url = os.environ.get("ZAPIER_WEBHOOK_URL", "").strip()
        if not webhook_url:
            raise RuntimeError("ZAPIER_WEBHOOK_URL environment variable is missing")
        if not args.video_url:
            raise RuntimeError("--video-url is required for --publish")

        payload = {
            "video_url": args.video_url,
            "title": meta["title"],
            **meta["captions"],
            "dry_run": bool(args.dry_run),
        }
        resp_text = post_webhook(webhook_url, payload)
        print("Webhook response:", resp_text)

        if not args.dry_run:
            item_id = meta["item_id"]
            matched = None
            for row in queue:
                if row["id"] == item_id:
                    row["status"] = "posted"
                    row["posted_date"] = meta["date"]
                    row["video_url"] = args.video_url
                    matched = row
                    break
            QUEUE_PATH.write_text(
                json.dumps(queue, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            if matched:
                append_log(meta["date"], meta.get("slot", "evening"), matched, "sent (Zapier)")
        return

    parser.print_help()
    sys.exit(1)


if __name__ == "__main__":
    main()
