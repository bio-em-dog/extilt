# ExTilt — Tilt Series Screening

Web-based batch visual inspection tool for cryo-EM tilt series data. Review tilt images in a thumbnail grid, mark bad ones with click-and-drag, and export results.

## Features

- **Thumbnail grid review** — browse tilt series images with auto-contrast thumbnails
- **Click and drag selection** — mark bad images with mouse click or rectangle drag; Ctrl+drag to deselect
- **Auto-save** — marks persist automatically (500ms debounce), no save button needed
- **Multi-reviewer support** — weight-based folder assignment for collaborative screening
- **Three data source modes**:
  - **Plain folders** — any directory of image files
  - **Relion AlignTiltSeries** — reads `aligned_tilt_series.star` from Relion jobs
  - **Relion ExcludeTiltImages** — reads `selected_tilt_series.star`, supports applying marks back to STAR files
- **IMOD-style contrast** — Mean/SD auto-normalisation (target mean 150, SD 45)
- **Zoom and keyboard shortcuts** — Ctrl+wheel zoom, Ctrl+Z undo, preset size buttons
- **Background thumbnail pre-warming** — build cache before reviewing for instant browsing
- **Export** — plain text export of all marked images
- **LAN-ready** — designed for 3–4 simultaneous reviewers on a local network

## Quick Start

### Prerequisites

- Python 3.11+ and [UV](https://docs.astral.sh/uv/)
- Node.js 22+

### Install

```bash
git clone <repo-url> extilt
cd extilt

# Backend
cd backend && uv sync

# Frontend
cd ../frontend && npm install
```

### Run

```bash
./extilt.sh start     # Start both services
./extilt.sh status    # Check if running
./extilt.sh stop      # Stop
./extilt.sh restart   # Restart
```

Open `http://<lan-ip>:6869` in your browser.

### Configure

Copy `extilt.env.example` to `extilt.env` and adjust as needed:

```bash
cp extilt.env.example extilt.env
```

The backend reads `extilt.env` at startup. Values set via environment variables take priority over the file. See `docs/development.md` for all available variables.

To change the default ports, set in `extilt.env`:

```
EXTILT_BACKEND_PORT=6868
EXTILT_FRONTEND_PORT=6869
```

Or override temporarily: `EXTILT_FRONTEND_PORT=8080 ./extilt.sh start`

### Move the Data Directory

All session data, marks, and thumbnails are stored under `data/`. To place them elsewhere (e.g., a larger disk or network mount), set `EXTILT_DATA_ROOT` in `extilt.env`:

```
EXTILT_DATA_ROOT=/mnt/nas/extilt-data/
```

Then move existing data:

```bash
rsync -a data/ /mnt/nas/extilt-data/ && rm -rf data/
```

## Usage

### 1. Create a Session

Choose a mode and enter the directory path:

| Mode | Path |
|------|------|
| **Plain folders** | Root directory containing subdirectories of images |
| **Relion (AlignTilt)** | Relion AlignTiltSeries job directory (contains `aligned_tilt_series.star`) |
| **Relion (ExcludeTilt)** | Relion ExcludeTiltImages job directory (contains `selected_tilt_series.star`) |

The app automatically detects the folder type when you click "Create & Open". If the detected type differs from your selection, a confirmation dialog appears.

### 2. Session Setup (Optional)

Both reviewers and thumbnails are optional — you can click **Start Reviewing** right away.

**Assign Reviewers:** By default you work alone without folder distribution. For multi-reviewer collaboration, set the number of reviewers and weight ratios (e.g., `2:1` for a 2/3 to 1/3 split), then click **Assign** to distribute folders.

**Build Thumbnails:** Click **Build Thumbnails** to pre-generate the thumbnail cache for faster browsing. Without it, thumbnails are generated on demand.

### 3. Review Images

Click **Start Reviewing** to enter the review interface:

| Action | Result |
|--------|--------|
| Click thumbnail | Toggle mark (select/deselect) |
| Drag rectangle | Select all images in the area |
| Ctrl + drag | Deselect all images in the area |
| Ctrl + Z | Undo last mark action |
| Ctrl + wheel | Zoom thumbnails in/out |

Marks are auto-saved 500ms after your last change. The "Marked" counter in the toolbar shows your progress.

### 4. Export Results

Click **Export marks** in the toolbar to open a plain text listing of all marked images (`folder/filename` per line).

### Relion Directory Structure

Relion modes expect a standard Relion project layout. The job directory must be exactly two levels deep:

```
project_root/
  └── JobType/
      └── jobXXX/
          ├── aligned_tilt_series.star   (AlignTiltSeries)
          │   or selected_tilt_series.star (ExcludeTiltImages)
          └── tilt_series/
              └── Position_*.star
```

**AlignTiltSeries** (`relion`): reads `aligned_tilt_series.star`. Review aligned tilt series before tomogram reconstruction. Read-only.

**ExcludeTiltImages** (`relion_exclude`): reads `selected_tilt_series.star`. Mark images to exclude and write marks back to STAR files via **Apply to STAR**. Each per-series STAR file is backed up as `.star.orig` (one-time), then rewritten with marked rows removed. Restore with `mv Position_1.star.orig Position_1.star`.

## Documentation

| Document | Audience |
|----------|----------|
| [Architecture](docs/architecture.md) | Developers — system design |
| [Development Guide](docs/development.md) | Developers — setup and configuration |
| [Relion Mode](docs/relion-mode.md) | Developers — STAR parsing and data mapping |
| [Sessions](docs/sessions.md) | Developers — session lifecycle and API |
| [Thumbnail Cache](docs/thumbnail-cache.md) | Developers — pipeline and performance |

### Review Interface Details

**Sidebar (left):** Search folders by name, sort (Alphabetical / STAR order / Position group / Mark count), click to scroll, badge shows marked count per folder.

**Image panel (right):** Sticky folder headers, thumbnail grid with filename labels, lazy loading on scroll.

**Toolbar:** Zoom -/+ / Reset, View mode (Default / Enhanced contrast), Marked count, Apply to STAR (ExcludeTiltImages only), Export marks.

### Switching Sessions and Reviewers

Click **Sessions** in the header to return to the session management page. If reviewers were assigned, select your name from the header dropdown to see only your assigned folders.

### Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| Ctrl + = / Ctrl + wheel up | Zoom in |
| Ctrl + - / Ctrl + wheel down | Zoom out |
| Ctrl + 0 | Reset zoom |
| Ctrl + Z | Undo marks |
| Hold Ctrl | Switch to deselect mode |

## Tech Stack

- **Backend**: Python 3.11+, FastAPI, Uvicorn, mrcfile, Pillow, NumPy
- **Frontend**: Vue 3, TypeScript, Vite, Pinia
- **Storage**: Plain text files + JSON (no database)
- **Image formats**: MRC/MRCS/REC/ST, JPEG, PNG, WebP, TIFF, BMP

## License

PolyForm Noncommercial 1.0.0 — free for academic and noncommercial use. Commercial use requires a separate license.
