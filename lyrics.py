from __future__ import annotations

from bisect import bisect_right
import io
from pathlib import Path
import re
from typing import Any

import mutagen

_TIMESTAMP_RE = re.compile(r"\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]")


def parse_lrc(text: str) -> list[tuple[float, str]]:
    """Parse synced LRC text into sorted (seconds, line) pairs."""
    entries: list[tuple[float, str]] = []
    for raw_line in text.splitlines():
        matches = list(_TIMESTAMP_RE.finditer(raw_line))
        if not matches:
            continue
        lyric = _TIMESTAMP_RE.sub("", raw_line).strip()
        for match in matches:
            minutes = int(match.group(1))
            seconds = int(match.group(2))
            frac = match.group(3) or "0"
            millis = int(frac.ljust(3, "0")[:3])
            timestamp = minutes * 60.0 + seconds + millis / 1000.0
            entries.append((timestamp, lyric))

    entries.sort(key=lambda item: item[0])
    return entries


def extract_from_audio(audio: Any) -> list[tuple[float, str]]:
    """Extract synced LRC lines from an already-opened mutagen object."""
    if audio is None:
        return []

    for key in ("lyrics", "unsyncedlyrics"):
        values = audio.get(key)
        if values:
            parsed = parse_lrc(str(values[0]))
            if parsed:
                return parsed

    tags = getattr(audio, "tags", None)
    if tags is not None and hasattr(tags, "getall"):
        for frame in tags.getall("USLT"):
            parsed = parse_lrc(str(getattr(frame, "text", "")))
            if parsed:
                return parsed
    return []


def extract_from_file(path: str | Path) -> list[tuple[float, str]]:
    """Read synced LRC lyrics from a local audio file."""
    try:
        audio = mutagen.File(path, easy=True)
    except Exception:
        return []
    return extract_from_audio(audio)


def extract_from_bytes(buf: bytes, ext: str) -> list[tuple[float, str]]:
    """Read synced LRC lyrics from an in-memory audio header prefix."""
    try:
        bio = io.BytesIO(buf)
        bio.name = f"track{ext}"
        audio = mutagen.File(bio, easy=True)
    except Exception:
        return []
    return extract_from_audio(audio)


def current_line(lines: list[tuple[float, str]], timestamp: float) -> str:
    """Return the active lyric line for the given playback position in seconds."""
    if not lines or timestamp < lines[0][0]:
        return ""
    idx = bisect_right(lines, (timestamp, "\uffff")) - 1
    if idx < 0:
        return ""
    return lines[idx][1]
