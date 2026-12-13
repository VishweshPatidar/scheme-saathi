"""Tests for comparing an age group with a scheme's age limits. The numbers are examples, not scheme data."""

import pytest

from app.age_check import describe_limits, outside_age_limits, parse_band


@pytest.mark.parametrize(("band", "expected"), [
    ("18-40", (18, 40)), ("over 70", (71, 200)), ("gt_50", (51, 200)), ("young", None), ("", None), (None, None),
])
def test_parse_band(band, expected):
    assert parse_band(band) == expected


@pytest.mark.parametrize(("band", "min_age", "max_age", "outside"), [
    ("41-50", 18, 40, True),
    ("18-40", 18, 40, False),
    ("41-50", 18, 50, False),
    ("51-70", 18, 50, True),
    ("51-70", 18, 55, False),  # part of the group fits, so don't rule everyone out
    ("over 70", 18, 70, True),
    ("over 70", 18, None, False),
    ("18-40", 60, None, True),
    ("41-50", None, None, False),  # no age rule in the data
    ("unknown", 18, 40, False),
    (None, 18, 40, False),
])
def test_outside_age_limits(band, min_age, max_age, outside):
    assert outside_age_limits(band, min_age, max_age) is outside


def test_describe_limits():
    assert describe_limits(18, 40) == "18 to 40 years"
    assert describe_limits(18, None) == "at least 18 years"
    assert describe_limits(None, 50) == "at most 50 years"
