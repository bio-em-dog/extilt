from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from app.core.logging import logger
from app.schemas.models import MarkedImages, MarkedImagesResponse
from app.services.file_store import read_marks, write_marks, list_marked_folders

router = APIRouter(prefix="/api/marks", tags=["marks"])


def _validate_folder_name(folder_name: str) -> None:
    if ".." in folder_name or "/" in folder_name or "\\" in folder_name:
        raise HTTPException(status_code=400, detail="Invalid folder name")


@router.get("/export/{reviewer}")
def export_marks(reviewer: str):
    """Export all marked images for a reviewer as a plain text file."""
    lines = []
    for folder_name in list_marked_folders():
        for fname in read_marks(folder_name):
            lines.append(f"{folder_name}/{fname}")
    content = "\n".join(lines) + ("\n" if lines else "")
    return PlainTextResponse(content, media_type="text/plain")


@router.post("/import")
def import_marks(body: dict):
    """Import marks from exported text. Body: {text: "folder/img\\nfolder/img\\n"}."""
    text = body.get("text", "")
    if not text.strip():
        return {"imported": 0, "folders": []}

    from collections import defaultdict
    parsed: dict[str, list[str]] = defaultdict(list)
    skipped = 0
    for line in text.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("/", 1)
        if len(parts) != 2:
            skipped += 1
            continue
        parsed[parts[0]].append(parts[1])

    folders_imported = []
    total = 0
    for folder_name, names in parsed.items():
        try:
            # Merge with existing marks for this folder
            existing = set(read_marks(folder_name))
            existing.update(names)
            write_marks(folder_name, sorted(existing))
            folders_imported.append({"folder": folder_name, "count": len(names)})
            total += len(names)
        except Exception:
            logger.warning("Failed to import marks for folder: %s", folder_name, exc_info=True)

    return {"imported": total, "skipped": skipped, "folders": folders_imported}


@router.post("/apply-to-star")
def api_apply_marks_to_star():
    """Apply current marks to per-series STAR files (ExcludeTiltImages only)."""
    from app.services.session_store import get_active_session
    from app.services.star_writer import apply_marks_to_session

    session = get_active_session()
    if not session:
        raise HTTPException(status_code=400, detail="No active session")
    if session.get("mode") != "relion_exclude":
        raise HTTPException(status_code=400, detail="Only available in ExcludeTiltImages mode")

    try:
        result = apply_marks_to_session(session)
    except Exception as e:
        logger.error("Failed to apply marks to STAR: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

    return result


@router.get("/{folder_name}", response_model=MarkedImagesResponse)
def get_marks(folder_name: str):
    _validate_folder_name(folder_name)
    filenames = read_marks(folder_name)
    return MarkedImagesResponse(reviewer="", folder_name=folder_name, filenames=filenames)


@router.post("/{folder_name}", response_model=MarkedImagesResponse)
def save_marks(folder_name: str, body: MarkedImages):
    _validate_folder_name(folder_name)
    write_marks(folder_name, body.filenames)
    return MarkedImagesResponse(reviewer=body.reviewer, folder_name=folder_name, filenames=body.filenames)
