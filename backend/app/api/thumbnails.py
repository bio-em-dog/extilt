from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.core.config import get_image_root, resolve_thumbnails_dir, settings
from app.core.logging import logger
from app.services.session_store import get_active_session
from app.services.thumbnail import (
    thumbnail_path, collect_image_paths, prewarm_thumbnails,
    is_prewarm_active, stop_prewarm, get_prewarm_progress,
)

router = APIRouter(prefix="/api/thumbnails", tags=["thumbnails"])


def _validate_path_component(name: str) -> None:
    """Reject path traversal attempts in URL path components."""
    if ".." in name or "/" in name or "\\" in name:
        raise HTTPException(status_code=400, detail=f"Invalid path component: {name}")


class CacheStatusOut(BaseModel):
    cached_count: int
    thumbnail_dir: str


class ClearCacheOut(BaseModel):
    deleted: int


class PrewarmOut(BaseModel):
    started: bool
    detail: str = ""
    total: int = 0


def _get_bin() -> int:
    session = get_active_session()
    return session.get("thumbnail_bin", 2) if session else 2


def _get_width() -> int:
    session = get_active_session()
    return session.get("thumbnail_width", 256) if session else 256


def _resolve_session_cache(session_id: str) -> tuple[Path, int, int]:
    """Return (thumbnail_dir, bin, width) for a session, or defaults."""
    from app.core.config import get_session_thumbnails_dir
    from app.services.session_store import get_session
    s = get_session(session_id)
    tdir = Path(get_session_thumbnails_dir(session_id))
    bin_val = s.get("thumbnail_bin", 2) if s else 2
    width_val = s.get("thumbnail_width", 256) if s else 256
    return tdir, bin_val, width_val


@router.get("/cache-status", response_model=CacheStatusOut)
def api_cache_status(
    session_id: str = Query("", description="Optional: count thumbnails for a specific session"),
):
    if session_id:
        tdir, bin_val, width_val = _resolve_session_cache(session_id)
    else:
        tdir = Path(resolve_thumbnails_dir())
        bin_val = _get_bin()
        width_val = _get_width()
    if not tdir.exists():
        return CacheStatusOut(cached_count=0, thumbnail_dir=str(tdir))
    pattern = f"*_b{bin_val}_w{width_val}.{settings.thumbnail_format}"
    count = sum(1 for _ in tdir.glob(pattern))
    return CacheStatusOut(cached_count=count, thumbnail_dir=str(tdir))


@router.post("/clear-cache", response_model=ClearCacheOut)
def api_clear_cache():
    tdir = Path(resolve_thumbnails_dir())
    deleted = 0
    if tdir.exists():
        bin = _get_bin()
        width = _get_width()
        pattern = f"*_b{bin}_w{width}.{settings.thumbnail_format}"
        for f in tdir.glob(pattern):
            f.unlink()
            deleted += 1
    session = get_active_session()
    if session:
        try:
            paths = collect_image_paths(
                session["image_root"],
                session.get("mode", "plain"),
            )
            if paths:
                prewarm_thumbnails(paths, bin=session.get("thumbnail_bin", 2),
                                   width=session.get("thumbnail_width", 256))
        except Exception:
            logger.warning("Failed to prewarm after cache clear", exc_info=True)
    return ClearCacheOut(deleted=deleted)


@router.get("/prewarm-status")
def api_prewarm_status():
    return get_prewarm_progress()


@router.post("/prewarm", response_model=PrewarmOut)
def api_trigger_prewarm():
    session = get_active_session()
    if not session:
        raise HTTPException(status_code=400, detail="No active session")
    if is_prewarm_active():
        return PrewarmOut(started=False, detail="Pre-warm is already running")
    try:
        paths = collect_image_paths(
            session["image_root"],
            session.get("mode", "plain"),
        )
    except Exception:
        raise HTTPException(status_code=400, detail="Failed to collect image paths")
    if not paths:
        return PrewarmOut(started=False, detail="No images found")
    ok = prewarm_thumbnails(paths, bin=session.get("thumbnail_bin", 2),
                            width=session.get("thumbnail_width", 256),
                            session_id=session["id"])
    if ok:
        return PrewarmOut(started=True, detail=f"Pre-warming {len(paths)} images", total=len(paths))
    return PrewarmOut(started=False, detail="Pre-warm is already running")


@router.post("/stop-prewarm")
def api_stop_prewarm():
    drained = stop_prewarm()
    return {"drained": drained}


@router.get("/{folder_name}/{filename}")
def get_thumbnail(
    folder_name: str,
    filename: str,
    mtime: float = Query(0, description="Source file mtime for cache busting"),
    source: str = Query("", description="Absolute source path (Relion mode)"),
):
    _validate_path_component(folder_name)
    _validate_path_component(filename)
    bin = _get_bin()
    width = _get_width()
    if source:
        source_path = Path(source)
    else:
        source_path = Path(get_image_root()) / folder_name / filename

    tpath = thumbnail_path(source_path, bin=bin, width=width)
    if tpath.exists():
        if mtime and mtime > tpath.stat().st_mtime:
            tpath.unlink()
        else:
            return FileResponse(str(tpath), media_type=f"image/{settings.thumbnail_format}")

    raise HTTPException(status_code=404, detail="Thumbnail not yet cached")
