"""Saving files so that a save that fails doesn't leave half a file."""

from __future__ import annotations

from contextlib import suppress
import os
import tempfile
from pathlib import Path


def write_new(path: Path, data: bytes) -> None:
    """Write beside the file first, then give it its name. Stopped halfway, there is no file."""
    handle, beside = tempfile.mkstemp(dir=path.parent, prefix=f"{path.stem}-", suffix=".tmp")
    try:
        with open(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(handle)  # on the disk before it gets its name, in case the power goes
        os.replace(beside, path)
    except BaseException:
        os.unlink(beside)
        raise


def write_over(path: Path, data: bytes) -> None:
    """Write a file, and put back what was there if that fails.

    Not the way write_new does it: OneDrive holds the files in Documents while it
    uploads them, and swapping one it holds took 40 seconds.
    """
    before = path.read_bytes() if path.is_file() else None
    try:
        path.write_bytes(data)
    except OSError:
        with suppress(OSError):
            path.unlink() if before is None else path.write_bytes(before)
        raise
