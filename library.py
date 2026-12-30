from pathlib import Path
import json
import mutagen
from config import folder, mode, supported

# Path to the JSON cache file, resolved relative to this module so it works
# regardless of which directory the app is launched from.
CACHE_PATH = Path(__file__).parent / "songs.json"


def _load_cache() -> dict[str, dict]:
    """Load the on-disk song cache, returning an empty dict on any error."""
    if not CACHE_PATH.is_file():
        return {}
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return data.get("songs", {})
    except Exception:
        pass
    return {}


def _save_cache(cache: dict[str, dict]) -> None:
    """Persist the song cache to disk."""
    try:
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump({"songs": cache}, f, indent=4)
    except Exception:
        pass


def _read_tags(file: Path) -> dict[str, str] | None:
    """Open an audio file once and return a dict of its relevant tags.

    Returns None if the file cannot be read or has no album tag.
    """
    try:
        audio = mutagen.File(file, easy=True)
    except Exception:
        return None

    if audio is None:
        return None

    album_list = audio.get("album")
    if not album_list:
        return None

    return {
        "title":  str(audio.get("title",  [""])[0]),
        "artist": str(audio.get("artist", [""])[0]),
        "album":  str(album_list[0]),
    }


def scan_music() -> dict[str, list[str]]:
    """Scan the configured music directory and return a genre-to-paths mapping.

    Uses a mtime-based JSON cache (songs.json) to avoid re-reading FLAC tags
    for files that have not changed since the last run. Only new, modified, or
    deleted files cause cache updates; everything else is read from JSON
    directly, making subsequent startups essentially instant.
    """
    if mode == "tg":
        import tg_source

        return tg_source.scan_channel()

    genres: dict[str, list[str]] = {}
    music_dir = Path(folder)
    if not music_dir.is_dir():
        return genres

    cache = _load_cache()
    seen: set[str] = set()
    cache_dirty = False

    for file in music_dir.rglob("*"):
        if not file.is_file() or file.suffix.lower() not in supported:
            continue

        path_str = str(file)
        seen.add(path_str)

        try:
            mtime = file.stat().st_mtime
        except OSError:
            continue

        entry = cache.get(path_str)
        if entry and entry.get("modified") == mtime:
            # Cache hit — skip FLAC I/O entirely
            album = entry.get("album", "")
        else:
            # Cache miss or file changed — read tags from disk
            tags = _read_tags(file)
            if tags is None:
                continue
            album = tags["album"]
            cache[path_str] = {"modified": mtime, **tags}
            cache_dirty = True

        for genre_name in (g.strip() for g in album.split(",")):
            if genre_name:
                genres.setdefault(genre_name, []).append(path_str)

    # Remove stale entries for files that no longer exist on disk
    stale = [p for p in cache if p not in seen]
    if stale:
        for p in stale:
            del cache[p]
        cache_dirty = True

    if cache_dirty:
        _save_cache(cache)

    # Collect true singles (albums with only one song) into a Singles group
    singles: list[str] = [
        song for songs in genres.values() if len(songs) == 1 for song in songs
    ]
    for genre, songs in list(genres.items()):
        if len(songs) == 1:
            genres.pop(genre)
    if singles:
        genres["Singles"] = singles

    # Sort genres by song count descending
    return dict(
        sorted(genres.items(), key=lambda item: len(item[1]), reverse=True)
    )


if __name__ == "__main__":
    genres = scan_music()
    for no, (genre, songs) in enumerate(genres.items()):
        print(no, genre, end="\n\n")
        print("\n".join(f"     {Path(song).stem}" for song in songs))
