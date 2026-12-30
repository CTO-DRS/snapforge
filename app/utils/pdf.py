"""PDF export: image(s) -> PDF via Qt's QPdfWriter (no extra deps).

Pages are A4 portrait; each image is fitted with its aspect ratio kept and
centered. Powers the editor's 'Export PDF' action and the gallery's
'combine into PDF' action (multi-select)."""
from pathlib import Path

from PySide6.QtCore import QRectF, QMarginsF
from PySide6.QtGui import QImage, QPdfWriter, QPainter, QColor, QPageSize


def _fit_rect(page_w, page_h, img_w, img_h, margin):
    """Largest centered rect with the image aspect inside the page."""
    avail_w = page_w - 2 * margin
    avail_h = page_h - 2 * margin
    scale = min(avail_w / img_w, avail_h / img_h)
    w, h = img_w * scale, img_h * scale
    x = (page_w - w) / 2
    y = (page_h - h) / 2
    return QRectF(x, y, w, h)


def images_to_pdf(images, out_path, dpi=150) -> bool:
    """Write a multi-page PDF (one image per page). Returns success."""
    images = [im for im in images if im is not None and not im.isNull()]
    if not images:
        return False
    try:
        writer = QPdfWriter(str(out_path))
        writer.setResolution(dpi)
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        margin = 28  # px at the chosen dpi (~5 mm)
        page_w = writer.width()
        page_h = writer.height()
        p = QPainter(writer)
        ok = True
        for i, img in enumerate(images):
            if i > 0:
                writer.newPage()
            r = _fit_rect(page_w, page_h, img.width(), img.height(), margin)
            # QPdfWriter paints the image raster; high-quality scaling
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            p.drawImage(r, img)
        p.end()
        return ok and Path(out_path).stat().st_size > 500
    except Exception:
        return False


def image_to_pdf(img: QImage, out_path) -> bool:
    return images_to_pdf([img], out_path)
