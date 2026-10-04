# Repository Guidelines

## Project Structure & Module Organization

CybrPlay is a small, flat Python application. `cybrplay.py` is the primary runnable entry point and owns the Raylib frame loop (`renderer.py` is retained as a compatibility shim). Keep playback and state changes in `player.py`, library scanning and FLAC metadata handling in `library.py`, and CAVA process handling in `cava.py`.

Rendering is split by concern: `ui_render.py` draws playback metadata, `visualiser_render.py` draws spectrum bars, and `menu.py` draws the album-selection UI. Put shared colours, dimensions, and paths in `config.py`. Image assets live in `assets/`; the desktop launcher is `cybrplay.desktop`.

## Build, Test, and Development Commands

- `.venv/bin/python cybrplay.py` (or `.venv/bin/python renderer.py`) starts the desktop player. It requires Raylib, CAVA, configured audio, and music files (FLAC). Hyprland colors are loaded automatically if present with cyber-neon fallbacks.
- `.venv/bin/python test.py` opens the minimal Raylib smoke-test window.
- `.venv/bin/python library.py` rescans the configured music directory and prints discovered groups.
- `.venv/bin/python -m py_compile *.py` checks Python syntax before submitting a change.

There is no automated test framework, build system, formatter, or linter configured yet. Manually verify startup, play/pause, previous/next, album-menu navigation, resizing, and clean exit after UI or playback changes.

## Coding Style & Naming Conventions

Use four-space indentation, `snake_case` for modules, functions, variables, and parameters, and `UPPER_SNAKE_CASE` only for true constants. Prefer small functions with one responsibility and add type annotations to new public functions and non-obvious values. Follow the existing module boundaries instead of growing `renderer.py` into a catch-all file.

Avoid new import-time side effects where practical; make external resources and cleanup paths explicit. Preserve the existing Raylib byte-string usage when calling its bindings.

## Configuration & Runtime Data

`config.py` currently contains machine-specific paths for music and Hyprland colours. Do not commit personal library metadata, absolute paths, or generated cache data. Treat `songs.json` and `state.json` as local runtime state unless a change intentionally updates their tracked defaults.

## Commits & Pull Requests

Recent commits use short, lowercase, imperative descriptions such as `add album navigation and cache music library`. Keep commits focused and describe the visible outcome. For pull requests, include a concise summary, manual test results, any dependency/configuration changes, and a screenshot or recording for visual changes. Link relevant issues when available.
