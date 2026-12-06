#!/usr/bin/env python3
"""Visual DOM layout analysis via local Unbrowse node (Unbrowse-only)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from urllib.parse import ParseResult, urlparse

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import unbrowse_client  # noqa: E402


def normalize_url(url: str) -> tuple[str, ParseResult]:
    raw = (url or "").strip()
    if not raw.startswith(("http://", "https://")):
        raw = f"https://{raw}"
    return raw, urlparse(raw)


def analyze_visual(url: str, timeout: int = 60000) -> dict:
    norm, _ = normalize_url(url)
    page = unbrowse_client.fetch_page(norm, include_html=False, timeout=max(10, timeout // 1000))
    vp = page.get("viewport") or {}
    overflow = bool(vp.get("scrollWidth", 0) > vp.get("width", 0) > 0)
    return {
        "source": "unbrowse",
        "url": page["url"],
        "title": page["title"],
        "h1_count": len(page.get("h1") or []),
        "h1": page.get("h1") or [],
        "word_count": page["word_count"],
        "images_total": page["images_total"],
        "images_missing_alt": page["images_missing_alt"],
        "viewport": vp,
        "horizontal_overflow": overflow,
        "how": page["how"],
        "elapsed_ms": page["elapsed_ms"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Visual SEO check via local Unbrowse node")
    parser.add_argument("url")
    parser.add_argument("--timeout", type=int, default=60000)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(analyze_visual(args.url, timeout=args.timeout), indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"source": "unbrowse", "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
