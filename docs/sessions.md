# Session Management

## Concept

A session binds a review project to a specific data directory. Everything — marks, thumbnails, reviewer assignments — lives under the session directory. Sessions are independent and portable.

## Data Layout

```
data/
├── sessions.json                      # Index: {id: {label, image_root, mode, created_at, ...}}
└── sessions/
    └── <session_id>/                  # Per-session directory (ID = YYYYMMDD-HHMMSS)
        ├── session.json               # Full metadata + assignments
        ├── marks/
        │   └── <folder_name>.txt      # Per-folder marks (one filename per line)
        └── thumbnails/
            └── <stem>_b2_w256.webp    # Cached thumbnails
```

Sessions are isolated from each other: deleting a session removes its entire directory (`shutil.rmtree`), leaving other sessions untouched.

## Session Lifecycle

### 1. Create

User provides `image_root` path, mode (`plain`, `relion`, or `relion_exclude`), pre-Bin factor, and thumbnail width. Backend:

- Validates the directory exists
- For Relion modes, validates the expected main STAR file exists
- Checks for duplicates: same `image_root` returns HTTP 409 with existing session info
- Session ID is timestamp-based: `YYYYMMDD-HHMMSS`
- Writes session to `session.json` and index entry to `sessions.json`

### 2. Activate

Clicking a session in the list activates it and shows the Session Setup panel with two sections:

**Reviewers** (left):
- Set count and weight ratio (colon-separated: `2:1:1`)
- Click Assign to distribute folders proportionally
- Reviewer names are auto-generated: `reviewer1`, `reviewer2`, etc.

**Thumbnails** (right):
- Cache progress bar with live polling
- pre-Bin selector (1, 2, 4, 8)
- Thumbnail width selector (256, 512 px)
- Build / Re-Build / Stop buttons

### 3. Review

Click "Start Reviewing" to enter the main view. Select reviewer identity from the header dropdown. Folder list filters to assigned folders. Marks auto-save with 500ms debounce.

### 4. Delete

Removes the entire session directory (`shutil.rmtree`) and index entry. Requires typing the session ID in a confirmation dialog to prevent accidental deletion.

## Duplicate Detection

Creating a session for an already-used `image_root` returns HTTP 409 with the existing session's details. The UI shows options to:
- **Open existing** — activate the existing session
- **Create anyway** — force-create a new one (useful for re-reviewing)

## Active Session

The active session ID is held in process memory. It determines:

- Which marks directory is used
- Which thumbnails directory is used
- Which image root is resolved (overrides `EXTILT_IMAGE_ROOT`)
- Which mode's folder/image discovery logic runs

The frontend always starts at the session list; a session must be activated before reviewing.

## File Locking

Reads and writes to `sessions.json` and per-session `session.json` use `fcntl.flock` to protect against concurrent modification by multiple users. Marks files do not use locking — reviewer assignments ensure non-overlapping folder sets.

## Reviewer Assignment

- Weights are colon-separated integer ratios: `2:1:1` with 100 folders → reviewer1 gets 50, reviewer2 25, reviewer3 25
- Distribution algorithm: `floor(total × weight / sum_weight)`, remainders assigned by weight rank
- Stored in `session.json` under `assignments: {folder_name: reviewer_name}`
- Marks files are flat (not per-reviewer) — assignment splits the workload, not the output

## API Reference

| Method | Endpoint | Purpose |
|--------|----------|---------|
| `GET` | `/api/sessions` | List all sessions |
| `POST` | `/api/sessions` | Create session |
| `PUT` | `/api/sessions/{id}/activate` | Activate session |
| `GET` | `/api/sessions/active` | Get active session |
| `DELETE` | `/api/sessions/{id}` | Delete session + all data |
| `PUT` | `/api/sessions/active/assign` | Set folder→reviewer assignments |
| `GET` | `/api/sessions/active/assignments` | Get assignments |
| `GET` | `/api/sessions/active/reviewers` | List reviewer names |
| `POST` | `/api/sessions/active/auto-assign` | Auto-generate assignments |
| `PUT` | `/api/sessions/{id}/thumbnail-bin` | Update thumbnail bin factor |
| `PUT` | `/api/sessions/{id}/thumbnail-width` | Update thumbnail width |
| `GET` | `/api/sessions/detect-mode` | Auto-detect mode for a directory |
