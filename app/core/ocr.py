"""OCR (text extraction) via bundled tesseract — eng + ara.

The Windows build bundles a tesseract distribution under
assets/tesseract/ (added by CI). Dev environments fall back to a
`tesseract` binary on PATH. Everything degrades gracefully.
"""
import os
import shutil
import sys
from pathlib import Path

_LANGS = {"eng", "ara", "eng+ara"}


def tesseract_path() -> "Path | None":
    env = os.environ.get("SNAPFORGE_TESSERACT")
    if env and Path(env).exists():
        return Path(env)
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        cand = base / "assets" / "tesseract" / "tesseract.exe"
        if cand.exists():
            return cand
        cand = base / "tesseract" / "tesseract.exe"
        if cand.exists():
            return cand
    which = shutil.which("tesseract")
    return Path(which) if which else None


def available() -> bool:
    return tesseract_path() is not None


def _qimage_to_pil(qimage):
    from PySide6.QtGui import QImage
    img = qimage.convertToFormat(QImage.Format.Format_RGBA8888)
    import numpy as np
    from PIL import Image
    h, w = img.height(), img.width()
    arr = np.frombuffer(img.constBits(), dtype=np.uint8)
    arr = arr.reshape(h, img.bytesPerLine())[:, : w * 4].reshape(h, w, 4)
    return Image.fromarray(arr[:, :, :3], "RGB")


def extract_text(qimage, lang: str = "eng") -> str:
    """Run OCR on a QImage. lang: eng | ara | eng+ara. Raises on failure."""
    if lang not in _LANGS:
        lang = "eng"
    exe = tesseract_path()
    if exe is None:
        raise RuntimeError("tesseract not available")
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = str(exe)
    pil_img = _qimage_to_pil(qimage)
    cfg = ["-l", lang]
    return pytesseract.image_to_string(pil_img, config=" ".join(cfg)).strip()
