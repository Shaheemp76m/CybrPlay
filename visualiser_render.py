from collections.abc import Sequence
import raylib
from config import *

type ColorTuple = tuple[int, int, int, int]

_cached_height: int = 0
_gradient_cache: list[ColorTuple] = []


def _lerp_color(c1: ColorTuple, c2: ColorTuple, t: float) -> ColorTuple:
    """Linearly interpolate between two RGBA color tuples."""
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
        int(c1[3] + (c2[3] - c1[3]) * t),
    )


def _compute_color(y: int, screen_height: int) -> ColorTuple:
    position = y / screen_height
    if position < 0.5:
        return _lerp_color(top_color, middle_color, position / 0.5)
    return _lerp_color(middle_color, bottom_color, (position - 0.5) / 0.5)


def color_at(y: int, screen_height: int) -> ColorTuple:
    """Return the cached gradient color for vertical position y."""
    global _cached_height, _gradient_cache
    if screen_height <= 0:
        return bottom_color
    if screen_height != _cached_height:
        _gradient_cache = [_compute_color(row, screen_height) for row in range(screen_height)]
        _cached_height = screen_height
    if 0 <= y < screen_height:
        return _gradient_cache[y]
    return _compute_color(y, screen_height)


def render_visualiser(bars: Sequence[float], screen_height: int, bar_width: int) -> None:
    x = spacing
    middle_y = screen_height // 2
    for bar in bars:
        bar_height = int((bar / 1000) * screen_height)
        if bar_height <= 0:
            x += bar_width + spacing
            continue

        y = screen_height - bar_height

        if y < middle_y:
            raylib.DrawRectangleGradientV(x, y, bar_width, middle_y - y, color_at(y, screen_height), middle_color)  # pyright: ignore[reportUnknownMemberType]
            raylib.DrawRectangleGradientV(x, middle_y, bar_width, screen_height - middle_y, middle_color, bottom_color)  # pyright: ignore[reportUnknownMemberType]
        else:
            raylib.DrawRectangleGradientV(x, y, bar_width, bar_height, color_at(y, screen_height), bottom_color)  # pyright: ignore[reportUnknownMemberType]

        x += bar_width + spacing
