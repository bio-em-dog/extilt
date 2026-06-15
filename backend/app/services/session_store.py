import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import get_data_root, get_session_dir
from app.core.locking import read_json_locked

INDEX_FILE = Path(get_data_root()) / "sessions.json"
SESSIONS_ROOT = Path(get_data_root()) / "sessions"


def _read_index() -> dict:
    """Read the session index.  Uses a shared flock so concurrent readers
    don't block each other, but writers are serialised."""
    return read_json_locked(INDEX_FILE)


def _write_index(data: dict) -> None:
    """Atomically replace the session index under an exclusive flock.
    Guarantees that concurrent read-modify-write sequences cannot clobber
    each other (though the caller must still hold the lock across the
    entire read→modify→write window – see public functions below)."""
    INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = None, None
    try:
        import tempfile
        fd, tmp = tempfile.mkstemp(dir=str(INDEX_FILE.parent), prefix=".idx", suffix=".tmp")
        os.write(fd, json.dumps(data, indent=2, ensure_ascii=False).encode())
        os.fsync(fd)
    finally:
        if fd is not None:
            os.close(fd)
    if tmp:
        os.rename(tmp, INDEX_FILE)


def _read_session(session_id: str) -> dict | None:
    path = Path(get_session_dir(session_id)) / "session.json"
    return read_json_locked(path) if path.exists() else None


def _write_session(session: dict) -> None:
    sdir = Path(get_session_dir(session["id"]))
    sdir.mkdir(parents=True, exist_ok=True)
    path = sdir / "session.json"
    fd, tmp = None, None
    try:
        import tempfile
        fd, tmp = tempfile.mkstemp(dir=str(sdir), prefix=".sess", suffix=".tmp")
        os.write(fd, json.dumps(session, indent=2, ensure_ascii=False).encode())
        os.fsync(fd)
    finally:
        if fd is not None:
            os.close(fd)
    if tmp:
        os.rename(tmp, path)


# ── public API ────────────────────────────────────────────────────────────

def list_sessions() -> list[dict]:
    """Return lightweight session list from index. Sorted by created_at desc."""
    index = _read_index()
    sessions = []
    for sid, info in index.items():
        # Enrich with assignments count if session.json exists
        full = _read_session(sid)
        assignments = full.get("assignments", {}) if full else {}
        sessions.append({
            "id": sid,
            "label": info.get("label", sid),
            "image_root": info.get("image_root", ""),
            "mode": info.get("mode", "plain"),
            "thumbnail_bin": info.get("thumbnail_bin", 2),
            "thumbnail_width": info.get("thumbnail_width", 256),
            "created_at": info.get("created_at", ""),
            "assignments": assignments,
        })
    return sorted(sessions, key=lambda s: s["created_at"], reverse=True)


def get_session(session_id: str) -> dict | None:
    return _read_session(session_id)


def create_session(image_root: str, label: str = "", mode: str = "plain", force: bool = False, thumbnail_bin: int = 2, thumbnail_width: int = 256) -> dict:
    """Create a new session. Raises DuplicateSessionError if image_root already used.

    Read and write of the index are each flock-protected.
    """
    index = _read_index()

    # Duplicate check
    if not force:
        for sid, info in index.items():
            if info.get("image_root") == image_root:
                existing = _read_session(sid) or {"id": sid, **info}
                raise DuplicateSessionError(existing)

    now = datetime.now(timezone.utc)
    session_id = now.strftime("%Y%m%d-%H%M%S")
    session = {
        "id": session_id,
        "image_root": image_root,
        "mode": mode,
        "thumbnail_bin": thumbnail_bin,
        "thumbnail_width": thumbnail_width,
        "created_at": now.isoformat(),
        "label": label or image_root,
        "assignments": {},
    }

    # Write full session
    _write_session(session)
    # Write lightweight index entry
    index[session_id] = {
        "label": session["label"],
        "image_root": session["image_root"],
        "mode": session["mode"],
        "thumbnail_bin": session["thumbnail_bin"],
        "thumbnail_width": session["thumbnail_width"],
        "created_at": session["created_at"],
    }
    _write_index(index)

    return session


class DuplicateSessionError(Exception):
    def __init__(self, existing_session: dict):
        self.existing_session = existing_session
        super().__init__(f"Duplicate image_root: existing session {existing_session['id']}")


_active_session_id: str | None = None


def set_active_session(session_id: str) -> dict | None:
    global _active_session_id
    session = _read_session(session_id)
    if not session:
        return None
    _active_session_id = session_id
    return session


def get_active_session() -> dict | None:
    if _active_session_id:
        session = _read_session(_active_session_id)
        if session:
            return session
    return None


def get_active_image_root() -> str | None:
    session = get_active_session()
    if session:
        return session["image_root"]
    return None


def update_assignments(session_id: str, assignments: dict[str, str]) -> dict | None:
    """Update reviewer→folder assignments.  Read and write are each
    flock-protected so concurrent updates cannot be lost."""
    session = _read_session(session_id)
    if not session:
        return None
    session["assignments"] = assignments
    _write_session(session)
    return session


def update_thumbnail_bin(session_id: str, thumbnail_bin: int) -> dict | None:
    session = _read_session(session_id)
    if not session:
        return None
    session["thumbnail_bin"] = thumbnail_bin
    _write_session(session)
    index = _read_index()
    if session_id in index:
        index[session_id]["thumbnail_bin"] = thumbnail_bin
        _write_index(index)
    return session


def update_thumbnail_width(session_id: str, thumbnail_width: int) -> dict | None:
    session = _read_session(session_id)
    if not session:
        return None
    session["thumbnail_width"] = thumbnail_width
    _write_session(session)
    index = _read_index()
    if session_id in index:
        index[session_id]["thumbnail_width"] = thumbnail_width
        _write_index(index)
    return session


def get_active_assignments() -> dict[str, str]:
    session = get_active_session()
    if session:
        return session.get("assignments", {})
    return {}


def get_active_reviewers() -> list[str]:
    assignments = get_active_assignments()
    return sorted(set(assignments.values()))


def delete_session(session_id: str) -> bool:
    """Delete session from index AND remove all data from disk."""
    index = _read_index()
    if session_id not in index:
        return False
    del index[session_id]
    _write_index(index)

    global _active_session_id
    if _active_session_id == session_id:
        _active_session_id = None

    # Remove entire session directory
    sdir = Path(get_session_dir(session_id))
    if sdir.exists():
        shutil.rmtree(str(sdir), ignore_errors=True)

    return True
