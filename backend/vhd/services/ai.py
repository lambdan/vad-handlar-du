"""Is the local AI (Ollama) reachable, with the configured model pulled?

Checked lazily and cached, so starting the stack without the `ai` profile
simply means AI features are off.
"""
from __future__ import annotations

import logging
import threading
import time

import httpx

from ..config import settings

log = logging.getLogger(__name__)
_lock = threading.Lock()
_cache: dict = {"at": 0.0, "ok": False, "reason": "not checked"}
TTL_OK = 300
TTL_FAIL = 30


def _model_matches(name: str) -> bool:
    want = settings.ollama_model
    return name == want or (":" not in want and name.split(":")[0] == want)


def status(force: bool = False) -> dict:
    """{'ok': bool, 'reason': str}"""
    if not settings.ollama_url:
        return {"ok": False, "reason": "OLLAMA_URL är inte satt"}
    with _lock:
        ttl = TTL_OK if _cache["ok"] else TTL_FAIL
        if not force and time.monotonic() - _cache["at"] < ttl:
            return {"ok": _cache["ok"], "reason": _cache["reason"]}
        try:
            resp = httpx.get(f"{settings.ollama_url.rstrip('/')}/api/tags", timeout=3)
            resp.raise_for_status()
            models = [m.get("name", "") for m in resp.json().get("models", [])]
            if any(_model_matches(m) for m in models):
                ok, reason = True, f"{settings.ollama_model} redo"
            else:
                ok, reason = False, f"Modellen {settings.ollama_model} är inte nedladdad än"
        except (httpx.HTTPError, ValueError) as e:
            ok, reason = False, f"Ollama svarar inte ({type(e).__name__})"
        if ok != _cache["ok"]:
            log.info("AI available: %s (%s)", ok, reason)
        _cache.update(at=time.monotonic(), ok=ok, reason=reason)
        return {"ok": ok, "reason": reason}


def available() -> bool:
    return status()["ok"]
