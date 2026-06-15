import os
import tempfile
from pathlib import Path

from app.core.config import resolve_marks_dir


def _validate_folder_name(folder_name: str) -> None:
    if ".." in folder_name or "/" in folder_name or "\\" in folder_name:
        raise ValueError(f"Invalid folder name: {folder_name}")


def _marks_dir() -> Path:
    return Path(resolve_marks_dir())


def _marks_file(folder_name: str) -> Path:
    _validate_folder_name(folder_name)
    return _marks_dir() / f"{folder_name}.txt"


def list_marked_folders() -> list[str]:
    """Return folder names that have a non-empty marks file."""
    md = _marks_dir()
    if not md.exists():
        return []
    result = []
    for f in sorted(md.iterdir()):
        if f.suffix == ".txt" and f.stem != "_folder_status":
            if f.stat().st_size > 0:
                result.append(f.stem)
    return result


def read_marks(folder_name: str) -> list[str]:
    path = _marks_file(folder_name)
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text().splitlines() if line.strip()]


def write_marks(folder_name: str, filenames: list[str]) -> None:
    md = _marks_dir()
    md.mkdir(parents=True, exist_ok=True)

    target = _marks_file(folder_name)
    content = "\n".join(filenames) + ("\n" if filenames else "")

    fd, tmp_path = tempfile.mkstemp(dir=str(md), prefix=".", suffix=".tmp")
    try:
        os.write(fd, content.encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    os.rename(tmp_path, target)
