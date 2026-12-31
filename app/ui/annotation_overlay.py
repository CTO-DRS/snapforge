"""Live screen annotation during recording — advanced toolset.

A frameless, always-on-top, fully transparent window is placed over the
recorded region. Whatever is drawn on it is part of the composited screen,
so the recorder (mss GDI capture) records it directly — no post-processing
needed. Draw mode intercepts the mouse inside the region; toggling it off
returns the mouse to the apps below.

Tools: pen, highlighter (translucent), line, arrow, rectangle, ellipse,
text (inline editor committed with Enter). Right-click undoes the last
item, Esc or the ✕ button exits draw mode."""
from PySide6.QtCore import Qt, QPoint, Signal, QRect
from PySide6.QtGui import QColor, QPainter, QPen, QFont
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QFrame, QToolButton,
                               QLabel, QApplication, QLineEdit)

from app.i18n import tr
from app.ui.theme import icon, PALETTES

PALETTE = ["#ff4d5e", "#ffb020", "#22c3ae", "#3aa0ff", "#ffffff"]
WIDTHS = [3, 5, 9, 14]
TOOLS = [
    ("pen", "md.create", "tool.pen.hint"),
    ("hl", "md.highlight", "tool.marker.hint"),
    ("line", "md.show_chart", "tool.line.hint"),
    ("arrow", "md.arrow_forward", "tool.arrow.hint"),
    ("rect", "md.crop_square", "tool.rect.hint"),
    ("ellipse", "md.radio_button_unchecked", "tool.ellipse.hint"),
    ("text", "md.text_format", "tool.text.hint"),
    ("stamp", "md.photo_camera", "tool.stamp.hint"),
]
HL_ALPHA = 110


class AnnotationOverlay(QWidget):
    closed = Signal()

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool
                         | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self.setMouseTracking(True)
        self._items = []            # committed annotation dicts
        self._current = None
        self._tool = "pen"
        self._color = PALETTE[0]
        self._width = WIDTHS[1]
        self._buttons = {}
        self._tool_buttons = {}
        self._editor = None

        box = QFrame(self)
        box.setObjectName("card")
        lay = QHBoxLayout(box)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(5)
        title = QLabel(tr("rec.annotate"))
        title.setObjectName("cardTitle")
        lay.addWidget(title)
        lay.addSpacing(4)
        for key, ico, tip in TOOLS:
            b = QToolButton()
            b.setIcon(icon(ico))
            b.setFixedSize(26, 26)
            b.setCheckable(True)
            b.setToolTip(tr(tip))
            b.clicked.connect(lambda _=False, k=key: self.set_tool(k))
            lay.addWidget(b)
            self._tool_buttons[key] = b
        self.set_tool("pen")
        lay.addSpacing(4)
        for c in PALETTE:
            b = QToolButton()
            b.setFixedSize(18, 18)
            b.setCheckable(True)
            b.setStyleSheet(
                f"background:{c};border-radius:9px;border:2px solid "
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
        self._items = []
        self._current = None
        self.show()
        self.raise_()

    def exit_mode(self):
        self._close_editor()
        self.hide()
        self.closed.emit()

    def set_tool(self, key):
        self._tool = key
        for k, b in self._tool_buttons.items():
            b.setChecked(k == key)
        if key != "text":
            self._close_editor()

    def set_color(self, c):
        self._color = c
        for col, b in self._buttons.items():
            b.setChecked(col == c)

    def _cycle_width(self):
        i = (WIDTHS.index(self._width) + 1) % len(WIDTHS)
        self._width = WIDTHS[i]
        self._paint_width_icon()

    def _paint_width_icon(self):
        from PySide6.QtGui import QIcon, QPixmap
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
        if self._items:
            self._items.pop()
            self.update()

    def clear_all(self):
        self._items.clear()
        self._current = None
        self._close_editor()
        self.update()

    def _start_stroke(self, pos):
        self._current = {"t": self._tool, "c": self._color,
                         "w": self._width, "pts": [pos]}

    def _add_point(self, pos):
        if self._current is not None:
            self._current["pts"].append(pos)

    def _end_stroke(self):
        cur = self._current
        self._current = None
        if cur is None:
            return
        tool = cur["t"]
        if tool in ("pen", "hl"):
            if len(cur["pts"]) > 1:
                self._items.append(cur)
        else:
            if len(cur["pts"]) < 2:
                return
            p1, p2 = cur["pts"][0], cur["pts"][-1]
            r = QRect(p1, p2).normalized()
            if tool == "rect":
                self._items.append({"t": "rect", "c": cur["c"],
                                    "w": cur["w"], "r": r})
            elif tool == "ellipse":
                self._items.append({"t": "ellipse", "c": cur["c"],
                                    "w": cur["w"], "r": r})
            elif tool in ("line", "arrow"):
                self._items.append({"t": tool, "c": cur["c"],
                                    "w": cur["w"], "p1": p1, "p2": p2})
        self.update()

    def _open_text_editor(self, pos):
        self._close_editor()
        self._editor = QLineEdit(self)
        self._editor.setStyleSheet(
            f"background:{PALETTES['dark']['panel']};"
            f"color:{PALETTES['dark']['text']};"
            f"border:2px solid {self._color};"
            f"border-radius:6px; padding:4px 8px; font-size:16px;")
        self._editor.move(pos)
        self._editor.resize(260, 34)
        self._editor.show()
        self._editor.setFocus()
        self._editor.returnPressed.connect(lambda: self._commit_text(pos))
        self._editor.installEventFilter(self)

    def _commit_text(self, pos):
        if self._editor is None:
            return
        s = self._editor.text().strip()
        if s:
            self._items.append({"t": "text", "c": self._color,
                                "p": pos, "s": s, "w": self._width})
            self.update()
        self._close_editor()

    def _close_editor(self):
        if self._editor is not None:
            self._editor.deleteLater()
            self._editor = None

    def eventFilter(self, obj, event):
        if obj is self._editor and event.type() == event.Type.KeyPress:
            if event.key() == Qt.Key_Escape:
                self._close_editor()
                return True
        return super().eventFilter(obj, event)

    # ---------- events ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            pos = e.position().toPoint()
            if self._tool == "text":
                self._open_text_editor(pos)
            elif self._tool == "stamp":
                self._pick_stamp(pos)
            else:
                self._start_stroke(pos)
        elif e.button() == Qt.RightButton:
            self.undo()
        e.accept()

    def _pick_stamp(self, pos):
        """Place an image sticker under the click point (scaled to 25% of
        the region width)."""
        from PySide6.QtWidgets import QFileDialog
        from PySide6.QtGui import QImage
        path, _ = QFileDialog.getOpenFileName(
            self, tr("tool.stamp"), str(QApplication.applicationDirPath()),
            "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not path:
            return
        img = QImage(path)
        if img.isNull():
            return
        target_w = max(64, int(self.width() * 0.25))
        if img.width() > target_w:
            img = img.scaledToWidth(target_w, Qt.SmoothTransformation)
        self._items.append({"t": "stamp", "p": pos, "img": img})
        self.update()

    def mouseMoveEvent(self, e):
        if self._current is not None and e.buttons() & Qt.LeftButton:
            self._add_point(e.position().toPoint())
            self.update()
        e.accept()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._current is not None:
            self._add_point(e.position().toPoint())
            self._end_stroke()
        e.accept()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self._editor is None:
            self.exit_mode()
        super().keyPressEvent(e)

    # ---------- painting ----------
    def _arrow_head(self, p, p1, p2, size):
        import math
        ang = math.atan2(p2.y() - p1.y(), p2.x() - p1.x())
        for off in (2.6, -2.6):
            wx = p2.x() - size * math.cos(ang + off)
            wy = p2.y() - size * math.sin(ang + off)
            p.drawLine(p2, QPoint(int(wx), int(wy)))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        items = self._items
        if self._current is not None:
            cur = dict(self._current)
            if self._current["t"] in ("rect", "ellipse", "line", "arrow") \
                    and len(cur["pts"]) >= 2:
                p1, p2 = cur["pts"][0], cur["pts"][-1]
                r = QRect(p1, p2).normalized()
                if self._current["t"] == "rect":
                    cur = {"t": "rect", "c": cur["c"], "w": cur["w"], "r": r}
                elif self._current["t"] == "ellipse":
                    cur = {"t": "ellipse", "c": cur["c"], "w": cur["w"],
                           "r": r}
                else:
                    cur = {"t": self._current["t"], "c": cur["c"],
                           "w": cur["w"], "p1": p1, "p2": p2}
            items = items + [cur]
        for a in items:
            t = a["t"]
            if t in ("pen", "hl"):
                pen = QPen(QColor(a["c"]),
                           a["w"] * (3 if t == "hl" else 1),
                           Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                           Qt.PenJoinStyle.RoundJoin)
                if t == "hl":
                    col = QColor(a["c"])
                    col.setAlpha(HL_ALPHA)
                    pen.setColor(col)
                p.setPen(pen)
                pts = a["pts"]
                for i in range(1, len(pts)):
                    p.drawLine(pts[i - 1], pts[i])
            elif t == "rect":
                p.setPen(QPen(QColor(a["c"]), a["w"]))
                p.drawRect(a["r"])
            elif t == "ellipse":
                p.setPen(QPen(QColor(a["c"]), a["w"]))
                p.drawEllipse(a["r"])
            elif t in ("line", "arrow"):
                p.setPen(QPen(QColor(a["c"]), a["w"], Qt.PenStyle.SolidLine,
                              Qt.PenCapStyle.RoundCap))
                p.drawLine(a["p1"], a["p2"])
                if t == "arrow":
                    self._arrow_head(p, a["p1"], a["p2"], 6 + a["w"] * 1.5)
            elif t == "stamp":
                p.drawImage(a["p"], a["img"])
            elif t == "text":
                f = QFont()
                f.setPixelSize(max(16, 14 + a["w"] * 2))
                f.setBold(True)
                p.setFont(f)
                shadow = QColor(0, 0, 0, 170)
                for dx, dy in ((2, 2), (-2, 2), (2, -2), (-2, -2)):
                    p.setPen(shadow)
                    p.drawText(a["p"] + QPoint(dx, dy), a["s"])
                p.setPen(QColor(a["c"]))
                p.drawText(a["p"], a["s"])
        p.end()
