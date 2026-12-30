"""Vertical image stitching with automatic overlap detection.

Powers the editor's "Append image below" action — a practical alternative
to a dedicated scrolling-capture tool: take several screenshots while
scrolling a page, then append each one in the editor; overlapping rows
are detected and removed automatically (OpenCV template matching).
"""
import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

_MATCH_THRESHOLD = 0.9   # normalized cross-correlation confidence
_STRIP_FRAC = 60         # strip height = min(h)/60-ish, clamped below


def _to_rgb(img: QImage) -> np.ndarray:
    conv = img.convertToFormat(QImage.Format.Format_RGB888)
    h, w = conv.height(), conv.width()
    bpl = conv.bytesPerLine()
    arr = np.frombuffer(conv.constBits(), np.uint8).reshape(h, bpl)
    # np.array copies — a view would dangle once `conv` is collected
    return np.array(arr[:, : w * 3].reshape(h, w, 3))


def _from_rgb(arr: np.ndarray) -> QImage:
    arr = np.ascontiguousarray(arr)
    h, w, ch = arr.shape
    return QImage(arr.tobytes(), w, h, ch * w,
                  QImage.Format.Format_RGB888).copy()


def stitch_vertical(top: QImage, bottom: QImage) -> QImage | None:
    """Stack `bottom` under `top`, cutting detected overlap rows.

    Both images are normalized to the narrower width first. When the top
    strip of `bottom` matches a region of `top` with high confidence AND
    the full overlap verifies pixel-wise, the duplicated rows are removed;
    otherwise the images are stacked as-is. Content-free (flat) strips are
    never aligned — they cannot produce a trustworthy match.
    Returns None only on invalid input."""
    if top is None or bottom is None or top.isNull() or bottom.isNull():
        return None
    w = min(top.width(), bottom.width())
    if w < 2:
        return None
    t = top.scaledToWidth(w, Qt.SmoothTransformation) if top.width() != w else top
    b = bottom.scaledToWidth(w, Qt.SmoothTransformation) if bottom.width() != w else bottom
    arr_t, arr_b = _to_rgb(t), _to_rgb(b)
    th, bh = arr_t.shape[0], arr_b.shape[0]

    strip_h = max(8, min(_STRIP_FRAC, bh // 2, th // 2))
    keep = th  # rows of `top` kept above `bottom` (default: all)
    if th >= strip_h * 2:
        strip = arr_b[:strip_h]
        # flat strip (plain color region) — template matching is meaningless
        if float(strip.std()) > 1.0:
            res = cv2.matchTemplate(arr_t, strip, cv2.TM_CCOEFF_NORMED)
            _, maxv, _, maxloc = cv2.minMaxLoc(res)
            if maxv >= _MATCH_THRESHOLD and maxloc[0] == 0:
                y0 = int(maxloc[1])          # bottom row 0 == top row y0
                overlap = th - y0
                if overlap >= strip_h and overlap < th:
                    # verify the whole overlap region pixel-wise
                    diff = np.abs(arr_t[y0:].astype(np.int16)
                                  - arr_b[:overlap].astype(np.int16)).mean()
                    if diff <= 4.0:
                        keep = y0
    merged = np.vstack([arr_t[:keep], arr_b])
    return _from_rgb(merged)
