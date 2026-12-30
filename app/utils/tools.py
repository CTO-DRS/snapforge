"""Shared helpers: ffmpeg wrapper, clipboard, formatting, file ops."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PySide6.QtGui import (QImage, QPixmap, QPainter, QColor, QFont,
                           QFontMetricsF as QFontMetrics)
from PySide6.QtCore import QBuffer, QByteArray, QRectF, Qt
from app.utils.settings import get_settings

from app.utils.paths import screenshots_dir

_ffmpeg_cache = None


def ffmpeg_exe() -> str | None:
    """Path to a bundled/available ffmpeg binary (imageio-ffmpeg ships one)."""
    global _ffmpeg_cache
    if _ffmpeg_cache:
        return _ffmpeg_cache
    try:
        import imageio_ffmpeg
        _ffmpeg_cache = imageio_ffmpeg.get_ffmpeg_exe()
        return _ffmpeg_cache
    except Exception:
        pass
    p = shutil.which("ffmpeg")
    if p:
        _ffmpeg_cache = p
    return _ffmpeg_cache


def run_ffmpeg(args, on_progress=None, total_duration=None, timeout=None):
    """Run ffmpeg with progress parsing. Returns (ok: bool, err: str)."""
    ff = ffmpeg_exe()
    if not ff:
        return False, "ffmpeg not available"
    cmd = [ff, "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", "-nostats"] + \
        [str(a) for a in args]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True,
                                encoding="utf-8", errors="replace")
    except Exception as e:
        return False, str(e)
    last = 0.0
    try:
        for line in proc.stdout:
            line = line.strip()
            if line.startswith("out_time_ms=") or line.startswith("out_time_us="):
                try:
                    us = int(line.split("=", 1)[1])
                    if us > 0 and total_duration:
                        frac = min(1.0, (us / 1_000_000) / total_duration)
                        now = time.time()
                        if now - last > 0.2 or frac >= 1.0:
                            last = now
                            if on_progress:
                                on_progress(frac)
                except ValueError:
                    pass
        err = proc.stderr.read()
        code = proc.wait(timeout=timeout)
    except Exception as e:
        try:
            proc.kill()
        except Exception:
            pass
        return False, str(e)
    if on_progress:
        on_progress(1.0)
    return code == 0, err[-4000:] if code != 0 else ""


def format_size(n) -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "?"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return "?"


def format_duration(seconds) -> str:
    try:
        s = max(0, int(round(float(seconds))))
    except (TypeError, ValueError):
        return "0:00"
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def timestamp_str() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def copy_pixmap_to_clipboard(pixmap_or_image) -> bool:
    try:
        from PySide6.QtWidgets import QApplication
        pm = pixmap_or_image
        if isinstance(pm, QImage):
            pm = QPixmap.fromImage(pm)
        QApplication.clipboard().setPixmap(pm)
        return True
    except Exception:
        return False


def copy_text_to_clipboard(text: str) -> bool:
    try:
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(text)
        return True
    except Exception:
        return False


def open_path(path):
    path = str(path)
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
        return True
    except Exception:
        return False


def reveal_in_explorer(path):
    path = Path(path)
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", str(path)])
    else:
        open_path(path.parent)


def load_pixmap(path: str) -> QPixmap | None:
    try:
        img = QImage(str(path))
        if img.isNull():
            return None
        return QPixmap.fromImage(img)
    except Exception:
        return None


def bgra_to_qimage(arr: np.ndarray) -> QImage:
    """mss BGRA (h,w,4) -> QImage (zero-copy then deep copy)."""
    h, w, ch = arr.shape
    img = QImage(arr.data, w, h, ch * w, QImage.Format.Format_ARGB32)
    return img.copy()


def qimage_to_bgr(img: QImage) -> np.ndarray:
    img = img.convertToFormat(QImage.Format.Format_BGR888)
    h, bpl = img.height(), img.bytesPerLine()
    arr = np.frombuffer(img.constBits(), dtype=np.uint8)
    arr = arr.reshape(h, bpl)[:, : img.width() * 3]
    return np.array(arr.reshape(h, img.width(), 3))  # copy: safe lifetime


def video_has_audio(path) -> bool:
    ff = ffmpeg_exe()
    if not ff:
        return False
    try:
        out = subprocess.run(
            [ff, "-hide_banner", "-i", str(path)],
            capture_output=True, text=True, timeout=30).stderr
        return "Audio:" in out
    except Exception:
        return False


def video_info(path):
    """(fps, width, height, frame_count, duration_s) via OpenCV."""
    import cv2
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return None
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    dur = n / fps if fps > 0 else 0
    return fps, w, h, n, dur


def restart_app():
    """Spawn a fresh SnapForge process and close the current one.

    Works both frozen (PyInstaller exe) and from source. Returns True when
    the new process was started."""
    try:
        from PySide6.QtCore import QProcess
        if getattr(sys, "frozen", False):
            program = sys.executable
            args = []
        else:
            program = sys.executable
            args = [os.path.abspath(sys.argv[0])]
        ok = QProcess.startDetached(program, args)
        if ok:
            from PySide6.QtWidgets import QApplication
            QApplication.quit()
        return ok
    except Exception:
        return False


def apply_watermark(img: QImage) -> QImage:
    """Stamp the configured watermark text onto a capture.

    Controlled by the wm_* settings; returns the image unchanged when the
    watermark is disabled or the text is empty. Drawn semi-transparent
    with a subtle dark outline so it stays readable on any background."""
    try:
        s = get_settings()
    except Exception:
        return img
    if not s.get("wm_enabled"):
        return img
    text = (s.get("wm_text") or "").strip()
    if not text:
        return img
    out = img.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = out.width(), out.height()
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing, True)
    f = QFont()
    f.setPixelSize(max(12, min(w, h) // 28))
    f.setBold(True)
    p.setFont(f)
    fm = QFontMetrics(f)
    margin = max(10, min(w, h) // 40)
    corner = s.get("wm_corner", "br")
    rect_map = {
        "br": QRectF(margin, margin, w - 2 * margin, h - 2 * margin),
        "bl": QRectF(margin, margin, w - 2 * margin, h - 2 * margin),
        "tr": QRectF(margin, margin, w - 2 * margin, h - 2 * margin),
        "tl": QRectF(margin, margin, w - 2 * margin, h - 2 * margin),
    }
    align_map = {
        "br": int(Qt.AlignRight | Qt.AlignBottom),
        "bl": int(Qt.AlignLeft | Qt.AlignBottom),
        "tr": int(Qt.AlignRight | Qt.AlignTop),
        "tl": int(Qt.AlignLeft | Qt.AlignTop),
    }
    r = QRectF(rect_map.get(corner, rect_map["br"]))
    tw = fm.horizontalAdvance(text)
    # outline: shifted dark copy for readability on light backgrounds
    from PySide6.QtCore import QPointF
    anchor = {
        "br": QPointF(r.right() - tw, r.bottom() - fm.descent()),
        "bl": QPointF(r.left(), r.bottom() - fm.descent()),
        "tr": QPointF(r.right() - tw, r.top() + fm.ascent()),
        "tl": QPointF(r.left(), r.top() + fm.ascent()),
    }.get(corner, QPointF(r.right() - tw, r.bottom() - fm.descent()))
    col = QColor(255, 255, 255)
    col.setAlpha(int(255 * int(s.get("wm_opacity", 50)) / 100))
    shadow = QColor(0, 0, 0)
    shadow.setAlpha(min(255, int(255 * int(s.get("wm_opacity", 50)) / 100) + 60))
    for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        p.setPen(shadow)
        p.drawText(anchor + QPointF(dx, dy), text)
    p.setPen(col)
    p.drawText(anchor, text)
    p.end()
    return out
