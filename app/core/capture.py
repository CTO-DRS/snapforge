"""Screen capture built on mss, with HiDPI-aware coordinate mapping."""
import platform

import numpy as np
from PySide6.QtCore import QRect, QRectF

from app.utils.tools import bgra_to_qimage


def screens() -> list:
    from PySide6.QtGui import QGuiApplication
    return QGuiApplication.screens()


def screen_for_rect(rect: QRect):
    """QScreen whose geometry contains the rect (fallback: primary)."""
    scr = screens()
    for s in scr:
        if s.geometry().contains(rect.center()):
            return s
    return scr[0] if scr else None


def device_pixel_ratio(screen) -> float:
    try:
        return float(screen.devicePixelRatio()) or 1.0
    except Exception:
        return 1.0


def physical_region(logical: QRect, screen=None) -> dict:
    """Convert a logical global QRect to an mss grab region (physical px)."""
    screen = screen or screen_for_rect(logical)
    dpr = device_pixel_ratio(screen) if screen else 1.0
    left = int(round(logical.x() * dpr))
    top = int(round(logical.y() * dpr))
    w = int(round(logical.width() * dpr))
    h = int(round(logical.height() * dpr))
    return {"left": left, "top": top, "width": max(1, w), "height": max(1, h)}


def physical_to_logical_rect(physical: dict, screen=None) -> QRect:
    screen = screen or screens()[0]
    dpr = device_pixel_ratio(screen)
    x = int(physical["left"] / dpr)
    y = int(physical["top"] / dpr)
    w = int(physical["width"] / dpr)
    h = int(physical["height"] / dpr)
    return QRect(x, y, w, h)


def grab_region(logical: QRect) -> "object":
    """Capture a logical global rect -> QImage. Returns None on failure."""
    import mss
    region = physical_region(logical)
    try:
        with mss.mss() as sct:
            raw = sct.grab(region)
            arr = np.asarray(raw)  # BGRA
            return bgra_to_qimage(arr)
    except Exception:
        return None


def grab_screen(screen=None):
    """Capture an entire QScreen -> QImage or None."""
    screen = screen or (screens()[0] if screens() else None)
    if screen is None:
        return None
    return grab_region(screen.geometry())


def grab_entire_desktop():
    """Capture the union of all screens (multi-monitor)."""
    import mss
    scr = screens()
    if not scr:
        return None
    if len(scr) == 1:
        return grab_screen(scr[0])
    x1 = min(s.geometry().x() for s in scr)
    y1 = min(s.geometry().y() for s in scr)
    x2 = max(s.geometry().x() + s.geometry().width() for s in scr)
    y2 = max(s.geometry().y() + s.geometry().height() for s in scr)
    return grab_region(QRect(x1, y1, x2 - x1, y2 - y1))


def monitor_list():
    """[(index, label, geometry)] in logical coords, ordered left→right."""
    items = []
    for i, s in enumerate(sorted(screens(), key=lambda s: (s.geometry().x(), s.geometry().y()))):
        g = s.geometry()
        items.append((i, f"Monitor {i + 1}  ({g.width()}×{g.height()})", g))
    return items
