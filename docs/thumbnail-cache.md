# Thumbnail Cache

## Overview

Each source image (MRC file) produces one WebP thumbnail on disk.  
Generation happens in a **producer-consumer pipeline** that reads MRC files
sequentially and processes them in parallel. Once cached, thumbnails are
served as static files with zero overhead.

## Cache Storage

```
data/sessions/{session_id}/thumbnails/
├── Position_1_040_-60_00_20260422_135023_EER_b2.webp
├── Position_1_039_-57_00_20260422_135023_EER_b2.webp
└── ...
```

| Component | Meaning |
|-----------|---------|
| Stem | Source file name (no extension) |
| `_b{bin}` | Bin factor — the stride used when downsampling from the raw MRC |
| `.webp` | Output format, configurable via `EXTILT_THUMBNAIL_FORMAT` (default `webp`) |

## Normalisation Algorithm

IMOD-style Mean/SD auto contrast (target mean 150, SD 45 on a 0-255 display scale):

```
M = arr.mean()
S = arr.std()
if S < 0.1: S = 0.1               # guard against flat images
black = M - 150 × S / 45
white = M + 105 × S / 45
if white - black < 4:              # minimum spread
    center = (white + black) / 2
    black, white = center - 2, center + 2
return clip(arr, black, white) → linear stretch → uint8
```

With targetMean=150, targetSD=45 the effective range is approximately:
`black ≈ M - 3.33S`, `white ≈ M + 2.33S`. The asymmetry (150 > 127.5) biases
the display slightly brighter — suitable for cryo-EM dark-background imagery.

This is **O(n)** — two passes (mean + std) — no percentile sorting. At bin=2
(~2048 px, ~4 Mpixel) it takes ~0.01 s per image.

## Pipeline

```
Producer Thread (1 daemon)           BoundedSemaphore(200)        CPU Pool (cpucount/2)
┌────────────────────────┐          ┌──────────────────┐        ┌─────────────────────────┐
│ for each path:          │ submit()│ acquire() blocks │        │ _generate_from_raw()    │
│   mmap → bin → .copy()  │────────→│ when qsize ≥ 200  │───────→│  Mean/SD → black/white  │
│   顺序读，磁头不抖动     │         │                  │        │  clip/stretch           │
│                         │         │ callback:release │        │  PIL resize → webp save │
└────────────────────────┘          └──────────────────┘        └─────────────────────────┘
```

Interactive requests (browser `<img>` loads):
- Cache hit → `FileResponse` immediately, no queue
- Cache miss → 404 — the browser never triggers generation; only background
  pre-warming produces thumbnails

## Bin Factor

The **bin** controls how many pixels are read from the original MRC file.

| Bin | Stride | Example (4096 px MRC) | Disk read per image |
|-----|--------|-----------------------|---------------------|
| 1   | `[::1, ::1]` | 4096×4096 | ~64 MB |
| 2   | `[::2, ::2]` | 2048×2048 | ~16 MB |
| 4   | `[::4, ::4]` | 1024×1024 | ~4 MB |
| 8   | `[::8, ::8]` | 512×512 | ~1 MB |

Bin (called **pre-Bin** in the UI to distinguish it from full-image binning) is
set **per session** when creating a new session, or changed later in the Session
panel.  Changing pre-Bin and clicking **Re-Build Thumbnails** regenerates all
thumbnails at the new resolution.  Old bin files are orphaned on disk; only the
current bin's files are counted in cache status.

Memory-mapped I/O (`mrcfile.mmap`) ensures only the strided rows are paged in
from disk.

## Frontend Enhance Mode

The toolbar has a **View** dropdown: `Default` / `Enhanced`.

- **Default**: thumbnails are displayed as-is with the IMOD Mean/SD contrast
- **Enhanced**: applies CSS `filter: contrast(1.3)` on top — pure browser-side,
  no re-generation, no network requests

Each source image produces one WebP thumbnail. The frontend Enhance toggle
applies CSS `filter: contrast(1.3)` for additional visual boost without
re-generation.

## Background Pre-warming

In the Session Setup panel, clicking **Build Thumbnails** (or **Re-Build Thumbnails**
if pre-Bin was changed) enqueues all source image paths for sequential generation.

- Only uncached images (for the current bin) are enqueued
- A single producer thread reads MRC files one-by-one (no HDD thrashing)
- The button becomes **Stop** while running — clicking it drains pending items
- Progress (cached / total) is displayed in a progress bar, refreshed every 3 s.
  Total comes from summing folder `image_count` values (not from the backend
  prewarm global, which is reset on every session switch).
- Idempotent: clicking again while already running returns `"already running"`
- If pre-Bin is changed, the session's `thumbnail_bin` is updated server-side
  before pre-warming starts. These two steps run sequentially (`await`).

### Session Switch Behaviour

When switching sessions:
1. **Prewarming is NOT stopped**. The backend `activate` endpoint no longer calls
   `stop_prewarm()`. A running prewarm continues in the background while the user
   browses another session.
2. Frontend syncs `prewarmRunning` from the server and checks whether the active
   prewarm belongs to the current session via `session_id`. Only the owning session
   shows "Stop Build" and live progress; other sessions show "Build Thumbnails".
3. Cache polling (every 3 s) passes the current session ID to `cache-status`, so
   each session sees its own thumbnail counts independently.

#### Prewarm Conflict

Only one prewarm can run at a time (backend global singleton). If the user clicks
**Build Thumbnails** on session B while session A is prewarming, a confirmation
dialog appears: "Session A is already building thumbnails. Stop it and start here?"
— **Stop & Build** / **Cancel**.

When clicking **Start Reviewing** on a session while another is prewarming in the
background, an informational reminder dialog is shown (no choice — just dismiss
and proceed). Thumbnails for the current session generate on-demand in the review
view.

### Start Reviewing Flow

Clicking **Start Reviewing >** calls `startPrewarm()` with `await` before emitting
the view-switch event. This guarantees the bin update completes server-side and
prewarm is kicked off before the review view loads its first thumbnail. Without
the `await`, the review view could briefly request thumbnails at the old bin.

## UI Cache Status

The image stream toolbar shows real-time thumbnail cache progress:

```
Thumbnails  1234 / 13482 (9%)
```

- **First number**: cached WebP files on disk for the current bin
  (`GET /api/thumbnails/cache-status`, polled every 5 s)
- **Second number**: total source images across all folders
- **Percentage**: green when ≥80%, amber when <80%
- **Force refresh** was removed — all thumbnail management (build, stop, bin
  switching) is consolidated in the Session Setup page

### Per-Session Cache Status

The `cache-status` endpoint accepts an optional `?session_id=` query parameter.
When provided, it counts thumbnails in that session's directory with that session's
bin/width settings — regardless of which session is currently active. The frontend
always passes the current session ID, so each session's thumbnail counts are
displayed independently.

Different bin thumbnails coexist on disk (e.g., `image_b2.webp` and `image_b4.webp`).
Old bin files are orphaned if not manually cleaned up. Switching back and regenerating
is harmless — existing same-bin files are skipped, different-bin files are ignored.

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/thumbnails/cache-status` | GET | `{cached_count, thumbnail_dir}` — optional `?session_id=` for per-session counting |
| `/api/thumbnails/clear-cache` | POST | Deletes current-bin thumbnails, triggers pre-warm |
| `/api/thumbnails/prewarm` | POST | Starts background pre-warming (idempotent) |
| `/api/thumbnails/prewarm-status` | GET | `{active, total_paths}` — total persists across prewarm runs |
| `/api/thumbnails/stop-prewarm` | POST | Drains pending prewarm items from the queue |
| `/api/sessions/{id}/thumbnail-bin` | PUT | Update session pre-Bin (query: `bin`) |

## Layout Stability

The review view uses two measures to prevent layout shift during scroll navigation:

**`aspect-ratio: 1` on thumbnails** — Since MRC source images are square, each `<img>` gets `aspect-ratio: 1` in CSS. Before the image loads, the browser reserves a square area matching the thumbnail width. Once the image decodes, the natural aspect ratio replaces the CSS placeholder. This eliminates the primary source of layout shift (images going from 0→full height).

**Thumbnail preloading** — When clicking a folder in the sidebar, the first 6 thumbnail URLs are preloaded via `new Image()` before `scrollIntoView` runs. Combined with `aspect-ratio`, this ensures the critical area around the scroll target has stable dimensions before the scroll animation starts.

**Dynamic bottom spacer** — A `ResizeObserver` monitors the image panel content and sizes a spacer element so the last folder's header can always reach the sticky position (`top: 0`). When the last folder's images don't fill the viewport, exact padding is added; when they exceed one screen, the spacer is zero-height. The spacer height is calculated from `lastAnchor.offsetTop + lastAnchor.offsetHeight` (excluding the spacer itself to avoid oscillation).

## Memory Budget

A `BoundedSemaphore(200)` gates submissions to the CPU pool. At bin=2 each raw
array from the producer is ~16 MB (2048×2048 float32), so the in-flight memory
ceiling is ~3.2 GB.

## Performance Notes

- **HDD**: Single-threaded sequential reading is critical. The producer-consumer
  design avoids head thrashing entirely.
- **SSD/NVMe**: The bounded queue still prevents memory exhaustion on large
  datasets (100k+ images).
- **CPU**: The compute pool size is `os.cpu_count() // 2` (minimum 2).

## Configuration

| Env variable | Default | Description |
|-------------|---------|-------------|
| `EXTILT_DATA_ROOT` | `./data` | Base data directory |
| `EXTILT_THUMBNAIL_WIDTH` | `256` | Output thumbnail width in pixels |
| `EXTILT_THUMBNAIL_FORMAT` | `webp` | Output format (PIL-supported) |
