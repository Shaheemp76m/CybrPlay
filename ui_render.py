import raylib
from config import *


def draw_song_ui(
    color: tuple[int, int, int, int],
    subtitle_color: tuple[int, int, int, int],
    font: raylib.Font,
    font2: raylib.Font,
    subtitle_font: raylib.Font,
    info: bytes,
    title: bytes,
    subtitle: bytes,
    info_x: float,
    song_x: float,
    screen_width: int,
    screen_height: int,
) -> None:
    raylib.DrawTextEx(font, info, (info_x, info_y), info_font_size, 1, color)  # pyright: ignore[reportUnknownMemberType]
    raylib.DrawTextEx(font2, title, (song_x, title_y), title_font_size, 1, color)  # pyright: ignore[reportUnknownMemberType]
    if subtitle:
        sub_size = raylib.MeasureTextEx(subtitle_font, subtitle, subtitle_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
        sub_x = (screen_width - sub_size.x) / 2
        sub_y = (screen_height - sub_size.y) / 2
        raylib.DrawTextEx(subtitle_font, subtitle, (sub_x, sub_y), subtitle_font_size, 1, subtitle_color)  # pyright: ignore[reportUnknownMemberType]


def song_and_metadata(
    waiting_for_next: bool,
    fading_in_frames: int,
    fading_in: bool,
    font: raylib.Font,
    font2: raylib.Font,
    subtitle_font: raylib.Font,
    info: bytes,
    title: bytes,
    subtitle: bytes,
    info_x: float,
    song_x: float,
    gap_frames: int,
    screen_width: int,
    screen_height: int,
) -> tuple[bool, int]:
    if waiting_for_next:
        alpha = 255 - (gap_frames * 255 // gap_btw_tracks)
    elif fading_in:
        alpha = fading_in_frames * 255 // 30
        fading_in_frames += 1
        if alpha == 255:
            fading_in = False
            fading_in_frames = 0
    else:
        alpha = 255
    color = (
        ui_color[0],
        ui_color[1],
        ui_color[2],
        alpha,
    )
    subtitle_color = (
        top_color[0],
        top_color[1],
        top_color[2],
        alpha,
    )
    draw_song_ui(color, subtitle_color, font, font2, subtitle_font, info, title, subtitle, info_x, song_x, screen_width, screen_height)
    return fading_in, fading_in_frames
