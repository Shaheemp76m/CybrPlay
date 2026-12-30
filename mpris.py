import asyncio
import os
import queue
import threading
from pathlib import Path
from typing import Any

from dbus_next import Variant
from dbus_next.aio import MessageBus
from dbus_next.service import PropertyAccess, ServiceInterface, dbus_property, method

BUS_NAME = "org.mpris.MediaPlayer2.cybrplay"
OBJECT_PATH = "/org/mpris/MediaPlayer2"

_commands: queue.SimpleQueue[str] = queue.SimpleQueue()
_loop: asyncio.AbstractEventLoop | None = None
_thread: threading.Thread | None = None
_player_iface: _MediaPlayer2Player | None = None


class _MediaPlayer2(ServiceInterface):
    def __init__(self) -> None:
        super().__init__("org.mpris.MediaPlayer2")

    @method()
    def Raise(self) -> None:  # noqa: N802
        pass

    @method()
    def Quit(self) -> None:  # noqa: N802
        _commands.put("quit")

    @dbus_property(access=PropertyAccess.READ)
    def CanQuit(self) -> "b":  # noqa: F821, N802
        return True

    @dbus_property(access=PropertyAccess.READ)
    def CanRaise(self) -> "b":  # noqa: F821, N802
        return False

    @dbus_property(access=PropertyAccess.READ)
    def HasTrackList(self) -> "b":  # noqa: F821, N802
        return False

    @dbus_property(access=PropertyAccess.READ)
    def Identity(self) -> "s":  # noqa: F821, N802
        return "CybrPlay"

    @dbus_property(access=PropertyAccess.READ)
    def DesktopEntry(self) -> "s":  # noqa: F821, N802
        return "cybrplay"

    @dbus_property(access=PropertyAccess.READ)
    def SupportedUriSchemes(self) -> "as":  # noqa: F821, N802
        return ["file"]

    @dbus_property(access=PropertyAccess.READ)
    def SupportedMimeTypes(self) -> "as":  # noqa: F821, N802
        return ["audio/flac", "audio/mpeg", "audio/ogg", "audio/wav"]


class _MediaPlayer2Player(ServiceInterface):
    def __init__(self) -> None:
        super().__init__("org.mpris.MediaPlayer2.Player")
        self._status = "Stopped"
        self._metadata: dict[str, Variant] = {}

    @method()
    def Next(self) -> None:  # noqa: N802
        _commands.put("next")

    @method()
    def Previous(self) -> None:  # noqa: N802
        _commands.put("previous")

    @method()
    def Pause(self) -> None:  # noqa: N802
        _commands.put("pause")

    @method()
    def PlayPause(self) -> None:  # noqa: N802
        _commands.put("play_pause")

    @method()
    def Stop(self) -> None:  # noqa: N802
        _commands.put("pause")

    @method()
    def Play(self) -> None:  # noqa: N802
        _commands.put("play")

    @dbus_property(access=PropertyAccess.READ)
    def PlaybackStatus(self) -> "s":  # noqa: F821, N802
        return self._status

    @dbus_property(access=PropertyAccess.READ)
    def Metadata(self) -> "a{sv}":  # noqa: F821, N802
        return self._metadata

    @dbus_property(access=PropertyAccess.READ)
    def CanGoNext(self) -> "b":  # noqa: F821, N802
        return True

    @dbus_property(access=PropertyAccess.READ)
    def CanGoPrevious(self) -> "b":  # noqa: F821, N802
        return True

    @dbus_property(access=PropertyAccess.READ)
    def CanPlay(self) -> "b":  # noqa: F821, N802
        return True

    @dbus_property(access=PropertyAccess.READ)
    def CanPause(self) -> "b":  # noqa: F821, N802
        return True

    @dbus_property(access=PropertyAccess.READ)
    def CanSeek(self) -> "b":  # noqa: F821, N802
        return False

    @dbus_property(access=PropertyAccess.READ)
    def CanControl(self) -> "b":  # noqa: F821, N802
        return True

    @dbus_property(access=PropertyAccess.READ)
    def Position(self) -> "x":  # noqa: F821, N802
        return 0

    @dbus_property(access=PropertyAccess.READ)
    def Rate(self) -> "d":  # noqa: F821, N802
        return 1.0

    @dbus_property(access=PropertyAccess.READ)
    def MinimumRate(self) -> "d":  # noqa: F821, N802
        return 1.0

    @dbus_property(access=PropertyAccess.READ)
    def MaximumRate(self) -> "d":  # noqa: F821, N802
        return 1.0

    @dbus_property(access=PropertyAccess.READ)
    def Volume(self) -> "d":  # noqa: F821, N802
        return 1.0

    def set_state(self, status: str, title: str, artist: str, album: str) -> None:
        changed: dict[str, Any] = {}
        if status != self._status:
            self._status = status
            changed["PlaybackStatus"] = status

        new_meta = {
            "mpris:trackid": Variant("o", "/org/mpris/MediaPlayer2/TrackList/NoTrack"),
            "xesam:title": Variant("s", title),
            "xesam:artist": Variant("as", [artist] if artist else []),
            "xesam:album": Variant("s", album),
        }
        if {k: v.value for k, v in new_meta.items()} != {k: v.value for k, v in self._metadata.items()}:
            self._metadata = new_meta
            changed["Metadata"] = new_meta

        if changed:
            self.emit_properties_changed(changed)


def start() -> None:
    """Start the MPRIS2 D-Bus service on a background thread."""
    global _loop, _thread, _player_iface
    if _loop is not None and _loop.is_running():
        return

    if not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        bus_sock = Path(f"/run/user/{os.getuid()}/bus")
        if bus_sock.exists():
            os.environ["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={bus_sock}"

    ready = threading.Event()

    def _runner() -> None:
        global _loop, _player_iface
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        _loop = loop

        async def _serve() -> None:
            global _player_iface
            bus = await MessageBus().connect()
            root = _MediaPlayer2()
            player_iface = _MediaPlayer2Player()
            _player_iface = player_iface
            bus.export(OBJECT_PATH, root)
            bus.export(OBJECT_PATH, player_iface)
            await bus.request_name(BUS_NAME)
            ready.set()

        try:
            loop.run_until_complete(_serve())
            loop.run_forever()
        except Exception as exc:
            print(f"MPRIS service error: {exc}")
            ready.set()

    _thread = threading.Thread(target=_runner, daemon=True)
    _thread.start()
    ready.wait(timeout=2)


def poll_commands() -> list[str]:
    """Drain queued MPRIS commands for handling on the main loop."""
    cmds: list[str] = []
    while True:
        try:
            cmds.append(_commands.get_nowait())
        except queue.Empty:
            return cmds


def update_state(paused: bool, title: bytes, info: bytes) -> None:
    """Push current playback status and track metadata to D-Bus."""
    if _loop is None or not _loop.is_running() or _player_iface is None:
        return
    status = "Paused" if paused else "Playing"
    title_str = title.decode("utf-8", errors="replace")
    info_str = info.decode("utf-8", errors="replace")
    if " - " in info_str:
        album_str, artist_str = info_str.split(" - ", 1)
    else:
        album_str, artist_str = "", info_str
    _loop.call_soon_threadsafe(_player_iface.set_state, status, title_str, artist_str, album_str)


def shutdown() -> None:
    """Stop the MPRIS2 D-Bus event loop."""
    global _loop, _thread, _player_iface
    if _loop is not None and _loop.is_running():
        _loop.call_soon_threadsafe(_loop.stop)
    if _thread is not None:
        _thread.join(timeout=1)
    _loop = None
    _thread = None
    _player_iface = None
