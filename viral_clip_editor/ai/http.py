"""Minimal JSON-over-HTTP helper (standard library only)."""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from typing import Any, Optional

from .base import AIError

USER_AGENT = "ViralClipEditor/2.0"


def _error_message(body: str) -> str:
    try:
        data = json.loads(body)
        err = data.get("error", data)
        if isinstance(err, dict):
            return str(err.get("message") or err)
        return str(err)
    except Exception:
        return body.strip()[:300]


def request_json(method: str, url: str, payload: Optional[dict] = None,
                 headers: Optional[dict] = None, timeout: float = 60) -> Any:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    h = {"Content-Type": "application/json", "Accept": "application/json",
         "User-Agent": USER_AGENT}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise AIError(f"HTTP {exc.code}: {_error_message(body)}") from exc
    except urllib.error.URLError as exc:
        raise AIError(f"Connection failed: {exc.reason}") from exc
    except (socket.timeout, TimeoutError) as exc:
        raise AIError("The request timed out") from exc
    except OSError as exc:
        raise AIError(f"Network error: {exc}") from exc
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise AIError("The server returned invalid JSON") from exc
