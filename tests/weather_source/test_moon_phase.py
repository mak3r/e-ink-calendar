"""Coverage for the moon phase fix: the device showed "Waxing Gibbous" on the
day of the 2026-11-24 full moon and "Full Moon" a day late, because astral's
phase value was bucketed into ranges that began at, rather than straddled,
each principal phase.

Reference instants were computed independently with PyEphem (not a
project dependency).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from itertools import pairwise

import pytest

from eink_calendar.weather_source.moon_phase import (
    moon_phase_name,
    principal_phase_time,
)

_NY = "America/New_York"


@pytest.mark.parametrize(
    ("k", "expected_utc"),
    [
        (332.5, datetime(2026, 11, 24, 14, 53, tzinfo=timezone.utc)),  # full
        (330.0, datetime(2026, 9, 11, 3, 26, tzinfo=timezone.utc)),  # new
        (334.25, datetime(2027, 1, 15, 20, 34, tzinfo=timezone.utc)),  # first quarter
        (332.75, datetime(2026, 12, 1, 6, 8, tzinfo=timezone.utc)),  # last quarter
    ],
)
def test_principal_phase_time_is_within_minutes_of_the_published_instant(k, expected_utc):
    assert abs(principal_phase_time(k) - expected_utc) < timedelta(minutes=5)


def test_full_moon_day_is_labelled_full_moon_not_the_day_after():
    assert moon_phase_name(date(2026, 11, 23), _NY) == "Waxing Gibbous"
    assert moon_phase_name(date(2026, 11, 24), _NY) == "Full Moon"
    assert moon_phase_name(date(2026, 11, 25), _NY) == "Waning Gibbous"


def test_principal_phase_uses_the_local_date():
    """The 2026-09-11 03:27 UTC new moon is Sep 10 in New York but Sep 11
    in London."""
    assert moon_phase_name(date(2026, 9, 10), _NY) == "New Moon"
    assert moon_phase_name(date(2026, 9, 11), _NY) == "Waxing Crescent"
    assert moon_phase_name(date(2026, 9, 10), "Europe/London") == "Waning Crescent"
    assert moon_phase_name(date(2026, 9, 11), "Europe/London") == "New Moon"


def test_each_principal_phase_gets_exactly_one_day_per_lunation():
    """2026 has 13 full moons and 12 new moons; every one must land on
    exactly one day, never zero (a gap) or two (a smear)."""
    day = date(2026, 1, 1)
    names = []
    while day.year == 2026:
        names.append(moon_phase_name(day, _NY))
        day += timedelta(days=1)

    assert names.count("Full Moon") == 13
    assert names.count("New Moon") == 12
    for principal in ("New Moon", "First Quarter", "Full Moon", "Last Quarter"):
        for prev, cur in pairwise(names):
            assert not (prev == cur == principal), f"{principal} on two days in a row"
