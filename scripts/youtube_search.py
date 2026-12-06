#!/usr/bin/env python3
"""YouTube discovery via local Unbrowse node (Unbrowse-only)."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import unbrowse_client  # noqa: E402


def search_videos(query: str, *, max_results: int = 10, timeout: int = 60, **_kwargs: Any) -> dict[str, Any]:
    res = unbrowse_client.google_serp(f"site:youtube.com/watch {query}", depth=max_results, timeout=timeout)
    videos = []
    for it in res["items"]:
        url = str(it.get("url") or "")
        m = re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})", url)
        videos.append({
            "video_id": m.group(1) if m else "",
            "title": it.get("title") or "",
            "url": url,
            "snippet": it.get("snippet") or "",
            "position": it.get("position"),
        })
    return {"source": "unbrowse", "query": query, "videos": videos, "count": len(videos)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search YouTube videos via local Unbrowse node")
    parser.add_argument("query")
    parser.add_argument("--max-results", type=int, default=10)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(search_videos(args.query, max_results=args.max_results), indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"source": "unbrowse", "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
