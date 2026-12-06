#!/usr/bin/env python3
"""Backlinks/mentions provider status (Unbrowse-only; paid API tiers removed)."""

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


def detect_tier() -> dict[str, Any]:
    health = unbrowse_client.check_node_health()
    return {
        "tier": "unbrowse",
        "ok": health["ok"],
        "node_url": health["node_url"],
        "capabilities": ["public_web_mentions", "live_serp", "rendered_page_audit"],
        "note": "Paid third-party backlink indexes removed; public mentions come from live SERP via local Unbrowse node.",
    }


def check_credentials(service: str = "unbrowse") -> dict[str, Any]:
    return detect_tier()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check Unbrowse local node status for mention checks")
    parser.add_argument("--json", action="store_true")
    parser.parse_args(argv)
    info = detect_tier()
    print(json.dumps(info, indent=2))
    return 0 if info["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
