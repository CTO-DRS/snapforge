"""Live screen annotation during recording.

A frameless, always-on-top, fully transparent window is placed over the
recorded region. Whatever is drawn on it is part of the composited screen,
so the recorder (mss GDI capture) records it directly — no post-processing
needed. Draw mode intercepts the mouse inside the region; toggling it off
returns the mouse to the apps below.

Strokes are plain polylines with a selected color/width. Right-click
undoes the last stroke, Esc or the ✕ button exits draw mode."""
from PySide6.QtCore import Qt, QPoint, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QFrame, QToolButton,
                               QLabel, QApplication)

from app.i18n import tr, trf
from app.ui.theme import icon, PALETTES

PALETTE = ["#ff4d5e", "#ffb020", "#22c3ae", "#3aa0ff", "#ffffff"]
WIDTHS = [3, 5, 9, 14]


class AnnotationOverlay(QWidget):
    closed = Signal()

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool
                         | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self._strokes = []          # {"c": hex, "w": int, "pts": [QPoint]}
        self._current = None
        self._color = PALETTE[0]
        self._width = WIDTHS[1]
        self._buttons = {}

        box = QFrame(self)
        box.setObjectName("card")
        lay = QHBoxLayout(box)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(6)
        title = QLabel(tr("rec.annotate"))
        title.setObjectName("cardTitle")
        lay.addWidget(title)
        for c in PALETTE:
            b = QToolButton()
            b.setFixedSize(20, 20)
            b.setCheckable(True)
            b.setStyleSheet(
                f"background:{c};border-radius:10px;border:2px solid "
                f"{PALETTES['dark']['border']};")
            b.clicked.connect(lambda _=False, col=c: self.set_color(col))
            lay.addWidget(b)
            self._buttons[c] = b
        self._buttons[self._color].setChecked(True)
        self._width_btn = QToolButton()
        self._width_btn.setFixedSize(24, 24)
        self._width_btn.setToolTip(tr("anno.width_tip"))
        self._width_btn.clicked.connect(self._cycle_width)
        self._paint_width_icon()
        lay.addWidget(self._width_btn)
        undo_b = QToolButton()
        undo_b.setIcon(icon("md.undo"))
        undo_b.setToolTip(tr("editor.undo"))
        undo_b.clicked.connect(self.undo)
        lay.addWidget(undo_b)
        clear_b = QToolButton()
        clear_b.setIcon(icon("md.delete"))
        clear_b.setToolTip(tr("anno.clear"))
        clear_b.clicked.connect(self.clear_all)
        lay.addWidget(clear_b)
        close_b = QToolButton()
        close_b.setText("✕")
        close_b.setToolTip(tr("anno.close_tip"))
        close_b.clicked.connect(self.exit_mode)
        lay.addWidget(close_b)
        self._box = box

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)

    # ---------- public ----------
    def show_for_rect(self, rect):
        """Cover the given logical region and enter draw mode."""
        self.setGeometry(rect)
        self._box.move(8, 8)
        self._strokes = []
        self._current = None
        self.show()
        self.raise_()

    def exit_mode(self):
        self.hide()
        self.closed.emit()

    def set_color(self, c):
        self._color = c
        for col, b in self._buttons.items():
            b.setChecked(col == c)

    def _cycle_width(self):
        i = (WIDTHS.index(self._width) + 1) % len(WIDTHS)
        self._width = WIDTHS[i]
        self._paint_width_icon()

    def _paint_width_icon(self):
        from PySide6.QtGui import QIcon, QPixmap, QPainter
        pm = QPixmap(24, 24)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(PALETTES["dark"]["text"]), self._width,
                      Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(6, 12, 18, 12)
        p.end()
        self._width_btn.setIcon(QIcon(pm))

    # ---------- drawing ----------
    def undo(self):
        if self._strokes:
            self._strokes.pop()
            self.update()

    def clear_all(self):
        self._strokes.clear()
        self._current = None
        self.update()

    def _start_stroke(self, pos):
        self._current = {"c": self._color, "w": self._width, "pts": [pos]}

    def _add_point(self, pos):
        if self._current is not None:
            self._current["pts"].append(pos)

    def _end_stroke(self):
        if self._current is not None and len(self._current["pts"]) > 1:
            self._strokes.append(self._current)
        self._current = None
        self.update()

    # ---------- events ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._start_stroke(e.position().toPoint())
        elif e.button() == Qt.RightButton:
            self.undo()
        e.accept()

    def mouseMoveEvent(self, e):
        if self._current is not None and e.buttons() & Qt.LeftButton:
            self._add_point(e.position().toPoint())
            self.update()
        e.accept()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._end_stroke()
        e.accept()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.exit_mode()
        super().keyPressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(Qt.NoBrush)
        for s in self._strokes + ([self._current] if self._current else []):
            pen = QPen(QColor(s["c"]), s["w"], Qt.PenStyle.SolidLine,
                       Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            pts = s["pts"]
            for i in range(1, len(pts)):
                p.drawLine(pts[i - 1], pts[i])
        p.end()
