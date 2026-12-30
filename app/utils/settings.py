"""Persistent settings stored as JSON (inspectable, portable)."""
import json
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from app.utils.paths import settings_file, default_save_dir

DEFAULTS = {
    "save_dir": "",                # empty -> default Pictures/SnapForge
    "theme": "dark",
    "language": "ar",              # ar | en  (Arabic-first)
    "img_format": "png",
    "jpg_quality": 92,
    "auto_copy": True,
    "auto_open_editor": True,
    "close_to_tray": True,
    "autostart": False,
    "rec_fps": 30,
    "rec_audio": "none",           # none | mic | system | both
    "rec_quality": "medium",       # high | medium | low
    "rec_countdown": 3,
    "rec_cursor_marker": True,
    "ocr_lang": "eng",             # eng | ara | eng+ara
    "wm_enabled": False,
    "wm_text": "",
    "wm_corner": "br",             # br | bl | tr | tl
    "wm_opacity": 50,              # percent
    "gallery_sort": "newest",      # newest | name | size
    "share_host": "tmpfiles",      # tmpfiles | 0x0 | catbox
    "rec_webcam": False,
    "rec_webcam_size": "medium",   # small | medium | large
    "rec_webcam_pos": "br",        # br | bl | tr | tl
    "rec_perf_osd": False,         # CPU/RAM/fps OSD while recording
    "start_minimized": False,      # launch hidden in the tray
    "hotkey_textgrab": "ctrl+alt+t",  # OCR region -> clipboard
    "hotkey_quick": "ctrl+alt+q",  # quick-capture popup
    "hotkey_snip": "ctrl+alt+s",
    "hotkey_fullscreen": "ctrl+alt+f",
    "hotkey_window": "ctrl+alt+w",
    "hotkey_record": "ctrl+alt+r",
    "hotkey_stop": "ctrl+alt+x",
}

_lock = threading.Lock()
_settings: "Settings | None" = None


class Settings(QObject):
    changed = Signal(str)

    def __init__(self):
        super().__init__()
        self._data = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            f = Path(settings_file())
            if f.exists():
                raw = json.loads(f.read_text("utf-8"))
                for k, v in raw.items():
                    if k in DEFAULTS:
                        self._data[k] = v
        except Exception:
            pass

    def save(self):
        try:
            Path(settings_file()).write_text(
                json.dumps(self._data, indent=2, ensure_ascii=False), "utf-8")
        except Exception:
            pass

    def get(self, key, default=None):
        return self._data.get(key, DEFAULTS.get(key, default))

    def set(self, key, value):
        if key not in DEFAULTS:
            return
        self._data[key] = value
        self.save()
        self.changed.emit(key)

    def reset_defaults(self):
        self._data = dict(DEFAULTS)
        self.save()
        for k in DEFAULTS:
            self.changed.emit(k)

    def export_to(self, path) -> bool:
        """Write all current settings as a portable JSON file."""
        try:
            payload = {"_app": "SnapForge", "_settings_version": 1,
                       "settings": dict(self._data)}
            Path(str(path)).write_text(
                json.dumps(payload, indent=2, ensure_ascii=False), "utf-8")
            return True
        except Exception:
            return False

    def import_from(self, path) -> int:
        """Load known keys from an exported file. Returns the number of
        keys applied (settings are saved but NOT emitted — restart
        recommended after importing)."""
        applied = 0
        try:
            raw = json.loads(Path(str(path)).read_text("utf-8"))
            data = raw.get("settings", raw) if isinstance(raw, dict) else {}
            for k, v in data.items():
                if k in DEFAULTS:
                    self._data[k] = v
                    applied += 1
            if applied:
                self.save()
            return applied
        except Exception:
            return 0


def get_settings() -> Settings:
    global _settings
    with _lock:
        if _settings is None:
            _settings = Settings()
        return _settings
