"""One time budget for a whole question, shared by every step (search, retries, the answer model).

Without it each step has its own timeout, and the worst case is their sum (it was about 2 minutes), while the
backend stops waiting much earlier. Then the user sees "unavailable", but this service keeps working and spends
free quota on an answer nobody reads.

Java comparison: a gRPC Deadline. It is created once, passed down, and everyone asks it "how much time is left?".
"""

import time
from typing import Callable


class Deadline:
    def __init__(self, seconds: float, clock: Callable[[], float] = time.monotonic):
        # clock: tests pass a fake one. monotonic() never jumps, unlike the wall clock.
        self._clock = clock
        self._end = clock() + seconds

    def remaining(self) -> float:
        """Seconds left; negative once the time is over."""
        return self._end - self._clock()
