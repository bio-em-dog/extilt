"""Rewrite per-series STAR files — remove rows for excluded tilt images.

Only meaningful for ExcludeTiltImages (relion_exclude) mode.
"""

import os
import shutil
import tempfile
from pathlib import Path

from app.core.logging import logger
from app.services.file_store import read_marks


def apply_marks_to_session(session: dict) -> dict:
    """Apply marks from all folders to their per-series STAR files.

    If all rows in a per-series file are removed, the corresponding entry
    is also removed from the main STAR file (``selected_tilt_series.star``
    or ``aligned_tilt_series.star``).

    Returns a summary dict:
      {"modified": int, "removed": int, "folders": [...], "main_star_removed": int}
    """
    from app.services.star_reader import _MAIN_STAR_FILE, read_relion_folders

    image_root = Path(session["image_root"])
    mode = session.get("mode", "relion")
    project_root = image_root.parent.parent

    folders = read_relion_folders(str(image_root), mode=mode)

    modified = 0
    total_removed = 0
    details = []
    fully_removed: list[str] = []  # folder names entirely removed

    for f in folders:
        marks = set(read_marks(f["name"]))
        star_path = project_root / f["star_file"]
        if not star_path.exists():
            logger.warning("STAR file not found: %s", star_path)
            continue

        orig_path = Path(str(star_path) + ".orig")
        has_orig = orig_path.exists()
        if not marks and not has_orig:
            continue

        if not marks and has_orig:
            # Restore original — no marks remain for this folder
            shutil.copy2(orig_path, star_path)
            modified += 1
            details.append({
                "folder": f["name"],
                "removed": 0,
                "star_file": str(star_path),
            })
            continue

        removed, kept = _filter_star_file(star_path, marks)
        if removed > 0 or has_orig:
            modified += 1
            total_removed += removed
            details.append({
                "folder": f["name"],
                "removed": removed,
                "star_file": str(star_path),
            })
            if kept == 0 and removed > 0:
                fully_removed.append(f["name"])

    main_star_removed = 0
    if fully_removed and mode == "relion_exclude":
        main_star = image_root / _MAIN_STAR_FILE.get(mode, "selected_tilt_series.star")
        main_star_removed = _remove_from_main_star(main_star, fully_removed)

    return {
        "modified": modified,
        "removed": total_removed,
        "folders": details,
        "main_star_removed": main_star_removed,
    }


# ── internal helpers ────────────────────────────────────────────────────────

def _backup(star_path: Path) -> None:
    """Create a one-time .orig backup."""
    backup_path = Path(str(star_path) + ".orig")
    if not backup_path.exists():
        shutil.copy2(star_path, backup_path)
        logger.info("Backed up %s -> %s", star_path.name, backup_path.name)


def _parse_star_lines(lines: list[str]) -> tuple[list[str], list[str], int | None]:
    """Split a STAR file into header/doc lines, data lines, and the
    0-based column index of ``_rlnMicrographMovieName``.

    Returns (header_lines, data_lines, col_idx).
    *col_idx* is None if the column was not found.
    """
    header_lines: list[str] = []
    data_lines: list[str] = []
    col_idx: int | None = None
    in_headers = False
    in_data = False

    for line in lines:
        stripped = line.strip()

        # Detect loop_ → entering header section
        if stripped == "loop_":
            header_lines.append(line)
            in_headers = True
            continue

        if in_headers and stripped.startswith("_"):
            header_lines.append(line)
            # Parse column index — try both AlignTiltSeries and ExcludeTiltImages formats
            if col_idx is None:
                col_idx = _parse_col_idx(stripped, "_rlnMicrographMovieName")
            if col_idx is None:
                col_idx = _parse_col_idx(stripped, "_rlnMicrographName")
            continue

        # First non-header line after loop_ → data starts
        if in_headers and not stripped.startswith("_"):
            in_headers = False
            in_data = True

        if in_data:
            if stripped:
                data_lines.append(line)
            # blank line in data = end of data block
            else:
                in_data = False
        else:
            # Before loop_ or after data block — preserve as header/doc
            header_lines.append(line)

    return header_lines, data_lines, col_idx


def _parse_col_idx(header_line: str, column_name: str) -> int | None:
    """Parse the 0-based column index from a STAR header line like
    ``_rlnMicrographMovieName #1``."""
    import re
    line = header_line.strip()
    if not line.startswith(column_name):
        return None
    m = re.match(r"_\w+\s+#(\d+)", line)
    if m:
        return int(m.group(1)) - 1  # 1-based → 0-based
    return None


def _filter_star_file(star_path: Path, marked_stems: set[str]) -> tuple[int, int]:
    """Filter a single per-series STAR file in place.

    * Creates a ``.orig`` backup on first modification.
    * Removes rows whose movie-name stem is in *marked_stems*.
    * Preserves the original file's formatting.
    * Always reads from the .orig backup (if it exists) so previously removed
      rows are restored when their marks are cleared.

    Returns (removed, kept) — the number of rows removed and kept.
    """
    _backup(star_path)

    # Always work from the original backup so each apply is idempotent
    # — previously removed rows come back if no longer marked.
    orig_path = Path(str(star_path) + ".orig")
    source = orig_path if orig_path.exists() else star_path
    lines = source.read_text().splitlines()
    header_lines, data_lines, col_idx = _parse_star_lines(lines)

    if col_idx is None:
        logger.warning("Column not found in %s", source.name)
        return 0

    kept: list[str] = []
    removed = 0

    for line in data_lines:
        parts = line.split()
        if len(parts) <= col_idx:
            kept.append(line)
            continue
        movie_name = parts[col_idx]
        stem = Path(movie_name).stem
        if stem in marked_stems:
            removed += 1
        else:
            kept.append(line)

    # Reassemble and write atomically
    content = "\n".join(header_lines + kept) + "\n"

    fd, tmp = tempfile.mkstemp(dir=str(star_path.parent), prefix=".", suffix=".tmp")
    try:
        os.write(fd, content.encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    os.rename(tmp, star_path)

    logger.info("Removed %d rows from %s (%d kept)", removed, star_path.name, len(kept))
    return removed, len(kept)


def _remove_from_main_star(main_star: Path, removed_names: list[str]) -> int:
    """Remove entries from the main STAR file for fully-excluded tilt series.

    Creates a .orig backup before first modification.
    Returns the number of rows removed.
    """
    if not main_star.exists():
        return 0

    _backup(main_star)
    lines = main_star.read_text().splitlines()
    header_lines, data_lines, col_idx = _parse_star_lines_for_column(lines, "_rlnTomoName")

    if col_idx is None:
        logger.warning("_rlnTomoName not found in %s", main_star.name)
        return 0

    exclude = set(removed_names)
    kept: list[str] = []
    removed = 0

    for line in data_lines:
        parts = line.split()
        if len(parts) <= col_idx:
            kept.append(line)
            continue
        if parts[col_idx] in exclude:
            removed += 1
        else:
            kept.append(line)

    if removed == 0:
        return 0

    content = "\n".join(header_lines + kept) + "\n"
    fd, tmp = tempfile.mkstemp(dir=str(main_star.parent), prefix=".", suffix=".tmp")
    try:
        os.write(fd, content.encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    os.rename(tmp, main_star)

    logger.info("Removed %d rows from %s (%d kept)", removed, main_star.name, len(kept))
    return removed


def _parse_star_lines_for_column(lines: list[str], column_name: str) -> tuple[list[str], list[str], int | None]:
    """Like _parse_star_lines but looks for a specific column name."""
    header_lines: list[str] = []
    data_lines: list[str] = []
    col_idx: int | None = None
    in_headers = False
    in_data = False

    for line in lines:
        stripped = line.strip()

        if stripped == "loop_":
            header_lines.append(line)
            in_headers = True
            continue

        if in_headers and stripped.startswith("_"):
            header_lines.append(line)
            if col_idx is None:
                col_idx = _parse_col_idx(stripped, column_name)
            continue

        if in_headers and not stripped.startswith("_"):
            in_headers = False
            in_data = True

        if in_data:
            if stripped:
                data_lines.append(line)
            else:
                in_data = False
        else:
            header_lines.append(line)

    return header_lines, data_lines, col_idx
