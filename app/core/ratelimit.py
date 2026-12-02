"""Sliding-window rate limiter for the public (unauthenticated) endpoints."""
from __future__ import annotations

import threading
import time
from collections import deque
from typing import Deque, Dict, Optional


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0, max_keys: int = 10_000):
        self.limit = limit
        self.window = window_seconds
        self.max_keys = max_keys
        self._hits: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, now: Optional[float] = None) -> Optional[float]:
        """Record a request. Returns None if allowed, else seconds until retry."""
        if self.limit <= 0:
            return None
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return round(hits[0] + self.window - now, 1)
            hits.append(now)
            if len(self._hits) > self.max_keys:   # bound memory under address spoofing
                self._evict(now)
            return None

    def _evict(self, now: float) -> None:
        for k in [k for k, v in self._hits.items() if not v or v[-1] <= now - self.window]:
            del self._hits[k]
