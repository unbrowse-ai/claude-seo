"""Offline unit tests for claude-seo Unbrowse-only internals."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import agent_ux_check  # noqa: E402
import crawl_site  # noqa: E402
import unbrowse_client  # noqa: E402


class TestClaudeSeoUnbrowse(unittest.TestCase):
    def test_extract_google_goto_and_reddit_card(self) -> None:
        data = {
            "links": [
                {
                    "text": "Rust Programming Language Rust Programming Language https://www.rust-lang.org › learn",
                    "url": "https://www.google.com/goto?url=CAES_DEMO_1",
                },
                {
                    "text": "Rust Web Dev Reddit · r/rust",
                    "url": "https://www.google.com/goto?url=CAES_DEMO_2",
                },
                {
                    "text": "Settings",
                    "url": "https://www.google.com/preferences",
                },
            ]
        }
        rows = unbrowse_client.extract_organic_results(data)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["url"], "https://www.rust-lang.org/learn")
        self.assertEqual(rows[0]["domain"], "rust-lang.org")
        self.assertEqual(rows[1]["url"], "https://www.reddit.com/r/rust")

    def test_crawl_site_bfs_uses_unbrowse_fetch(self) -> None:
        fake_pages = {
            "https://example.org/": {
                "source": "unbrowse", "how": "browse", "url": "https://example.org/",
                "status_code": 200, "title": "Home", "description": "Desc",
                "canonical": "https://example.org/", "robots": "", "h1": ["Home"],
                "headings": ["H1: Home"], "links": [{"text": "Docs", "url": "https://example.org/docs"}],
                "text": "Welcome home", "word_count": 2, "images_total": 1, "images_missing_alt": 0,
            },
            "https://example.org/docs": {
                "source": "unbrowse", "how": "browse", "url": "https://example.org/docs",
                "status_code": 200, "title": "Docs", "description": "",
                "canonical": "", "robots": "", "h1": ["Docs"],
                "headings": ["H1: Docs"], "links": [],
                "text": "Documentation text", "word_count": 2, "images_total": 0, "images_missing_alt": 0,
            },
        }
        with mock.patch.object(unbrowse_client, "fetch_page", side_effect=lambda u, **_k: fake_pages[u]):
            out = crawl_site.crawl_site("https://example.org/", max_pages=5, max_depth=1)
        self.assertEqual(out["source"], "unbrowse")
        self.assertEqual(out["pages_crawled"], 2)
        self.assertEqual([p["title"] for p in out["pages"]], ["Home", "Docs"])

    def test_agent_ux_score(self) -> None:
        hf = agent_ux_check.analyze_html(
            '<html><body><nav></nav><main><h1>Title</h1><button aria-label="Go">Go</button>'
            '<script type="application/ld+json">{}</script></main></body></html>'
        )
        self.assertEqual(agent_ux_check.score(hf)["score"], 100)

    def test_unwrap_double_encoded_eval(self) -> None:
        raw = '"{\\"title\\": \\"Rust\\", \\"text\\": \\"Fast\\"}"'
        self.assertEqual(unbrowse_client._unwrap_eval_json(raw)["title"], "Rust")


if __name__ == "__main__":
    unittest.main()
