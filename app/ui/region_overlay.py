"""Region / window selection overlay: frozen screen, crosshair + magnifier,
adjustable selection with handles, confirm bar. Multi-monitor aware."""
from PySide6.QtCore import Qt, QObject, QRect, QRectF, QEventLoop, QPoint, Signal
from PySide6.QtGui import (QPainter, QColor, QPixmap, QFont, QPen, QCursor,
                           QImage)
from PySide6.QtWidgets import (QWidget, QLabel, QToolButton, QHBoxLayout,
                               QFrame, QApplication)

from app.core import capture
from app.core.windows_api import get_window_rect_under_cursor
from app.utils.settings import get_settings
from app.ui.theme import PALETTES

HANDLE = 9


class SelectionSession(QObject):
    finished = Signal()

    def __init__(self, kind: str):
        super().__init__()
        self.kind = kind            # 'region' | 'window'
        self.overlays: list["_Overlay"] = []
        self.rect: QRect | None = None          # global logical
        self.state = "idle"                     # idle | selecting | adjusting
        self.origin: QPoint | None = None
        self.mode = None                        # None | 'move' | handle index 0..7
        self.move_offset = QPoint(0, 0)
        self.window_rect = None                 # (logical QRect, physical dict)
        self.result: dict | None = None
        self._bar: QFrame | None = None
        self._desktop = None

    # ---- lifecycle ----
    def start(self):
        scr = capture.screens()
        if not scr:
            self.finished.emit()
            return
        x1 = min(s.geometry().x() for s in scr)
        y1 = min(s.geometry().y() for s in scr)
        x2 = max(s.geometry().x() + s.geometry().width() for s in scr)
        y2 = max(s.geometry().y() + s.geometry().height() for s in scr)
        self._desktop = QRect(x1, y1, x2 - x1, y2 - y1)
        for s in scr:
            ov = _Overlay(self, s)
            self.overlays.append(ov)
        for ov in self.overlays:
            ov.show()
            ov.raise_()
            ov.activateWindow()
        QApplication.setOverrideCursor(QCursor(Qt.CrossCursor))

    def finish(self):
        QApplication.restoreOverrideCursor()
        for ov in self.overlays:
            ov.close()
        self.overlays.clear()
        self.finished.emit()

    def cancel(self):
        self.result = None
        self.finish()

    def confirm(self):
        if self.rect is None or self.rect.width() < 4 or self.rect.height() < 4:
            return
        phys = capture.physical_region(self.rect)
        idx = 0
        for i, (ix, label, geo) in enumerate(capture.monitor_list()):
            if geo.intersects(self.rect.center()):
                idx = i
                break
        self.result = {"kind": self.kind, "rect": QRect(self.rect),
                       "physical": phys, "monitor": idx}
        self.finish()

    # ---- interaction ----
    def press(self, ov, e):
        pos = e.globalPosition().toPoint()
        if self.state == "adjusting" and self.rect is not None:
            h = self._hit_handle(ov, pos)
            if h is not None:
                self.mode = h
                return
            if self.rect.contains(pos):
                self.mode = "move"
                self.move_offset = pos - self.rect.topLeft()
                return
        self.state = "selecting"
        self.origin = pos
        self.rect = QRect(pos, pos)
        self._update_all(ov)

    def move(self, ov, e):
        pos = e.globalPosition().toPoint()
        ov.cursor_pos = pos
        if self.kind == "window" and self.state != "selecting":
            self._poll_window()
        if self.state == "selecting" and self.origin is not None:
            self.rect = QRect(self.origin, pos).normalized()
        elif self.state == "adjusting" and self.rect is not None:
            if self.mode == "move":
                tl = pos - self.move_offset
                r = QRect(tl, self.rect.size())
                self._clamp(r)
                self.rect = r
            elif isinstance(self.mode, int):
                self._resize(pos)
            self._poll_window_clear()
        self._update_all(ov)

    def release(self, ov, e):
        if self.state == "selecting":
            if (self.rect is None or self.rect.width() < 6
                    or self.rect.height() < 6):
                if self.kind == "window" and self.window_rect:
                    self.rect = QRect(self.window_rect[0])
                else:
                    self.rect = None
                    self.state = "idle"
                    self._update_all(ov)
                    return
            self.state = "adjusting"
            self._show_bar(ov)
        self.mode = None
        self._update_all(ov)

    def _poll_window(self):
        if self.kind != "window":
            return
        w = get_window_rect_under_cursor()
        if w:
            self.window_rect = w

    def _poll_window_clear(self):
        pass

    def _resize(self, pos):
        r = QRect(self.rect)
        n, s_, w_, e_ = True, True, True, True
        h = self.mode
        if h in (0, 4, 5):
            r.setTopLeft(QPoint(r.x(), pos.y()))
        if h in (1, 6, 4):
            r.setTopRight(QPoint(pos.x(), r.y()))
        if h in (2, 5, 6):
            r.setBottomRight(QPoint(pos.x(), pos.y()))
        if h in (3, 7, 5):
            r.setBottomLeft(QPoint(r.x(), pos.y()))
        if r.width() < 10:
            if w_ and h in (1, 6, 4):
                pass
            r.setWidth(10)
        if r.height() < 10:
            r.setHeight(10)
        self._clamp(r)
        self.rect = r.normalized()

    def _clamp(self, r):
        d = self._desktop
        r.moveLeft(max(d.left(), min(r.left(), d.right() - 10)))
        r.moveTop(max(d.top(), min(r.top(), d.bottom() - 10)))

    def _hit_handle(self, ov, gpos) -> "int | None":
        if self.rect is None or not ov.geometry().contains(gpos):
            return None
        r = self.rect
        pts = [r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft(),
               QPoint(r.center().x(), r.top()), QPoint(r.right(), r.center().y()),
               QPoint(r.center().x(), r.bottom()), QPoint(r.left(), r.center().y())]
        for i, p in enumerate(pts):
            if (QRect(p.x() - HANDLE, p.y() - HANDLE, HANDLE * 2, HANDLE * 2)
                    .contains(gpos)):
                return i
        return None

    # ---- chrome ----
    def _show_bar(self, ov):
        if self._bar is None:
            self._bar = QFrame(ov)
            self._bar.setObjectName("card")
            lay = QHBoxLayout(self._bar)
            lay.setContentsMargins(10, 6, 10, 6)
            lay.setSpacing(8)
            self._bar_size = QLabel("0 × 0")
            self._bar_size.setObjectName("muted")
            ok = QToolButton()
            ok.setText("✓  Capture")
            ok.setStyleSheet(
                f"background:{PALETTES[get_settings().get('theme')]['accent']};"
                "color:#fff;border-radius:6px;padding:5px 12px;font-weight:600;")
            ok.clicked.connect(self.confirm)
            no = QToolButton()
            no.setText("✕")
            no.setStyleSheet("color:#ff5c7a;padding:5px 9px;")
            no.clicked.connect(self._reset)
            lay.addWidget(self._bar_size)
            lay.addWidget(ok)
            lay.addWidget(no)
        self._bar.setParent(ov)
        self._bar.show()
        self._place_bar(ov)
        self._bar.raise_()

    def _reset(self):
        self.rect = None
        self.state = "idle"
        if self._bar is not None:
            self._bar.hide()
        self._update_all()

    def _place_bar(self, ov):
        if self._bar is None or self.rect is None:
            return
        self._bar.adjustSize()
        b = self._bar
        r = self.rect
        x = r.center().x() - b.width() // 2
        y = r.top() - b.height() - 12
        local = ov.geometry()
        if y < local.top() + 8:
            y = r.bottom() + 12
        b.move(QPoint(max(local.left() + 4, min(x, local.right() - b.width() - 4)), y))

    def _update_all(self, focus_ov=None):
        for ov in self.overlays:
            ov.update()
        if self.state == "adjusting" and self.rect is not None:
            for ov in self.overlays:
                if ov.geometry().contains(self.rect.center()):
                    if self._bar is None or self._bar.parent() is not ov:
                        self._show_bar(ov)
                    self._bar_size.setText(f"{self.rect.width()} × {self.rect.height()}")
                    self._place_bar(ov)
                    break
        elif self._bar is not None:
            self._bar.hide()


def _Overlay_paintHelper():  # placeholder to keep lints quiet
    pass


class _Overlay(QWidget):
    def __init__(self, session: SelectionSession, screen):
        super().__init__(None)
        self.session = session
        self.screen = screen
        self.geo = screen.geometry()
        self.cursor_pos: QPoint | None = None
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setGeometry(self.geo)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        dpr = capture.device_pixel_ratio(screen)
        self._dpr = dpr
        img = capture.grab_screen(screen)
        if img is not None:
            self._frozen = img
            self._frozen_pm = QPixmap.fromImage(img)
            self._frozen_pm.setDevicePixelRatio(dpr)
        else:
            self._frozen = None
            self._frozen_pm = None
        c = PALETTES[get_settings().get("theme")]
        self._accent = QColor(c["accent"])
        self._danger = QColor(c["danger"])

    # ---- painting ----
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        if self._frozen_pm is not None:
            p.drawPixmap(0, 0, self._frozen_pm)
        else:
            p.fillRect(self.rect(), QColor(24, 26, 36))
        p.fillRect(self.rect(), QColor(0, 0, 0, 110))

        # window highlight
        if (self.session.kind == "window" and self.session.window_rect
                and self.session.state != "adjusting"):
            wr = self.session.window_rect[0]
            if wr.intersects(self.geo):
                local = wr.translated(-self.geo.topLeft())
                pen = QPen(QColor("#3aa0ff"), 2)
                p.setPen(pen)
                p.drawRect(local)
                p.setPen(QPen(QColor("#3aa0ff")))
                p.drawText(local.adjusted(0, 2, 0, 2).translated(0, -18),
                           "Window")

        # crosshair
        if self.session.state in ("idle", "selecting") and self.cursor_pos:
            cp = self.cursor_pos - self.geo.topLeft()
            pen = QPen(QColor(255, 255, 255, 130), 1, Qt.DashLine)
            p.setPen(pen)
            p.drawLine(0, cp.y(), self.width(), cp.y())
            p.drawLine(cp.x(), 0, cp.x(), self.height())
            self._paint_magnifier(p, cp)

        # selection
        r = self.session.rect
        if r is not None and r.intersects(self.geo):
            local = QRect(r.translated(-self.geo.topLeft()))
            p.setPen(QPen(self._accent, 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(local)
            for pt in self._handle_points(local):
                p.fillRect(QRect(pt.x() - HANDLE, pt.y() - HANDLE,
                                 HANDLE * 2, HANDLE * 2),
                           QColor("#ffffff"))
                p.setPen(QPen(self._accent, 1))
                p.drawRect(QRect(pt.x() - HANDLE, pt.y() - HANDLE,
                                 HANDLE * 2, HANDLE * 2))
                p.setPen(QPen(self._accent, 2))
            if self.session.state == "selecting":
                label = f"{r.width()} × {r.height()}"
                p.setPen(QPen(QColor("#ffffff")))
                p.drawText(local.translated(6, -8), label)
        p.end()

    def _handle_points(self, local):
        r = local
        return [r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft(),
                QPoint(r.center().x(), r.top()), QPoint(r.right(), r.center().y()),
                QPoint(r.center().x(), r.bottom()), QPoint(r.left(), r.center().y())]

    def _paint_magnifier(self, p, cp):
        if self._frozen is None:
            return
        Z = 12           # zoom factor
        SRC = 13         # source px around cursor
        box = 150
        x = self.width() - box - 16
        y = self.height() - box - 16
        src = QRect(cp.x() * int(self._dpr) - SRC // 2,
                    cp.y() * int(self._dpr) - SRC // 2, SRC, SRC)
        src = src.intersected(QRect(0, 0, self._frozen.width(),
                                    self._frozen.height()))
        p.save()
        p.setClipRect(QRect(x, y, box, box))
        p.drawImage(QRect(x, y, box, box), self._frozen, src)
        p.restore()
        p.setPen(QPen(QColor("#ffffff"), 1))
        p.drawRect(x, y, box, box)
        c = self._frozen.pixelColor(
            min(self._frozen.width() - 1, max(0, cp.x() * int(self._dpr))),
            min(self._frozen.height() - 1, max(0, cp.y() * int(self._dpr))))
        p.fillRect(x, y + box + 4, box, 20, QColor(0, 0, 0, 160))
        p.setPen(QPen(QColor("#ffffff")))
        p.drawText(QRect(x, y + box + 4, box, 20), Qt.AlignCenter,
                   f"{cp.x()}, {cp.y()}   #{c.name()[1:].upper()}")

    # ---- events ----
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.session.press(self, e)
        elif e.button() == Qt.RightButton:
            self.session.cancel()

    def mouseMoveEvent(self, e):
        self.session.move(self, e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.session.release(self, e)

    def mouseDoubleClickEvent(self, e):
        self.session.confirm()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.session.cancel()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.session.confirm()

    def closeEvent(self, e):
        super().closeEvent(e)


def select(kind: str = "region") -> "dict | None":
    """Run the overlay selection; returns result dict or None."""
    app = QApplication.instance()
    if app is None or not capture.screens():
        return None
    session = SelectionSession(kind)
    loop = QEventLoop()
    session.finished.connect(loop.quit)
    session.start()
    loop.exec()
    return session.result
