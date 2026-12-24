"""Bounded reads of regular files, shared by both offline auditors."""
from pathlib import Path
import os
import stat


def read_regular(path: Path, limit: int) -> tuple[bytes, os.stat_result]:
    # Preserve existing support for aliases to regular files. Reject special
    # files before opening and verify the opened descriptor as well.
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("migration input must be a regular file")
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("migration input must be a regular file")
        return stream.read(limit + 1), info
