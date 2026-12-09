"""Tests for the hit-rate scoring maths. Made-up rows, no service needed."""

import pytest

from hit_rate import Row, best_threshold, gate_passes, rank_of_expected, score


def row(expected, ranked, lang="en", qtype="lookup", rid="g001"):
    return Row(rid, lang, qtype, "question", expected, ranked)


def test_rank_of_expected():
    r = row(["b"], [("a", 0.8), ("b", 0.7), ("c", 0.6)])

    assert rank_of_expected(r, threshold=0.5, k=5) == 2
    assert rank_of_expected(r, threshold=0.5, k=1) is None  # not first
    assert rank_of_expected(r, threshold=0.9, k=5) is None  # best score 0.8 < 0.9: nothing returned


def test_any_expected_scheme_counts_for_discovery_questions():
    r = row(["x", "c"], [("a", 0.8), ("b", 0.7), ("c", 0.6)])

    assert rank_of_expected(r, 0.5, 5) == 3


def test_score_hit_rates_and_mrr():
    rows = [row(["a"], [("a", 0.9)]),               # rank 1
            row(["b"], [("a", 0.9), ("b", 0.8)]),   # rank 2
            row(["z"], [("a", 0.9)]),               # missed
            row([], [("a", 0.40)], qtype="no_answer")]

    s = score(rows, threshold=0.5, k=5)

    assert s.questions == 3
    assert s.hit1 == pytest.approx(1 / 3)
    assert s.hitk == pytest.approx(2 / 3)
    assert s.mrr == pytest.approx((1 + 0.5) / 3)
    assert (s.no_match_ok, s.no_match_total) == (1, 1)  # 0.40 is below 0.5, so nothing returned


def test_best_threshold_is_the_highest_that_keeps_hits():
    rows = [row(["a"], [("a", 0.70)], lang="hi"), row(["b"], [("b", 0.65)], lang="en"),
            row([], [("a", 0.55)], qtype="no_answer")]

    assert best_threshold(rows, k=5) == 0.65
    assert gate_passes(rows, 0.65, 5)
    assert not gate_passes(rows, 0.5, 5)  # the off-topic question would get schemes back
