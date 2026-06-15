"""Thumbnail generation — single producer-consumer pipeline.

One daemon producer thread reads MRC files sequentially from disk (avoiding
HDD head thrashing).  CPU work runs in a parallel pool.  A bounded semaphore
caps in-flight raw arrays at ~200 items (~3.2 GB at bin=2).

Normalisation uses IMOD's Mean/SD algorithm (target mean 150, SD 45 on a
0-255 display scale) — no percentile sorting needed.
"""

import os
import queue
import threading
from concurrent.futures import ThreadPoolExecutor, Future
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from app.core.config import settings, resolve_thumbnails_dir
from app.core.constants import IMAGE_EXTENSIONS
from app.core.logging import logger
from app.services.image_reader import read_image, read_mrc_mmap

# ---------------------------------------------------------------------------
# CPU pool
# ---------------------------------------------------------------------------

_cpu_count = max(2, (os.cpu_count() or 4) // 2)
_cpu_pool = ThreadPoolExecutor(max_workers=_cpu_count)

_max_inflight = 200
_submit_sem = threading.BoundedSemaphore(_max_inflight)


def _submit(fn, *args) -> Future:
    _submit_sem.acquire()
    fut = _cpu_pool.submit(fn, *args)
    fut.add_done_callback(lambda _: _submit_sem.release())
    return fut


# ---------------------------------------------------------------------------
# Request queue and producer thread
# ---------------------------------------------------------------------------

def _on_prewarm_done(_fut: Future) -> None:
    global _prewarm_pending
    with _prewarm_lock:
        _prewarm_pending = max(0, _prewarm_pending - 1)


_SENTINEL = object()


@dataclass
class _Request:
    source_path: str
    bin: int
    width: int
    event: threading.Event | None  # None = prewarm (fire-and-forget)


_request_queue: queue.Queue[_Request | object] = queue.Queue()
_producer_started = False
_producer_lock = threading.Lock()


def _ensure_producer() -> None:
    global _producer_started
    if _producer_started:
        return
    with _producer_lock:
        if _producer_started:
            return
        _producer_started = True
    t = threading.Thread(target=_producer_loop, daemon=True)
    t.start()


def _producer_loop() -> None:
    while True:
        req = _request_queue.get()
        if req is _SENTINEL:
            break
        req = req  # type: _Request
        tpath = thumbnail_path(req.source_path, req.bin, req.width)
        if tpath.exists():
            if req.event:
                req.event.set()
            continue
        try:
            if Path(req.source_path).suffix.lower() in {'.mrc', '.mrcs', '.rec', '.st'}:
                raw = _read_mrc_binned(req.source_path, req.bin)
            else:
                raw, _meta = read_image(req.source_path)
        except Exception:
            logger.warning("Failed to read: %s", req.source_path, exc_info=True)
            if req.event:
                req.event.set()
            else:
                global _prewarm_pending
                with _prewarm_lock:
                    _prewarm_pending = max(0, _prewarm_pending - 1)
            continue
        fut = _submit(_generate_from_raw, raw, req.source_path, req.bin, req.width)
        if req.event:
            fut.add_done_callback(lambda _, evt=req.event: evt.set())
        else:
            fut.add_done_callback(_on_prewarm_done)


# ---------------------------------------------------------------------------
# IMOD-style normalisation (Mean/SD → black/white → clip → stretch)
# ---------------------------------------------------------------------------

_TARGET_MEAN = 150.0
_TARGET_SD = 45.0


def _normalize(arr: np.ndarray) -> np.ndarray:
    """IMOD auto contrast: map data so the 0-255 display has the target
    mean and standard deviation, then clip and stretch."""
    # Cast to float32 — float16 overflows in std() squaring.
    if arr.dtype == np.float16:
        arr = arr.astype(np.float32)
    M = float(arr.mean())
    S = float(arr.std())
    if S < 0.1:
        S = 0.1
    black = M - _TARGET_MEAN * S / _TARGET_SD
    white = M + (255.0 - _TARGET_MEAN) * S / _TARGET_SD
    if white - black < 4.0:
        center = (white + black) / 2.0
        black = center - 2.0
        white = center + 2.0
    return ((arr.clip(black, white) - black) / (white - black) * 255.0).astype(np.uint8)


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

def thumbnail_path(source_path: str | Path, bin: int = 2, width: int = 256) -> Path:
    source = Path(source_path)
    suffix = f"_b{bin}_w{width}.{settings.thumbnail_format}"
    # Include the parent folder name in the thumbnail key to avoid collisions
    # when different folders contain images with the same filename (common in
    # plain-folder mode).
    folder = source.parent.name
    return Path(resolve_thumbnails_dir()) / f"{folder}_{source.stem}{suffix}"


# ---------------------------------------------------------------------------
# MRC reading (only called from the producer thread)
# ---------------------------------------------------------------------------

def _read_mrc_binned(path: str, bin: int) -> np.ndarray:
    arr, handle, _meta = read_mrc_mmap(Path(path))
    try:
        if bin > 1:
            arr = arr[::bin, ::bin].copy()
        else:
            arr = arr.copy()
    finally:
        handle.close()
    return arr


# ---------------------------------------------------------------------------
# CPU worker
# ---------------------------------------------------------------------------

def _generate_from_raw(raw: np.ndarray, source_path: str, bin: int, width: int) -> Path:
    normalized = _normalize(raw)
    img = Image.fromarray(normalized)
    height = int(img.height * (width / img.width))
    img = img.resize((width, height), Image.LANCZOS)
    out_path = thumbnail_path(source_path, bin, width)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out_path), format=settings.thumbnail_format.upper())
    return out_path


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_thumbnail(source_path: str | Path, bin: int = 2, width: int = 256) -> Path:
    """Synchronous one-shot (tests).  Bypasses the queue."""
    raw = _read_mrc_binned(str(source_path), bin)
    return _generate_from_raw(raw, str(source_path), bin, width)


def ensure_thumbnail(source_path: str | Path, bin: int = 2, width: int = 256) -> Path:
    """Cache hit → instant; miss → enqueue and wait."""
    sp = str(source_path)
    tpath = thumbnail_path(sp, bin, width)
    if tpath.exists():
        return tpath

    _ensure_producer()
    event = threading.Event()
    _request_queue.put(_Request(sp, bin, width, event))
    event.wait()
    return tpath


def collect_image_paths(image_root: str, mode: str) -> list[str]:
    root = Path(image_root)
    if mode in ("relion", "relion_exclude"):
        from app.services.star_reader import read_relion_folders, read_relion_images
        try:
            folder_list = read_relion_folders(str(root), mode=mode)
        except FileNotFoundError:
            return []
        project_root = root.parent.parent
        paths = []
        for f in folder_list:
            try:
                imgs = read_relion_images(str(project_root), f["star_file"])
                paths.extend(img["path"] for img in imgs)
            except Exception:
                logger.warning("Failed to parse STAR series: %s", f.get("star_file", "?"), exc_info=True)
                continue
        return paths
    else:
        if not root.exists():
            return []
        paths = []
        for entry in sorted(root.iterdir()):
            if not entry.is_dir():
                continue
            for f in sorted(entry.iterdir()):
                if f.is_file() and f.suffix.lower() in IMAGE_EXTENSIONS:
                    paths.append(str(f))
        return paths


_prewarm_active = False
_prewarm_pending = 0
_prewarm_total = 0
_prewarm_session_id: str | None = None
_prewarm_lock = threading.Lock()


def is_prewarm_active() -> bool:
    return _prewarm_active or _prewarm_pending > 0


def get_prewarm_progress() -> dict:
    return {"active": is_prewarm_active(), "total_paths": _prewarm_total, "session_id": _prewarm_session_id}


def stop_prewarm() -> int:
    """Cancel background pre-warming.  Drains pending prewarm items from
    the request queue and returns how many were removed.  Interactive
    requests (those with an event) are left untouched."""
    global _prewarm_active, _prewarm_pending, _prewarm_total, _prewarm_session_id
    with _prewarm_lock:
        _prewarm_active = False
        _prewarm_pending = 0
        _prewarm_total = 0
        _prewarm_session_id = None
    drained = 0
    survivors: list[_Request] = []
    while True:
        try:
            req = _request_queue.get_nowait()
        except queue.Empty:
            break
        if req is not _SENTINEL and req.event is None:
            drained += 1
        else:
            survivors.append(req)  # type: ignore[arg-type]
    for r in survivors:
        _request_queue.put(r)
    return drained


def prewarm_thumbnails(source_paths: list[str], bin: int = 2, width: int = 256, session_id: str | None = None) -> bool:
    global _prewarm_active, _prewarm_pending, _prewarm_total, _prewarm_session_id
    with _prewarm_lock:
        if _prewarm_active or _prewarm_pending > 0:
            return False
        _prewarm_active = True
        _prewarm_total = len(source_paths)
        _prewarm_session_id = session_id

    _ensure_producer()

    def _enqueue():
        global _prewarm_active, _prewarm_pending
        try:
            for sp in source_paths:
                tpath = thumbnail_path(sp, bin, width)
                if tpath.exists():
                    continue
                _prewarm_pending += 1
                _request_queue.put(_Request(sp, bin, width, None))
        finally:
            _prewarm_active = False

    t = threading.Thread(target=_enqueue, daemon=True)
    t.start()
    return True
