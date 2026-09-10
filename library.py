from pathlib import Path
from config import folder
from mutagen.flac import FLAC
import json

def scan_music():
    data = {
        "songs": {}
    }
    songs: list[str] = []
    genres: dict[str, list[str]] = {}
    genres["Singles"] = []
    suported = ".flac"
    music_dir = Path(folder)

    for file in music_dir.rglob("*"):
        if file.is_file() and file.suffix.lower() in suported:
            genres = metadata(file, genres)
            audio: FLAC = FLAC(file)
            data["songs"][str(file)] = {
                "modified": file.stat().st_mtime,
                "title": audio.get("title", ["Unknown"])[0],
                "artist": audio.get("artist", ["Unknown"])[0],
                "album": audio.get("album", ["Unknown"])[0],
                "genre": audio.get("genre", ["Unknown"])[0],
            }
            songs.append(str(file))

    with open("songs.json", "w") as file:
        json.dump(data, file, indent=4)
    return genres

def metadata(file: Path, genres: dict[str, list[str]]):
    audio = FLAC(file)
    if "album" not in audio:
        return genres
    genres_of_song: list[str] = str(audio["album"][0]).split(",")

    for current_genre in genres_of_song:
        current_genre = current_genre.strip()
        if current_genre in genres:
           genres[current_genre].append(str(file))
        else:
           genres[current_genre] = []
           genres[current_genre].append(str(file))
    genres = dict(
        sorted(
            genres.items(),
            key=lambda item: len(item[1]),
            reverse = True
        )
    )
    return genres

if __name__ == '__main__':
    genres = scan_music()
    genres = {
        genres: songs
        for genres, songs in genres.items()
        if len(songs) >= 2
    }
    no = 0
    for genre, songs in genres.items():
        print(no, genre)
        no += 1
        for song in songs:
            print("     ", song)

