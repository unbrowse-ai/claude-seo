#!/usr/bin/env python3
"""Deterministic BFS site crawler routed exclusively through local Unbrowse node."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
from collections import deque
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import unbrowse_client  # noqa: E402

_TRACKING_PARAMS = frozenset({"fbclid", "gclid", "ref", "mc_cid", "mc_eid", "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"})
_NON_HTML_EXT = frozenset({".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".pdf", ".zip", ".gz", ".mp4", ".mp3", ".css", ".js", ".woff", ".woff2", ".xml"})


def _normalize_url(url: str) -> str:
    p = urllib.parse.urlparse(url)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if k.lower() not in _TRACKING_PARAMS]
    path = p.path or "/"
    return urllib.parse.urlunparse((p.scheme.lower(), p.netloc.lower(), path, "", urllib.parse.urlencode(q), ""))


def _is_crawlable_html(url: str, root_domain: str) -> bool:
    p = urllib.parse.urlparse(url)
    if p.scheme not in ("http", "https"):
        return False
    if unbrowse_client.normalize_domain(p.netloc) != root_domain:
        return False
    low = p.path.lower()
    return not any(low.endswith(ext) for ext in _NON_HTML_EXT)


def crawl_site(
    start_url: str,
    *,
    max_pages: int = 20,
    max_depth: int = 2,
    timeout: int = 60,
    **_kwargs: Any,
) -> dict[str, Any]:
    if not start_url.startswith(("http://", "https://")):
        start_url = f"https://{start_url}"
    seed = _normalize_url(start_url)
    root_domain = unbrowse_client.normalize_domain(seed)
    queue: deque[tuple[str, int]] = deque([(seed, 0)])
    visited: set[str] = set()
    pages: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    while queue and len(pages) < max(1, min(max_pages, 200)):
        cur, depth = queue.popleft()
        if cur in visited:
            continue
        visited.add(cur)
        try:
            page = unbrowse_client.fetch_page(cur, include_html=False, timeout=timeout)
        except Exception as exc:
            errors.append({"url": cur, "error": str(exc)})
            continue

        internal_links: list[str] = []
        external_links: list[str] = []
        for lk in page.get("links") or []:
            href = _normalize_url(str(lk.get("url") or ""))
            if not href.startswith(("http://", "https://")):
                continue
            if unbrowse_client.normalize_domain(href) == root_domain:
                if href not in internal_links:
                    internal_links.append(href)
                if depth < max_depth and href not in visited and _is_crawlable_html(href, root_domain):
                    queue.append((href, depth + 1))
            elif href not in external_links:
                external_links.append(href)

        pages.append({
            "url": page["url"],
            "depth": depth,
            "status_code": page["status_code"],
            "how": page["how"],
            "title": page["title"],
            "meta_description": page["description"],
            "canonical": page["canonical"],
            "meta_robots": page["robots"],
            "h1": page["h1"],
            "headings": page["headings"][:40],
            "word_count": page["word_count"],
            "internal_links_count": len(internal_links),
            "external_links_count": len(external_links),
            "internal_links": internal_links[:100],
            "images_total": page["images_total"],
            "images_missing_alt": page["images_missing_alt"],
            "text_excerpt": page["text"][:4000],
        })

    return {
        "source": "unbrowse",
        "start_url": seed,
        "domain": root_domain,
        "max_pages": max_pages,
        "max_depth": max_depth,
        "pages_crawled": len(pages),
        "errors_count": len(errors),
        "pages": pages,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Crawl a site via local Unbrowse node")
    parser.add_argument("url")
    parser.add_argument("--max-pages", type=int, default=20)
    parser.add_argument("--max-depth", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--output", "-o", default="")
    parser.add_argument("--no-sitemap", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    summary = crawl_site(args.url, max_pages=args.max_pages, max_depth=args.max_depth, timeout=args.timeout)
    if args.output:
        Path(args.output).write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.json or not args.output:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if summary["pages_crawled"] > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
