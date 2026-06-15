from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import get_browse_blacklist, get_browse_roots, get_image_root, is_path_blacklisted, is_path_within_roots
from app.core.logging import logger
from app.services.session_store import (
    list_sessions,
    get_session,
    create_session,
    set_active_session,
    get_active_session,
    update_assignments,
    update_thumbnail_bin,
    update_thumbnail_width,
    get_active_assignments,
    get_active_reviewers,
    delete_session,
    DuplicateSessionError,
)

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _background_prewarm(image_root: str, mode: str, session_id: str, bin: int = 2) -> None:
    """Fire-and-forget: submit all thumbnails to the generation pool."""
    import threading
    def _run():
        try:
            from app.services import session_store as ss
            from app.services.thumbnail import collect_image_paths, prewarm_thumbnails
            ss._active_session_id = session_id
            paths = collect_image_paths(image_root, mode)
            if paths:
                prewarm_thumbnails(paths, bin=bin)
        except Exception:
            logger.warning("Background prewarm failed", exc_info=True)
    t = threading.Thread(target=_run, daemon=True)
    t.start()


class SessionOut(BaseModel):
    id: str
    image_root: str
    mode: str = "plain"
    thumbnail_bin: int = 2
    thumbnail_width: int = 256
    created_at: str
    label: str
    assignments: dict[str, str] = {}


class SessionListOut(BaseModel):
    sessions: list[SessionOut]
    active: str | None


class CreateSessionIn(BaseModel):
    image_root: str
    label: str = ""
    mode: str = "plain"
    force: bool = False
    thumbnail_bin: int = 2
    thumbnail_width: int = 256


class AssignmentsIn(BaseModel):
    assignments: dict[str, str]


class AutoAssignIn(BaseModel):
    count: int
    weights: list[int]


@router.get("", response_model=SessionListOut)
def api_list_sessions():
    sessions = list_sessions()
    active = get_active_session()
    return SessionListOut(
        sessions=[SessionOut(**s) for s in sessions],
        active=active["id"] if active else None,
    )


@router.post("", response_model=SessionOut)
def api_create_session(body: CreateSessionIn):
    from app.services.star_reader import _MAIN_STAR_FILE

    image_root = Path(body.image_root)
    if not image_root.is_absolute():
        raise HTTPException(
            status_code=400,
            detail="Path must be absolute, e.g. /home/user/data",
        )
    if not image_root.is_dir():
        raise HTTPException(status_code=400, detail="Directory does not exist")
    # Validate against browse whitelist (if configured)
    browse_roots = get_browse_roots()
    if browse_roots and not is_path_within_roots(image_root, browse_roots):
        raise HTTPException(
            status_code=400,
            detail="Path is outside allowed directories",
        )
    # Validate against browse blacklist (if configured)
    browse_blacklist = get_browse_blacklist()
    if browse_blacklist and is_path_blacklisted(image_root, browse_blacklist):
        raise HTTPException(
            status_code=400,
            detail="Path is in the restricted directories list",
        )
    if body.mode in ("relion", "relion_exclude"):
        star_filename = _MAIN_STAR_FILE.get(body.mode, "aligned_tilt_series.star")
        if not (image_root / star_filename).exists():
            raise HTTPException(
                status_code=400,
                detail=f"{star_filename} not found in the job directory",
            )
    try:
        session = create_session(body.image_root, body.label, mode=body.mode,
                                 force=body.force, thumbnail_bin=body.thumbnail_bin,
                                 thumbnail_width=body.thumbnail_width)
    except DuplicateSessionError as e:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "A session for this directory already exists",
                "existing_session": SessionOut(**e.existing_session).model_dump(),
            },
        )
    return SessionOut(**session)


@router.put("/{session_id}/activate", response_model=SessionOut)
def api_activate_session(session_id: str):
    session = set_active_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    from app.api.folders import invalidate_folder_cache
    invalidate_folder_cache()
    return SessionOut(**session)


@router.get("/active", response_model=SessionOut | None)
def api_get_active():
    session = get_active_session()
    if not session:
        return None
    return SessionOut(**session)


@router.put("/active/assign")
def api_assign_folders(body: AssignmentsIn):
    active = get_active_session()
    if not active:
        raise HTTPException(status_code=400, detail="No active session")
    update_assignments(active["id"], body.assignments)
    return {"assignments": body.assignments}


@router.get("/active/assignments")
def api_get_assignments():
    return {"assignments": get_active_assignments()}


@router.get("/active/reviewers")
def api_get_reviewers():
    return {"reviewers": get_active_reviewers()}


@router.post("/active/auto-assign")
def api_auto_assign(body: AutoAssignIn):
    active = get_active_session()
    if not active:
        raise HTTPException(status_code=400, detail="No active session")

    image_root = Path(get_image_root())
    if not image_root.exists():
        raise HTTPException(status_code=400, detail="Image root not found")

    mode = active.get("mode", "plain")
    if mode in ("relion", "relion_exclude"):
        from app.services.star_reader import read_relion_folders
        try:
            folder_list = read_relion_folders(str(image_root), mode=mode)
        except FileNotFoundError:
            raise HTTPException(status_code=400, detail="Main STAR file not found")
        folder_names = sorted([f["name"] for f in folder_list])
    else:
        from app.core.constants import IMAGE_EXTENSIONS
        folder_names = sorted([
            d.name for d in image_root.iterdir()
            if d.is_dir() and any(
                f.is_file() and f.suffix.lower() in IMAGE_EXTENSIONS
                for f in d.iterdir()
            )
        ])

    total_weight = sum(body.weights)
    if total_weight == 0:
        raise HTTPException(status_code=400, detail="Weights must sum to > 0")

    total = len(folder_names)
    if total == 0:
        raise HTTPException(status_code=400, detail="No folders found to assign")

    base = [int(total * w / total_weight) for w in body.weights]
    remainder = total - sum(base)
    indexed = sorted(enumerate(body.weights), key=lambda x: -x[1])
    for i in range(remainder):
        base[indexed[i % len(indexed)][0]] += 1

    assignments: dict[str, str] = {}
    idx = 0
    for ri in range(body.count):
        reviewer = f"reviewer{ri + 1}"
        for _ in range(base[ri]):
            if idx < total:
                assignments[folder_names[idx]] = reviewer
                idx += 1

    update_assignments(active["id"], assignments)
    return {"assignments": assignments, "reviewers": sorted(set(assignments.values()))}


@router.put("/{session_id}/thumbnail-bin")
def api_set_thumbnail_bin(session_id: str, bin: int = 2):
    session = update_thumbnail_bin(session_id, bin)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"thumbnail_bin": session["thumbnail_bin"]}


@router.put("/{session_id}/thumbnail-width")
def api_set_thumbnail_width(session_id: str, width: int = 256):
    session = update_thumbnail_width(session_id, width)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"thumbnail_width": session["thumbnail_width"]}


@router.get("/detect-mode")
def api_detect_mode(dir_path: str = Query("", description="Directory path to inspect")):
    """Auto-detect the Relion job type (or plain) for a given directory."""
    if not dir_path.strip():
        return {"mode": "unknown"}
    p = Path(dir_path)
    if not p.is_dir():
        return {"mode": "unknown"}
    browse_roots = get_browse_roots()
    if browse_roots and not is_path_within_roots(p, browse_roots):
        raise HTTPException(status_code=400, detail="Path is outside allowed directories")
    browse_blacklist = get_browse_blacklist()
    if browse_blacklist and is_path_blacklisted(p, browse_blacklist):
        raise HTTPException(status_code=400, detail="Path is in the restricted directories list")
    if (p / "selected_tilt_series.star").exists():
        return {"mode": "relion_exclude"}
    if (p / "aligned_tilt_series.star").exists():
        return {"mode": "relion"}
    return {"mode": "plain"}


@router.delete("/{session_id}")
def api_delete_session(session_id: str):
    if not delete_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    from app.api.folders import invalidate_folder_cache
    invalidate_folder_cache()
    return {"deleted": session_id}
