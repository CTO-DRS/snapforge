"""Automatic scrolling capture: capture a region, scroll, repeat, stitch.

ScrollSession is engine-agnostic — grab and scroll behaviors are injected,
which keeps the whole loop unit-testable. The Windows wheel-scroll helper
(SendInput) provides the real-world behavior; on other platforms it
degrades gracefully so the session simply returns one frame."""
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from app.utils.stitch import stitch_vertical

SETTLE_S = 0.45          # wait after a scroll for repaints
MIN_PROGRESS = 8         # rows; less than this per step = bottom reached
MAX_HEIGHT = 30000       # safety cap for the stitched result


def images_equal(a: QImage, b: QImage) -> bool:
    """Byte-exact image comparison (same size + same pixel data)."""
    if a is None or b is None or a.size() != b.size():
        return False
    import numpy as np

    def packed(img: QImage):
        # constBits() exposes a properly-sized buffer (bits() does not);
        # np.array(...) forces a copy — ascontiguousarray may return a VIEW
        # over the QImage buffer, which dies when this function returns
        img = img.convertToFormat(QImage.Format.Format_ARGB32)
        w, h = img.width(), img.height()
        raw = np.frombuffer(img.constBits(), np.uint8)
        arr = raw.reshape(h, img.bytesPerLine())[:, : w * 4]
        return np.array(arr)

    return bool(np.array_equal(packed(a), packed(b)))


class ScrollSession:
    """Runs the capture/scroll/stitch loop.

    grab_fn()      -> QImage of the region content (or None)
    scroll_fn()    -> bool: perform one page-down scroll step
    max_steps      -> hard stop for very long pages
    """

    def __init__(self, grab_fn, scroll_fn, max_steps=25,
                 settle=SETTLE_S, progress_cb=None, should_cancel=None,
                 max_seconds=120):
        self.grab_fn = grab_fn
        self.scroll_fn = scroll_fn
        self.max_steps = max_steps
        self.settle = settle
        self.progress_cb = progress_cb
        self.should_cancel = should_cancel   # callable -> bool (e.g. Esc)
        self.max_seconds = max_seconds       # hard time budget

    def run(self) -> QImage | None:
        first = self.grab_fn()
        if first is None or first.isNull():
            return None
        acc = first.convertToFormat(QImage.Format.Format_ARGB32)
        prev = acc
        start = time.monotonic()
        for step in range(self.max_steps):
            if self.progress_cb is not None:
                self.progress_cb(step + 1)
            if self.should_cancel is not None and self.should_cancel():
                break
            if time.monotonic() - start > self.max_seconds:
                break
            if not self.scroll_fn():
                break
            # short sleeps so a cancel request is honored mid-settle
            remaining = self.settle
            while remaining > 0:
                if self.should_cancel is not None and self.should_cancel():
                    return acc
                time.sleep(min(0.05, remaining))
                remaining -= 0.05
            frame = self.grab_fn()
            if frame is None or frame.isNull():
                break
            frame = frame.convertToFormat(QImage.Format.Format_ARGB32)
            if images_equal(frame, prev):
                break  # page did not move -> bottom (or blocked scroll)
            merged = stitch_vertical(acc, frame)
            if merged is None or merged.height() >= MAX_HEIGHT:
                break
            if merged.height() - acc.height() < MIN_PROGRESS:
                acc = merged
                break
            acc = merged
            prev = frame
        return acc


def scroll_wheel_at(x: int, y: int, clicks: int = 3) -> bool:
    """Windows: move the cursor to (x, y) and roll the wheel down.

    `clicks` wheel-notches (each 120 delta). Returns False on other OSes."""
    import sys
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                        ("mouseData", ctypes.c_ulong),
                        ("dwFlags", ctypes.c_ulong),
                        ("time", ctypes.c_ulong),
                        ("dwExtraInfo", ctypes.c_void_p)]

        class _INPUTUNION(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", ctypes.c_ulong), ("union", _INPUTUNION)]

        user32 = ctypes.windll.user32
        user32.SetCursorPos(int(x), int(y))
        time.sleep(0.05)
        MOUSEEVENTF_WHEEL = 0x0800
        INPUT_MOUSE = 0
        delta = -120 * clicks
        inp = INPUT(type=INPUT_MOUSE)
        inp.union.mi = MOUSEINPUT(0, 0, 0, MOUSEEVENTF_WHEEL, 0, None)
        inp.union.mi.mouseData = delta & 0xFFFFFFFF
        arr = (INPUT * 1)(inp)
        res = user32.SendInput(1, arr, ctypes.sizeof(INPUT))
        return res == 1
    except Exception:
        return False
