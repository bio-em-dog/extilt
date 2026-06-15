# Development Guide

## Prerequisites

- Python 3.11+ (managed by UV)
- Node.js 22+
- UV: `curl -LsSf https://astral.sh/uv/install.sh | sh`

## Setup

```bash
# Backend
cd backend
uv sync

# Frontend
cd frontend
npm install
```

## Running

```bash
# One command
./extilt.sh start

# Or manually
cd backend && uv run uvicorn app.main:app --host 0.0.0.0 --port 6868
cd frontend && ./node_modules/.bin/vite --host 0.0.0.0 --port 6869
```

Open `http://<lan-ip>:6869`. The Vite dev server proxies `/api` to the backend.

## Environment Variables

All prefixed with `EXTILT_`:

| Variable | Default | Purpose |
|----------|---------|---------|
| `EXTILT_DATA_ROOT` | `data/` (relative to project root) | Base data directory |
| `EXTILT_IMAGE_ROOT` | `data/images/` | Default image directory |
| `EXTILT_THUMBNAIL_WIDTH` | `256` | Thumbnail width in pixels |
| `EXTILT_LOG_LEVEL` | `INFO` | Logging level (DEBUG, INFO, WARNING, ERROR) |

The IMOD Mean/SD auto-contrast algorithm uses hardcoded parameters
(target mean 150, SD 45 on a 0-255 display scale). See
[Thumbnail Cache](thumbnail-cache.md) for details.

## UI Style Reference

All form elements use a unified sizing baseline: `font-size: 12px`, `padding: 6px` (vertical), `line-height: 1.4`, `box-sizing: border-box`. Text colours follow a functional role scheme.

### Colour Roles

| Role | Colour | Used On |
|------|--------|---------|
| **Heading** | `#aaa` | Section titles (h2), column titles, field labels, bin labels, summary reviewer names |
| **Dimmed hint** | `#555` | Inactive prompts (".hint-dim", sessions with no active session) |
| **Unselected control** | `#888` | Radio buttons / bin-opt in default state |
| **Selected control** | `#e0e0e0` | Radio buttons / bin-opt in `.active` state |
| **Progress text** | `#999` | Cache progress numbers, loading states |
| **Interactive accent** | `#9cf` | Assign, Build Thumbnails button text |
| **Stop / danger** | `#faa` | Stop Build button text |
| **Error** | `#f66` | Validation errors, API failures |
| **Success** | `#6a6` | Auto-assign confirmation |
| **Browse / Auto** | `#adf` | Browse and Auto action buttons |

### Sizing Baseline

| Property | Value |
|----------|-------|
| font-size (forms) | 12px |
| padding (vertical) | 6px |
| line-height | 1.4 |
| box-sizing | border-box |
| border-radius | 4px |

Inputs: `padding: 6px 12px` (horizontal padding for text entry).  
Buttons: `padding: 6px 16px` (wider horizontal padding for click targets).  
Radio labels: `padding: 6px 0` (no horizontal — text fills grid cell).

### Form Grid

The Create form uses a 3-column CSS grid (`auto 18px 1fr`, gap 8px) for label / InfoTip / content alignment. Within the content column, rows use a 4-column sub-grid (`.control-grid`: `repeat(4, 1fr)`, gap 4px) so buttons and inputs share the same column edges across rows.

Session Setup card rows (`.assign-row`, `.bin-row`) use a mini 3-column grid (`8em 18px 1fr`) matching the Create form's label / InfoTip / content pattern.

## Project Structure

See [Architecture](architecture.md) for the full directory tree.

## API Endpoints

### Sessions
`GET/POST /api/sessions` | `PUT /api/sessions/{id}/activate` | `DELETE /api/sessions/{id}` | `PUT /api/sessions/active/assign` | `POST /api/sessions/active/auto-assign`

### Folders
`GET /api/folders?reviewer=` | `GET /api/folders/{name}/images`

### Marks
`GET /api/marks/{folder}` | `POST /api/marks/{folder}` | `GET /api/marks/export/{reviewer}`

### Thumbnails
`GET /api/thumbnails/{folder}/{file}?contrast=auto|full&source=` (source is absolute path for Relion mode)

### Health
`GET /api/health`

## Key Composables

| Composable | Purpose |
|-----------|---------|
| `useDragSelect` | Mouse-based rubber-band selection with Ctrl+deselect. Exposes `selecting`, `selectRect`, `dragHovering`, `selectMode`. Document-level mousemove/mouseup for reliable capture. |
| `useZoom` | Thumbnail size control (80-600px). Ctrl+wheel handler, `zoomIn`/`zoomOut`/`resetZoom` functions. |
| `useShortcuts` | Keyboard shortcut binding. Input-aware (skips when focused on INPUT/TEXTAREA/SELECT). |

## E2E Tests

```bash
cd frontend
npx playwright test
```

Tests cover: click-select, drag-select, Ctrl-deselect. Requires backend running on `:6868` and frontend on `:6869`.

## Build

```bash
cd frontend && ./node_modules/.bin/vite build
```

Output in `frontend/dist/`. Serve with nginx using the included `nginx.conf`.

## Code Quality

- Python: Ruff linting (E, F, I, N rules)
- TypeScript: `vue-tsc --noEmit` for type checking
- Both pass clean before every commit
