"""The saved list of open files: a JSON array of URIs. Pure Python, no GI."""

import json
import os
import tempfile
from pathlib import Path


def default_path() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "xed" / "restore-tabs.json"


def load(path: Path) -> list[str]:
    """The saved URIs in tab order; empty if the file is missing or damaged."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [uri for uri in data if isinstance(uri, str)]


def save(path: Path, uris: list[str]) -> None:
    """Replace the list atomically. Only the user can read it. Raises OSError."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".restore-tabs-")  # mode 0600
    try:
        with open(fd, "w", encoding="utf-8") as f:
            json.dump(uris, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise
