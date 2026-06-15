from pathlib import Path

from pydantic_settings import BaseSettings

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


class Settings(BaseSettings):
    model_config = {
        "env_prefix": "EXTILT_",
        "env_file": str(_PROJECT_ROOT / "extilt.env"),
        "env_file_encoding": "utf-8",
    }

    data_root: str = str(Path(__file__).parent.parent.parent.parent / "data")
    image_root: str = str(Path(data_root) / "images")
    thumbnail_width: int = 256
    thumbnail_format: str = "webp"
    backend_port: int = 6868
    frontend_port: int = 6869
    browse_roots: str = ""  # EXTILT_BROWSE_ROOTS — comma-separated whitelist of browsable dirs
    browse_blacklist: str = ""  # EXTILT_BROWSE_BLACKLIST — comma-separated blacklisted dirs


settings = Settings()


def get_data_root() -> str:
    return settings.data_root


def get_image_root() -> str:
    """Resolve effective image_root: active session first, then env/settings default."""
    try:
        from app.services.session_store import get_active_image_root
        active = get_active_image_root()
        if active:
            return active
    except (ImportError, AttributeError):
        pass  # session_store not yet importable during early startup
    return settings.image_root


def get_session_dir(session_id: str) -> str:
    return str(Path(settings.data_root) / "sessions" / session_id)


def get_session_marks_dir(session_id: str) -> str:
    return str(Path(get_session_dir(session_id)) / "marks")


def get_session_thumbnails_dir(session_id: str) -> str:
    return str(Path(get_session_dir(session_id)) / "thumbnails")


def resolve_marks_dir() -> str:
    """Resolve marks dir from active session, fallback to default."""
    try:
        from app.services.session_store import get_active_session
        session = get_active_session()
        if session:
            return get_session_marks_dir(session["id"])
    except (ImportError, AttributeError):
        pass  # session_store not yet importable during early startup
    return str(Path(settings.data_root) / "marks")


def resolve_thumbnails_dir() -> str:
    """Resolve thumbnails dir from active session, fallback to default."""
    try:
        from app.services.session_store import get_active_session
        session = get_active_session()
        if session:
            return get_session_thumbnails_dir(session["id"])
    except (ImportError, AttributeError):
        pass  # session_store not yet importable during early startup
    return str(Path(settings.data_root) / "thumbnails")


def get_browse_roots() -> list[Path]:
    """Parse EXTILT_BROWSE_ROOTS into a list of Path objects."""
    raw = settings.browse_roots.strip()
    if not raw:
        return []
    return [Path(p.strip()) for p in raw.split(",") if p.strip()]


def get_browse_blacklist() -> list[Path]:
    """Parse EXTILT_BROWSE_BLACKLIST into a list of Path objects."""
    raw = settings.browse_blacklist.strip()
    if not raw:
        return []
    return [Path(p.strip()) for p in raw.split(",") if p.strip()]


def is_path_within_roots(target: Path, roots: list[Path]) -> bool:
    """Return True if *target* is within (or equal to) one of the allowed roots.

    Uses resolve() to follow symlinks, so a symlink inside a whitelisted root
    that points outside will be correctly rejected.
    """
    resolved = target.resolve()
    for root in roots:
        try:
            resolved.relative_to(root.resolve())
            return True
        except ValueError:
            continue
    return False


def is_path_blacklisted(target: Path, blacklist: list[Path]) -> bool:
    """Return True if *target* is within (or equal to) a blacklisted directory."""
    resolved = target.resolve()
    for blocked in blacklist:
        try:
            resolved.relative_to(blocked.resolve())
            return True
        except ValueError:
            continue
    return False
