import raylib
from config import *


def color_at(y: int, screen_height: int) -> raylib.Color:
    position = y / screen_height
    if position < 0.5:
        return raylib.ColorLerp(top_color, middle_color, position / 0.5)  # pyright: ignore[reportUnknownMemberType]
    return raylib.ColorLerp(middle_color, bottom_color, (position - 0.5) / 0.5)  # pyright: ignore[reportUnknownMemberType]


def render_visualiser(bars: list[int], screen_height: int, bar_width: int) -> None:
    x = spacing
    for bar in bars:
        bar_height = int((bar / 1000) * screen_height)
        if bar_height <= 0:
            x += bar_width + spacing
            continue

        y = screen_height - bar_height
        middle_y = screen_height // 2

        if y < middle_y:
            raylib.DrawRectangleGradientV(x, y, bar_width, middle_y - y, color_at(y, screen_height), middle_color)  # pyright: ignore[reportUnknownMemberType]
            raylib.DrawRectangleGradientV(x, middle_y, bar_width, screen_height - middle_y, middle_color, bottom_color)  # pyright: ignore[reportUnknownMemberType]
        else:
            raylib.DrawRectangleGradientV(x, y, bar_width, bar_height, color_at(y, screen_height), bottom_color)  # pyright: ignore[reportUnknownMemberType]

        x += bar_width + spacing
