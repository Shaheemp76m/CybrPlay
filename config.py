import json
import os
from pathlib import Path
from hextotuple import hextotuple

DEFAULT_COLORS = {
    "accent1": "#a89984",
    "accent2": "#ebdbb2",
    "accent3": "#ebdbb2",
}

colors = DEFAULT_COLORS.copy()
hypr_colors_path = Path.home() / ".config" / "hypr" / "colors.json"
if hypr_colors_path.is_file():
    try:
        with open(hypr_colors_path, "r", encoding="utf-8") as f:
            loaded_colors = json.load(f)
            if isinstance(loaded_colors, dict):
                colors.update(loaded_colors)
    except Exception:
        pass

bottom_color = hextotuple(colors.get("accent2", DEFAULT_COLORS["accent2"]), 255)
middle_color = hextotuple(colors.get("accent1", DEFAULT_COLORS["accent1"]), 255)
top_color = hextotuple(colors.get("accent3", DEFAULT_COLORS["accent3"]), 255)
ui_color = hextotuple(colors.get("accent1", DEFAULT_COLORS["accent1"]), 255)

block_height = 10
no_of_bars = 64
progress_y = 10
progress_width = 400
progress_height = 17
spacing = 5
gap_btw_tracks = 30  # fps
render_fps = 90
info_font_size = 40
title_font_size = 80
subtitle_font_size = 28
info_y = 50
title_y = info_y + info_font_size + 3
subtitle_y = title_y + title_font_size + 14

music_dir_env = os.getenv("CYBRPLAY_MUSIC_DIR")
if music_dir_env and Path(music_dir_env).is_dir():
    folder = music_dir_env
else:
    folder = str(Path.home() / "Music")

mode = os.getenv("CYBRPLAY_MODE", "normal").strip().lower() or "normal"  # "normal" (or "") or "tg"
tg_api_id = os.getenv("CYBRPLAY_TG_API_ID", "")
tg_api_hash = os.getenv("CYBRPLAY_TG_API_HASH", "")
tg_channel = os.getenv("CYBRPLAY_TG_CHANNEL", "")
tg_cache_dir = str(Path.home() / ".cache" / "cybrplay" / "tg")
tg_cache_max_mb = int(os.getenv("CYBRPLAY_TG_CACHE_MAX_MB", "500"))

supported = (".flac", ".mp3", ".ogg", ".wav")

total_spacing = no_of_bars * spacing

