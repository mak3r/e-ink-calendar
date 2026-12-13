"""Coverage for the moon icon fix: waxing phases were drawn lit on the left
(how a waning moon looks from the northern hemisphere), and the full moon was
a plain outlined white disk that read as a missing icon. The lit part is now
yellow and on the correct side.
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
_LIT = color("yellow")
_DARK = color("black")


def _icon_samples(phase: str) -> tuple[tuple, tuple, tuple]:
    """Pixel colors at the icon's left quarter, center, and right quarter on
    its midline."""
    snapshot = WeatherSnapshot(weather=None, sunrise=_WHEN, sunset=_WHEN, moon_phase=phase)
    image = day_view.render([], _WHEN.date(), RESOLUTION, weather=snapshot)
    width, _ = RESOLUTION
    column_right = MARGIN + round((width - 2 * MARGIN) * day_view._COLUMN_FRACTION)
    widget_left = column_right + day_view._WIDGET_GAP
    moon_top = MARGIN + day_view._WIDGET_DAWN_DUSK_H + day_view._WIDGET_V_GAP
    x0 = widget_left + day_view._WIDGET_PAD + day_view._MOON_ICON_OFFSET_X
    y0 = moon_top + (day_view._WIDGET_MOON_H - day_view._ICON_SIZE) // 2
    size = day_view._ICON_SIZE
    mid_y = y0 + size // 2
    px = image.load()
    return px[x0 + size // 8, mid_y], px[x0 + size // 2, mid_y], px[x0 + 7 * size // 8, mid_y]


@pytest.mark.parametrize("phase", ["Waxing Crescent", "First Quarter", "Waxing Gibbous"])
def test_waxing_phases_are_lit_on_the_right(phase):
    left, _, right = _icon_samples(phase)
    assert right == _LIT
    assert left == _DARK


@pytest.mark.parametrize("phase", ["Waning Gibbous", "Last Quarter", "Waning Crescent"])
def test_waning_phases_are_lit_on_the_left(phase):
    left, _, right = _icon_samples(phase)
    assert left == _LIT
    assert right == _DARK


def test_gibbous_lights_the_center_and_crescent_does_not():
    assert _icon_samples("Waxing Gibbous")[1] == _LIT
    assert _icon_samples("Waxing Crescent")[1] == _DARK


def test_full_moon_is_a_filled_lit_disk():
    assert _icon_samples("Full Moon") == (_LIT, _LIT, _LIT)


def test_new_moon_is_a_filled_dark_disk():
    assert _icon_samples("New Moon") == (_DARK, _DARK, _DARK)
