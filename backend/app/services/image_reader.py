from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

MRC_EXTENSIONS = {".mrc", ".mrcs", ".rec", ".st"}


def read_image(path: str | Path) -> tuple[np.ndarray, dict[str, Any]]:
    """Read an image file, returning (array, metadata).

    MRC/MRCS files are read via mrcfile.
    Standard formats (JPEG, PNG, WebP, TIFF, BMP) are read via Pillow.
    """
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix in MRC_EXTENSIONS:
        return _read_mrc(path)
    else:
        return _read_standard(path)


def _read_mrc(path: Path) -> tuple[np.ndarray, dict[str, Any]]:
    import mrcfile

    with mrcfile.open(str(path), permissive=True) as mrc:
        data = mrc.data
        data = _slice_mrc_data(data)
        meta = _mrc_meta(data, mrc)
        return data.copy(), meta


def read_mrc_mmap(path: Path) -> tuple[np.ndarray, Any, dict[str, Any]]:
    """Memory-map an MRC file. Returns (array, mrc_handle, metadata).

    The returned array is a numpy memmap — only accessed pages are read
    from disk. Use ``arr[::stride, ::stride].copy()`` to read only the
    pixels you need, then ``mrc_handle.close()``.
    """
    import mrcfile

    mrc = mrcfile.mmap(str(path), permissive=True)
    data = mrc.data
    data = _slice_mrc_data(data)
    meta = _mrc_meta(data, mrc)
    return data, mrc, meta


def _slice_mrc_data(data: np.ndarray) -> np.ndarray:
    """Extract a 2D slice from 3D/4D MRC data (lazy view, no copy)."""
    if data.ndim == 4:
        data = data[0]
    if data.ndim == 3:
        data = data[data.shape[0] // 2]
    return data


def _mrc_meta(data: np.ndarray, mrc) -> dict[str, Any]:
    return {
        "format": "mrc",
        "dtype": str(data.dtype),
        "shape": data.shape,
        "voxel_size": float(mrc.voxel_size.x) if mrc.voxel_size.x else None,
        "mode": mrc.header.mode if hasattr(mrc.header, "mode") else None,
    }


def _read_standard(path: Path) -> tuple[np.ndarray, dict[str, Any]]:
    img = Image.open(str(path))
    arr = np.array(img)
    meta = {
        "format": img.format.lower() if img.format else "unknown",
        "mode": img.mode,
        "size": img.size,
    }
    return arr, meta


def is_mrc(path: str | Path) -> bool:
    return Path(path).suffix.lower() in MRC_EXTENSIONS
