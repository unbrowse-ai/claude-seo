#!/usr/bin/env python3
"""Agent UX HTML check routed via local Unbrowse node (Unbrowse-only)."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Optional

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import unbrowse_client  # noqa: E402


def analyze_html(html: str) -> dict[str, Any]:
    low = (html or "").lower()
    return {
        "has_main": "<main" in low,
        "has_nav": "<nav" in low,
        "has_h1": "<h1" in low,
        "has_aria_label": "aria-label=" in low,
        "has_json_ld": "application/ld+json" in low,
        "form_count": len(re.findall(r"<form\b", low)),
        "button_count": len(re.findall(r"<button\b", low)),
        "link_count": len(re.findall(r"<a\b", low)),
    }


def analyze_accessibility_tree(tree: Optional[dict]) -> dict[str, Any]:
    return {"available": bool(tree), "note": "Evaluated against post-render DOM via Unbrowse."}


def score(html_findings: dict[str, Any], a11y_findings: dict[str, Any] | None = None) -> dict[str, Any]:
    checks = ("has_main", "has_nav", "has_h1", "has_aria_label", "has_json_ld")
    passed = sum(1 for k in checks if html_findings.get(k))
    return {"score": int(round(100 * passed / len(checks))), "passed": passed, "total": len(checks)}


def audit(url: str, *, timeout_ms: int = 30000) -> dict[str, Any]:
    page = unbrowse_client.fetch_page(url, include_html=True, timeout=max(10, timeout_ms // 1000))
    hf = analyze_html(page.get("content") or "")
    af = analyze_accessibility_tree(None)
    return {
        "source": "unbrowse",
        "url": page["url"],
        "title": page["title"],
        "html_findings": hf,
        "a11y_findings": af,
        "score": score(hf, af),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit agent UX via local Unbrowse node")
    parser.add_argument("url")
    parser.add_argument("--timeout-ms", type=int, default=30000)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(audit(args.url, timeout_ms=args.timeout_ms), indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"source": "unbrowse", "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
