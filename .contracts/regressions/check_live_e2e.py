#!/usr/bin/env python3
"""Standing contract: live E2E verification of claude-seo against local unbrowse-node."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / "scripts"


def _resolve_token() -> str:
    tok = (os.environ.get("UNBROWSE_AGENT_TOKEN") or "").strip()
    if tok:
        return tok
    node_bin = "/Applications/Unbrowse.app/Contents/MacOS/unbrowse-node"
    if Path(node_bin).is_file():
        out = subprocess.run([node_bin, "agent", "token"], capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    return ""


def _run_json(cmd: list[str], env: dict[str, str], timeout: int = 120) -> dict:
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"{cmd[1]} exited {proc.returncode}: {proc.stderr[-400:]}")
    return json.loads(proc.stdout)


def main() -> int:
    env = dict(os.environ)
    env.setdefault("UNBROWSE_NODE", "http://127.0.0.1:7788")
    tok = _resolve_token()
    if tok:
        env["UNBROWSE_AGENT_TOKEN"] = tok

    try:
        serp = _run_json(
            [sys.executable, str(SCRIPTS / "unbrowse_serp.py"), "serp", "rust programming language", "--depth", "10"],
            env,
        )
        items = serp.get("items") or []
        if len(items) < 2:
            print(f"FAIL: unbrowse_serp.py returned too few organic items: {serp}")
            return 1
        domains = [str(it.get("domain") or "") for it in items]
        if not any("rust-lang.org" in d for d in domains):
            print(f"FAIL: expected rust-lang.org in SERP domains, got {domains}")
            return 1

        ac = _run_json(
            [sys.executable, str(SCRIPTS / "unbrowse_serp.py"), "autocomplete", "rust programming"],
            env,
        )
        suggestions = ac.get("suggestions") or []
        if len(suggestions) < 3:
            print(f"FAIL: autocomplete returned too few suggestions: {ac}")
            return 1

        page = _run_json(
            [sys.executable, str(SCRIPTS / "fetch_page.py"), "https://www.rust-lang.org", "--json"],
            env,
        )
        title = str(page.get("title") or "")
        if "rust" not in title.lower() or page.get("source") != "unbrowse":
            print(f"FAIL: fetch_page.py unexpected payload: title={title!r} source={page.get('source')!r}")
            return 1

        with tempfile.TemporaryDirectory(prefix="claude_seo_crawl_") as tmp:
            crawl_out = Path(tmp) / "crawl.json"
            crawl = _run_json(
                [
                    sys.executable,
                    str(SCRIPTS / "crawl_site.py"),
                    "https://www.rust-lang.org",
                    "--max-pages",
                    "1",
                    "--max-depth",
                    "0",
                    "--output",
                    str(crawl_out),
                    "--json",
                ],
                env,
            )
            pages_crawled = len(crawl.get("pages") or [])
            if pages_crawled < 1:
                print(f"FAIL: crawl_site.py crawled 0 pages: {crawl}")
                return 1
    except Exception as exc:
        print(f"FAIL: claude-seo live E2E error: {exc}")
        return 1

    print(
        f"PASS: claude-seo live E2E verified "
        f"(serp={len(items)} items, top_domains={domains[:4]}, suggestions={len(suggestions)}, "
        f"fetch_title={title!r}, crawl_pages={pages_crawled}, source=unbrowse)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
