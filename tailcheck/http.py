"""HTTP client with on-disk cache, 429 backoff and a call trace.

Every network call the agent makes is recorded so the report can cite the
exact request that produced each figure.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request

from .progress import say, short

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(ROOT, ".cache")


class Trace:
    """Ordered log of every data call: what was asked, what came back."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, **kw) -> int:
        kw["n"] = len(self.rows) + 1
        kw["at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.rows.append(kw)
        return kw["n"]

    def write(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.rows, fh, indent=2)


class HttpClient:
    def __init__(self, trace: Trace, cache_ttl: int = 1800, min_interval: float = 2.5):
        self.trace = trace
        self.cache_ttl = cache_ttl
        self.min_interval = min_interval
        self._last_call = 0.0
        os.makedirs(CACHE_DIR, exist_ok=True)

    def _cache_path(self, url: str) -> str:
        return os.path.join(CACHE_DIR, hashlib.sha256(url.encode()).hexdigest() + ".json")

    def _from_cache(self, url: str):
        path = self._cache_path(url)
        if not os.path.exists(path):
            return None
        if time.time() - os.path.getmtime(path) > self.cache_ttl:
            return None
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def get_json(self, url: str, headers: dict | None = None, attempts: int = 5):
        cached = self._from_cache(url)
        if cached is not None:
            self.trace.add(url=url, status=200, cached=True, bytes=len(json.dumps(cached)))
            say("cache", short(url))
            return cached

        delay = 4.0
        last_err = ""
        for attempt in range(1, attempts + 1):
            wait = self.min_interval - (time.time() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            started = time.time()
            if attempt == 1:
                say("call", short(url))
            req = urllib.request.Request(url, headers=headers or {})
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    body = resp.read().decode("utf-8", "replace")
                    status = resp.status
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", "replace")
                status = exc.code
            except Exception as exc:  # network failure
                body, status = str(exc), 0
            self._last_call = time.time()
            latency = int((time.time() - started) * 1000)

            if status == 200:
                data = json.loads(body)
                with open(self._cache_path(url), "w", encoding="utf-8") as fh:
                    json.dump(data, fh)
                self.trace.add(url=url, status=200, cached=False, bytes=len(body), ms=latency, attempt=attempt)
                say("ok", "%d ms, %s bytes" % (latency, len(body)))
                return data

            last_err = f"HTTP {status}: {body[:120]}"
            self.trace.add(url=url, status=status, cached=False, ms=latency, attempt=attempt, error=body[:200])
            if status in (429, 500, 502, 503, 504):
                say("retry", "HTTP %d on attempt %d/%d, backing off %.0fs" % (status, attempt, attempts, delay))
                time.sleep(delay)
                delay *= 2
                continue
            say("fail", "HTTP %d, not retryable" % status)
            break
        raise RuntimeError(f"request failed: {url} -> {last_err}")
