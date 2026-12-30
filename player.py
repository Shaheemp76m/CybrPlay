import raylib
from raylib import ffi
import json
from pathlib import Path
import mutagen
import library
import lyrics
import tg_source
from config import *

music = None
audio = None
audio_stream = None
tg_stream = None
stream_frames_played: int = 0
stream_duration: float = 0.0
is_paused: bool = False
current_lyrics: list[tuple[float, str]] = []
_cached_lyric_str: str = ""
_cached_lyric_bytes: bytes = b""

def stop_current_music() -> None:
    global music, audio_stream, tg_stream, stream_frames_played, stream_duration, is_paused
    if "music" in globals() and music is not None:
        try:
            raylib.StopMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
        except Exception:
            pass
        music = None
    if audio_stream is not None:
        try:
            raylib.StopAudioStream(audio_stream)  # pyright: ignore[reportUnknownMemberType]
            raylib.UnloadAudioStream(audio_stream)  # pyright: ignore[reportUnknownMemberType]
        except Exception:
            pass
        audio_stream = None
    if tg_stream is not None:
        try:
            tg_stream.stop()
        except Exception:
            pass
        tg_stream = None
    stream_frames_played = 0
    stream_duration = 0.0
    is_paused = False
    global current_lyrics, _cached_lyric_str, _cached_lyric_bytes
    current_lyrics = []
    _cached_lyric_str = ""
    _cached_lyric_bytes = b""

def _load_track(track_id: str) -> tuple[bytes, bytes]:
    """Resolve metadata and start streaming a local or Telegram track."""
    global music, audio, audio_stream, tg_stream, stream_frames_played, stream_duration, is_paused
    global current_lyrics, _cached_lyric_str, _cached_lyric_bytes

    is_paused = False
    current_lyrics = []
    _cached_lyric_str = ""
    _cached_lyric_bytes = b""
    if track_id.startswith("tg:"):
        meta = tg_source.get_track_metadata(track_id)
        title_text = meta["title"]
        album_text = meta["album"]
        artist_text = meta["artist"]
        cached_path = tg_source.get_cached_path(track_id)
        next_prefetch = None
        if songs and len(songs) > 1:
            next_id = songs[(current_song + 1) % len(songs)]
            if not tg_source.get_cached_path(next_id):
                next_prefetch = next_id
        if cached_path:
            current_lyrics = lyrics.extract_from_file(cached_path)
            music = raylib.LoadMusicStream(cached_path.encode())
            raylib.PlayMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
            if next_prefetch:
                tg_source.prefetch_track(next_prefetch)
        else:
            stream_frames_played = 0
            stream_duration = float(meta.get("duration", 0) or 0)
            on_done = (lambda nid=next_prefetch: tg_source.prefetch_track(nid)) if next_prefetch else None
            tg_stream = tg_source.TelegramAudioStream(track_id, on_download_complete=on_done)
            audio_stream = raylib.LoadAudioStream(44100, 16, 2)
            raylib.PlayAudioStream(audio_stream)
        return title_text.encode(), f"{album_text} - {artist_text}".encode()
    else:
        local_path = track_id
        try:
            audio = mutagen.File(local_path, easy=True)
            current_lyrics = lyrics.extract_from_audio(audio)
            title_text = str(audio.get("title", [Path(local_path).stem])[0]) if audio else Path(local_path).stem
            album_text = str(audio.get("album", ["Unknown Album"])[0]) if audio else "Unknown Album"
            artist_text = str(audio.get("artist", ["Unknown Artist"])[0]) if audio else "Unknown Artist"
        except Exception:
            audio = None
            title_text = Path(local_path).stem
            album_text = "Unknown Album"
            artist_text = "Unknown Artist"

    music = raylib.LoadMusicStream(local_path.encode())
    raylib.PlayMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
    return title_text.encode(), f"{album_text} - {artist_text}".encode()


def update_playback() -> None:
    """Pump the active music stream or live Telegram PCM stream."""
    global stream_frames_played, current_lyrics
    if music is not None:
        raylib.UpdateMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
    elif audio_stream is not None and tg_stream is not None:
        if not current_lyrics and tg_stream.lyrics:
            current_lyrics = tg_stream.lyrics
        if not is_paused:
            while raylib.IsAudioStreamProcessed(audio_stream):
                chunk = tg_stream.read_chunk()
                if not chunk:
                    break
                frames = len(chunk) // 4
                raylib.UpdateAudioStream(audio_stream, ffi.from_buffer(chunk), frames)
                stream_frames_played += frames


def get_current_subtitle() -> bytes:
    """Return the active synced lyric line encoded as UTF-8 bytes."""
    global _cached_lyric_str, _cached_lyric_bytes
    if not current_lyrics:
        return b""
    if audio_stream is not None and tg_stream is not None:
        played_sec = stream_frames_played / 44100.0
    elif music is not None:
        played_sec = float(raylib.GetMusicTimePlayed(music))  # pyright: ignore[reportUnknownMemberType]
    else:
        return b""

    line = lyrics.current_line(current_lyrics, played_sec)
    if line != _cached_lyric_str:
        _cached_lyric_str = line
        _cached_lyric_bytes = line.encode("utf-8", errors="replace") if line else b""
    return _cached_lyric_bytes


def pause_playback() -> None:
    """Pause whichever playback stream is currently active."""
    global is_paused
    if music is not None:
        raylib.PauseMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
    elif audio_stream is not None:
        raylib.PauseAudioStream(audio_stream)
    is_paused = True


def start_playing(font: raylib.Font, font2: raylib.Font, screen_width: int):
    global music, audio, current_song

    if not songs or current_song >= len(songs):
        title = b"No songs found"
        info = b"Configure Telegram channel or add music files"
        song_width = raylib.MeasureTextEx(font2, title, title_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
        info_width = raylib.MeasureTextEx(font, info, info_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
        song_x = (screen_width - song_width.x) / 2
        info_x = (screen_width - info_width.x) / 2
        return False, 0, title, info, song_x, info_x

    stop_current_music()
    fading_in = True
    fading_in_frames = 0
    title, info = _load_track(songs[current_song])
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
    fading_in = True
    fading_in_frames = 0
    title, info = _load_track(songs[current_song])
    song_width = raylib.MeasureTextEx(font2, title, title_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
    info_width = raylib.MeasureTextEx(font, info, info_font_size, 1)  # pyright: ignore[reportUnknownMemberType]
    song_x = (screen_width - song_width.x) / 2
    info_x = (screen_width - info_width.x) / 2
    return fading_in, fading_in_frames, title, info, song_x, info_x, cursor

def pause(paused: bool) -> bool:
    global music, audio_stream, is_paused
    if music is None and audio_stream is None:
        return paused
    if paused:
        if music is not None:
            raylib.ResumeMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
        elif audio_stream is not None:
            raylib.ResumeAudioStream(audio_stream)
        paused = False
    else:
        if music is not None:
            raylib.PauseMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
        elif audio_stream is not None:
            raylib.PauseAudioStream(audio_stream)
        paused = True
    is_paused = paused
    return paused

def next_song():
    pause_playback()
    waiting_for_next = True
    fading_in = True
    return waiting_for_next, fading_in

def song_progress(waiting_for_next: bool, go_to: str):
    global current_song, music
    if audio_stream is not None and tg_stream is not None and songs:
        played_sec = stream_frames_played / 44100.0
        finished = (
            tg_stream.eof
            and tg_stream.empty()
            and raylib.IsAudioStreamProcessed(audio_stream)
        )
        if finished:
            progress = 1.0
            pause_playback()
            waiting_for_next = True
            go_to = "nextalbum" if current_song == len(songs) - 1 else "next"
        elif stream_duration > 0:
            progress = min(1.0, played_sec / stream_duration)
        else:
            progress = 0.0
        return progress, waiting_for_next, go_to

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

