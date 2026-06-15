from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.core.config import get_browse_roots, get_browse_blacklist, is_path_within_roots, is_path_blacklisted

router = APIRouter(prefix="/api/browse", tags=["browse"])


class BrowseEntry(BaseModel):
    name: str
    path: str


class BrowseResponse(BaseModel):
    entries: list[BrowseEntry]
    parent: str


@router.get("", response_model=BrowseResponse)
def api_browse(
    path: str = Query(
        "", description="Absolute directory path to list, or empty for whitelist roots"
    ),
):
    roots = get_browse_roots()

    if not path.strip():
        entries = []
        for r in roots:
            if r.exists() and r.is_dir():
                entries.append(BrowseEntry(name=r.name or str(r), path=str(r)))
        return BrowseResponse(entries=entries, parent="")

    # Security: reject path traversal
    if ".." in path:
        raise HTTPException(status_code=400, detail="Path traversal not allowed")

    dir_path = Path(path)

    if not dir_path.exists():
        raise HTTPException(status_code=400, detail="Directory does not exist")
    if not dir_path.is_dir():
        raise HTTPException(status_code=400, detail="Path is not a directory")

    # Validate against blacklist (if configured) — must run before whitelist
    blacklist = get_browse_blacklist()
    if blacklist and is_path_blacklisted(dir_path, blacklist):
        raise HTTPException(
            status_code=403,
            detail="Access denied: path is in the browse blacklist",
        )

    # Validate against whitelist (if configured)
    if roots and not is_path_within_roots(dir_path, roots):
        raise HTTPException(
            status_code=403,
            detail="Access denied: path is outside allowed browse roots",
        )

    entries = []
    try:
        for p in sorted(dir_path.iterdir()):
            if not p.is_dir() or p.name.startswith("."):
                continue
            # Skip blacklisted entries so they never appear in the list
            if blacklist and is_path_blacklisted(p, blacklist):
                continue
            entries.append(BrowseEntry(name=p.name, path=str(p)))
    except PermissionError:
        raise HTTPException(status_code=403, detail="Permission denied")

    parent = str(dir_path.parent) if str(dir_path) != "/" else ""

    return BrowseResponse(entries=entries, parent=parent)
