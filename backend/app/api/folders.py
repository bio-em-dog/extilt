from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from app.core.config import get_image_root
from app.core.constants import IMAGE_EXTENSIONS, MRC_EXTENSIONS
from app.core.logging import logger
from app.schemas.models import FolderInfo, ImageInfo
from app.services.session_store import get_active_assignments, get_active_session

router = APIRouter(prefix="/api/folders", tags=["folders"])

# ---------------------------------------------------------------------------
# In-memory cache — avoids re-reading hundreds of STAR files on every request.
# Invalidated when the active session changes (create / activate / delete).
# ---------------------------------------------------------------------------
_folder_cache: dict[str, list[FolderInfo]] = {}
_image_cache: dict[str, list[ImageInfo]] = {}


def invalidate_folder_cache() -> None:
    """Clear cached folder/image listings.  Called on session switch."""
    _folder_cache.clear()
    _image_cache.clear()


def _cached_key(*parts: str) -> str:
    return "\x00".join(parts)


def _get_mode() -> str:
    session = get_active_session()
    return session.get("mode", "plain") if session else "plain"


@router.get("", response_model=list[FolderInfo])
def list_folders(
    reviewer: str = Query("", description="Reviewer name for status lookup"),
):
    image_root = Path(get_image_root())
    mode = _get_mode()
    assignments = get_active_assignments()

    # ── cache check ──
    cache_key = _cached_key(str(image_root), mode)
    if cache_key in _folder_cache:
        all_folders = _folder_cache[cache_key]
    else:
        all_folders = _compute_folders(image_root, mode)
        _folder_cache[cache_key] = all_folders

    # ── reviewer filter (fast, in-memory) ──
    if not reviewer or not assignments:
        return all_folders
    allowed = {f for f, r in assignments.items() if r == reviewer}
    return [f for f in all_folders if f.name in allowed]


def _compute_folders(image_root: Path, mode: str) -> list[FolderInfo]:
    if mode in ("relion", "relion_exclude"):
        from app.services.star_reader import read_relion_folders, read_relion_image_count
        try:
            folder_list = read_relion_folders(str(image_root), mode=mode)
        except FileNotFoundError:
            return []

        project_root = image_root.parent.parent
        folders = []
        for i, f in enumerate(folder_list):
            try:
                count = read_relion_image_count(str(project_root), f["star_file"])
            except Exception:
                logger.warning("Failed to read image count for %s", f["star_file"], exc_info=True)
                count = -1
            folders.append(FolderInfo(
                name=f["name"],
                source_path=f["star_file"],
                source_type="star",
                image_count=count,
                order_index=i,
            ))
        return folders

    # Plain mode: directory scan
    if not image_root.exists():
        return []

    folders = []
    for entry in sorted(image_root.iterdir()):
        if not entry.is_dir():
            continue
        images = [f for f in entry.iterdir() if f.is_file() and f.suffix.lower() in IMAGE_EXTENSIONS]
        if not images:
            continue
        folders.append(FolderInfo(
            name=entry.name,
            source_path=str(entry.relative_to(image_root)),
            source_type="filesystem",
            image_count=len(images),
        ))
    return folders


@router.get("/{folder_name}/images", response_model=list[ImageInfo])
def list_images(folder_name: str):
    image_root = Path(get_image_root())
    mode = _get_mode()

    # ── cache check ──
    cache_key = _cached_key(str(image_root), mode, folder_name)
    if cache_key in _image_cache:
        return _image_cache[cache_key]

    images = _compute_images(image_root, mode, folder_name)
    _image_cache[cache_key] = images
    return images


def _compute_images(image_root: Path, mode: str, folder_name: str) -> list[ImageInfo]:
    if mode in ("relion", "relion_exclude"):
        from app.services.star_reader import read_relion_folders, read_relion_images
        try:
            folder_list = read_relion_folders(str(image_root), mode=mode)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="Main STAR file not found")
        star_file = None
        for f in folder_list:
            if f["name"] == folder_name:
                star_file = f["star_file"]
                break
        if not star_file:
            raise HTTPException(status_code=404, detail="Tilt series not found")

        project_root = image_root.parent.parent
        img_list = read_relion_images(str(project_root), star_file)
        images = []
        for img in img_list:
            images.append(ImageInfo(
                name=img["name"],
                path=img["path"],
                is_mrc=True,
            ))
        return images

    # Plain mode: filesystem scan
    folder_path = image_root / folder_name
    if not folder_path.exists() or not folder_path.is_dir():
        raise HTTPException(status_code=404, detail="Folder not found")

    images = []
    for f in sorted(folder_path.iterdir()):
        if f.is_file() and f.suffix.lower() in IMAGE_EXTENSIONS:
            images.append(ImageInfo(
                name=f.name,
                path=str(f.relative_to(image_root)),
                is_mrc=f.suffix.lower() in MRC_EXTENSIONS,
            ))
    return images
