#!/usr/bin/env python3
"""Standing contract: claude-seo must be Unbrowse-only with no Playwright or paid SEO scrapers."""

from __future__ import annotations

import py_compile
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / "scripts"

REQUIRED_FILES = [
    SCRIPTS / "unbrowse" / "client.py",
    SCRIPTS / "unbrowse" / "__init__.py",
    SCRIPTS / "unbrowse_client.py",
    SCRIPTS / "unbrowse_serp.py",
]

FORBIDDEN_PATHS = [
    REPO / "extensions" / "ahrefs",
    REPO / "extensions" / "dataforseo",
    REPO / "extensions" / "firecrawl",
    REPO / "extensions" / "profound",
    REPO / "extensions" / "seranking",
    REPO / "extensions" / "unlighthouse",
    REPO / "skills" / "seo-dataforseo",
    REPO / "agents" / "seo-dataforseo.md",
    SCRIPTS / "dataforseo_costs.py",
    SCRIPTS / "dataforseo_merchant.py",
    SCRIPTS / "dataforseo_normalize.py",
    SCRIPTS / "moz_api.py",
    SCRIPTS / "keywordseverywhere_api.py",
    SCRIPTS / "browser_proxy.py",
    SCRIPTS / "unlighthouse_http_proxy.cjs",
    SCRIPTS / "unlighthouse_run.py",
]

FORBIDDEN_RX = re.compile(
    r"\bplaywright\b|DATAFORSEO_(?:USERNAME|PASSWORD)|api\.dataforseo\.com|"
    r"FIRECRAWL_API_KEY|api\.firecrawl\.dev|AHREFS_API_KEY|SEMRUSH_API_KEY|"
    r"SERANKING_API_KEY|MOZ_API_KEY|KEYWORDS_?EVERYWHERE|PROFOUND_API_KEY|"
    r"SERPAPI_API_KEY|SERPER_API_KEY|ac\.duckduckgo\.com|suggestqueries\.google\.com|"
    r"\bfrom browser_proxy\b|\bimport browser_proxy\b|\bmoz_api\b|\bkeywordseverywhere_api\b|"
    r"\bdataforseo_(?:costs|merchant|normalize)\b",
    re.IGNORECASE,
)


def main() -> int:
    errors: list[str] = []
    for req in REQUIRED_FILES:
        if not req.is_file():
            errors.append(f"MISSING required file: {req.relative_to(REPO)}")
    for path in FORBIDDEN_PATHS:
        if path.exists():
            errors.append(f"FORBIDDEN legacy path still exists: {path.relative_to(REPO)}")

    for cfg in (REPO / "pyproject.toml", REPO / "requirements.txt"):
        if cfg.is_file():
            txt = cfg.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"\bplaywright\b", txt, re.I):
                errors.append(f"FORBIDDEN playwright dependency in {cfg.name}")

    py_files = sorted(SCRIPTS.rglob("*.py"))
    for py in py_files:
        rel = py.relative_to(REPO).as_posix()
        if rel.startswith("scripts/unbrowse/"):
            continue
        txt = py.read_text(encoding="utf-8", errors="ignore")
        for m in FORBIDDEN_RX.finditer(txt):
            ln = txt.count("\n", 0, m.start()) + 1
            errors.append(f"FORBIDDEN token {m.group(0)!r} in {rel}:{ln}")
            if len(errors) > 40:
                break
        if len(errors) <= 40:
            try:
                py_compile.compile(str(py), doraise=True)
            except py_compile.PyCompileError as exc:
                errors.append(f"SYNTAX error in {rel}: {exc}")

    if errors:
        print(f"FAIL: claude-seo unbrowse-only check found {len(errors)} issue(s):")
        for e in errors[:40]:
            print(f"  - {e}")
        return 1

    print(
        f"PASS: claude-seo is Unbrowse-only "
        f"(checked {len(FORBIDDEN_PATHS)} removed legacy paths, {len(py_files)} Python files compile cleanly)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
