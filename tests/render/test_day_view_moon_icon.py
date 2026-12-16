"""Coverage for the moon icon fixes: waxing phases were drawn lit on the
left (how a waning moon looks from the northern hemisphere), and the full
moon was a plain outlined white disk that read as a missing icon. The icon
is now white and gray: a white lit side with light-gray maria, a darker-gray
unlit side, both grays dithered from palette black and white.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from eink_calendar.render import day_view
from eink_calendar.render.layout_common import MARGIN
from eink_calendar.render.palette import color
from eink_calendar.weather_source.models import WeatherSnapshot

RESOLUTION = (800, 480)
_WHEN = datetime(2026, 11, 24, tzinfo=timezone.utc)
_WINDOW = 4  # px; a multiple of the 2x2 dither cell
_PHASES = [
    "New Moon",
    "Waxing Crescent",
    "First Quarter",
    "Waxing Gibbous",
    "Full Moon",
    "Waning Gibbous",
    "Last Quarter",
    "Waning Crescent",
]


def _render(phase: str):
    snapshot = WeatherSnapshot(weather=None, sunrise=_WHEN, sunset=_WHEN, moon_phase=phase)
    image = day_view.render([], _WHEN.date(), RESOLUTION, weather=snapshot)
    width, _ = RESOLUTION
    column_right = MARGIN + round((width - 2 * MARGIN) * day_view._COLUMN_FRACTION)
    widget_left = column_right + day_view._WIDGET_GAP
    moon_top = MARGIN + day_view._WIDGET_DAWN_DUSK_H + day_view._WIDGET_V_GAP
    x0 = widget_left + day_view._WIDGET_PAD + day_view._MOON_ICON_OFFSET_X
    y0 = moon_top + (day_view._WIDGET_MOON_H - day_view._ICON_SIZE) // 2
    return image, x0, y0


def _ink(image, cx: int, cy: int) -> float:
    """Fraction of black pixels in a small window centered on (cx, cy)."""
    px = image.load()
    half = _WINDOW // 2
    cells = [
        px[x, y]
        for x in range(cx - half, cx + half)
        for y in range(cy - half, cy + half)
    ]
    return sum(c == color("black") for c in cells) / len(cells)


def _left_right(phase: str) -> tuple[float, float]:
    image, x0, y0 = _render(phase)
    size = day_view._ICON_SIZE
    mid_y = y0 + size // 2
    return _ink(image, x0 + size // 6, mid_y), _ink(image, x0 + 5 * size // 6, mid_y)


@pytest.mark.parametrize("phase", ["Waxing Crescent", "First Quarter", "Waxing Gibbous"])
def test_waxing_phases_are_lit_on_the_right(phase):
    left, right = _left_right(phase)
    assert right == 0.0, "lit side should be white"
    assert left == 0.5, "unlit side should be the 50% gray dither"


@pytest.mark.parametrize("phase", ["Waning Gibbous", "Last Quarter", "Waning Crescent"])
def test_waning_phases_are_lit_on_the_left(phase):
    left, right = _left_right(phase)
    assert left == 0.0
    assert right == 0.5


def test_full_moon_is_white_with_gray_maria_not_an_empty_circle():
    image, x0, y0 = _render("Full Moon")
    size = day_view._ICON_SIZE
    assert _left_right("Full Moon") == (0.0, 0.0)
    cx, cy, _, _ = day_view._MOON_MARIA[0]
    assert _ink(image, x0 + round(cx * size), y0 + round(cy * size)) == 0.25


def test_new_moon_is_a_gray_disk():
    assert _left_right("New Moon") == (0.5, 0.5)


@pytest.mark.parametrize("phase", _PHASES)
def test_moon_icon_uses_only_black_and_white(phase):
    image, x0, y0 = _render(phase)
    size = day_view._ICON_SIZE
    px = image.load()
    allowed = {color("black"), color("white")}
    assert {
        px[x, y] for x in range(x0, x0 + size + 1) for y in range(y0, y0 + size + 1)
    } <= allowed
