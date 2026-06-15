"""File locking using fcntl.flock for inter-process advisory locks.

Only works on Linux/macOS. This project targets Linux, so that's fine.
"""

import fcntl
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any


@contextmanager
def file_lock(lockfile: Path, exclusive: bool = True):
    """Context manager that acquires a flock on *lockfile*.

    The lock is released when the context exits.
    """
    lockfile.parent.mkdir(parents=True, exist_ok=True)
    with open(lockfile, "a+") as fh:
        op = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        fcntl.flock(fh.fileno(), op)
        try:
            yield fh
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def read_json_locked(path: Path) -> dict[str, Any]:
    """Read a JSON file under a shared (read) lock."""
    if not path.exists():
        return {}
    with file_lock(path, exclusive=False) as fh:
        fh.seek(0)
        raw = fh.read()
        if not raw.strip():
            return {}
        return json.loads(raw)


def write_json_locked(path: Path, data: dict[str, Any]) -> None:
    """Write a JSON file under an exclusive (write) lock."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with file_lock(path, exclusive=True) as fh:
        fh.seek(0)
        fh.truncate()
        fh.write(json.dumps(data, indent=2, ensure_ascii=False))
        fh.flush()
        import os
        os.fsync(fh.fileno())
