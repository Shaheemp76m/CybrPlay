from pathlib import Path
from config import folder, supported
from mutagen.flac import FLAC

def scan_music():
    genres: dict[str, list[str]] = {}
    music_dir = Path(folder)

    [metadata(file, genres) for file in music_dir.rglob("*") if file.is_file() and file.suffix.lower() in supported]
    # it tooks all the flac files and give it to the metadata funtion
    genres["Singles"] = [song for songs in genres.values() if len(songs) == 1 for song in songs]
    # make an singles playlist and add every song in genres which only have a song
    [genres.pop(genre) for genre, songs in list(genres.items()) if len(songs) == 1]
    # removes every genre with only 1 song
    return genres

def metadata(file: Path, genres: dict[str, list[str]]):
    audio = FLAC(file)
    if "album" not in audio: return genres # exit for songs with no album/genre name
    genres_of_song: list[str] = str(audio["album"][0]).split(",")

    [genres.setdefault(current_genre.strip(), []).append(str(file)) for current_genre in genres_of_song]
    # add song to the genre list and make the genre first it its not there

    genres = dict(
        sorted(
            genres.items(),
            key=lambda item: len(item[1]),
            reverse = True
        )
    )
    return genres

if __name__ == '__main__':
    # only ran when the file is run directly 
    # its for testing purpose
    genres = scan_music()
    for no , (genre, songs) in enumerate(genres.items()):
        print(no, genre, end="\n\n")
        print("\n".join(f"     {Path(song).stem}" for song in songs))
