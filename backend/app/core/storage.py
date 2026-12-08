"""Storage backend — local filesystem now, S3-compatible later.

Hot tier: fast local disk (SSD)
Archive tier: slower disk / NAS / S3 — managed by retention job
"""
import os
import shutil
from pathlib import Path
from datetime import datetime
from ..config import settings


def _ensure(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def hot_root() -> Path:
    return _ensure(Path(settings.storage_root) / settings.hot_dir)


def archive_root() -> Path:
    return _ensure(Path(settings.storage_root) / settings.archive_dir)


def clip_path(tier: str, station_code: str, when: datetime, order_code: str, ext: str = "mp4") -> Path:
    """Compose: <tier>/<station>/<YYYY/MM/DD>/<HHMMSS>_<order>.mp4"""
    base = hot_root() if tier == "hot" else archive_root()
    sub = base / station_code / when.strftime("%Y/%m/%d")
    _ensure(sub)
    stamp = when.strftime("%H%M%S")
    safe_order = "".join(c for c in order_code if c.isalnum() or c in "-_") or "unknown"
    return sub / f"{stamp}_{safe_order}.{ext}"


def save_stream(dest: Path, chunks) -> int:
    """Write chunks (iterable of bytes) to dest, return total bytes."""
    total = 0
    with dest.open("wb") as f:
        for chunk in chunks:
            if not chunk:
                continue
            f.write(chunk)
            total += len(chunk)
    return total


def disk_free_gb(path: str | Path = None) -> float:
    path = str(path or settings.storage_root)
    os.makedirs(path, exist_ok=True)
    du = shutil.disk_usage(path)
    return round(du.free / (1024 ** 3), 1)


def move_to_archive(hot_path: Path, station_code: str, when: datetime, order_code: str) -> Path:
    """Move a clip from hot to archive tier, return new path."""
    new_path = clip_path("archive", station_code, when, order_code, ext=hot_path.suffix.lstrip("."))
    shutil.move(str(hot_path), str(new_path))
    return new_path


def file_exists_and_size(rel_path: str) -> tuple[bool, int]:
    full = Path(settings.storage_root) / rel_path
    if full.exists():
        return True, full.stat().st_size
    return False, 0
