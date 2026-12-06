#!/usr/bin/env python3
"""Capture screenshots exclusively via local Unbrowse node's browser."""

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


def capture_screenshot(url: str, output_path: str = "screenshot.png", *, timeout: int = 60, **_kwargs) -> dict:
    norm, _ = normalize_url(url)
    return unbrowse_client.capture_screenshot(norm, output_path, timeout=timeout)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capture a page screenshot via local Unbrowse node")
    parser.add_argument("url")
    parser.add_argument("--output", "-o", default="screenshot.png")
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args(argv)
    try:
        res = capture_screenshot(args.url, args.output, timeout=args.timeout)
        print(json.dumps(res, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"source": "unbrowse", "ok": False, "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
