# Relion STAR Mode — Developer Reference

## Data Mapping

| ExTilt concept | Plain mode source | Relion mode source |
|---------------|-------------------|-------------------|
| Folder (tilt series) | Subdirectory name | `_rlnTomoName` in main STAR |
| Image | File in subdirectory | `_rlnMicrographMovieName` in per-series STAR |
| Display name | Filename with extension | Stem of `_rlnMicrographMovieName` (extension stripped) |
| Image path | `image_root/folder/file` | Project root + `_rlnMicrographName` |

Column positions are looked up by name (not position), so the parser handles both AlignTiltSeries (column #2) and ExcludeTiltImages (column #8) main STAR formats.

## Path Resolution

Given job directory `/project/AlignTiltSeries/job006/`:

1. Project root = `/project/` (two levels up from job directory)
2. Main STAR → `tilt_series/Position_1.star` (relative to project root)
3. Per-series STAR → `MotionCorr/job003/frames/...EER.mrc` (relative to project root)
4. Absolute path = project root + relative path

The `image_root.parent.parent` convention assumes:

```
project_root/
  └── JobType/
      └── jobXXX/
          ├── aligned_tilt_series.star  (or selected_tilt_series.star)
          └── tilt_series/
              └── Position_*.star
```

## Star File Format Differences

### AlignTiltSeries (`relion`)

- Main STAR: `aligned_tilt_series.star`
- Per-series STARs: 27 columns, RELION native format
- Column format: space-delimited, `# version 50001`

### ExcludeTiltImages (`relion_exclude`)

- Main STAR: `selected_tilt_series.star`
- Per-series STARs: 22 columns, Python starfile library format
- Column format: tab-delimited, `# Created by the starfile Python package`

## Constraints

- The job directory must contain the expected main STAR file
- Image paths in STAR files must be valid and reachable from the project root
- The `image_root.parent.parent` convention requires standard Relion directory layout
- Apply to STAR only works in ExcludeTiltImages mode; AlignTiltSeries mode is read-only

## Implementation

`backend/app/services/star_reader.py` — pure Python STAR parser:
- Finds `loop_` keyword in STAR files
- Reads column headers with `#N` index notation
- Splits whitespace-separated data lines (handles both tab and space delimiters)
- Column mapping by name, not position
- No external dependencies

`backend/app/services/star_writer.py` — STAR file filtering:
- Reads per-series STAR files, filters rows by marked stems
- Creates `.orig` backup on first modification
- Writes back via atomic tempfile + rename
