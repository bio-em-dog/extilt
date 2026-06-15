"""Read Relion STAR files to discover tilt series folder/image structure."""

import re
from pathlib import Path

# Main STAR filename per Relion job type.
_MAIN_STAR_FILE = {
    "relion": "aligned_tilt_series.star",
    "relion_exclude": "selected_tilt_series.star",
}


def parse_star_table(path: str | Path, column_map: dict[str, str]) -> list[dict]:
    """Parse a STAR file's `loop_` table. Returns list of rows, each a dict.

    `column_map` maps output key → STAR column name (without #N suffix).
    The #N suffix in the header line determines which data column to read.

    Example:
        column_map={"name": "_rlnTomoName", "star_file": "_rlnTomoTiltSeriesStarFile"}
        The parser finds `_rlnTomoName #1` → data column 0, `_rlnTomoTiltSeriesStarFile #2` → data column 1.

    Only one `loop_` block is parsed; stops at first blank line after data.
    """
    path = Path(path)
    lines = path.read_text().splitlines()

    # Build: output_key → data column index (0-based), by parsing #N from headers
    key_to_col_idx: dict[str, int] = {}
    # Also record the 1-based max column we need (for validation)
    col_to_key: dict[int, str] = {}

    in_loop = False
    in_header = False
    results: list[dict] = []

    for line in lines:
        stripped = line.strip()

        if not stripped or stripped.startswith("#"):
            if in_loop and not in_header and results:
                break  # blank line after data ends the loop
            continue

        if stripped == "loop_":
            in_loop = True
            in_header = True
            continue

        if in_loop and in_header:
            if stripped.startswith("_"):
                # Parse column header: extract base name and #N index
                match = re.match(r"^(_\w+)\s+#(\d+)", stripped)
                if match:
                    star_name = match.group(1)
                    col_num = int(match.group(2))
                    # Check if this is a column we want
                    for out_key, wanted_name in column_map.items():
                        if star_name == wanted_name:
                            key_to_col_idx[out_key] = col_num - 1  # 0-based
                            col_to_key[col_num] = out_key
                continue
            else:
                in_header = False  # first data line

        if in_loop and not in_header:
            # We must have found all wanted columns
            if not key_to_col_idx:
                return results  # no matching columns found

            max_col_idx = max(key_to_col_idx.values())
            parts = stripped.split()
            if len(parts) <= max_col_idx:
                continue  # skip incomplete lines

            row = {}
            for out_key, col_idx in key_to_col_idx.items():
                row[out_key] = parts[col_idx]
            results.append(row)

    return results


def count_star_table_rows(path: str | Path) -> int:
    """Count data rows in a STAR file's loop_ table (fast, no full parsing)."""
    path = Path(path)
    lines = path.read_text().splitlines()

    in_loop = False
    in_header = False
    count = 0

    for line in lines:
        stripped = line.strip()

        if not stripped or stripped.startswith("#"):
            if in_loop and not in_header and count > 0:
                break
            continue

        if stripped == "loop_":
            in_loop = True
            in_header = True
            continue

        if in_loop and in_header:
            if stripped.startswith("_"):
                continue
            else:
                in_header = False

        if in_loop and not in_header:
            count += 1

    return count


def read_relion_folders(job_dir: str, mode: str = "relion") -> list[dict]:
    """Parse the main STAR file for a Relion job. Returns [{name, star_file}, ...].

    *mode* selects which main STAR file to read:
      - ``"relion"`` → ``aligned_tilt_series.star`` (AlignTiltSeries)
      - ``"relion_exclude"`` → ``selected_tilt_series.star`` (ExcludeTiltImages)
    """
    filename = _MAIN_STAR_FILE.get(mode, _MAIN_STAR_FILE["relion"])
    index_path = Path(job_dir) / filename
    if not index_path.exists():
        raise FileNotFoundError(f"{filename} not found in {job_dir}")
    return parse_star_table(index_path, {
        "name": "_rlnTomoName",
        "star_file": "_rlnTomoTiltSeriesStarFile",
    })


def read_relion_images(project_root: str, star_file_rel: str) -> list[dict]:
    """Parse a per-tilt-series .star file. Returns [{name, path}, ...].

    `name` is the base filename (for display). `path` is the absolute source path.
    """
    full_path = Path(project_root) / star_file_rel
    rows = parse_star_table(full_path, {
        "name": "_rlnMicrographMovieName",
        "rel_path": "_rlnMicrographName",
    })
    for row in rows:
        row["path"] = str(Path(project_root) / row["rel_path"])
        # ExcludeTiltImages STAR files use _rlnMicrographName but not
        # _rlnMicrographMovieName — fall back to rel_path stem
        if "name" not in row:
            row["name"] = row["rel_path"]
        # Always stem the name for clean display (handles "frames/X.eer" etc.)
        row["name"] = Path(row["name"]).stem
    return rows


def read_relion_image_count(project_root: str, star_file_rel: str) -> int:
    """Return the number of images in a per-tilt-series .star file."""
    full_path = Path(project_root) / star_file_rel
    return count_star_table_rows(full_path)
