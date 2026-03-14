"""
Rate limiter + retry wrapper for Gemini free tier.

gemini-2.0-flash-lite limits:
  - 30 RPM  → we cap at 25 to stay safe
  - 1,500 RPD
  - 1,000,000 TPM

Two failure modes handled:
  1. RPM exhaustion  → 429, retryDelay given → sleep and retry
  2. Model has limit:0 (wrong model / region) → DailyQuotaExceeded immediately
"""

import re
import time
import threading
from collections import deque
from utils.logging import setup_logging

logger = setup_logging("rate_limiter")


# ── Exceptions ────────────────────────────────────────────────────────────────

class RateLimitError(Exception):
    """Raised after all retries are exhausted on a 429 RPM error."""


class DailyQuotaExceeded(Exception):
    """Raised immediately when limit:0 is detected (model blocked or RPD gone)."""


# ── Helpers ───────────────────────────────────────────────────────────────────

def _parse_retry_delay(exc: Exception) -> float:
    """Read the retryDelay from the Gemini 429 error body. Falls back to 60s."""
    match = re.search(r"retry in ([\d.]+)s", str(exc))
    return float(match.group(1)) if match else 60.0


def _is_quota_error(exc: Exception) -> bool:
    msg = str(exc)
    return "429" in msg or "RESOURCE_EXHAUSTED" in msg


def _is_limit_zero(exc: Exception) -> bool:
    """limit:0 means the model is unavailable on this account — no retry will help."""
    return "limit: 0" in str(exc)


# ── Sliding-window RPM limiter ────────────────────────────────────────────────

class RateLimiter:
    """Thread-safe sliding-window rate limiter."""

    def __init__(self, max_requests_per_minute: int = 25):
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
        """Block until an RPM slot is free."""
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


# ── Retry wrapper ─────────────────────────────────────────────────────────────

def call_with_retry(fn, *args, max_retries: int = 3, **kwargs):
    """
    Call fn(*args, **kwargs) and retry on 429 RPM errors.
    Raises DailyQuotaExceeded immediately if limit:0 is detected.
    Raises RateLimitError after max_retries failed attempts.
    """
    for attempt in range(max_retries + 1):
        try:
            return fn(*args, **kwargs)

        except Exception as exc:
            if not _is_quota_error(exc):
                raise  # unrelated error — don't swallow it

            if _is_limit_zero(exc):
                logger.error(
                    "limit:0 detected"
                )
                raise DailyQuotaExceeded(
                    "Model has limit:0"
                ) from exc

            delay = _parse_retry_delay(exc)

            if attempt >= max_retries:
                logger.error(f"429 persisted after {max_retries} retries. Giving up.")
                raise RateLimitError(f"Rate limit persisted after {max_retries} retries.") from exc

            logger.warning(
                f"429 RPM error (attempt {attempt + 1}/{max_retries}). "
                f"Sleeping {delay:.1f}s..."
            )
            print(f"  ⚠️  Rate limited. Retrying in {delay:.1f}s... ({attempt + 1}/{max_retries})")
            time.sleep(delay + 1.0)


# ── Singleton — gemini-2.0-flash-lite has 30 RPM, capped at 25 ───────────────
gemini_limiter = RateLimiter(max_requests_per_minute=25)
