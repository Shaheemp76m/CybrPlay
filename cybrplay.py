from pathlib import Path
import raylib
from raylib import ffi
import menu
import ui_render
import visualiser_render
import player
from config import *
import cava
import tg_source
import mpris

screen_width: int = 1254
screen_height: int = 739


def update_layout(font: raylib.Font, font2: raylib.Font, title: bytes, info: bytes) -> tuple[int, float, float]:
    bar_width = (screen_width - total_spacing) // no_of_bars
    song_width = raylib.MeasureTextEx(font2, title, title_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
    info_width = raylib.MeasureTextEx(font, info, info_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
    song_x = (screen_width - song_width.x) / 2
    info_x = (screen_width - info_width.x) / 2
    return bar_width, song_x, info_x


def update_screen() -> None:
    global screen_width, screen_height
    screen_width = raylib.GetScreenWidth()
    screen_height = raylib.GetScreenHeight()


def renderer() -> None:
    global screen_width, screen_height

    raylib.SetConfigFlags(
        raylib.FLAG_WINDOW_RESIZABLE
        #| raylib.FLAG_WINDOW_TRANSPARENT
        #| raylib.FLAG_VSYNC_HINT
    )
    raylib.InitWindow(700, 480, b"cybrplay")
    raylib.SetAudioStreamBufferSizeDefault(8192)
    raylib.InitAudioDevice()

    regular_font_path = Path("/usr/share/fonts/TTF/JetBrainsMono-Regular.ttf")
    bold_font_path = Path("/usr/share/fonts/TTF/JetBrainsMono-Bold.ttf")

    if regular_font_path.is_file() and bold_font_path.is_file():
        font = raylib.LoadFontEx(str(regular_font_path).encode(), info_font_size, ffi.NULL, 0)
        font2 = raylib.LoadFontEx(str(bold_font_path).encode(), title_font_size, ffi.NULL, 0)
        font3 = raylib.LoadFontEx(str(regular_font_path).encode(), 40, ffi.NULL, 0)
        font4 = raylib.LoadFontEx(str(regular_font_path).encode(), subtitle_font_size, ffi.NULL, 0)
        has_custom_fonts = True
    else:
        font = raylib.GetFontDefault()
        font2 = raylib.GetFontDefault()
        font3 = raylib.GetFontDefault()
        font4 = raylib.GetFontDefault()
        has_custom_fonts = False

    raylib.SetTargetFPS(render_fps)

    visualiser = cava.start()
    mpris.start()
    waiting_for_next = False
    gap_frames = 0

    paused = False
    should_quit = False
    starting: bool = True
    ismenu = False
    cursor = player.selected_genre
    go_to: str = ""
    target_bars: list[int] = [0] * no_of_bars
    bars: list[float] = [0.0] * no_of_bars

    try:
        while not should_quit and not raylib.WindowShouldClose():
            update_screen()
            if starting:
                fading_in, fading_in_frames, title, info, song_x, info_x = player.start_playing(font, font2, screen_width)
                bar_width, song_x, info_x = update_layout(font, font2, title, info)
                mpris.update_state(paused, title, info)
                starting = False

            if not waiting_for_next:
                player.update_playback()
                go_to = "next"
            else:
                if gap_frames >= gap_btw_tracks:
                    if ismenu:
                        menu.render_menu(font3, cursor, screen_width)
                    else:
                        fading_in, fading_in_frames, title, info, song_x, info_x, cursor = player.song_change(
                            go_to, font, font2, cursor, screen_width
                        )
                        paused = False
                        mpris.update_state(paused, title, info)
                        waiting_for_next = False
                        gap_frames = 0
                else:
                    gap_frames += 1

            if ismenu:
                if raylib.IsKeyPressed(raylib.KEY_DOWN):
                    if cursor < (len(player.genre_names) - 1):
                        cursor += 1
                if raylib.IsKeyPressed(raylib.KEY_UP):
                    if cursor > 0:
                        cursor -= 1
                if raylib.IsKeyPressed(raylib.KEY_ENTER):
                    player.change_genre(cursor, 0)
                    player.load_state()
                    ismenu = False
            else:
                if raylib.IsKeyPressed(raylib.KEY_DOWN):
                    player.pause_playback()
                    ismenu = True
                    waiting_for_next = True

                if raylib.IsKeyPressed(raylib.KEY_RIGHT):
                    if player.songs and player.current_song == len(player.songs) - 1:
                        go_to = "nextalbum"
                    else:
                        go_to = "next"
                    waiting_for_next, fading_in = player.next_song()

                if raylib.IsKeyPressed(raylib.KEY_SPACE):
                    paused = player.pause(paused)
                    mpris.update_state(paused, title, info)

                if raylib.IsKeyPressed(raylib.KEY_LEFT):
                    if player.current_song != 0:
                        go_to = "prev"
                    else:
                        go_to = "prevalbum"
                    waiting_for_next, fading_in = player.next_song()

            for cmd in mpris.poll_commands():
                if cmd == "play_pause":
                    paused = player.pause(paused)
                    mpris.update_state(paused, title, info)
                elif cmd == "play" and paused:
                    paused = player.pause(paused)
                    mpris.update_state(paused, title, info)
                elif cmd == "pause" and not paused:
                    paused = player.pause(paused)
                    mpris.update_state(paused, title, info)
                elif cmd == "next" and not ismenu:
                    go_to = "nextalbum" if (player.songs and player.current_song == len(player.songs) - 1) else "next"
                    waiting_for_next, fading_in = player.next_song()
                elif cmd == "previous" and not ismenu:
                    go_to = "prev" if player.current_song != 0 else "prevalbum"
                    waiting_for_next, fading_in = player.next_song()
                elif cmd == "quit":
                    should_quit = True

            target_bars = cava.read_latest_frame(visualiser, target_bars)
            if len(bars) != len(target_bars):
                bars = [float(value) for value in target_bars]
            else:
                alpha = min(1.0, max(0.05, raylib.GetFrameTime() * 28.0))
                for i, target in enumerate(target_bars):
                    bars[i] += (target - bars[i]) * alpha

            raylib.BeginDrawing()
            raylib.ClearBackground((40, 40, 40, 255))  # matches kitty #282828; Hyprland applies 0.95 opacity

            _, waiting_for_next, go_to = player.song_progress(waiting_for_next, go_to)

            if raylib.IsWindowResized():
                bar_width, song_x, info_x = update_layout(font, font2, title, info)

            visualiser_render.render_visualiser(bars, screen_height, bar_width)
            subtitle = player.get_current_subtitle()
            fading_in, fading_in_frames = ui_render.song_and_metadata(
                waiting_for_next, fading_in_frames, fading_in, font, font2, font4, info, title, subtitle, info_x, song_x, gap_frames, screen_width, screen_height
            )
            raylib.EndDrawing()
    finally:
        player.stop_current_music()
        if visualiser is not None:
            cava.stop(visualiser)
        raylib.CloseAudioDevice()
        if has_custom_fonts:
            raylib.UnloadFont(font)  # pyright: ignore[reportUnknownMemberType]
            raylib.UnloadFont(font2)  # pyright: ignore[reportUnknownMemberType]
            raylib.UnloadFont(font3)  # pyright: ignore[reportUnknownMemberType]
            raylib.UnloadFont(font4)  # pyright: ignore[reportUnknownMemberType]
        raylib.CloseWindow()
        mpris.shutdown()
        tg_source.shutdown()
        player.save_state()


def main() -> None:
    renderer()


if __name__ == "__main__":
    main()
