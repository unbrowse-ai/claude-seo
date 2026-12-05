#!/usr/bin/env python3
"""Unbrowse SERP, autocomplete, and Bing results for Claude SEO.

Calls a local Unbrowse node (default http://127.0.0.1:7788). The node learns
a site's own route once and replays it over HTTP. This client sends the
documented goals and page URLs; it does not fetch Google or Bing itself.

Search volume, keyword difficulty, CPC, and backlinks are always null with
status "not measured". Unbrowse does not supply those metrics.

Usage:
    unbrowse_serp.py check
    unbrowse_serp.py serp --keyword "best coffee"
    unbrowse_serp.py autocomplete --keyword "coffee"
    unbrowse_serp.py bing --keyword "best coffee"
    unbrowse_serp.py normalize serp --file response.json

Exit codes: 0 success, 1 the node failed or the page needs a browser, 2 bad arguments or no token.

Environment:
    UNBROWSE_NODE or UNBROWSE_URL   node base URL (default http://127.0.0.1:7788)
    UNBROWSE_AGENT_TOKEN            agent token; named in the signature, never sent
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Mapping, Optional
from urllib.parse import urlencode, urlsplit

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from unbrowse_sign import (  # noqa: E402
    answer_holds,
    answer_is_the_nodes,
    body_hash,
    node_proof,
    port_of,
    sign_request,
    token_key,
)

DEFAULT_NODE = "http://127.0.0.1:7788"
GOOGLE_SERP_GOAL = "Google organic search results for a keyword (titles, urls, snippets, people also ask)"
AUTOCOMPLETE_GOAL = "Google autocomplete keyword suggestions for a query"
BING_GOAL = "Bing organic search results for a keyword"

NOT_MEASURED = {
    "search_volume": None,
    "keyword_difficulty": None,
    "cpc": None,
    "backlinks": None,
    "status": "not measured",
    "reason": (
        "Unbrowse replays search-result pages. It does not supply search volume, "
        "keyword difficulty, CPC, or backlink metrics."
    ),
}

_TITLE_KEYS = ("title", "name", "headline")
_URL_KEYS = ("url", "link", "href", "targeturl", "target_url")
_SNIPPET_KEYS = ("snippet", "description", "snippet_text", "content")
_ORGANIC_KEYS = ("organic", "organic_results", "organicresults", "results", "items", "webpages")
_PAA_KEYS = ("people_also_ask", "peoplealsoask", "related_questions", "relatedquestions", "paa")
_AI_KEYS = ("ai_overview", "aioverview", "ai_overview_text", "generative_ai", "sge")
_SUGGESTION_KEYS = ("suggestions", "keyword_suggestions", "keywordsuggestions")
_MAX_DEPTH = 6
_MAX_ROWS = 20


class UnbrowseError(Exception):
    """The node was not called, or its answer was not accepted."""

    def __init__(self, message: str, code: str = "error") -> None:
        super().__init__(message)
        self.code = code


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def node_base_url() -> str:
    """UNBROWSE_NODE, else UNBROWSE_URL, else the documented local default."""
    named = os.environ.get("UNBROWSE_NODE") or os.environ.get("UNBROWSE_URL") or DEFAULT_NODE
    return named.rstrip("/")


def assert_loopback(base_url: str) -> None:
    """The node serves 127.0.0.1 only. Refuse any other host."""
    parts = urlsplit(base_url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or host not in ("127.0.0.1", "localhost") or parts.username or parts.password:
        raise UnbrowseError(
            "UNBROWSE_NODE must be http://127.0.0.1:<port> or http://localhost:<port>",
            "bad_node",
        )
    if port_of(base_url) is None:
        raise UnbrowseError("the node address names no port", "bad_node")


def _check_keyword(keyword: str) -> str:
    text = keyword.strip()
    if not text or any(ord(ch) < 32 for ch in text) or len(text) > 200:
        raise UnbrowseError("keyword must be 1-200 characters with no control characters", "bad_keyword")
    return text


def google_search_url(keyword: str, *, hl: str = "en", gl: str = "us", num: int = 10) -> str:
    """The Google results page the node learns. Defaults match the documented URL."""
    query = urlencode({"q": _check_keyword(keyword), "hl": hl, "gl": gl, "num": str(num)})
    return f"https://www.google.com/search?{query}"


def autocomplete_url(seed: str) -> str:
    """Firefox-client autocomplete. The public response is [query, [suggestions], ...]."""
    query = urlencode({"client": "firefox", "q": _check_keyword(seed)})
    return f"https://suggestqueries.google.com/complete/search?{query}"


def bing_search_url(keyword: str) -> str:
    query = urlencode({"q": _check_keyword(keyword), "setlang": "en-US", "cc": "us", "count": "10"})
    return f"https://www.bing.com/search?{query}"


def do_body(goal: str, url: str, *, session: Optional[str] = None, fields: Optional[list[str]] = None) -> dict[str, Any]:
    """Snake-case body for POST /v1/do. fields ['*'] asks for the whole answer."""
    return {
        "goal": goal,
        "url": url,
        "inputs": {},
        "session": session or uuid.uuid4().hex,
        "fields": list(fields) if fields is not None else ["*"],
    }


def _header_map(headers: Mapping[str, str]) -> dict[str, str]:
    return {str(key).lower(): str(value) for key, value in headers.items()}


def _read_json(raw: bytes) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def _request(base_url: str, token: str, method: str, path: str, body: Optional[dict[str, Any]], timeout: float) -> Any:
    assert_loopback(base_url)
    _prove(base_url, token, timeout)
    url = f"{base_url}{path}"
    data = json.dumps(body).encode() if body is not None else None
    headers, nonce = sign_request(token, method, url, data or b"")
    if data is not None:
        headers["content-type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            got = response.read()
            status = response.status
            answer_headers = _header_map(response.headers)
    except urllib.error.HTTPError as exc:
        got = exc.read()
        if not answer_is_the_nodes(token, exc.code, _header_map(exc.headers), body_hash(got), nonce):
            raise UnbrowseError(
                f"the node refused the request before signing an answer (status {exc.code})",
                "unsigned",
            ) from None
        parsed = _read_json(got)
        why = parsed.get("error") if isinstance(parsed, dict) and isinstance(parsed.get("error"), str) else f"HTTP {exc.code}"
        raise UnbrowseError(str(why), "http") from None
    except urllib.error.URLError as exc:
        raise UnbrowseError(f"couldn't reach the Unbrowse node at {base_url} ({exc.reason})", "unreachable") from None
    except (TimeoutError, OSError) as exc:
        raise UnbrowseError(f"couldn't reach the Unbrowse node at {base_url} ({exc})", "unreachable") from None
    if not answer_is_the_nodes(token, status, answer_headers, body_hash(got), nonce):
        raise UnbrowseError("the answer was not signed by the node; nothing it said is used", "unsigned")
    parsed = _read_json(got)
    if parsed is None:
        raise UnbrowseError("the node answer was not JSON", "bad_json")
    return parsed


def _prove(base_url: str, token: str, timeout: float) -> None:
    """GET /v1/node/proof. The token is not sent; the node must prove it holds it."""
    port = port_of(base_url)
    if port is None:
        raise UnbrowseError("the node address names no port", "bad_node")
    challenge = os.urandom(32)
    url = f"{base_url}/v1/node/proof?challenge={challenge.hex()}&key={token_key(token)}"
    request = urllib.request.Request(url, method="GET")
    try:
        with _OPENER.open(request, timeout=min(timeout, 30.0)) as response:
            answer = _read_json(response.read())
    except urllib.error.HTTPError as exc:
        answer = _read_json(exc.read())
    except urllib.error.URLError as exc:
        raise UnbrowseError(f"couldn't reach the Unbrowse node at {base_url} ({exc.reason})", "unreachable") from None
    except (TimeoutError, OSError) as exc:
        raise UnbrowseError(f"couldn't reach the Unbrowse node at {base_url} ({exc})", "unreachable") from None
    if not answer_holds(answer, node_proof(token, port, challenge)):
        raise UnbrowseError(
            "what answered at the node address could not prove it holds this agent token",
            "unauthorized",
        )


def _first(item: Mapping[str, Any], keys: tuple[str, ...]) -> Optional[str]:
    lowered = {str(key).lower(): value for key, value in item.items()}
    for key in keys:
        value = lowered.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _http_url(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    parts = urlsplit(value.strip())
    if parts.scheme in ("http", "https") and parts.netloc:
        return value.strip()
    return None


def _organic_row(item: Mapping[str, Any], position: int) -> Optional[dict[str, Any]]:
    url = _http_url(_first(item, _URL_KEYS))
    title = _first(item, _TITLE_KEYS)
    if not url or not title:
        return None
    return {"position": position, "title": title, "url": url, "snippet": _first(item, _SNIPPET_KEYS) or ""}


def _walk_lists(node: Any, keys: tuple[str, ...], depth: int = 0) -> list[Any]:
    if depth > _MAX_DEPTH:
        return []
    found: list[Any] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if str(key).lower() in keys and isinstance(value, list):
                found.extend(value)
            elif str(key).lower() == "value" and isinstance(value, list) and depth > 0:
                found.extend(value)
            else:
                found.extend(_walk_lists(value, keys, depth + 1))
    elif isinstance(node, list) and depth == 0:
        found.extend(node)
    return found


def _paa_text(item: Any) -> Optional[str]:
    if isinstance(item, str) and item.strip():
        return item.strip()
    if isinstance(item, dict):
        return _first(item, ("question", "title", "text", "query"))
    return None


def _ai_text(node: Any) -> Optional[str]:
    if isinstance(node, str) and node.strip():
        return node.strip()
    if isinstance(node, dict):
        direct = _first(node, ("text", "content", "snippet", "description"))
        if direct:
            return direct
        parts = [_ai_text(value) for value in node.values()]
        joined = "\n".join(part for part in parts if part)
        return joined or None
    if isinstance(node, list):
        parts = [_ai_text(item) for item in node[:_MAX_ROWS]]
        joined = "\n".join(part for part in parts if part)
        return joined or None
    return None


def _suggestion_strings(data: Any) -> list[str]:
    """Firefox autocomplete is [query, [suggestions], ...]. Also accept a suggestions list."""
    if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
        return [item.strip() for item in data[1] if isinstance(item, str) and item.strip()][:_MAX_ROWS]
    found: list[str] = []
    for item in _walk_lists(data, _SUGGESTION_KEYS):
        if isinstance(item, str) and item.strip():
            found.append(item.strip())
    return found[:_MAX_ROWS]


def result_data(response: Any) -> Any:
    """The site's JSON. The node returns it at result.data (camel-case answers use the same key)."""
    if not isinstance(response, dict):
        return response
    result = response.get("result")
    if isinstance(result, dict) and "data" in result:
        return result["data"]
    if "data" in response and "how" in response:
        return response["data"]
    return result if result is not None else response


def normalize(command: str, keyword: str, response: Any) -> dict[str, Any]:
    """Map a node answer onto SERP rows. Metrics stay not measured even if the payload has numbers."""
    how = response.get("how") if isinstance(response, dict) else None
    base = {
        "provider": "unbrowse",
        "command": command,
        "keyword": keyword,
        "how": how,
        "organic": [],
        "people_also_ask": [],
        "ai_overview": None,
        "suggestions": [],
        "metrics": dict(NOT_MEASURED),
        "recognized": False,
        "ok": False,
        "error": None,
    }
    if how == "browse":
        base["error"] = "The page needs clicks or typing in the Unbrowse node (how: browse). No results were invented."
        return base
    if how == "working":
        base["error"] = "The node is still learning this page (how: working). No results were invented."
        return base
    if isinstance(response, dict) and response.get("ok") is False:
        base["error"] = str(response.get("error") or "the node call did not pass")
        return base
    data = result_data(response)
    if command == "autocomplete":
        suggestions = _suggestion_strings(data)
        base["suggestions"] = suggestions
        base["recognized"] = bool(suggestions)
        base["ok"] = how in ("called", "learned", "network") and bool(suggestions)
        if base["ok"] is False and how in ("called", "learned", "network"):
            base["error"] = "The node answered, but no autocomplete suggestions were recognized. Nothing was invented."
        elif how not in ("called", "learned", "network"):
            base["error"] = "The node did not return a completed autocomplete call."
        return base

    rows: list[dict[str, Any]] = []
    for item in _walk_lists(data, _ORGANIC_KEYS):
        if isinstance(item, dict):
            row = _organic_row(item, len(rows) + 1)
            if row:
                rows.append(row)
        if len(rows) >= _MAX_ROWS:
            break
    questions = []
    for item in _walk_lists(data, _PAA_KEYS):
        text = _paa_text(item)
        if text and text not in questions:
            questions.append(text)
        if len(questions) >= _MAX_ROWS:
            break
    overview = None
    if isinstance(data, dict):
        for key, value in data.items():
            if str(key).lower() in _AI_KEYS:
                overview = _ai_text(value)
                if overview:
                    break
    base["organic"] = rows
    base["people_also_ask"] = questions
    base["ai_overview"] = overview
    base["recognized"] = bool(rows)
    base["ok"] = how in ("called", "learned", "network") and bool(rows)
    if not rows and how in ("called", "learned", "network"):
        base["error"] = (
            "The node answered, but no organic titles and urls were recognized. "
            "Raw fields were not turned into results, and no metrics were filled in."
        )
    elif how not in ("called", "learned", "network"):
        base["error"] = "The node did not return a completed search call."
    return base


def command_spec(command: str, keyword: str) -> tuple[str, str]:
    if command == "serp":
        return GOOGLE_SERP_GOAL, google_search_url(keyword)
    if command == "autocomplete":
        return AUTOCOMPLETE_GOAL, autocomplete_url(keyword)
    if command == "bing":
        return BING_GOAL, bing_search_url(keyword)
    raise UnbrowseError(f"unknown command {command}", "bad_command")


def run_query(command: str, keyword: str, *, base_url: Optional[str] = None, token: Optional[str] = None, timeout: float = 120.0) -> dict[str, Any]:
    goal, url = command_spec(command, keyword)
    token = token if token is not None else os.environ.get("UNBROWSE_AGENT_TOKEN")
    if not token:
        raise UnbrowseError(
            "UNBROWSE_AGENT_TOKEN is not set. Connect with `unbrowse connect` or export the token from `unbrowse agent token`.",
            "no_token",
        )
    base = (base_url or node_base_url())
    response = _request(base, token, "POST", "/v1/do", do_body(goal, url), timeout)
    out = normalize(command, _check_keyword(keyword), response)
    out["goal"] = goal
    out["url"] = url
    return out


def check_node(*, base_url: Optional[str] = None, token: Optional[str] = None, timeout: float = 30.0) -> dict[str, Any]:
    token = token if token is not None else os.environ.get("UNBROWSE_AGENT_TOKEN")
    base = base_url or node_base_url()
    assert_loopback(base)
    if not token:
        raise UnbrowseError(
            "UNBROWSE_AGENT_TOKEN is not set. The MCP entry `unb mcp --agent first` signs without putting the token in Claude's config.",
            "no_token",
        )
    who = _request(base, token, "GET", "/v1/whoami", None, timeout)
    agent = who.get("agent") if isinstance(who, dict) else None
    return {"ok": True, "provider": "unbrowse", "base_url": base, "agent": agent, "metrics": dict(NOT_MEASURED)}


def _print(payload: dict[str, Any], code: int) -> int:
    json.dump(payload, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return code


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Unbrowse SERP, autocomplete, and Bing results")
    parser.add_argument("command", choices=("check", "serp", "autocomplete", "bing", "normalize"))
    parser.add_argument("normalize_command", nargs="?", choices=("serp", "autocomplete", "bing"))
    parser.add_argument("--keyword", default="")
    parser.add_argument("--file", help="Node JSON for normalize; no network call")
    parser.add_argument("--timeout", type=float, default=120.0)
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            return _print(check_node(timeout=args.timeout), 0)
        if args.command == "normalize":
            if not args.normalize_command or not args.file:
                raise UnbrowseError("normalize needs a command and --file", "bad_args")
            payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
            out = normalize(args.normalize_command, args.keyword or "", payload)
            goal, url = command_spec(args.normalize_command, args.keyword or "keyword")
            out["goal"] = goal
            out["url"] = url
            return _print(out, 0 if out["ok"] else 1)
        if not args.keyword:
            raise UnbrowseError("--keyword is required", "bad_keyword")
        out = run_query(args.command, args.keyword, timeout=args.timeout)
        return _print(out, 0 if out["ok"] else 1)
    except UnbrowseError as exc:
        return _print({"ok": False, "provider": "unbrowse", "error": str(exc), "code": exc.code, "metrics": dict(NOT_MEASURED)}, 2 if exc.code in ("bad_keyword", "bad_args", "bad_command", "no_token", "bad_node") else 1)


if __name__ == "__main__":
    raise SystemExit(main())
