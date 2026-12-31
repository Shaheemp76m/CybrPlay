from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import mutagen
import raylib
from raylib import ffi

import library
import lyrics
import tg_source

STATE_PATH = Path(__file__).parent / "state.json"
STREAM_SAMPLE_RATE = 44100
STREAM_FRAME_BYTES = 4  # stereo 16-bit PCM

music: Any = None
audio: Any = None
audio_stream: Any = None
tg_stream: tg_source.TelegramAudioStream | None = None
stream_frames_played: int = 0
is_paused: bool = False

current_lyrics: list[tuple[float, str]] = []
_cached_lyric_str: str = ""
_cached_lyric_bytes: bytes = b""

current_song: int = 0
songs: list[str] = []
selected_genre: int = 0
genre_names: list[str] = []
genres: dict[str, list[str]] = {}


def init_library() -> None:
    """Scan the configured music source and restore saved playback state."""
    global genres
    genres = library.scan_music()
    load_state()


def _reset_lyrics() -> None:
    global current_lyrics, _cached_lyric_str, _cached_lyric_bytes
    current_lyrics = []
    _cached_lyric_str = ""
    _cached_lyric_bytes = b""


def stop_current_music() -> None:
    """Stop and unload any active local or Telegram audio stream."""
    global music, audio, audio_stream, tg_stream, stream_frames_played, is_paused
    if music is not None:
        try:
            raylib.StopMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
            raylib.UnloadMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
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
    audio = None
    stream_frames_played = 0
    is_paused = False
    _reset_lyrics()


def _next_uncached_tg_id() -> str | None:
    if len(songs) <= 1:
        return None
    next_id = songs[(current_song + 1) % len(songs)]
    if next_id.startswith("tg:") and not tg_source.get_cached_path(next_id):
        return next_id
    return None


def _load_track(track_id: str) -> tuple[bytes, bytes]:
    """Resolve metadata and start playback for a local file or Telegram track."""
    global music, audio, audio_stream, tg_stream, stream_frames_played, is_paused
    global current_lyrics

    is_paused = False
    _reset_lyrics()

    if track_id.startswith("tg:"):
        meta = tg_source.get_track_metadata(track_id)
        title_text = meta["title"]
        info_text = f"{meta['album']} - {meta['artist']}"
        cached_path = tg_source.get_cached_path(track_id)
        next_prefetch = _next_uncached_tg_id()

        if cached_path:
            current_lyrics = lyrics.extract_from_file(cached_path)
            music = raylib.LoadMusicStream(cached_path.encode())
            raylib.PlayMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
            if next_prefetch:
                tg_source.prefetch_track(next_prefetch)
        else:
            stream_frames_played = 0
            on_done = (lambda nid=next_prefetch: tg_source.prefetch_track(nid)) if next_prefetch else None
            tg_stream = tg_source.TelegramAudioStream(track_id, on_download_complete=on_done)
            audio_stream = raylib.LoadAudioStream(STREAM_SAMPLE_RATE, 16, 2)
            raylib.PlayAudioStream(audio_stream)
        return title_text.encode(), info_text.encode()

    try:
        audio = mutagen.File(track_id, easy=True)
        current_lyrics = lyrics.extract_from_audio(audio)
        stem = Path(track_id).stem
        title_text = str(audio.get("title", [stem])[0]) if audio else stem
        album_text = str(audio.get("album", ["Unknown Album"])[0]) if audio else "Unknown Album"
        artist_text = str(audio.get("artist", ["Unknown Artist"])[0]) if audio else "Unknown Artist"
    except Exception:
        audio = None
        title_text = Path(track_id).stem
        album_text = "Unknown Album"
        artist_text = "Unknown Artist"

    music = raylib.LoadMusicStream(track_id.encode())
    raylib.PlayMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
    return title_text.encode(), f"{album_text} - {artist_text}".encode()


def update_playback() -> None:
    """Pump the active music stream or live Telegram PCM stream."""
    global stream_frames_played, current_lyrics
    if music is not None:
        raylib.UpdateMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
        return
    if audio_stream is None or tg_stream is None:
        return
    if not current_lyrics and tg_stream.lyrics:
        current_lyrics = tg_stream.lyrics
    if is_paused:
        return
    while raylib.IsAudioStreamProcessed(audio_stream):
        chunk = tg_stream.read_chunk()
        if not chunk:
            break
        frames = len(chunk) // STREAM_FRAME_BYTES
        raylib.UpdateAudioStream(audio_stream, ffi.from_buffer(chunk), frames)
        stream_frames_played += frames


def get_current_subtitle() -> bytes:
    """Return the active synced lyric line encoded as UTF-8 bytes."""
    global _cached_lyric_str, _cached_lyric_bytes
    if not current_lyrics:
        return b""
    if audio_stream is not None and tg_stream is not None:
        played_sec = stream_frames_played / STREAM_SAMPLE_RATE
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


def start_playing() -> tuple[bool, int, bytes, bytes]:
    """Start playing the current track and return (fading_in, frames, title, info)."""
    if not songs or current_song >= len(songs):
        return False, 0, b"No songs found", b"Configure Telegram channel or add music files"

    stop_current_music()
    title, info = _load_track(songs[current_song])
    return True, 0, title, info


def song_change(go_to: str, cursor: int) -> tuple[bool, int, bytes, bytes, int]:
    """Advance to next/prev track or album and return (fading_in, frames, title, info, cursor)."""
    global current_song, selected_genre

    if not songs:
        fading_in, fading_in_frames, title, info = start_playing()
        return fading_in, fading_in_frames, title, info, cursor

    if go_to == "next":
        current_song = (current_song + 1) % len(songs)
    elif go_to == "prev":
        if current_song > 0:
            current_song -= 1
    elif go_to == "nextalbum" and genre_names:
        selected_genre = (selected_genre + 1) % len(genre_names)
        cursor = selected_genre
        change_genre(cursor, 0)
        load_state()
    elif go_to == "prevalbum" and genre_names:
        selected_genre = (selected_genre - 1) % len(genre_names)
        cursor = selected_genre
        change_genre(cursor, 0)
        load_state()
        current_song = len(songs) - 1 if songs else 0

    fading_in, fading_in_frames, title, info = start_playing()
    return fading_in, fading_in_frames, title, info, cursor


def pause(paused: bool) -> bool:
    """Toggle pause/resume on the active stream and return the new paused state."""
    global is_paused
    if music is None and audio_stream is None:
        return paused

    if paused:
        if music is not None:
            raylib.ResumeMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
        elif audio_stream is not None:
            raylib.ResumeAudioStream(audio_stream)
        is_paused = False
    else:
        if music is not None:
            raylib.PauseMusicStream(music)  # pyright: ignore[reportUnknownMemberType]
        elif audio_stream is not None:
            raylib.PauseAudioStream(audio_stream)
        is_paused = True
    return is_paused


def next_song() -> tuple[bool, bool]:
    """Pause current playback and signal a pending track transition."""
    pause_playback()
    return True, True


def check_track_end(waiting_for_next: bool, go_to: str) -> tuple[bool, str]:
    """Detect whether the active track has finished and trigger the next transition."""
    if not songs:
        return waiting_for_next, go_to

    if audio_stream is not None and tg_stream is not None:
        finished = (
            tg_stream.eof
            and tg_stream.empty()
            and raylib.IsAudioStreamProcessed(audio_stream)
        )
        if finished:
            pause_playback()
            next_action = "nextalbum" if current_song == len(songs) - 1 else "next"
            return True, next_action
        return waiting_for_next, go_to

    if music is None:
        return waiting_for_next, go_to

    time_length = raylib.GetMusicTimeLength(music)  # pyright: ignore[reportUnknownMemberType]
    time_played = raylib.GetMusicTimePlayed(music)  # pyright: ignore[reportUnknownMemberType]
    if int(time_length) > 0 and int(time_length) <= int(time_played):
        pause_playback()
        next_action = "nextalbum" if current_song == len(songs) - 1 else "next"
        return True, next_action
    return waiting_for_next, go_to


def change_genre(selected_genre_idx: int, current_song_idx: int) -> None:
    """Update the active genre and track index and persist state."""
    global selected_genre, current_song
    selected_genre = selected_genre_idx
    current_song = current_song_idx
    save_state()


def load_state() -> tuple[list[str], int, int, list[str]]:
    """Restore selected genre and song index from state.json."""
    global current_song, selected_genre, songs, genre_names
    state = {"current_song": 0, "selected_genre": 0}
    if STATE_PATH.is_file():
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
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

    selected_genre = int(state.get("selected_genre", 0))
    if not 0 <= selected_genre < len(genre_names):
        selected_genre = 0

    songs = genres[genre_names[selected_genre]]
    current_song = int(state.get("current_song", 0))
    if not 0 <= current_song < len(songs):
        current_song = 0

    return songs, current_song, selected_genre, genre_names


def save_state() -> None:
    """Persist selected genre and song index to state.json."""
    state = {
        "current_song": current_song,
        "selected_genre": selected_genre,
    }
    try:
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=4)
    except Exception:
        pass
