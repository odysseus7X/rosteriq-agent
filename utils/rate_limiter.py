"""
General-purpose sliding-window rate limiter + retry wrapper.
Configure via RateLimiter(max_requests_per_minute=N) and call_with_retry().
"""

import re
import time
import threading
from collections import deque
from utils.logging import setup_logging

logger = setup_logging("rate_limiter")


class RateLimitError(Exception):
    """Raised after all retries are exhausted."""


class QuotaExceeded(Exception):
    """Raised when the API signals a hard quota block (no retry possible)."""


def _parse_retry_delay(exc: Exception) -> float:
    match = re.search(r"retry in ([\d.]+)s", str(exc))
    return float(match.group(1)) if match else 60.0


def _is_rate_limit_error(exc: Exception) -> bool:
    msg = str(exc)
    return "429" in msg or "RESOURCE_EXHAUSTED" in msg


def _is_hard_quota_block(exc: Exception) -> bool:
    """Detect limit:0 — model unavailable, retrying won't help."""
    return "limit: 0" in str(exc)


class RateLimiter:
    """Thread-safe sliding-window rate limiter. Provider-agnostic."""

    def __init__(self, max_requests_per_minute: int):
        self.max_rpm = max_requests_per_minute
        self.window = 60
        self._timestamps: deque = deque()
        self._lock = threading.Lock()
        self._session_count = 0

    def _purge_old(self):
        cutoff = time.monotonic() - self.window
        while self._timestamps and self._timestamps[0] < cutoff:
            self._timestamps.popleft()

    def acquire(self):
        while True:
            with self._lock:
                self._purge_old()
                if len(self._timestamps) < self.max_rpm:
                    self._timestamps.append(time.monotonic())
                    self._session_count += 1
                    logger.debug(
                        f"Slot acquired. Window: {len(self._timestamps)}/{self.max_rpm} RPM | "
                        f"Session total: {self._session_count}"
                    )
                    return
                wait_time = self.window - (time.monotonic() - self._timestamps[0])

            logger.info(f"RPM window full. Waiting {wait_time:.1f}s...")
            print(f"  ⏳ Rate limit: waiting {wait_time:.1f}s before next LLM call...")
            time.sleep(max(wait_time, 0.5))


def call_with_retry(fn, *args, max_retries: int = 5, **kwargs):
    """
    Call fn(*args, **kwargs) with retry on transient rate-limit errors.
    Raises QuotaExceeded immediately on hard blocks (limit:0).
    Raises RateLimitError after max_retries exhausted.
    All messages derived from the original exception.
    """
    for attempt in range(max_retries + 1):
        try:
            return fn(*args, **kwargs)

        except Exception as exc:
            if not _is_rate_limit_error(exc):
                raise

            if _is_hard_quota_block(exc):
                logger.error(f"Hard quota block detected: {exc}")
                raise QuotaExceeded(str(exc)) from exc

            delay = _parse_retry_delay(exc)

            if attempt >= max_retries:
                logger.error(f"Rate limit persisted after {max_retries} retries: {exc}")
                raise RateLimitError(str(exc)) from exc

            logger.warning(
                f"Rate limited (attempt {attempt + 1}/{max_retries}). "
                f"Sleeping {delay:.1f}s... Original error: {exc}"
            )
            print(f"  ⚠️  Rate limited. Retrying in {delay:.1f}s... ({attempt + 1}/{max_retries})")
            time.sleep(delay + 1.0)


# Configure for your provider's actual limits via environment or direct instantiation
import os
llm_rate_limiter = RateLimiter(
    max_requests_per_minute=int(os.getenv("LLM_RPM_LIMIT", "3"))
)