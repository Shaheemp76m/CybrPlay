import raylib
import json
from pathlib import Path
import library
from config import *
from mutagen.flac import FLAC

music = None
audio = None

def stop_current_music() -> None:
    global music
    if "music" in globals() and music is not None:
        try:
            raylib.StopMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
        except Exception:
            pass
        music = None

def start_playing(font: raylib.Font, font2: raylib.Font, screen_width: int):
    global music, audio, current_song

    if not songs or current_song >= len(songs):
        title = b"No FLAC songs found"
        info = b"Add .flac files to Music folder"
        song_width = raylib.MeasureTextEx(font2, title, title_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
        info_width = raylib.MeasureTextEx(font, info, info_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
        song_x = (screen_width - song_width.x) / 2
        info_x = (screen_width - info_width.x) / 2
        return False, 0, title, info, song_x, info_x

    stop_current_music()
    try:
        audio = FLAC(songs[current_song])
        title_text = audio.get("title", [Path(songs[current_song]).stem])[0]
        album_text = audio.get("album", ["Unknown Album"])[0]
        artist_text = audio.get("artist", ["Unknown Artist"])[0]
    except Exception:
        audio = None
        title_text = Path(songs[current_song]).stem
        album_text = "Unknown Album"
        artist_text = "Unknown Artist"

    music = raylib.LoadMusicStream(songs[current_song].encode())
    raylib.PlayMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
    fading_in = True
    fading_in_frames = 0
    title: bytes = title_text.encode()
    info: bytes = f"{album_text} - {artist_text}".encode()
    song_width = raylib.MeasureTextEx(font2, title, title_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
    info_width = raylib.MeasureTextEx(font, info, info_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
    song_x = (screen_width - song_width.x) / 2
    info_x = (screen_width - info_width.x) / 2
    return fading_in, fading_in_frames, title, info, song_x, info_x

def song_change(go_to: str, font: raylib.Font, font2: raylib.Font, cursor: int, screen_width: int):
    global music, audio, current_song, selected_genre

    if not songs:
        fading_in, fading_in_frames, title, info, song_x, info_x = start_playing(font, font2, screen_width)
        return fading_in, fading_in_frames, title, info, song_x, info_x, cursor

    if go_to == "next":
        if current_song < len(songs) - 1:
            current_song += 1
        else:
            current_song = 0
            change_genre(cursor, 0)
            load_state()

    elif go_to == "prev":
        if current_song != 0:
            current_song -= 1

    elif go_to == "nextalbum":
        current_song = 0
        if genre_names:
            selected_genre = (selected_genre + 1) % len(genre_names)
            cursor = selected_genre
            change_genre(cursor, 0)
            load_state()

    elif go_to == "prevalbum":
        if genre_names:
            selected_genre = (selected_genre - 1) % len(genre_names)
            cursor = selected_genre
            change_genre(cursor, 0)
            load_state()
            current_song = len(songs) - 1 if songs else 0

    if not songs or current_song >= len(songs):
        fading_in, fading_in_frames, title, info, song_x, info_x = start_playing(font, font2, screen_width)
        return fading_in, fading_in_frames, title, info, song_x, info_x, cursor

    stop_current_music()
    try:
        audio = FLAC(songs[current_song])
        title_text = audio.get("title", [Path(songs[current_song]).stem])[0]
        album_text = audio.get("album", ["Unknown Album"])[0]
        artist_text = audio.get("artist", ["Unknown Artist"])[0]
    except Exception:
        audio = None
        title_text = Path(songs[current_song]).stem
        album_text = "Unknown Album"
        artist_text = "Unknown Artist"

    music = raylib.LoadMusicStream(songs[current_song].encode())
    raylib.PlayMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
    fading_in = True
    fading_in_frames = 0
    title = title_text.encode()
    info = f"{album_text} - {artist_text}".encode()
    song_width = raylib.MeasureTextEx(font2, title, title_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
    info_width = raylib.MeasureTextEx(font, info, info_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
    song_x = (screen_width - song_width.x) / 2
    info_x = (screen_width - info_width.x) / 2
    return fading_in, fading_in_frames, title, info, song_x, info_x, cursor

def pause(paused: bool) -> bool:
    global music
    if "music" not in globals() or music is None:
        return paused
    if paused:
        raylib.ResumeMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
        paused = False
    else:
        raylib.PauseMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
        paused = True
    return paused

def next_song():
    global music
    if "music" in globals() and music is not None:
        raylib.PauseMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
    waiting_for_next = True
    fading_in = True
    return waiting_for_next, fading_in

def song_progress(waiting_for_next: bool, go_to: str):
    global current_song, music
    if "music" not in globals() or music is None or not songs:
        return 0.0, waiting_for_next, go_to

    time_length = raylib.GetMusicTimeLength(music)  # pyright: ignore[reportUnknownMemberType]
    time_played = raylib.GetMusicTimePlayed(music)  # pyright: ignore[reportUnknownMemberType]

    if int(time_length) > 0 and int(time_length) <= int(time_played):
        progress = 1.0
        raylib.PauseMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
        waiting_for_next = True
        if current_song == len(songs) - 1:
            go_to = "nextalbum"
        else:
            go_to = "next"
    elif time_length > 0:
        progress = time_played / time_length
    else:
        progress = 0.0
    return progress, waiting_for_next, go_to

def change_genre(selected_genre_idx: int, current_song_idx: int):
    global selected_genre, current_song
    selected_genre = selected_genre_idx
    current_song = current_song_idx
    save_state()

def load_state():
    global current_song, selected_genre, songs, genre_names, genres
    state = {"current_song": 0, "selected_genre": 0}
    state_file = Path("state.json")
    if state_file.is_file():
        try:
            with open(state_file, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    state.update(loaded)
        except Exception:
            pass

    genre_names = list(genres.keys())
    if not genre_names:
        songs = []
        current_song = 0
        selected_genre = 0
        return songs, current_song, selected_genre, genre_names

    selected_genre = state.get("selected_genre", 0)
    if selected_genre < 0 or selected_genre >= len(genre_names):
        selected_genre = 0

    songs = genres[genre_names[selected_genre]]
    current_song = state.get("current_song", 0)
    if current_song < 0 or current_song >= len(songs):
        current_song = 0

    return songs, current_song, selected_genre, genre_names

def save_state():
    state = {
        "current_song": current_song,
        "selected_genre": selected_genre,
    }
    try:
        with open("state.json", "w", encoding="utf-8") as f:
            json.dump(state, f, indent=4)
    except Exception:
        pass

current_song: int = 0
songs: list[str] = []
selected_genre: int = 0
genre_names: list[str] = []
genres = library.scan_music()
songs, current_song, selected_genre, genre_names = load_state()

