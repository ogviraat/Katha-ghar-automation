#!/usr/bin/env python3
"""Optional X (Twitter) publisher using Free Tier API v1.1 media upload + v2 tweet creation.

Requires GitHub Secrets:
  X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET
Skips gracefully if secrets are not configured yet.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def build_tweet_text(meta: dict) -> str:
    title = meta["title"].strip()
    captions = meta.get("captions", {})
    fb_title = captions.get("fb_title", title).strip()
    ig_caption = captions.get("ig_caption", "")
    # Extract teaser (2nd non-empty paragraph)
    paras = [p.strip() for p in ig_caption.split("\n\n") if p.strip()]
    teaser = paras[1] if len(paras) > 1 else ""
    if len(teaser) > 95:
        teaser = teaser[:92].rstrip() + "..."

    tweet = (
        f"{fb_title}\n\n"
        f"{teaser}\n\n"
        f"– विराट गुप्ता\n"
        f"फ़ॉलो करें @kathaaghar | YouTube पर सब्सक्राइब करें 🔔\n"
        f"#कथाघर #KathaGhar #HindiKavita #ViraatGupta"
    )
    return tweet[:278]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--meta", type=str, default="render_meta.json")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    keys = [
        os.environ.get("X_API_KEY", "").strip(),
        os.environ.get("X_API_SECRET", "").strip(),
        os.environ.get("X_ACCESS_TOKEN", "").strip(),
        os.environ.get("X_ACCESS_SECRET", "").strip(),
    ]
    if not all(keys):
        print(json.dumps({"twitter_posted": False, "reason": "x_secrets_not_configured"}))
        return

    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    if not meta.get("rendered"):
        print(json.dumps({"twitter_posted": False, "reason": "nothing_rendered"}))
        return

    tweet_text = build_tweet_text(meta)
    mp4_path = meta["mp4_path"]

    if args.dry_run:
        print(json.dumps({"twitter_posted": False, "dry_run": True, "tweet": tweet_text}, ensure_ascii=False))
        return

    try:
        import tweepy

        api_key, api_secret, access_token, access_secret = keys
        auth = tweepy.OAuth1UserHandler(api_key, api_secret, access_token, access_secret)
        api_v1 = tweepy.API(auth)
        media = api_v1.media_upload(filename=mp4_path, media_category="tweet_video")

        client = tweepy.Client(
            consumer_key=api_key,
            consumer_secret=api_secret,
            access_token=access_token,
            access_token_secret=access_secret,
        )
        resp = client.create_tweet(text=tweet_text, media_ids=[media.media_id])
        print(json.dumps({"twitter_posted": True, "tweet_id": resp.data["id"]}, ensure_ascii=False))
    except Exception as exc:
        # Never fail the main pipeline or block queue/log commits if X API credits are depleted
        print(json.dumps({"twitter_posted": False, "error": str(exc)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
