"""Countdown overlay + floating recording toolbar."""
import time

from PySide6.QtCore import Qt, QTimer, Signal, QPoint, QEventLoop
from PySide6.QtGui import QPainter, QColor, QFont
from PySide6.QtWidgets import (QWidget, QLabel, QHBoxLayout, QToolButton,
                               QFrame, QApplication)

from app.core import capture
from app.i18n import tr, trf
from app.utils.settings import get_settings
from app.ui.theme import PALETTES, icon


class CountdownOverlay(QWidget):
    finished = Signal()
    cancelled = Signal()

    def __init__(self, seconds: int, screen=None):
        super().__init__(None)
        self.seconds = max(0, seconds)
        screen = screen or (capture.screens()[0] if capture.screens() else None)
        if screen:
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                                | Qt.WindowType.WindowStaysOnTopHint
                                | Qt.WindowType.Tool)
            self.setGeometry(screen.geometry())
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._n = self.seconds if self.seconds > 0 else None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(8, 10, 18, 170))
        if self._n is not None:
            p.setPen(QColor("#ffffff"))
            f = QFont(self.font())
            f.setPixelSize(160)
            f.setBold(True)
            p.setFont(f)
            p.drawText(self.rect(), Qt.AlignCenter, str(self._n))
            f2 = QFont(self.font())
            f2.setPixelSize(22)
            p.setFont(f2)
            p.setPen(QColor(255, 255, 255, 160))
            sub = self.rect().adjusted(0, 130, 0, 0)
            p.drawText(sub, Qt.AlignHCenter | Qt.AlignTop,
                       tr("countdown.hint"))

    def _tick(self):
        if self._n is None:
            self._finish()
            return
        self._n -= 1
        if self._n <= 0:
            self._finish()
        else:
            self.update()

    def _finish(self):
        self._timer.stop()
        self.close()
        self.finished.emit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self._timer.stop()
            self.close()
            self.cancelled.emit()

    def mousePressEvent(self, e):
        pass


def run_countdown(seconds: int, screen=None) -> bool:
    """Blocking countdown. Returns True when finished, False if cancelled."""
    if seconds <= 0:
        return True
    ov = CountdownOverlay(seconds, screen)
    loop = QEventLoop()
    result = {"ok": True}

    def done():
        loop.quit()

    def cancelled():
        result["ok"] = False
        loop.quit()

    ov.finished.connect(done)
    ov.cancelled.connect(cancelled)
    ov.showFullScreen()
    ov.raise_()
    ov.activateWindow()
    loop.exec()
    return result["ok"]


class RecToolbar(QFrame):
    """Small always-on-top floating bar with timer, live fps, pause,
    annotate toggle, perf-OSD toggle and stop."""
    pauseToggled = Signal(bool)
    annotateToggled = Signal(bool)
    osdToggled = Signal(bool)
    stopClicked = Signal()

    def __init__(self, get_fps=None):
        super().__init__(None)
        self._get_fps = get_fps
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._drag = None
        self._paused = False
        self._t0 = time.perf_counter()
        self._paused_total = 0.0
        self._pause_start = None

        box = QFrame(self)
        box.setObjectName("card")
        lay = QHBoxLayout(box)
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(10)
        self.dot = QLabel("⏺")
        self.dot.setStyleSheet("color:#ff5c7a; font-size:15px;")
        self.time_label = QLabel("00:00")
        f = self.time_label.font()
        f.setPixelSize(15)
        f.setBold(True)
        self.time_label.setFont(f)
        self.pause_btn = QToolButton()
        self.pause_btn.setText("⏸")
        self.pause_btn.setFixedSize(30, 30)
        self.pause_btn.clicked.connect(self._toggle_pause)
        self.anno_btn = QToolButton()
        self.anno_btn.setIcon(icon("md.create"))
        self.anno_btn.setFixedSize(30, 30)
        self.anno_btn.setCheckable(True)
        self.anno_btn.setToolTip(tr("rec.annotate_tip"))
        self.anno_btn.toggled.connect(self.annotateToggled.emit)
        self.osd_btn = QToolButton()
        self.osd_btn.setText("📊")
        self.osd_btn.setFixedSize(30, 30)
        self.osd_btn.setCheckable(True)
        self.osd_btn.setToolTip(tr("rec.osd_tip"))
        self.osd_btn.toggled.connect(self.osdToggled.emit)
        stop = QToolButton()
        stop.setText("⏹")
        stop.setFixedSize(30, 30)
        stop.setStyleSheet("color:#ff5c7a;")
        stop.clicked.connect(self.stopClicked.emit)
        lay.addWidget(self.dot)
        lay.addWidget(self.time_label)
        lay.addWidget(self.pause_btn)
        lay.addWidget(self.anno_btn)
        lay.addWidget(self.osd_btn)
        lay.addWidget(stop)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(500)
        self.adjustSize()

    def _toggle_pause(self):
        self._paused = not self._paused
        if self._paused:
            self._pause_start = time.perf_counter()
            self.pause_btn.setText("▶")
            self.dot.setStyleSheet("color:#f0b429; font-size:15px;")
        else:
            if self._pause_start:
                self._paused_total += time.perf_counter() - self._pause_start
                self._pause_start = None
            self.pause_btn.setText("⏸")
            self.dot.setStyleSheet("color:#ff5c7a; font-size:15px;")
        self.pauseToggled.emit(self._paused)

    def set_paused(self, paused: bool):
        if paused != self._paused:
            self._toggle_pause()

    def _tick(self):
        extra = (time.perf_counter() - self._pause_start) if self._pause_start else 0
        s = max(0, int(time.perf_counter() - self._t0 - self._paused_total - extra))
        m, sec = divmod(s, 60)
        h, m = divmod(m, 60)
        text = f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"
        if self._get_fps is not None:
            try:
                fps = self._get_fps()
                if fps > 0.5:
                    text = trf("state.fps", t=text, fps=int(round(fps)))
            except Exception:
                pass
        self.time_label.setText(text)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None

    def place_for_rect(self, rect):
        """Put the toolbar inside the recorded region, bottom-right."""
        self.adjustSize()
        x = rect.x() + rect.width() - self.width() - 12
        y = rect.y() + rect.height() - self.height() - 12
        self.move(QPoint(x, y))
