from pathlib import Path
from config import folder, supported
from mutagen.flac import FLAC

def scan_music() -> dict[str, list[str]]:
    genres: dict[str, list[str]] = {}
    music_dir = Path(folder)
    if not music_dir.is_dir():
        return genres

    for file in music_dir.rglob("*"):
        if file.is_file() and file.suffix.lower() in supported:
            metadata(file, genres)

    singles: list[str] = [song for songs in genres.values() if len(songs) == 1 for song in songs]
    for genre, songs in list(genres.items()):
        if len(songs) == 1:
            genres.pop(genre)
    if singles:
        genres["Singles"] = singles

    # Sort genres by song count descending once
    return dict(
        sorted(
            genres.items(),
            key=lambda item: len(item[1]),
            reverse=True,
        )
    )

def metadata(file: Path, genres: dict[str, list[str]]) -> dict[str, list[str]]:
    try:
        audio = FLAC(file)
    except Exception:
        return genres

    if "album" not in audio or not audio["album"]:
        return genres

    genres_of_song: list[str] = str(audio["album"][0]).split(",")
    for current_genre in genres_of_song:
        genre_name = current_genre.strip()
        if genre_name:
            genres.setdefault(genre_name, []).append(str(file))

    return genres

if __name__ == '__main__':
    # only ran when the file is run directly 
    # its for testing purpose
    genres = scan_music()
    for no , (genre, songs) in enumerate(genres.items()):
        print(no, genre, end="\n\n")
        print("\n".join(f"     {Path(song).stem}" for song in songs))
