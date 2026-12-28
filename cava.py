import os
from dataclasses import dataclass, field
from subprocess import PIPE, Popen, TimeoutExpired
from pathlib import Path


@dataclass
class CavaProcess:
    process: Popen[bytes]
    pending_output: bytes = b""
    latest_frame: list[int] = field(default_factory=list)


def start() -> CavaProcess:
    config_path = Path(__file__).with_name("cava.conf")
    process = Popen(
        ["cava", "-p", str(config_path)],
        stdout=PIPE,
        bufsize=0,
    )
    assert process.stdout is not None
    os.set_blocking(process.stdout.fileno(), False)
    return CavaProcess(process)


def read_latest_frame(cava: CavaProcess, fallback: list[int]) -> list[int]:
    """Drain CAVA's output and keep only its newest complete frame."""
    assert cava.process.stdout is not None

    chunks: list[bytes] = []
    while True:
        try:
            chunk = os.read(cava.process.stdout.fileno(), 65536)
        except BlockingIOError:
            break

        if not chunk:
            break
        chunks.append(chunk)

    if not chunks:
        return cava.latest_frame or fallback

    cava.pending_output += b"".join(chunks)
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
