import raylib
from config import *


def draw_song_ui(
    color: tuple[int, int, int, int],
    font: raylib.Font,
    font2: raylib.Font,
    info: bytes,
    title: bytes,
    info_x: float,
    song_x: float,
) -> None:
    raylib.DrawTextEx(font, info, (info_x, info_y), info_font_size, 1, color)  # pyright: ignore[reportUnknownMemberType]
    raylib.DrawTextEx(font2, title, (song_x, title_y), title_font_size, 1, color)  # pyright: ignore[reportUnknownMemberType]


def song_and_metadata(
    waiting_for_next: bool,
    fading_in_frames: int,
    fading_in: bool,
    font: raylib.Font,
    font2: raylib.Font,
    info: bytes,
    title: bytes,
    info_x: float,
    song_x: float,
    gap_frames: int,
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
    draw_song_ui(color, font, font2, info, title, info_x, song_x)
    return fading_in, fading_in_frames
