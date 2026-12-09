"""Stay under a provider's per-minute limits by waiting before a call, instead of getting 429 errors.

Gemini's free tier counts every text as one request, even when 50 texts go in one HTTP call
(seen 2026-12-09: two batches of 50 used up the 100-per-minute limit). So we budget texts and tokens.

How it works (a "sliding window"): remember what was sent in the last 60 seconds. Before sending more, if
the new batch would push the total over the budget, wait until enough old sends drop out of the window.
Java comparison: like Guava's RateLimiter, but counting two things (texts and tokens) per minute.
"""

import threading
import time
from collections import deque
from typing import Callable

WINDOW_S = 60.0


class BudgetExceeded(Exception):
    """Waiting for the budget would take longer than the caller allows."""


def estimate_tokens(text: str) -> int:
    # Rough and on the safe side: English is ~4 characters per token, Hindi needs more tokens per character.
    return len(text) // 3 + 1


class MinuteBudget:
    def __init__(self, max_texts: int, max_tokens: int,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep):
        # clock and sleep are passed in so tests can use a fake clock and never really wait.
        self.max_texts = max_texts
        self.max_tokens = max_tokens
        self._clock = clock
        self._sleep = sleep
        self._sent: deque[tuple[float, int, int]] = deque()  # (time, texts, tokens), oldest first
        # The web service handles requests on several threads at once; the lock lets one check at a time
        # (like a Java synchronized block).
        self._lock = threading.Lock()

    def _drop_old(self, now: float) -> None:
        while self._sent and now - self._sent[0][0] >= WINDOW_S:
            self._sent.popleft()

    def acquire(self, texts: int, tokens: int, max_wait: float | None = None) -> float:
        """Wait until `texts` and `tokens` fit in the last-minute budget, then record them. Returns seconds waited.

        max_wait: give up with BudgetExceeded instead of waiting longer than this. The loader waits as long as
        needed; a user's question should rather fail fast with a friendly message than hang for a minute.
        """
        with self._lock:
            return self._acquire(texts, tokens, max_wait)

    def _acquire(self, texts: int, tokens: int, max_wait: float | None) -> float:
        # A single batch bigger than the whole budget could never fit; let it through alone rather than wait forever.
        texts_cap, tokens_cap = min(texts, self.max_texts), min(tokens, self.max_tokens)
        waited = 0.0
        while True:
            now = self._clock()
            self._drop_old(now)
            used_texts = sum(s[1] for s in self._sent)
            used_tokens = sum(s[2] for s in self._sent)
            if used_texts + texts_cap <= self.max_texts and used_tokens + tokens_cap <= self.max_tokens:
                self._sent.append((now, texts, tokens))
                return waited
            # Wait until the oldest send leaves the window, then check again.
            pause = WINDOW_S - (now - self._sent[0][0]) + 0.05
            if max_wait is not None and waited + pause > max_wait:
                raise BudgetExceeded(f"per-minute budget used up; would need to wait {waited + pause:.0f}s")
            self._sleep(pause)
            waited += pause
