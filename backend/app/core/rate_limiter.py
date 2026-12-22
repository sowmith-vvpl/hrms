"""
Thread-safe sliding-window login brute-force protector.

Tracks failed login attempts by (ip, username) and by ip alone so both targeted
account guessing and distributed username stuffing are throttled, while normal
sign-ins clear the counter immediately.
"""

import threading
import time
from collections import deque
from typing import Dict, Optional, Tuple

from app.core.config import settings

MAX_TRACKED_KEYS = 10_000


class LoginRateLimiter:
    def __init__(self):
        self._lock = threading.Lock()
        self._buckets: Dict[Tuple[str, ...], deque] = {}

    def _prune(self, key: Tuple[str, ...], cutoff: float) -> deque:
        bucket = self._buckets.get(key)
        if not bucket:
            return deque()
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if not bucket:
            self._buckets.pop(key, None)
        return bucket

    def check_blocked(self, ip: str, username: str) -> Optional[int]:
        """Return remaining lockout seconds if blocked, else None."""
        window = max(settings.LOGIN_LOCKOUT_SECONDS, 1)
        max_attempts = max(settings.LOGIN_MAX_ATTEMPTS, 1)
        now = time.monotonic()
        cutoff = now - window
        user_key = ("u", ip, (username or "").strip().lower())
        ip_key = ("ip", ip)

        with self._lock:
            user_bucket = self._prune(user_key, cutoff)
            if len(user_bucket) >= max_attempts:
                return max(int(user_bucket[0] + window - now) + 1, 1)

            ip_bucket = self._prune(ip_key, cutoff)
            if len(ip_bucket) >= max_attempts * 3:
                return max(int(ip_bucket[0] + window - now) + 1, 1)

        return None

    def record_failure(self, ip: str, username: str) -> None:
        window = max(settings.LOGIN_LOCKOUT_SECONDS, 1)
        now = time.monotonic()
        cutoff = now - window
        user_key = ("u", ip, (username or "").strip().lower())
        ip_key = ("ip", ip)

        with self._lock:
            if len(self._buckets) >= MAX_TRACKED_KEYS:
                for key in list(self._buckets.keys()):
                    self._prune(key, cutoff)
                if len(self._buckets) >= MAX_TRACKED_KEYS:
                    self._buckets.pop(next(iter(self._buckets)), None)

            for key in (user_key, ip_key):
                bucket = self._prune(key, cutoff)
                bucket.append(now)
                self._buckets[key] = bucket

    def record_success(self, ip: str, username: str) -> None:
        user_key = ("u", ip, (username or "").strip().lower())
        with self._lock:
            self._buckets.pop(user_key, None)

    def reset_all(self) -> None:
        with self._lock:
            self._buckets.clear()


login_rate_limiter = LoginRateLimiter()
