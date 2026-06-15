# Architecture

## Overview

```
Browser (Vue 3 SPA) ──LAN──▶ Nginx (optional) ──▶ FastAPI (Uvicorn)
                               /images/* → disk    SQLite-free: text files + JSON
```

The frontend is a single-page app with no router. All state lives in Pinia stores. The backend is a REST API with no database — all data stored as plain files.

## Data Flow

1. User creates session → backend writes `sessions.json` index + `sessions/{id}/session.json`
2. User opens session → backend reads `session.json`, resolves `image_root`
3. Folder list: `folders.py` scans directory (plain mode) or parses STAR files (Relion mode)
4. Image list: per-folder scan or per-tilt-series STAR parse
5. Thumbnails: producer-consumer pipeline, mmap I/O, cached under `sessions/{id}/thumbnails/`
   — see [Thumbnail Cache](thumbnail-cache.md) for details
6. Marks: auto-saved as `sessions/{id}/marks/{folder}.txt`
7. Assignments: per-session reviewer→folder mapping stored in `sessions/{id}/session.json`

## Directory Structure

```
extilt/
├── backend/
│   └── app/
│       ├── main.py              # FastAPI app, lifespan, CORS
│       ├── core/config.py       # Settings, dynamic path resolution
│       ├── api/
│       │   ├── folders.py       # Folder/image listing (plain + Relion)
│       │   ├── marks.py         # Mark CRUD + export
│       │   ├── sessions.py      # Session CRUD + auto-assign + delete
│       │   └── thumbnails.py    # Thumbnail generation + cache
│       ├── services/
│       │   ├── file_store.py    # Text file marks with atomic writes
│       │   ├── image_reader.py  # MRC/Pillow format dispatch
│       │   ├── session_store.py # Session index + metadata + dedup
│       │   ├── star_reader.py   # Relion STAR file parser
│       │   └── thumbnail.py     # Generate + cache + auto_contrast
│       └── schemas/models.py    # Pydantic models
├── frontend/
│   ├── index.html              # Page title, favicon link
│   ├── public/
│   │   └── favicon.svg         # 4×4 grid icon (red = marked images)
│   └── src/
│       ├── App.vue              # Three-step flow: session → main
│       ├── api/index.ts         # Fetch wrappers
│       ├── components/
│       │   ├── SessionSelect.vue # Session CRUD + assignment + mode
│       │   ├── MainView.vue     # Split-panel layout
│       │   ├── ImageStream.vue  # Unified image grid + zoom + drag + toolbar
│       │   ├── FolderList.vue   # Sidebar folder list + scroll-to
│       │   ├── SelectionOverlay.vue # Drag rectangle (select/deselect colors)
│       │   └── InfoTip.vue      # Inline help popovers
│       ├── composables/
│       │   ├── useDragSelect.ts # Mouse-based drag selection
│       │   ├── useZoom.ts       # Thumbnail size zoom
│       │   └── useShortcuts.ts  # Keyboard shortcut binding
│       └── stores/
│           ├── folders.ts       # Folder/image data
│           ├── selection.ts     # Marked image Set
│           └── preferences.ts   # Reviewer name, contrast, shortcuts
└── data/                        # All runtime data
    ├── sessions.json            # Lightweight session index
    ├── images/                  # Test images (not used in Relion mode)
    └── sessions/{id}/
        ├── session.json         # Full session metadata
        ├── marks/               # Per-folder mark files
        └── thumbnails/          # Cached WebP thumbnails
```

## Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| No database | Human-readable files, git-friendly, trivially scriptable |
| Session-scoped data | Clean deletion (`rm -rf`), portable, isolated |
| Auto-save (500ms debounce) | No save button needed, no lost work on crash |
| CSS flex-wrap grid (no virtua) | virtua VGrid not exported; 40-100 imgs/folder fits without virtualization |
| Mouse events (not Pointer Events) | Better cross-browser reliability (esp. Edge) |
| Thumbnail size zoom (not transform) | Simpler, viewport stays fixed, images reflow naturally |
| `?source=` param for thumbnails | Relion absolute paths vs plain relative paths |
| Producer-consumer thumbnails | Single I/O thread avoids HDD thrashing; bounded queue caps memory |
| IMOD Mean/SD contrast | O(n) vs percentile O(n log n); consistent brightness across tilt series |
| In-memory folder cache | Avoids re-reading 333 STAR files per API call; invalidated on session switch |
| Reviewer + Thumbnails as peers | Both optional before reviewing; two-column layout communicates this |
