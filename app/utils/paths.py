"""Filesystem locations used by SnapForge."""
import os
import sys
from pathlib import Path

from app import APP_NAME


def config_dir() -> Path:
    base = os.environ.get("APPDATA")
    if not base:
        base = Path.home() / ".config"
    p = Path(base) / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def settings_file() -> Path:
    return config_dir() / "settings.json"


def lock_file() -> Path:
    return config_dir() / "snapforge.lock"


def default_save_dir() -> Path:
    try:
        from PySide6.QtGui import QStandardPaths
        pics = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        if pics:
            base = Path(pics)
        else:
            base = Path.home() / "Pictures"
    except Exception:
        base = Path.home() / "Pictures"
    return base / APP_NAME


def save_dir() -> Path:
    from app.utils.settings import get_settings
    d = Path(get_settings().get("save_dir") or default_save_dir())
    d.mkdir(parents=True, exist_ok=True)
    return d


def screenshots_dir() -> Path:
    d = save_dir() / "Screenshots"
    d.mkdir(parents=True, exist_ok=True)
    return d


def recordings_dir() -> Path:
    d = save_dir() / "Recordings"
    d.mkdir(parents=True, exist_ok=True)
    return d


def exports_dir() -> Path:
    d = save_dir() / "Exports"
    d.mkdir(parents=True, exist_ok=True)
    return d


def tmp_dir() -> Path:
    d = config_dir() / "tmp"
    d.mkdir(parents=True, exist_ok=True)
    return d


def assets_dir() -> Path:
    # PyInstaller bundles assets under _MEIPASS/assets
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return base / "assets"
    here = Path(__file__).resolve()
    return here.parents[2] / "assets"


def asset(name: str) -> Path:
    return assets_dir() / name


def unique_path(folder: Path, prefix: str, ext: str) -> Path:
    """Timestamped, collision-free path."""
    import time
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    p = folder / f"{prefix}_{stamp}.{ext}"
    i = 1
    while p.exists():
        p = folder / f"{prefix}_{stamp}_{i}.{ext}"
        i += 1
    return p
