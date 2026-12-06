#!/usr/bin/env python3
"""Rendered page fetching via local Unbrowse node (replaces headless browser automation)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import unbrowse_client  # noqa: E402


def render_page(
    url: str,
    *,
    mode: str = "auto",
    timeout: int = 60,
    include_html: bool = True,
    **_kwargs: Any,
) -> dict[str, Any]:
    res = unbrowse_client.fetch_page(url, include_html=include_html, timeout=timeout)
    return {
        "source": "unbrowse",
        "url": res["url"],
        "status_code": res["status_code"],
        "title": res["title"],
        "description": res["description"],
        "canonical": res["canonical"],
        "robots": res["robots"],
        "h1": res["h1"],
        "headings": res["headings"],
        "links": res["links"],
        "content": res.get("content") or "",
        "raw_content": "",
        "extracted_text": res["text"],
        "word_count": res["word_count"],
        "is_spa": False,
        "render_engine": f"unbrowse:{res['how']}",
        "render_ms": res["elapsed_ms"],
        "mode_used": "rendered" if res["how"] == "browse" else "route",
        "render_diagnostics": [],
        "console_errors": [],
        "error": None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render a web page via local Unbrowse node")
    parser.add_argument("url")
    parser.add_argument("--mode", choices=["auto", "always", "never"], default="auto")
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        out = render_page(args.url, mode=args.mode, timeout=args.timeout)
        if args.json:
            print(json.dumps(out, indent=2, ensure_ascii=False))
        else:
            print(out.get("content") or out.get("extracted_text") or "")
        return 0
    except Exception as exc:
        print(json.dumps({"source": "unbrowse", "url": args.url, "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
