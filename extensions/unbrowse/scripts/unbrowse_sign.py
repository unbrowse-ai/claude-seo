#!/usr/bin/env python3
"""Request signing for a local Unbrowse node.

Adapted from the MIT-licensed Unbrowse SDK (unbrowse-ai/unbrowse,
unbrowse-sdk/python/src/unbrowse/_signed.py and _proof.py). The token is
named by a key and never sent. HMAC-SHA256 covers the method, the host and
port, the path and query, the body hash, the time, and a nonce. The node
proves it holds the token with Keccak-256 before any signed call.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from typing import Dict, Mapping, Optional, Tuple
from urllib.parse import urlsplit

STREAM = "event-stream"

_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B,
    0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088,
    0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
    0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_ROT = [0, 1, 62, 28, 27, 36, 44, 6, 55, 20, 3, 10, 43, 25, 39, 41, 45, 15, 21, 8, 18, 2, 61, 56, 14]
_MASK = (1 << 64) - 1


def _rol(value: int, bits: int) -> int:
    return ((value << bits) | (value >> (64 - bits))) & _MASK if bits else value


def _permute(state: list[int]) -> None:
    for rc in _RC:
        column = [state[x] ^ state[x + 5] ^ state[x + 10] ^ state[x + 15] ^ state[x + 20] for x in range(5)]
        for x in range(5):
            mixed = column[(x + 4) % 5] ^ _rol(column[(x + 1) % 5], 1)
            for y in range(0, 25, 5):
                state[x + y] ^= mixed
        rotated = [0] * 25
        for x in range(5):
            for y in range(5):
                rotated[y + 5 * ((2 * x + 3 * y) % 5)] = _rol(state[x + 5 * y], _ROT[x + 5 * y])
        for y in range(0, 25, 5):
            for x in range(5):
                state[x + y] = rotated[x + y] ^ (~rotated[(x + 1) % 5 + y] & rotated[(x + 2) % 5 + y])
        state[0] ^= rc


def keccak256(data: bytes) -> bytes:
    """Keccak-256 (padding 0x01), the same function the node uses."""
    rate = 136
    padded = bytearray(data)
    padded.append(0x01)
    padded.extend(b"\x00" * (-len(padded) % rate))
    padded[-1] |= 0x80
    state = [0] * 25
    for offset in range(0, len(padded), rate):
        for index in range(rate // 8):
            state[index] ^= int.from_bytes(padded[offset + 8 * index: offset + 8 * index + 8], "little")
        _permute(state)
    return b"".join(state[index].to_bytes(8, "little") for index in range(4))


def token_key(token: str) -> str:
    """The name the node finds a token by, without the token."""
    return keccak256(b"unbrowse/node-key\n" + token.encode()).hex()


def node_proof(token: str, port: int, challenge: bytes) -> str:
    """What the node answers for this token, port, and challenge."""
    return keccak256(
        b"unbrowse/node-proof\n" + token.encode() + b"\n" + port.to_bytes(2, "big") + challenge
    ).hex()


def port_of(base_url: str) -> Optional[int]:
    """The port a base URL reaches: the one named, else the scheme default."""
    try:
        parts = urlsplit(base_url)
        if parts.port:
            return parts.port
    except ValueError:
        return None
    return {"https": 443, "http": 80}.get(parts.scheme)


def answer_holds(answer: object, want: str) -> bool:
    """Whether a proof answer contains the expected hex proof."""
    if not isinstance(answer, dict):
        return False
    agents = answer.get("agents")
    said = (list(agents) if isinstance(agents, list) else []) + [answer.get("owner"), answer.get("agent")]
    return any(isinstance(item, str) and item.lower().removeprefix("0x") == want for item in said)


def body_hash(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def _mac(token: str, parts: Tuple[str, ...]) -> str:
    return hmac.new(token.encode(), "\n".join(parts).encode(), hashlib.sha256).hexdigest()


def request_mac(token: str, method: str, authority: str, target: str, body: bytes, at: int, nonce: str) -> str:
    return _mac(token, ("unbrowse/request/v2", method.upper(), authority.lower(), target, body_hash(body), str(at), nonce))


def address_of(url: str) -> Tuple[str, str]:
    """Authority (`host:port`, port always written) and the path plus query."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if ":" in host:
        host = f"[{host}]"
    port = parts.port or (443 if parts.scheme == "https" else 80)
    return f"{host}:{port}", parts.path + (f"?{parts.query}" if parts.query else "")


def reply_mac(token: str, status: int, hashed: str, nonce: str) -> str:
    return _mac(token, ("unbrowse/reply/v1", str(status), hashed, nonce))


def sign_request(token: str, method: str, url: str, body: bytes, *, at: Optional[int] = None, nonce: Optional[str] = None) -> Tuple[Dict[str, str], str]:
    """Headers that sign a request, and the nonce the answer is signed over."""
    authority, target = address_of(url)
    nonce = nonce or os.urandom(16).hex()
    at = int(time.time()) if at is None else int(at)
    return (
        {
            "x-unbrowse-key": token_key(token),
            "x-unbrowse-time": str(at),
            "x-unbrowse-nonce": nonce,
            "x-unbrowse-signature": request_mac(token, method, authority, target, body, at, nonce),
        },
        nonce,
    )


def answer_is_the_nodes(token: str, status: int, headers: Mapping[str, str], hashed: str, nonce: str) -> bool:
    theirs = headers.get("x-unbrowse-reply") or headers.get("X-Unbrowse-Reply") or ""
    return bool(theirs) and hmac.compare_digest(reply_mac(token, status, hashed, nonce), theirs.strip().lower())
