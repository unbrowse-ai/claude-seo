#!/usr/bin/env python3
"""Core Unbrowse client for claude-seo (replaces browser automation and paid SEO providers).

Uses the vendored zero-dependency official `unbrowse` Python SDK (`./unbrowse`)
against a local Unbrowse node (`UNBROWSE_NODE` / `UNBROWSE_URL`, default
`http://127.0.0.1:7788`) with mutual proof (`/v1/node/proof`), `unbrowse/request/v2`
HMAC-SHA256 signing, and `unbrowse/reply/v1` verification.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from unbrowse import Unbrowse, UnbrowseError  # noqa: E402

DEFAULT_NODE_URL = "http://127.0.0.1:7788"
DEFAULT_TIMEOUT = 120
MAX_UNAVAILABLE_RETRIES = 3

GOOGLE_ORGANIC_GOAL = (
    "Google organic search results for a keyword "
    "(titles, urls, snippets, people also ask)"
)
GOOGLE_AUTOCOMPLETE_GOAL = "Google search autocomplete suggestions for a keyword"
YOUTUBE_SEARCH_GOAL = "Search YouTube videos and return titles, channels, video ids, urls, view counts"
PAGE_CONTENT_GOAL = "Read page title, text content, headings, and links"

_CHALLENGE_TITLES = (
    "just a moment",
    "attention required",
    "verify you are human",
    "are you a robot",
    "access denied",
    "security check",
    "bot verification",
)

_PREFERRED_KEYS = (
    "organic_results", "organic", "organicResults", "search_results", "results", "items", "links",
)
_SKIP_KEYS = {
    "people_also_ask", "peopleAlsoAsk", "related_questions", "relatedQuestions",
    "paa", "ads", "ad_results", "paid_results", "knowledge_graph", "state",
}
_NOISE_TEXT = re.compile(
    r"^(read more|privacy policy|terms|about|settings|help|feedback|sign in|"
    r"more results from |next|previous|images|videos|news|shopping|maps|books|flights|finance)$",
    re.IGNORECASE,
)
_CRUMB_RE = re.compile(r"(https?://[^\s›]+(?:\s*›\s*[^\s›]+)*)", re.IGNORECASE)
_REDDIT_CARD_RE = re.compile(r"^(.*?)\s+Reddit\s*·\s*(r/[A-Za-z0-9_]+)", re.IGNORECASE)

_DOM_EXTRACT_JS = (
    'JSON.stringify({'
    'title: document.title || "", '
    'url: location.href, '
    'description: (document.querySelector("meta[name=\\"description\\"]") || {}).content || "", '
    'canonical: (document.querySelector("link[rel=\\"canonical\\"]") || {}).href || "", '
    'robots: (document.querySelector("meta[name=\\"robots\\"]") || {}).content || "", '
    'h1: Array.from(document.querySelectorAll("h1")).slice(0, 10).map(h => (h.innerText || "").replace(/\\s+/g, " ").trim()).filter(Boolean), '
    'headings: Array.from(document.querySelectorAll("h1,h2,h3,h4,h5,h6")).slice(0, 100)'
    '.map(h => h.tagName + ": " + (h.innerText || "").replace(/\\s+/g, " ").trim())'
    '.filter(s => !s.endsWith(": ")), '
    'links: Array.from(document.querySelectorAll("a[href]")).slice(0, 250)'
    '.map(a => ({text: (a.innerText || "").replace(/\\s+/g, " ").trim().slice(0, 200), url: a.href}))'
    '.filter(l => l.url && /^https?:/i.test(l.url)), '
    'images_total: document.querySelectorAll("img").length, '
    'images_missing_alt: Array.from(document.querySelectorAll("img")).filter(i => !(i.getAttribute("alt") || "").trim()).length, '
    'viewport: {width: window.innerWidth, height: window.innerHeight, scrollWidth: document.documentElement ? document.documentElement.scrollWidth : 0, scrollHeight: document.body ? document.body.scrollHeight : 0}, '
    'text: (document.body ? document.body.innerText : "").slice(0, 40000)'
    '})'
)
_HTML_EXTRACT_JS = '(document.documentElement ? document.documentElement.outerHTML : "").slice(0, 60000)'


class UnbrowseClientError(RuntimeError):
    """Raised when local Unbrowse node cannot satisfy a request."""


def get_node_url() -> str:
    raw = (os.environ.get("UNBROWSE_NODE") or os.environ.get("UNBROWSE_URL") or DEFAULT_NODE_URL).strip()
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise UnbrowseClientError(f"Invalid UNBROWSE_NODE URL: {raw!r}")
    return f"{parsed.scheme}://{parsed.netloc}"


def get_agent_token() -> str:
    tok = (os.environ.get("UNBROWSE_AGENT_TOKEN") or "").strip()
    if tok and tok != "your_agent_token_here":
        return tok
    for candidate in (
        shutil.which("unbrowse-node"),
        shutil.which("unbrowse"),
        "/Applications/Unbrowse.app/Contents/MacOS/unbrowse-node",
    ):
        if not candidate or not Path(candidate).is_file():
            continue
        try:
            proc = subprocess.run([candidate, "agent", "token"], text=True, capture_output=True, timeout=5)
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip().splitlines()[-1].strip()
        except Exception:
            continue
    return ""


def get_client(timeout: int = DEFAULT_TIMEOUT) -> Unbrowse:
    return Unbrowse(token=get_agent_token() or None, base_url=get_node_url(), timeout=float(timeout))


def check_node_health(timeout: int = 5) -> dict[str, Any]:
    url = get_node_url()
    try:
        info = get_client(timeout=timeout).whoami()
        return {
            "ok": True,
            "node_url": url,
            "agent": getattr(info, "agent", ""),
            "browser": getattr(info, "browser", ""),
            "browser_fetch": bool(getattr(info, "browser_fetch", False)),
        }
    except Exception as exc:
        return {"ok": False, "node_url": url, "error": str(exc)}


def normalize_domain(value: str) -> str:
    value = (value or "").strip()
    for prefix in ("https://", "http://"):
        if value.lower().startswith(prefix):
            value = value[len(prefix):]
    value = value.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    if value.lower().startswith("www."):
        value = value[4:]
    return value.lower().rstrip(".")


def _is_google_host(hostname: str) -> bool:
    h = (hostname or "").lower()
    return h == "google.com" or h.endswith(".google.com")


def _clean_url(raw: str) -> str:
    try:
        u = urllib.parse.urlparse(raw)
        if _is_google_host(u.hostname or "") and u.path == "/url":
            qs = urllib.parse.parse_qs(u.query)
            target = (qs.get("q") or qs.get("url") or [""])[0]
            if target.startswith(("http://", "https://")):
                return target
    except Exception:
        pass
    return raw


def _is_google_redirect(raw: str) -> bool:
    try:
        u = urllib.parse.urlparse(raw)
        return _is_google_host(u.hostname or "") and u.path in ("/goto", "/url")
    except Exception:
        return False


def _is_internal_google(raw: str) -> bool:
    try:
        u = urllib.parse.urlparse(raw)
        return _is_google_host(u.hostname or "") and u.path not in ("/goto", "/url")
    except Exception:
        return False


def _collapse_doubled(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    words = cleaned.split(" ")
    if len(words) >= 2 and len(words) % 2 == 0:
        half = len(words) // 2
        if " ".join(words[:half]).lower() == " ".join(words[half:]).lower():
            return " ".join(words[:half])
    return cleaned


def _parse_dom_link(text: str) -> tuple[str, str] | None:
    trimmed = re.sub(r"\s+", " ", text).strip()
    if not trimmed or _NOISE_TEXT.match(trimmed):
        return None
    m = _CRUMB_RE.search(trimmed)
    if m:
        before = trimmed[:m.start()].strip()
        parts = [p.strip() for p in re.split(r"\s*›\s*", m.group(1)) if p.strip()]
        base_part = re.sub(r"(\.\.\.|…)$", "", parts[0])
        u = urllib.parse.urlparse(base_part)
        if u.scheme in ("http", "https") and u.netloc and not _is_google_host(u.hostname or ""):
            segs = [s for s in parts[1:] if s and "..." not in s and "…" not in s]
            prefix = u.path.rstrip("/")
            path = (
                prefix + "/" + "/".join(urllib.parse.quote(s, safe="-._~()") for s in segs)
                if segs
                else (u.path or "/")
            )
            return _collapse_doubled(before or u.netloc), f"{u.scheme}://{u.netloc}{path}"
        return None
    rm = _REDDIT_CARD_RE.match(trimmed)
    if rm:
        return _collapse_doubled(rm.group(1) or rm.group(2)), f"https://www.reddit.com/{rm.group(2)}"
    return None


def _rows_from_list(items: list[Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        raw_title = item.get("title", "").strip() if isinstance(item.get("title"), str) else ""
        raw_text = item.get("text", "").strip() if isinstance(item.get("text"), str) else ""
        raw_url = next(
            (item[k] for k in ("url", "link", "href", "uri") if isinstance(item.get(k), str)),
            "",
        )
        url = _clean_url(raw_url) if raw_url else ""
        title = raw_title
        snippet = next(
            (item[k] for k in ("description", "snippet", "summary") if isinstance(item.get(k), str)),
            "",
        )
        if url and _is_internal_google(url):
            continue
        if url and _is_google_redirect(url):
            parsed = _parse_dom_link(raw_text or raw_title)
            if not parsed:
                continue
            title = raw_title or parsed[0]
            url = parsed[1]
        elif not title and raw_text:
            if _NOISE_TEXT.match(raw_text):
                continue
            parsed = _parse_dom_link(raw_text)
            title = parsed[0] if parsed else _collapse_doubled(raw_text)
        if not title or not url.startswith(("http://", "https://")):
            continue
        pos = item.get("position") or item.get("rank") or (len(rows) + 1)
        rows.append({
            "position": int(pos) if isinstance(pos, (int, float)) else len(rows) + 1,
            "title": title,
            "url": url,
            "domain": normalize_domain(url),
            "snippet": snippet,
        })
    return rows


def extract_organic_results(data: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def walk(node: Any, key: str, depth: int) -> None:
        if depth > 8 or node is None or key in _SKIP_KEYS:
            return
        if isinstance(node, list):
            rows = _rows_from_list(node)
            if rows:
                out.extend(rows)
            else:
                for ch in node:
                    walk(ch, key, depth + 1)
            return
        if not isinstance(node, dict):
            return
        for pref in _PREFERRED_KEYS:
            if pref in node:
                before = len(out)
                walk(node[pref], pref, depth + 1)
                if len(out) > before:
                    return
        for k, v in node.items():
            if k not in _PREFERRED_KEYS:
                before = len(out)
                walk(v, k, depth + 1)
                if len(out) > before:
                    return

    walk(data, "", 0)
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for row in sorted(out, key=lambda r: r["position"]):
        norm = row["url"].rstrip("/").lower()
        if norm in seen:
            continue
        seen.add(norm)
        row["position"] = len(unique) + 1
        unique.append(row)
    return unique


def _unwrap_eval_json(raw: Any) -> dict[str, Any]:
    val = raw
    for _ in range(3):
        if isinstance(val, dict):
            return val
        if isinstance(val, str):
            s = val.strip()
            if not s:
                return {}
            try:
                val = json.loads(s)
                continue
            except Exception:
                return {"text": s}
        break
    return {}


def _is_challenge_title(title: str) -> bool:
    low = (title or "").strip().lower()
    return any(tok in low for tok in _CHALLENGE_TITLES)


def _do_with_retry(goal: str, url: str, *, browser: str | None = None, timeout: int = DEFAULT_TIMEOUT) -> tuple[Any, str, int]:
    client = get_client(timeout=timeout)
    last_exc: Exception | None = None
    for attempt in range(MAX_UNAVAILABLE_RETRIES):
        try:
            kwargs: dict[str, Any] = {
                "url": url,
                "fields": ["*"],
                "wait_ms": min(timeout * 1000, 180000),
            }
            if browser:
                kwargs["browser"] = browser
            res = client.do(goal, **kwargs)
            how = str(getattr(res, "how", "called") or "called")
            if how == "browse":
                raise UnbrowseClientError(f"Page requires interaction ({getattr(res, 'why', '') or 'browse'})")
            inner = getattr(res, "result", None)
            if not inner or not getattr(inner, "ok", False):
                err = getattr(inner, "error", None) if inner else "empty response"
                raise UnbrowseClientError(f"Unbrowse call failed for {url}: {err}")
            data = inner.data
            if isinstance(data, dict) and _is_challenge_title(str(data.get("title") or "")):
                raise UnbrowseClientError(f"Challenge/interstitial page returned for {url}: {data.get('title')!r}")
            return data, how, int(getattr(inner, "ms", 0) or 0)
        except UnbrowseError as exc:
            last_exc = exc
            if (getattr(exc, "code", "") or "").lower() == "unavailable" and attempt + 1 < MAX_UNAVAILABLE_RETRIES:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise UnbrowseClientError(f"Unbrowse error ({getattr(exc, 'code', 'error')}): {exc}") from exc
    raise UnbrowseClientError(f"Unbrowse unavailable after retries: {last_exc}")


def google_serp(
    keyword: str,
    *,
    gl: str = "us",
    hl: str = "en",
    depth: int = 10,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    url = "https://www.google.com/search?" + urllib.parse.urlencode({
        "q": keyword.strip(),
        "hl": hl.lower(),
        "gl": gl.lower(),
        "num": min(max(depth, 10), 20),
    })
    data, how, ms = _do_with_retry(GOOGLE_ORGANIC_GOAL, url, timeout=timeout)
    items = extract_organic_results(data)[:depth]
    paa: list[str] = []
    if isinstance(data, dict):
        text = str(data.get("text") or "")
        for line in text.splitlines():
            s = line.strip()
            if s.endswith("?") and 15 <= len(s) <= 140 and s not in paa:
                paa.append(s)
                if len(paa) >= 10:
                    break
    return {
        "source": "unbrowse",
        "how": how,
        "elapsed_ms": ms,
        "keyword": keyword,
        "gl": gl.lower(),
        "hl": hl.lower(),
        "items": items,
        "people_also_ask": paa,
        "metrics_note": "Proprietary search volume / CPC / KD are unmeasured (Unbrowse live SERP only).",
    }


def google_autocomplete(
    seed: str,
    *,
    gl: str = "us",
    hl: str = "en",
    timeout: int = DEFAULT_TIMEOUT,
) -> list[str]:
    url = "https://www.google.com/complete/search?" + urllib.parse.urlencode({
        "client": "firefox",
        "hl": hl.lower(),
        "gl": gl.lower(),
        "q": seed.strip(),
    })
    data, _, _ = _do_with_retry(GOOGLE_AUTOCOMPLETE_GOAL, url, timeout=timeout)
    suggestions: list[str] = []
    if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
        suggestions = [str(s).strip() for s in data[1] if isinstance(s, str) and s.strip()]
    elif isinstance(data, dict):
        if isinstance(data.get("suggestions"), list):
            suggestions = [str(s).strip() for s in data["suggestions"] if str(s).strip()]
        elif isinstance(data.get("text"), str):
            try:
                parsed = json.loads(data["text"].strip())
                if isinstance(parsed, list) and len(parsed) >= 2 and isinstance(parsed[1], list):
                    suggestions = [str(s).strip() for s in parsed[1] if isinstance(s, str) and s.strip()]
            except Exception:
                pass
    return list(dict.fromkeys(suggestions))


def fetch_page(
    url: str,
    *,
    include_html: bool = False,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Fetch a rendered page via Unbrowse (`do(..., browser='never')`, then `browse open` + `eval`)."""
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    host = urllib.parse.urlparse(url).hostname or normalize_domain(url)
    t0 = time.time()
    data: dict[str, Any] | None = None
    how = "browse"
    elapsed_ms = 0

    if not include_html:
        try:
            cached, c_how, c_ms = _do_with_retry(PAGE_CONTENT_GOAL, url, browser="never", timeout=min(timeout, 25))
            if isinstance(cached, dict) and (cached.get("text") or cached.get("title")):
                data = cached
                how = c_how
                elapsed_ms = c_ms
        except UnbrowseClientError:
            pass

    if data is None:
        client = get_client(timeout=timeout)
        try:
            open_reply = client.browse(["open", url], site=host, goal=PAGE_CONTENT_GOAL, timeout=min(timeout, 60))
            if getattr(open_reply, "needs_owner", False):
                raise UnbrowseClientError(f"Page requires owner interaction: {str(getattr(open_reply, 'output', ''))[:200]}")
            eval_reply = client.browse(["eval", _DOM_EXTRACT_JS], site=host, timeout=min(timeout, 30))
            data = _unwrap_eval_json(getattr(eval_reply, "output", ""))
            if include_html:
                html_reply = client.browse(["eval", _HTML_EXTRACT_JS], site=host, timeout=min(timeout, 30))
                raw_html = getattr(html_reply, "output", "")
                if isinstance(raw_html, str):
                    try:
                        raw_html = json.loads(raw_html) if raw_html.startswith('"') else raw_html
                    except Exception:
                        pass
                data["html"] = str(raw_html or "")
            how = "browse"
            elapsed_ms = int((time.time() - t0) * 1000)
        except UnbrowseError as exc:
            raise UnbrowseClientError(f"Unbrowse page fetch error for {url}: {exc}") from exc

    title = str(data.get("title") or "").strip()
    if _is_challenge_title(title):
        raise UnbrowseClientError(f"Challenge/interstitial page returned for {url}: {title!r}")
    text = str(data.get("text") or "").strip()
    raw_links = data.get("links") if isinstance(data.get("links"), list) else []
    links = [
        {"text": str(l.get("text") or "").strip(), "url": str(l.get("url") or "").strip()}
        for l in raw_links
        if isinstance(l, dict) and str(l.get("url") or "").startswith(("http://", "https://"))
    ]
    return {
        "source": "unbrowse",
        "how": how,
        "url": str(data.get("url") or url),
        "status_code": 200,
        "title": title,
        "description": str(data.get("description") or "").strip(),
        "canonical": str(data.get("canonical") or "").strip(),
        "robots": str(data.get("robots") or "").strip(),
        "h1": data.get("h1") if isinstance(data.get("h1"), list) else [],
        "headings": data.get("headings") if isinstance(data.get("headings"), list) else [],
        "links": links,
        "text": text,
        "word_count": len(text.split()),
        "content": str(data.get("html") or "") if include_html else "",
        "images_total": int(data.get("images_total") or 0),
        "images_missing_alt": int(data.get("images_missing_alt") or 0),
        "viewport": data.get("viewport") if isinstance(data.get("viewport"), dict) else {},
        "elapsed_ms": elapsed_ms,
        "error": None,
    }


def capture_screenshot(url: str, output_path: str, *, timeout: int = DEFAULT_TIMEOUT) -> dict[str, Any]:
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    host = urllib.parse.urlparse(url).hostname or normalize_domain(url)
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    client = get_client(timeout=timeout)
    t0 = time.time()
    open_reply = client.browse(["open", url], site=host, goal="Capture page screenshot for visual SEO audit", timeout=min(timeout, 60))
    if getattr(open_reply, "needs_owner", False):
        raise UnbrowseClientError(f"Page requires owner interaction: {str(getattr(open_reply, 'output', ''))[:200]}")
    shot = client.browse(["screenshot", str(out)], site=host, timeout=min(timeout, 30))
    return {
        "source": "unbrowse",
        "url": url,
        "output_path": str(out),
        "exists": out.is_file(),
        "output": str(getattr(shot, "output", "")),
        "elapsed_ms": int((time.time() - t0) * 1000),
    }


def public_mentions(domain: str, *, depth: int = 10, timeout: int = DEFAULT_TIMEOUT) -> dict[str, Any]:
    clean = normalize_domain(domain)
    res = google_serp(f'"{clean}" -site:{clean}', depth=depth, timeout=timeout)
    return {
        "source": "unbrowse",
        "domain": clean,
        "mentions": res["items"],
        "count": len(res["items"]),
        "metrics_note": "Public web mentions discovered via live Google SERP; proprietary DR/DA/total backlink counts are unmeasured.",
    }
