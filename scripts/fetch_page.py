#!/usr/bin/env python3
"""Fetch a web page exclusively via local Unbrowse node (claude-seo)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Optional

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import unbrowse_client  # noqa: E402

DEFAULT_USER_AGENT = "Unbrowse-Node/local"


def fetch_page(
    url: str,
    *,
    timeout: int = 60,
    max_time: Optional[float] = None,
    render: str = "auto",
    include_html: bool = False,
    **_kwargs: Any,
) -> dict[str, Any]:
    budget = int(max_time) if max_time else int(timeout)
    want_html = include_html or render == "always"
    res = unbrowse_client.fetch_page(url, include_html=want_html, timeout=budget)
    return {
        "source": "unbrowse",
        "how": res["how"],
        "url": res["url"],
        "final_url": res["url"],
        "status_code": res["status_code"],
        "title": res["title"],
        "description": res["description"],
        "canonical": res["canonical"],
        "robots": res["robots"],
        "h1": res["h1"],
        "headings": res["headings"],
        "links": res["links"],
        "text": res["text"],
        "word_count": res["word_count"],
        "content": res.get("content") or res["text"],
        "fetch_duration_ms": res["elapsed_ms"],
        "response_time_ms": res["elapsed_ms"],
        "ttfb_ms": res["elapsed_ms"],
        "mode_used": "rendered" if res["how"] == "browse" else "route",
        "error": None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch a web page via local Unbrowse node")
    parser.add_argument("url", help="Target URL")
    parser.add_argument("--output", "-o", help="Write HTML/text output to path")
    parser.add_argument("--json", action="store_true", help="Emit JSON summary")
    parser.add_argument("--html", action="store_true", help="Include post-render outerHTML")
    parser.add_argument("--render", choices=["auto", "always", "never"], default="auto")
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--max-time", type=float, default=None)
    args = parser.parse_args(argv)
    try:
        res = fetch_page(
            args.url,
            timeout=args.timeout,
            max_time=args.max_time,
            render=args.render,
            include_html=args.html or bool(args.output),
        )
        if args.output:
            Path(args.output).write_text(res.get("content") or res.get("text") or "", encoding="utf-8")
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(res.get("content") or res.get("text") or "")
        return 0
    except Exception as exc:
        if args.json:
            print(json.dumps({"source": "unbrowse", "url": args.url, "error": str(exc)}, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
