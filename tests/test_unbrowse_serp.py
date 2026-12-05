"""Unbrowse provider: signed local HTTP, SERP shape, and unmeasured metrics."""

from __future__ import annotations

import importlib.util
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "extensions" / "unbrowse" / "scripts" / "unbrowse_serp.py"
SIGN = ROOT / "extensions" / "unbrowse" / "scripts" / "unbrowse_sign.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


serp = _load(SCRIPT, "unbrowse_serp_test")
sign = _load(SIGN, "unbrowse_sign_test")

TOKEN = "test-agent-token"
GOOGLE = {
    "how": "called",
    "result": {
        "data": {
            "organic": [
                {"title": "Example", "url": "https://example.com/a", "snippet": "A snippet"},
                {"title": "Other", "link": "https://other.example/b", "description": "Bee"},
            ],
            "peopleAlsoAsk": ["What is example?", {"question": "Why example?"}],
            "aiOverview": {"text": "Example is a demonstration domain."},
            "search_volume": 99999,
            "keyword_difficulty": 40,
            "cpc": 1.2,
            "backlinks": 50,
        }
    },
}


def test_keccak256_empty_matches_the_node_padding() -> None:
    assert sign.keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"


def test_documented_urls() -> None:
    assert serp.google_search_url("coffee") == "https://www.google.com/search?q=coffee&hl=en&gl=us&num=10"
    assert serp.google_search_url("best coffee") == "https://www.google.com/search?q=best+coffee&hl=en&gl=us&num=10"
    assert (
        serp.autocomplete_url("coffee")
        == "https://suggestqueries.google.com/complete/search?client=firefox&q=coffee"
    )
    assert serp.bing_search_url("coffee") == "https://www.bing.com/search?q=coffee&setlang=en-US&cc=us&count=10"


def test_do_body_uses_the_documented_goal_and_all_fields() -> None:
    body = serp.do_body(serp.GOOGLE_SERP_GOAL, serp.google_search_url("coffee"), session="fixed")
    assert body["goal"] == "Google organic search results for a keyword (titles, urls, snippets, people also ask)"
    assert body["url"].startswith("https://www.google.com/search?q=coffee")
    assert body["fields"] == ["*"]
    assert body["inputs"] == {}
    assert body["session"] == "fixed"


def test_normalize_google_serp_keeps_rows_and_drops_metrics() -> None:
    out = serp.normalize("serp", "coffee", GOOGLE)
    assert out["ok"] is True
    assert out["how"] == "called"
    assert out["organic"] == [
        {"position": 1, "title": "Example", "url": "https://example.com/a", "snippet": "A snippet"},
        {"position": 2, "title": "Other", "url": "https://other.example/b", "snippet": "Bee"},
    ]
    assert out["people_also_ask"] == ["What is example?", "Why example?"]
    assert out["ai_overview"] == "Example is a demonstration domain."
    for field in ("search_volume", "keyword_difficulty", "cpc", "backlinks"):
        assert out["metrics"][field] is None
    assert out["metrics"]["status"] == "not measured"
    assert "99999" not in json.dumps(out["metrics"])


def test_normalize_firefox_autocomplete() -> None:
    payload = {"how": "learned", "result": {"data": ["coffee", ["coffee shop", "coffee near me"], [], {}]}}
    out = serp.normalize("autocomplete", "coffee", payload)
    assert out["ok"] is True
    assert out["suggestions"] == ["coffee shop", "coffee near me"]
    assert out["metrics"]["status"] == "not measured"
    assert out["organic"] == []


def test_normalize_bing_webpages_value() -> None:
    payload = {
        "how": "network",
        "result": {
            "data": {
                "webPages": {
                    "value": [
                        {"name": "Bing hit", "url": "https://bing.example/p", "snippet": "From Bing"},
                    ]
                }
            }
        },
    }
    out = serp.normalize("bing", "coffee", payload)
    assert out["ok"] is True
    assert out["organic"][0]["title"] == "Bing hit"
    assert out["organic"][0]["url"] == "https://bing.example/p"


def test_unrecognized_payload_invents_nothing() -> None:
    out = serp.normalize("serp", "coffee", {"how": "called", "result": {"data": {"unexpected": True}}})
    assert out["ok"] is False
    assert out["organic"] == []
    assert out["people_also_ask"] == []
    assert out["ai_overview"] is None
    assert out["recognized"] is False
    assert "were recognized" in out["error"]
    assert "no metrics" in out["error"]


def test_browse_is_not_success() -> None:
    out = serp.normalize("serp", "coffee", {"how": "browse", "why": "login", "page": {"output": "sign in"}})
    assert out["ok"] is False
    assert out["organic"] == []
    assert "browse" in out["error"]


def test_node_must_be_loopback() -> None:
    with pytest.raises(serp.UnbrowseError):
        serp.assert_loopback("https://unbrowse.ai")
    with pytest.raises(serp.UnbrowseError):
        serp.assert_loopback("http://10.0.0.5:7788")


def test_signed_round_trip_against_a_local_node(monkeypatch) -> None:
    seen = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # noqa: A003
            return

        def _send(self, status: int, payload: dict, nonce: str = "") -> None:
            raw = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            if nonce:
                self.send_header("x-unbrowse-reply", sign.reply_mac(TOKEN, status, sign.body_hash(raw), nonce))
            self.send_header("content-length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):  # noqa: N802
            parts = urlsplit(self.path)
            if parts.path != "/v1/node/proof":
                self._send(404, {"error": "no"})
                return
            query = parse_qs(parts.query)
            challenge = bytes.fromhex(query["challenge"][0])
            proof = sign.node_proof(TOKEN, self.server.server_address[1], challenge)
            self._send(200, {"agents": [proof]})

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("content-length") or 0)
            raw = self.rfile.read(length)
            nonce = self.headers["x-unbrowse-nonce"]
            authority, target = sign.address_of(f"http://127.0.0.1:{self.server.server_address[1]}{self.path}")
            expected = sign.request_mac(
                TOKEN,
                "POST",
                authority,
                target,
                raw,
                int(self.headers["x-unbrowse-time"]),
                nonce,
            )
            if self.headers["x-unbrowse-signature"] != expected:
                self._send(401, {"error": "bad signature"})
                return
            if self.headers["x-unbrowse-key"] != sign.token_key(TOKEN):
                self._send(401, {"error": "bad key"})
                return
            seen["body"] = json.loads(raw.decode())
            self._send(200, GOOGLE, nonce)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        out = serp.run_query("serp", "coffee", base_url=base, token=TOKEN, timeout=5)
    finally:
        server.shutdown()
        server.server_close()
    assert seen["body"]["goal"] == serp.GOOGLE_SERP_GOAL
    assert seen["body"]["fields"] == ["*"]
    assert seen["body"]["url"] == "https://www.google.com/search?q=coffee&hl=en&gl=us&num=10"
    assert "test-agent-token" not in json.dumps(seen["body"])
    assert out["ok"] is True
    assert out["organic"][0]["url"] == "https://example.com/a"
    assert out["metrics"]["search_volume"] is None


def test_example_and_installer_do_not_store_a_token() -> None:
    example = (ROOT / "extensions/unbrowse/unbrowse.env.example").read_text(encoding="utf-8")
    assert "UNBROWSE_AGENT_TOKEN=\n" in example
    installer = (ROOT / "extensions/unbrowse/install.sh").read_text(encoding="utf-8")
    assert '"UNBROWSE_NODE"' in installer
    assert "UNBROWSE_AGENT_TOKEN" not in installer


def test_missing_token_exits_2(monkeypatch, capsys) -> None:
    monkeypatch.delenv("UNBROWSE_AGENT_TOKEN", raising=False)
    code = serp.main(["serp", "--keyword", "coffee"])
    assert code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert payload["metrics"]["status"] == "not measured"


@pytest.mark.skipif(os.environ.get("UNBROWSE_LIVE") != "1", reason="set UNBROWSE_LIVE=1 with a running node")
def test_live_whoami_when_opted_in() -> None:
    out = serp.check_node(timeout=10)
    assert out["ok"] is True
    assert out["metrics"]["status"] == "not measured"
