"""Pin-to-screen: floating always-on-top snapshot windows (like Snagit pins)."""
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QPixmap, QPainter, QColor, QCursor, QIcon
from PySide6.QtWidgets import (QWidget, QMenu, QApplication, QMessageBox,
                               QFileDialog)

from app import APP_NAME
from app.i18n import tr, trf
from app.utils import paths
from app.utils.settings import get_settings
from app.utils.tools import timestamp_str, copy_pixmap_to_clipboard


class PinWindow(QWidget):
    """Frameless always-on-top image. Wheel = zoom, drag = move,
    right-click = menu, Esc = close."""

    def __init__(self, image, zoom: float = 1.0):
        super().__init__(None)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setWindowTitle("SnapForge Pin")
        self.pm = QPixmap.fromImage(image) if not isinstance(image, QPixmap) else image
        self._scale = float(zoom)
        self._drag = None
        self._opacity = 1.0
        self._apply_size()
        icon_path = paths.asset("icon.png")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

    def _apply_size(self):
        w = max(80, int(self.pm.width() * self._scale))
        h = max(60, int(self.pm.height() * self._scale))
        self.setFixedSize(w, h)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(self._opacity)
        p.drawPixmap(self.rect(), self.pm)
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None

    def wheelEvent(self, e):
        f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        new_scale = min(4.0, max(0.2, self._scale * f))
        if abs(new_scale - self._scale) > 1e-6:
            self._scale = new_scale
            self._apply_size()
            self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()

    def contextMenuEvent(self, ev):
        menu = QMenu(self)
        a_copy = menu.addAction(tr("gallery.copy_image"))
        a_save = menu.addAction(tr("editor.save_as"))
        menu.addSeparator()
        op_menu = menu.addMenu("Opacity")
        a100 = op_menu.addAction("100%")
        a80 = op_menu.addAction("80%")
        a60 = op_menu.addAction("60%")
        menu.addSeparator()
        a_close = menu.addAction(tr("tray.quit"))
        chosen = menu.exec(ev.globalPos())
        if chosen == a_copy:
            copy_pixmap_to_clipboard(self.pm)
        elif chosen == a_save:
            path, _ = QFileDialog.getSaveFileName(
                self, tr("editor.save_as"),
                str(paths.screenshots_dir() / f"Pin_{timestamp_str()}.png"),
                "PNG (*.png)")
            if path:
                self.pm.save(path, "PNG")
        elif chosen == a100:
            self._opacity = 1.0
            self.update()
        elif chosen == a80:
            self._opacity = 0.8
            self.update()
        elif chosen == a60:
            self._opacity = 0.6
            self.update()
        elif chosen == a_close:
            self.close()
