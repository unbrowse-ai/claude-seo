#!/usr/bin/env python3
"""Unified Unbrowse CLI for claude-seo (SERP, autocomplete, mentions, page audit, health)."""

from __future__ import annotations

import argparse
import json
import sys

import unbrowse_client


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="claude-seo Unbrowse CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("health", help="Check local unbrowse-node connectivity")

    p_serp = sub.add_parser("serp", help="Run live Google organic SERP lookup via Unbrowse")
    p_serp.add_argument("keyword", help="Search query")
    p_serp.add_argument("--gl", default="us", help="Country code (default: us)")
    p_serp.add_argument("--hl", default="en", help="Language code (default: en)")
    p_serp.add_argument("--depth", type=int, default=10, help="Max organic items")

    p_ac = sub.add_parser("autocomplete", help="Fetch Google autocomplete suggestions via Unbrowse")
    p_ac.add_argument("seed", help="Seed keyword")
    p_ac.add_argument("--gl", default="us")
    p_ac.add_argument("--hl", default="en")

    p_m = sub.add_parser("mentions", help="Find public web mentions for a domain via Unbrowse")
    p_m.add_argument("domain", help="Target domain")
    p_m.add_argument("--depth", type=int, default=10)

    p_pg = sub.add_parser("page", help="Fetch rendered page summary via Unbrowse")
    p_pg.add_argument("url", help="Target URL")
    p_pg.add_argument("--html", action="store_true", help="Include post-render outerHTML")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "health":
            out = unbrowse_client.check_node_health()
        elif args.cmd == "serp":
            out = unbrowse_client.google_serp(args.keyword, gl=args.gl, hl=args.hl, depth=args.depth)
        elif args.cmd == "autocomplete":
            sug = unbrowse_client.google_autocomplete(args.seed, gl=args.gl, hl=args.hl)
            out = {"source": "unbrowse", "seed": args.seed, "gl": args.gl, "hl": args.hl, "suggestions": sug, "count": len(sug)}
        elif args.cmd == "mentions":
            out = unbrowse_client.public_mentions(args.domain, depth=args.depth)
        elif args.cmd == "page":
            out = unbrowse_client.fetch_page(args.url, include_html=args.html)
        else:
            parser.error(f"Unknown command: {args.cmd}")
            return 2
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0 if out.get("ok", True) else 1
    except Exception as exc:
        print(json.dumps({"source": "unbrowse", "ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
