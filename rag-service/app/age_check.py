"""Compares a user's age group with a scheme's age limits, in code.

Asked to do this itself, the model sometimes told a 41-50 year old farmer that a scheme for ages 18 to 40 "is
available for you". Comparing numbers is easy for code and unreliable for a language model, so the code does it and
the model only passes the result on. The limits are min_age and max_age from the verified scheme files.
"""

import re

_RANGE = re.compile(r"^(\d{1,3})-(\d{1,3})$")  # "41-50"
_OVER = re.compile(r"^(?:over |gt_)(\d{1,3})$")  # "over 70"


def parse_band(band: str | None) -> tuple[int, int] | None:
    """Lowest and highest age in the group: "41-50" -> (41, 50), "over 70" -> (71, 200). None if unreadable."""
    if band and (m := _RANGE.match(band)):
        return int(m[1]), int(m[2])
    if band and (m := _OVER.match(band)):
        return int(m[1]) + 1, 200
    return None


def outside_age_limits(band: str | None, min_age: int | None, max_age: int | None) -> bool:
    """True only if nobody in the group fits. For 18-55 and the group "51-70" it is False: a 52 year old fits."""
    ages = parse_band(band)
    if ages is None:
        return False
    youngest, oldest = ages
    return (max_age is not None and youngest > max_age) or (min_age is not None and oldest < min_age)


def describe_limits(min_age: int | None, max_age: int | None) -> str:
    if min_age is not None and max_age is not None:
        return f"{min_age} to {max_age} years"
    return f"at most {max_age} years" if max_age is not None else f"at least {min_age} years"
