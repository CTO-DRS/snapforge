"""Tiny progress card shown while the automatic scrolling capture runs.

A small always-on-top card near the top-left of the region: current step,
elapsed time and an Esc-to-cancel hint. Esc is polled through the keyboard
library (global), so the user can cancel without focus."""
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QWidget, QHBoxLayout, QFrame, QLabel

from app.i18n import tr, trf
from app.ui.theme import PALETTES


class ScrollProgressCard(QWidget):
    def __init__(self, max_seconds=120):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool
                         | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._t0 = time.monotonic()
        self._cancelled = False
        box = QFrame(self)
        box.setObjectName("card")
        self.label = QLabel("…")
        f = self.label.font()
        f.setPixelSize(13)
        f.setBold(True)
        self.label.setFont(f)
        self.label.setStyleSheet(f"color:{PALETTES['dark']['accent2']};")
        lay = QHBoxLayout(box)
        lay.setContentsMargins(12, 5, 12, 5)
        lay.addWidget(self.label)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(500)
        self.adjustSize()

    def show_for_rect(self, rect):
        self.adjustSize()
        self.move(rect.x() + 12, rect.y() + 34)
        self.show()
        self.raise_()
        self.refresh()  # first paint immediately, not after the timer

    def cancelled(self) -> bool:
        return self._cancelled

    def refresh(self):
        secs = int(time.monotonic() - self._t0)
        try:
            import keyboard
            if keyboard.is_pressed("esc"):
                self._cancelled = True
        except Exception:
            pass
        hint = tr("scroll.cancel_hint")
        self.label.setText(trf("scroll.progress", n=secs,
                               hint=hint))
        self.adjustSize()
