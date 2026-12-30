"""Quick-capture popup: a smart floating toolbar.

- Toggled by the global quick hotkey (default Ctrl+Alt+Q) and the tray.
- Appears near the mouse cursor with a short fade-in, stays on top.
- Hides smartly: action chosen -> fade out then run; mouse leaves the
  popup -> fades after a short grace; idle timeout; Escape; focus loss.
- Hovering keeps it alive. One-shot click-through, never steals more
  attention than needed (no taskbar entry, frameless, translucent).
"""
from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, QPoint, Signal
from PySide6.QtGui import QColor, QPainter, QCursor
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QToolButton, QFrame,
                               QGraphicsOpacityEffect, QApplication, QLabel)

from app.i18n import tr
from app.ui.theme import icon

ACTIONS = [
    ("snip", "md.crop_free", "capture.region"),
    ("fullscreen", "md.fullscreen", "capture.fullscreen"),
    ("window", "md.web_asset", "capture.window"),
    ("pin", "md.pin", "capture.pin"),
    ("record", "md.videocam", "tray.record"),
    ("paste", "md.content_paste", "capture.paste_clip"),
]

AUTO_HIDE_MS = 4500      # idle timeout
LEAVE_GRACE_MS = 900     # after the mouse leaves
FADE_MS = 160


class QuickPopup(QWidget):
    actionChosen = Signal(str)
    closed = Signal()

    def __init__(self):
        super().__init__(None,
                         Qt.FramelessWindowHint | Qt.Tool
                         | Qt.WindowStaysOnTopHint
                         | Qt.WindowTransparentForInput * 0)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self.setMouseTracking(True)

        box = QFrame(self)
        box.setObjectName("card")
        lay = QHBoxLayout(box)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)
        title = QLabel(f"  {tr('quick.title')}")
        title.setObjectName("muted")
        lay.addWidget(title)
        self._btns = []
        for key, ico, label_key in ACTIONS:
            b = QToolButton()
            b.setIcon(icon(ico))
            b.setToolTip(f"{tr(label_key)} — {tr('quick.open_tip')}")
            b.setFixedSize(38, 38)
            b.setAutoRaise(True)
            b.clicked.connect(lambda _=False, k=key: self._choose(k))
            lay.addWidget(b)
            self._btns.append((key, b))

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)

        # fade machinery
        self._fx = QGraphicsOpacityEffect(self)
        self._fx.setOpacity(0.0)
        self.setGraphicsEffect(self._fx)
        self._anim = QPropertyAnimation(self._fx, b"opacity", self)
        self._anim.setDuration(FADE_MS)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.finished.connect(self._fade_done)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide_popup)
        self._pending_action = None
        self._fully_hidden = True

    # ---------- show / hide ----------
    def popup(self):
        """Fade in near the mouse cursor (clamped to the primary screen)."""
        self._pending_action = None
        geo = QApplication.primaryScreen().availableGeometry()
        p = QCursor.pos()
        self.adjustSize()
        x = min(max(geo.left() + 8, p.x() - self.width() // 2),
                geo.right() - self.width() - 8)
        y = min(max(geo.top() + 8, p.y() + 26),
                geo.bottom() - self.height() - 8)
        self.move(QPoint(x, y))
        self._fully_hidden = False
        self.show()
        self.raise_()
        self.activateWindow()
        self._animate_to(1.0)
        self._hide_timer.start(AUTO_HIDE_MS)

    def hide_popup(self):
        if self._fully_hidden:
            return
        self._animate_to(0.0)

    def _animate_to(self, value):
        self._anim.stop()
        self._anim.setStartValue(self._fx.opacity())
        self._anim.setEndValue(value)
        self._anim.start()

    def _fade_done(self):
        end = self._anim.endValue()
        if end == 0.0:
            self._fully_hidden = True
            self.hide()
            self.closed.emit()
            if self._pending_action is not None:
                act, self._pending_action = self._pending_action, None
                self.actionChosen.emit(act)
        else:
            self._hide_timer.start(AUTO_HIDE_MS)

    def _choose(self, key):
        self._pending_action = key
        self.hide_popup()

    # ---------- smart hiding ----------
    def leaveEvent(self, e):
        if not self._fully_hidden:
            self._hide_timer.start(LEAVE_GRACE_MS)
        super().leaveEvent(e)

    def enterEvent(self, e):
        self._hide_timer.start(AUTO_HIDE_MS)  # hovering = stay
        super().enterEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide_popup()
        super().keyPressEvent(e)

    def focusOutEvent(self, e):
        self.hide_popup()
        super().focusOutEvent(e)

    def paintEvent(self, e):
        # translucent rounded backdrop is handled by the QFrame stylesheet;
        # keep the widget itself paint-free
        pass
