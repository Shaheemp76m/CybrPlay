import os
import time
from dataclasses import dataclass, field
from subprocess import PIPE, Popen, TimeoutExpired


@dataclass
class CavaProcess:
    process: Popen[bytes]
    pending_output: bytes = b""
    latest_frame: list[int] = field(default_factory=list)
    last_restart_at: float = 0.0


def _spawn_cava() -> Popen[bytes]:
    process = Popen(
        ["cava", "-p", os.path.join(os.path.dirname(__file__), "cava.conf")],
        stdout=PIPE,
        bufsize=0,
    )
    assert process.stdout is not None
    os.set_blocking(process.stdout.fileno(), False)
    return process


def start() -> CavaProcess:
    return CavaProcess(_spawn_cava())


def _maybe_restart(cava: CavaProcess) -> None:
    now = time.monotonic()
    if now - cava.last_restart_at < 1.0:
        return
    cava.last_restart_at = now
    stop(cava)
    cava.pending_output = b""
    cava.latest_frame = []
    cava.process = _spawn_cava()


def read_latest_frame(cava: CavaProcess, fallback: list[int]) -> list[int]:
    """Drain CAVA's output and keep only its newest complete frame."""
    if cava.process.poll() is not None:
        _maybe_restart(cava)
        return fallback

    assert cava.process.stdout is not None
    chunks: list[bytes] = []
    eof = False
    while True:
        try:
            chunk = os.read(cava.process.stdout.fileno(), 65536)
        except BlockingIOError:
            break
        except OSError:
            eof = True
            break

        if not chunk:
            eof = True
            break
        chunks.append(chunk)

    if eof:
        _maybe_restart(cava)
        return fallback

    if not chunks:
        return cava.latest_frame or fallback

    cava.pending_output += b"".join(chunks)
    if len(cava.pending_output) > 131072:
        cava.pending_output = cava.pending_output[-65536:]

    complete_frames, separator, cava.pending_output = cava.pending_output.rpartition(b"\n")
    if not separator:
        return cava.latest_frame or fallback

    values = complete_frames.rsplit(b"\n", 1)[-1].rstrip(b";").split(b";")
    try:
        cava.latest_frame = [int(value) for value in values if value]
    except ValueError:
        pass
    return cava.latest_frame or fallback


def stop(cava: CavaProcess) -> None:
    if cava.process.poll() is not None:
        return

    cava.process.terminate()
    try:
        cava.process.wait(timeout=2)
    except TimeoutExpired:
        cava.process.kill()
