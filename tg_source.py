from __future__ import annotations

import asyncio
import io
import json
import mimetypes
import os
import queue
import subprocess
import threading
from pathlib import Path
from typing import Any

import mutagen

import lyrics
from config import supported, tg_api_hash, tg_api_id, tg_cache_dir, tg_cache_max_mb, tg_channel

CACHE_PATH = Path(__file__).parent / "tg_songs.json"
SESSION_PATH = Path(__file__).parent / "cybrplay_tg"

_download_lock = threading.Lock()
_tracks_index: dict[str, dict[str, Any]] = {}

_client_lock = threading.Lock()
_loop: asyncio.AbstractEventLoop | None = None
_loop_thread: threading.Thread | None = None
_client: Any = None
_entity_cache: Any = None


def _load_index() -> tuple[str, dict[str, dict[str, Any]]]:
    """Load the cached Telegram track index from disk."""
    if not CACHE_PATH.is_file():
        return "", {}
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return str(data.get("channel", "")), data.get("tracks", {})
    except Exception:
        pass
    return "", {}


def _save_index(channel: str, tracks: dict[str, dict[str, Any]]) -> None:
    """Persist the Telegram track index to disk."""
    try:
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump({"channel": channel, "tracks": tracks}, f, indent=4)
    except Exception:
        pass


def _parse_channel(value: str | int) -> str | int:
    """Convert numeric channel IDs (e.g. '-100123456') to int for Telethon."""
    if isinstance(value, int):
        return value
    stripped = value.strip()
    if stripped.lstrip("-").isdigit():
        return int(stripped)
    return stripped


def _ensure_loop() -> asyncio.AbstractEventLoop:
    """Start the single dedicated asyncio event-loop thread if not running."""
    global _loop, _loop_thread
    with _client_lock:
        if _loop is not None and _loop.is_running():
            return _loop

        ready = threading.Event()
        new_loop = asyncio.new_event_loop()

        def _runner() -> None:
            asyncio.set_event_loop(new_loop)
            ready.set()
            new_loop.run_forever()

        _loop = new_loop
        _loop_thread = threading.Thread(target=_runner, daemon=True)
        _loop_thread.start()
        ready.wait()
        return new_loop


async def _get_client_and_entity() -> tuple[Any, Any]:
    """Return the shared connected TelegramClient and resolved channel entity."""
    global _client, _entity_cache
    if not tg_api_id or not tg_api_hash or not tg_channel:
        raise RuntimeError(
            "Telegram mode requires tg_api_id, tg_api_hash, and tg_channel in config.py "
            "(or CYBRPLAY_TG_API_ID, CYBRPLAY_TG_API_HASH, CYBRPLAY_TG_CHANNEL)."
        )

    if _client is None:
        from telethon import TelegramClient

        _client = TelegramClient(str(SESSION_PATH), int(tg_api_id), tg_api_hash)
        await _client.start()
    elif not _client.is_connected():
        await _client.connect()

    if _entity_cache is None:
        _entity_cache = await _client.get_entity(_parse_channel(tg_channel))

    return _client, _entity_cache


def _run_coro(coro: Any) -> Any:
    """Submit a coroutine to the dedicated Telethon loop and wait for its result."""
    loop = _ensure_loop()
    future = asyncio.run_coroutine_threadsafe(coro, loop)
    return future.result()


def shutdown() -> None:
    """Cleanly disconnect the shared TelegramClient and stop its event loop."""
    global _client, _entity_cache, _loop, _loop_thread
    if _loop is None or not _loop.is_running():
        return

    async def _close() -> None:
        global _client, _entity_cache
        if _client is not None:
            await _client.disconnect()
            _client = None
        _entity_cache = None

    try:
        asyncio.run_coroutine_threadsafe(_close(), _loop).result(timeout=2)
    except Exception:
        pass
    _loop.call_soon_threadsafe(_loop.stop)
    if _loop_thread is not None:
        _loop_thread.join(timeout=2)
    _loop = None
    _loop_thread = None


def _extract_audio_info(message: Any) -> dict[str, Any] | None:
    """Extract track metadata from a Telegram message if it holds supported audio."""
    doc = getattr(message, "document", None)
    if doc is None:
        return None

    from telethon.tl.types import DocumentAttributeAudio, DocumentAttributeFilename

    file_name = ""
    title = ""
    artist = ""
    duration = 0
    for attr in getattr(doc, "attributes", []):
        if isinstance(attr, DocumentAttributeFilename):
            file_name = attr.file_name or ""
        elif isinstance(attr, DocumentAttributeAudio):
            if getattr(attr, "voice", False):
                return None
            title = attr.title or ""
            artist = attr.performer or ""
            duration = int(getattr(attr, "duration", 0) or 0)

    ext = Path(file_name).suffix.lower() if file_name else ""
    if not ext:
        mime = getattr(doc, "mime_type", "") or ""
        ext = (mimetypes.guess_extension(mime) or "").lower()
        if ext == ".mpga":
            ext = ".mp3"

    if ext not in supported:
        return None

    stem = Path(file_name).stem if file_name else f"track_{message.id}"
    return {
        "msg_id": message.id,
        "title": title or stem,
        "artist": artist or "Unknown Artist",
        "album": str(tg_channel).lstrip("@") or "Telegram",
        "duration": duration,
        "ext": ext,
        "file_name": file_name or f"{message.id}{ext}",
    }


def _read_genre_from_file(path: Path) -> str:
    """Read the genre tag from a local audio file."""
    try:
        audio = mutagen.File(path, easy=True)
        if audio is None:
            return ""
        genres = audio.get("genre") or []
        return ", ".join(str(g).strip() for g in genres if str(g).strip())
    except Exception:
        return ""


def _read_genre_from_bytes(buf: bytes, ext: str) -> str:
    """Read the genre tag from an in-memory audio header prefix."""
    try:
        bio = io.BytesIO(buf)
        bio.name = f"track{ext}"
        audio = mutagen.File(bio, easy=True)
        if audio is None:
            return ""
        genres = audio.get("genre") or []
        return ", ".join(str(g).strip() for g in genres if str(g).strip())
    except Exception:
        return ""


async def _peek_genre_async(client: Any, message: Any, ext: str) -> str:
    """Fetch only the audio header (up to 1 MB) to extract the genre tag."""
    local_path = get_cached_path(f"tg:{message.id}")
    if local_path:
        return _read_genre_from_file(Path(local_path))

    doc = getattr(message, "document", None)
    if doc is None:
        return ""

    buf = bytearray()
    try:
        idx = 0
        async for chunk in client.iter_download(doc, chunk_size=65536):
            buf.extend(chunk)
            genre = _read_genre_from_bytes(bytes(buf), ext)
            if genre or idx >= 15:
                return genre
            idx += 1
    except Exception:
        pass
    return ""


def _group_tracks(tracks: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    """Group indexed Telegram tracks by genre (with single-song genres in Singles)."""
    genres: dict[str, list[str]] = {}
    for track_id, entry in tracks.items():
        genre_str = str(entry.get("genre", "")).strip()
        names = [name.strip() for name in genre_str.split(",") if name.strip()]
        if not names:
            names = ["Unknown Genre"]
        for name in names:
            genres.setdefault(name, []).append(track_id)

    singles = list(dict.fromkeys(tid for tids in genres.values() if len(tids) == 1 for tid in tids))
    for genre, tids in list(genres.items()):
        if len(tids) == 1:
            genres.pop(genre)
    if singles:
        genres["Singles"] = singles

    return dict(sorted(genres.items(), key=lambda item: len(item[1]), reverse=True))


def scan_channel() -> dict[str, list[str]]:
    """Index audio messages from the configured Telegram channel and peek genre headers."""
    global _tracks_index
    if not tg_api_id or not tg_api_hash or not tg_channel:
        return {}

    cached_channel, cached_tracks = _load_index()
    channel_key = str(tg_channel)
    if cached_channel != channel_key:
        cached_tracks = {}

    max_id = max((int(t["msg_id"]) for t in cached_tracks.values()), default=0)

    for track_id, entry in cached_tracks.items():
        if "genre" not in entry:
            local_path = get_cached_path(track_id)
            if local_path:
                entry["genre"] = _read_genre_from_file(Path(local_path))

    missing_ids = [int(entry["msg_id"]) for entry in cached_tracks.values() if "genre" not in entry]

    async def _scan() -> None:
        client, entity = await _get_client_and_entity()
        async for message in client.iter_messages(entity, min_id=max_id):
            info = _extract_audio_info(message)
            if info is not None:
                info["genre"] = await _peek_genre_async(client, message, info["ext"])
                cached_tracks[f"tg:{message.id}"] = info

        if missing_ids:
            print(f"Scanning genre tags for {len(missing_ids)} Telegram tracks...")
            for i in range(0, len(missing_ids), 50):
                batch = missing_ids[i : i + 50]
                messages = await client.get_messages(entity, ids=batch)
                for msg in messages:
                    if msg is None:
                        continue
                    tid = f"tg:{msg.id}"
                    if tid in cached_tracks:
                        cached_tracks[tid]["genre"] = await _peek_genre_async(
                            client, msg, cached_tracks[tid]["ext"]
                        )
                _save_index(channel_key, cached_tracks)

    try:
        _run_coro(_scan())
    except Exception as exc:
        print(f"Telegram scan failed: {exc}")

    _tracks_index = cached_tracks
    _save_index(channel_key, cached_tracks)
    return _group_tracks(cached_tracks)


def get_track_metadata(track_id: str) -> dict[str, Any]:
    """Return cached metadata for a Telegram track ID."""
    global _tracks_index
    if not _tracks_index:
        _, _tracks_index = _load_index()
    entry = _tracks_index.get(track_id, {})
    return {
        "title": str(entry.get("title", track_id)),
        "artist": str(entry.get("artist", "Unknown Artist")),
        "album": str(entry.get("album", "Telegram")),
        "duration": int(entry.get("duration", 0) or 0),
    }


def get_cached_path(track_id: str) -> str | None:
    """Return the local cached file path for track_id if already downloaded."""
    global _tracks_index
    if not _tracks_index:
        _, _tracks_index = _load_index()
    entry = _tracks_index.get(track_id)
    if not entry:
        return None
    msg_id = int(entry["msg_id"])
    ext = str(entry.get("ext", ".mp3"))
    dest = Path(tg_cache_dir) / f"{msg_id}{ext}"
    if dest.is_file() and dest.stat().st_size > 0:
        try:
            os.utime(dest, None)
        except OSError:
            pass
        return str(dest)
    return None


def _enforce_cache_limit(keep: Path | None = None) -> None:
    """Evict oldest cached Telegram tracks until total size is within tg_cache_max_mb."""
    cache_dir = Path(tg_cache_dir)
    if not cache_dir.is_dir():
        return

    max_bytes = max(0, tg_cache_max_mb) * 1024 * 1024
    files: list[tuple[float, int, Path]] = []
    total_bytes = 0
    for entry in cache_dir.iterdir():
        if not entry.is_file() or entry.name.endswith(".part"):
            continue
        try:
            stat = entry.stat()
        except OSError:
            continue
        total_bytes += stat.st_size
        files.append((stat.st_mtime, stat.st_size, entry))

    if total_bytes <= max_bytes:
        return

    files.sort(key=lambda item: item[0])
    for _, size, path in files:
        if total_bytes <= max_bytes:
            break
        if keep is not None and path == keep:
            continue
        try:
            path.unlink(missing_ok=True)
            total_bytes -= size
        except OSError:
            pass


class TelegramAudioStream:
    """Streams a Telegram audio document through ffmpeg into 44.1 kHz stereo PCM chunks."""

    SAMPLE_RATE = 44100
    CHANNELS = 2
    SAMPLE_BYTES = 2
    BUFFER_FRAMES = 8192
    CHUNK_BYTES = BUFFER_FRAMES * CHANNELS * SAMPLE_BYTES

    def __init__(self, track_id: str, on_download_complete: Any = None) -> None:
        global _tracks_index
        if not _tracks_index:
            _, _tracks_index = _load_index()

        entry = _tracks_index.get(track_id)
        if not entry:
            raise KeyError(f"Unknown Telegram track: {track_id}")

        self.msg_id = int(entry["msg_id"])
        self.ext = str(entry.get("ext", ".mp3"))
        self.eof = False
        self.error: str | None = None
        self._stop_event = threading.Event()
        self._pcm_queue: queue.Queue[bytes] = queue.Queue(maxsize=128)
        self._started = False
        self._on_download_complete = on_download_complete
        self.lyrics: list[tuple[float, str]] = []
        self._lyrics_checked = False
        self._header_buf = bytearray()

        cache_dir = Path(tg_cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        self._dest = cache_dir / f"{self.msg_id}{self.ext}"
        self._part = cache_dir / f"{self.msg_id}{self.ext}.part"

        self._ffmpeg = subprocess.Popen(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                "-f",
                "s16le",
                "-acodec",
                "pcm_s16le",
                "-ac",
                str(self.CHANNELS),
                "-ar",
                str(self.SAMPLE_RATE),
                "pipe:1",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            bufsize=0,
        )

        self._feed_future = asyncio.run_coroutine_threadsafe(self._feed_telegram(), _ensure_loop())
        self._read_thread = threading.Thread(target=self._read_pcm, daemon=True)
        self._read_thread.start()

    async def _feed_telegram(self) -> None:
        completed = False
        try:
            client, entity = await _get_client_and_entity()
            message = await client.get_messages(entity, ids=self.msg_id)
            if message is None or getattr(message, "document", None) is None:
                self.error = "Track message not found"
                return

            with open(self._part, "wb") as cache_file:
                async for chunk in client.iter_download(message.document, chunk_size=524288):
                    if self._stop_event.is_set():
                        return
                    if not self._lyrics_checked:
                        self._header_buf.extend(chunk)
                        parsed = lyrics.extract_from_bytes(bytes(self._header_buf), self.ext)
                        if parsed:
                            self.lyrics = parsed
                            self._lyrics_checked = True
                            self._header_buf.clear()
                        elif len(self._header_buf) >= 1024 * 1024:
                            self._lyrics_checked = True
                            self._header_buf.clear()
                    cache_file.write(chunk)
                    if self._ffmpeg.stdin is not None:
                        self._ffmpeg.stdin.write(chunk)
                        self._ffmpeg.stdin.flush()
            completed = not self._stop_event.is_set()
        except BrokenPipeError:
            pass
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            self.error = str(exc)
            print(f"Telegram stream error for msg {self.msg_id}: {exc}")
        finally:
            if self._ffmpeg.stdin is not None:
                try:
                    self._ffmpeg.stdin.close()
                except Exception:
                    pass
            if completed and self._part.is_file() and self._part.stat().st_size > 0:
                if tg_cache_max_mb > 0:
                    self._part.replace(self._dest)
                    _enforce_cache_limit(keep=self._dest)
                else:
                    self._part.unlink(missing_ok=True)
                if self._on_download_complete is not None:
                    self._on_download_complete()
            elif self._part.is_file():
                self._part.unlink(missing_ok=True)

    def _read_pcm(self) -> None:
        stdout = self._ffmpeg.stdout
        if stdout is None:
            self.eof = True
            return

        pending = bytearray()
        try:
            while not self._stop_event.is_set():
                data = stdout.read(self.CHUNK_BYTES - len(pending))
                if not data:
                    break
                pending.extend(data)
                if len(pending) == self.CHUNK_BYTES:
                    self._put_chunk(bytes(pending))
                    pending.clear()
            if pending and not self._stop_event.is_set():
                pending.extend(b"\x00" * (self.CHUNK_BYTES - len(pending)))
                self._put_chunk(bytes(pending))
        finally:
            self.eof = True

    def _put_chunk(self, chunk: bytes) -> None:
        while not self._stop_event.is_set():
            try:
                self._pcm_queue.put(chunk, timeout=0.1)
                return
            except queue.Full:
                continue

    def read_chunk(self) -> bytes | None:
        if not self._started:
            if not self.eof and self._pcm_queue.qsize() < 4:
                return None
            self._started = True
        try:
            return self._pcm_queue.get_nowait()
        except queue.Empty:
            if not self.eof:
                self._started = False
            return None

    def empty(self) -> bool:
        return self._pcm_queue.empty()

    def stop(self) -> None:
        self._stop_event.set()
        if not self._feed_future.done():
            self._feed_future.cancel()

        proc = self._ffmpeg
        part = self._part

        def _cleanup() -> None:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    proc.kill()
            if part.is_file():
                part.unlink(missing_ok=True)

        threading.Thread(target=_cleanup, daemon=True).start()


def ensure_downloaded(track_id: str) -> str | None:
    """Download a Telegram track into tg_cache_dir if not already cached, returning its path."""
    global _tracks_index
    if not _tracks_index:
        _, _tracks_index = _load_index()

    entry = _tracks_index.get(track_id)
    if not entry:
        return None

    msg_id = int(entry["msg_id"])
    ext = str(entry.get("ext", ".mp3"))
    cache_dir = Path(tg_cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    dest = cache_dir / f"{msg_id}{ext}"

    with _download_lock:
        if dest.is_file() and dest.stat().st_size > 0:
            return str(dest)

        part = cache_dir / f"{msg_id}{ext}.part"

        async def _download() -> str | None:
            client, entity = await _get_client_and_entity()
            message = await client.get_messages(entity, ids=msg_id)
            if message is None or getattr(message, "document", None) is None:
                return None
            with open(part, "wb") as cache_file:
                async for chunk in client.iter_download(message.document, chunk_size=524288):
                    cache_file.write(chunk)
            if part.is_file() and part.stat().st_size > 0:
                part.replace(dest)
                _enforce_cache_limit(keep=dest)
                return str(dest)
            return None

        try:
            return _run_coro(_download())
        except Exception as exc:
            print(f"Telegram download failed for {track_id}: {exc}")
            if part.is_file():
                part.unlink(missing_ok=True)
            return None


def prefetch_track(track_id: str) -> None:
    """Prefetch a Telegram track in a background daemon thread."""
    if not track_id.startswith("tg:"):
        return
    threading.Thread(target=ensure_downloaded, args=(track_id,), daemon=True).start()
