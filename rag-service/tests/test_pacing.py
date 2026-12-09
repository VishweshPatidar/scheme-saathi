"""Tests for MinuteBudget with a fake clock, so nothing really waits."""

from app.pacing import MinuteBudget, estimate_tokens


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.waits: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


def make(max_texts=80, max_tokens=24000):
    clock = FakeClock()
    return MinuteBudget(max_texts, max_tokens, clock=clock, sleep=clock.sleep), clock


def test_no_wait_while_under_budget():
    budget, clock = make()

    for _ in range(4):
        assert budget.acquire(20, 1000) == 0  # 4 x 20 = 80 texts: exactly the budget

    assert clock.waits == []


def test_waits_when_texts_would_go_over():
    budget, clock = make()
    for _ in range(4):
        budget.acquire(20, 1000)
        clock.now += 1  # sent at t=0, 1, 2, 3

    waited = budget.acquire(20, 1000)  # at t=4 this would be 100 texts in one minute

    assert 55 < waited < 57  # waits until the t=0 send is a minute old
    assert clock.now >= 60


def test_waits_when_tokens_would_go_over():
    budget, clock = make(max_tokens=24000)
    budget.acquire(5, 20000)

    waited = budget.acquire(5, 5000)

    assert waited > 59


def test_old_sends_drop_out_of_the_window():
    budget, clock = make()
    budget.acquire(80, 1000)
    clock.now = 61

    assert budget.acquire(80, 1000) == 0


def test_batch_bigger_than_budget_goes_alone_instead_of_waiting_forever():
    budget, clock = make(max_texts=10)

    assert budget.acquire(50, 1) == 0  # empty window: allowed through
    assert budget.acquire(1, 1) > 59  # but the next one waits a full minute


def test_estimate_tokens_is_on_the_safe_side():
    assert estimate_tokens("x" * 300) == 101  # about 3 characters per token


def test_max_wait_gives_up_instead_of_waiting_long():
    import pytest

    from app.pacing import BudgetExceeded

    budget, clock = make(max_texts=1)
    budget.acquire(1, 1)

    with pytest.raises(BudgetExceeded):
        budget.acquire(1, 1, max_wait=5)
    assert clock.waits == []  # gave up at once, did not sleep
