"""Moon phase name for a local calendar date.

The four principal phases (new, first quarter, full, last quarter) are
instants, not days. This module finds the instant of each one with Jean
Meeus's algorithm (*Astronomical Algorithms*, 2nd ed., chapter 49; accurate
to a few minutes) and names a date after a principal phase only when that
instant falls within the date's local midnight-to-midnight window. Every
other date is named after the intermediate phase it sits in (waxing
crescent, waxing gibbous, waning gibbous, waning crescent).

This replaces bucketing astral's ``moon.phase()`` value into fixed ranges,
which put "Full Moon" on the day *after* the real full moon in November 2026
(astral's 0-28 scale reads 14.0 at the instant of full moon, but the
"Full Moon" range started at 14.0 rather than straddling it) and, being
evaluated at 00:00 UTC, could pick the wrong local day regardless.

Pure standard library, deterministic, no network.
"""

from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

__all__ = ["PRINCIPAL_PHASES", "moon_phase_name", "principal_phase_time"]

# Quarter offsets within a lunation, in Meeus's k units, with their names
# and the intermediate phase that follows each one.
PRINCIPAL_PHASES = (
    (0.0, "New Moon", "Waxing Crescent"),
    (0.25, "First Quarter", "Waxing Gibbous"),
    (0.5, "Full Moon", "Waning Gibbous"),
    (0.75, "Last Quarter", "Waning Crescent"),
)

_SYNODIC_MONTH = 29.530588861
_JD_UNIX_EPOCH = 2440587.5


def moon_phase_name(when: date, tz_name: str) -> str:
    """The phase name to show for local date ``when`` in ``tz_name``."""
    tz = ZoneInfo(tz_name)
    day_start = datetime.combine(when, time.min, tzinfo=tz)
    day_end = datetime.combine(when + timedelta(days=1), time.min, tzinfo=tz)

    # Walk the principal phases from a little over a lunation before the day
    # to just after it, keeping the latest one that started before day_end.
    k0 = math.floor(_approx_k(day_start)) - 1
    latest: tuple[datetime, str, str] | None = None
    for lunation in range(k0, k0 + 3):
        for offset, name, following in PRINCIPAL_PHASES:
            instant = principal_phase_time(lunation + offset)
            if instant < day_end and (latest is None or instant > latest[0]):
                latest = (instant, name, following)

    if latest is None:  # unreachable: k0 starts over a lunation before the day
        raise RuntimeError(f"no principal moon phase found before {day_end}")
    instant, name, following = latest
    return name if instant >= day_start else following


def principal_phase_time(k: float) -> datetime:
    """UTC instant of the principal phase ``k`` (Meeus ch. 49).

    ``k`` is an integer for a new moon, +0.25 for first quarter, +0.5 for
    full, +0.75 for last quarter; k=0 is the new moon of 2000-01-06. The
    result is in Terrestrial Time, which differs from UTC by about a minute
    — far below the day-level resolution this is used at.
    """
    t = k / 1236.85
    jde = (
        2451550.09766
        + _SYNODIC_MONTH * k
        + 0.00015437 * t**2
        - 0.000000150 * t**3
        + 0.00000000073 * t**4
    )
    e = 1 - 0.002516 * t - 0.0000074 * t**2
    m = math.radians(2.5534 + 29.10535670 * k - 0.0000014 * t**2 - 0.00000011 * t**3)
    mp = math.radians(
        201.5643
        + 385.81693528 * k
        + 0.0107582 * t**2
        + 0.00001238 * t**3
        - 0.000000058 * t**4
    )
    f = math.radians(
        160.7108
        + 390.67050284 * k
        - 0.0016118 * t**2
        - 0.00000227 * t**3
        + 0.000000011 * t**4
    )
    om = math.radians(124.7746 - 1.56375588 * k + 0.0020672 * t**2 + 0.00000215 * t**3)
    sin = math.sin

    fraction = round((k % 1) * 4) % 4  # 0 new, 1 first quarter, 2 full, 3 last
    if fraction in (0, 2):
        if fraction == 0:
            c = (-0.40720, 0.17241, 0.01608, 0.01039, 0.00739, -0.00514, 0.00208)
        else:
            c = (-0.40614, 0.17302, 0.01614, 0.01043, 0.00734, -0.00515, 0.00209)
        corr = (
            c[0] * sin(mp)
            + c[1] * e * sin(m)
            + c[2] * sin(2 * mp)
            + c[3] * sin(2 * f)
            + c[4] * e * sin(mp - m)
            + c[5] * e * sin(mp + m)
            + c[6] * e * e * sin(2 * m)
            - 0.00111 * sin(mp - 2 * f)
            - 0.00057 * sin(mp + 2 * f)
            + 0.00056 * e * sin(2 * mp + m)
            - 0.00042 * sin(3 * mp)
            + 0.00042 * e * sin(m + 2 * f)
            + 0.00038 * e * sin(m - 2 * f)
            - 0.00024 * e * sin(2 * mp - m)
            - 0.00017 * sin(om)
            - 0.00007 * sin(mp + 2 * m)
            + 0.00004 * sin(2 * mp - 2 * f)
            + 0.00004 * sin(3 * m)
            + 0.00003 * sin(mp + m - 2 * f)
            + 0.00003 * sin(2 * mp + 2 * f)
            - 0.00003 * sin(mp + m + 2 * f)
            + 0.00003 * sin(mp - m + 2 * f)
            - 0.00002 * sin(mp - m - 2 * f)
            - 0.00002 * sin(3 * mp + m)
            + 0.00002 * sin(4 * mp)
        )
    else:
        corr = (
            -0.62801 * sin(mp)
            + 0.17172 * e * sin(m)
            - 0.01183 * e * sin(mp + m)
            + 0.00862 * sin(2 * mp)
            + 0.00804 * sin(2 * f)
            + 0.00454 * e * sin(mp - m)
            + 0.00204 * e * e * sin(2 * m)
            - 0.00180 * sin(mp - 2 * f)
            - 0.00070 * sin(mp + 2 * f)
            - 0.00040 * sin(3 * mp)
            - 0.00034 * e * sin(2 * mp - m)
            + 0.00032 * e * sin(m + 2 * f)
            + 0.00032 * e * sin(m - 2 * f)
            - 0.00028 * e * e * sin(mp + 2 * m)
            + 0.00027 * e * sin(2 * mp + m)
            - 0.00017 * sin(om)
            - 0.00005 * sin(mp - m - 2 * f)
            + 0.00004 * sin(2 * mp + 2 * f)
            - 0.00004 * sin(mp + m + 2 * f)
            + 0.00004 * sin(mp - 2 * m)
            + 0.00003 * sin(mp + m - 2 * f)
            + 0.00003 * sin(3 * m)
            + 0.00002 * sin(2 * mp - 2 * f)
            + 0.00002 * sin(mp - m + 2 * f)
            - 0.00002 * sin(3 * mp + m)
        )
        w = (
            0.00306
            - 0.00038 * e * math.cos(m)
            + 0.00026 * math.cos(mp)
            - 0.00002 * math.cos(mp - m)
            + 0.00002 * math.cos(mp + m)
            + 0.00002 * math.cos(2 * f)
        )
        corr += w if fraction == 1 else -w

    jd = jde + corr
    return datetime.fromtimestamp((jd - _JD_UNIX_EPOCH) * 86400, tz=timezone.utc)


def _approx_k(when: datetime) -> float:
    """Lunations since the k=0 new moon (2000-01-06), as a float."""
    jd = when.timestamp() / 86400 + _JD_UNIX_EPOCH
    return (jd - 2451550.09766) / _SYNODIC_MONTH
