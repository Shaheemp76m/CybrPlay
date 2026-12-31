from __future__ import annotations

import json
from pathlib import Path

STATE_PATH = Path(__file__).parent / "state.json"


def load() -> tuple[int, int]:
    """Load (selected_genre, current_song) from state.json."""
    if not STATE_PATH.is_file():
        return 0, 0
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return int(data.get("selected_genre", 0)), int(data.get("current_song", 0))
    except Exception:
        pass
    return 0, 0


def save(selected_genre: int, current_song: int) -> None:
    """Persist (selected_genre, current_song) to state.json."""
    try:
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "current_song": current_song,
                    "selected_genre": selected_genre,
                },
                f,
                indent=4,
            )
    except Exception:
        pass
