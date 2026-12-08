"""Format local paths as SARIF artifact references without accessing them."""

from os import fsencode
from pathlib import Path
from urllib.parse import quote


def artifact_uri(filename: str) -> str:
    path = Path(filename)
    if path.is_absolute():
        return path.as_uri()
    return quote(fsencode(path.as_posix()), safe="/")
