"""Image editor: annotate (pen, marker, shapes, arrows, text, step numbers),
blur/pixelate regions, crop, rotate/flip/resize, zoom, undo/redo, export."""
import copy
import math
import threading
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import (Qt, QRect, QRectF, QPointF, QSize, Signal,
                            QObject, QTimer)
from PySide6.QtGui import (QImage, QPixmap, QPainter, QColor, QPen, QFont,
                           QPainterPath, QBrush, QTransform, QAction,
                           QKeySequence, QIcon)
from PySide6.QtWidgets import (QMainWindow, QGraphicsView, QGraphicsScene,
                               QToolBar, QToolButton, QLabel, QSlider,
                               QWidget, QHBoxLayout, QVBoxLayout, QColorDialog,
                               QFileDialog, QMessageBox, QSizePolicy, QFrame,
                               QApplication, QInputDialog, QDialog,
                               QPlainTextEdit, QPushButton, QComboBox)

from app import APP_NAME
from app.i18n import tr, trf
from app.utils import paths
from app.utils.settings import get_settings
from app.utils.tools import (copy_pixmap_to_clipboard, copy_text_to_clipboard,
                             timestamp_str)
from app.ui.theme import icon, PALETTES


TOOLS = [
    ("pen", "md.create", "tool.pen.hint"),
    ("marker", "md.highlight", "tool.marker.hint"),
    ("line", "md.show_chart", "tool.line.hint"),
    ("arrow", "md.arrow_forward", "tool.arrow.hint"),
    ("rect", "md.crop_square", "tool.rect.hint"),
    ("ellipse", "md.radio_button_unchecked", "tool.ellipse.hint"),
    ("text", "md.text_format", "tool.text.hint"),
    ("num", "md.looks_one", "tool.num.hint"),
    ("blur", "md.blur_on", "tool.blur.hint"),
    ("pixel", "md.grid_on", "tool.pixel.hint"),
    ("select", "md.select", "tool.select.hint"),
    ("crop", "md.crop_free", "tool.crop.hint"),
]

PRESET_COLORS = ["#ff4d5e", "#ffb020", "#22c3ae", "#3aa0ff", "#7c5cff",
                 "#ffffff", "#101010"]


class _OcrRunner(QObject):
    """Runs tesseract off the UI thread; emits the result as text."""
    done = Signal(str)

    def __init__(self, image, lang):
        super().__init__()
        self._img = image
        self._lang = lang

    def run(self):
        from app.core import ocr
        try:
            text = ocr.extract_text(self._img, self._lang) or tr("editor.ocr_empty")
        except Exception as e:
            text = trf("editor.ocr_failed", err=str(e)[:300])
        self.done.emit(text)


class Canvas(QGraphicsView):
    def __init__(self, window):
        super().__init__()
        self.win = window
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setBackgroundBrush(QBrush(QColor(PALETTES[get_settings().get("theme")]["panel"])))
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setFocusPolicy(Qt.StrongFocus)

        self.base: QImage | None = None
        self.annos: list[dict] = []
        self._undo: list = []
        self._redo: list = []
        self._blur_cache = None
        self._pixel_cache = None
        self._preview = []
        self._drawing = None       # in-progress anno dict
        self._start_pt = None
        self._editing_text = None  # live QGraphicsTextItem
        self.crop_rect: QRect | None = None
        self._crop_btns = None
        self._crop_dragging = False
        self._dirty = False
        # select-tool state
        self._selected: int | None = None
        self._move_start: QPointF | None = None
        self._move_orig = None
        self._moved = False

    # ---------- model ----------
    def set_base(self, img: QImage):
        self.base = img
        self.annos = []
        self._undo.clear()
        self._redo.clear()
        self._dirty = False
        self._invalidate_caches()
        self.rebuild()
        self.fit()

    def is_dirty(self):
        return self._dirty

    def push_undo(self):
        self._undo.append((self.base.copy(), copy.deepcopy(self.annos)))
        if len(self._undo) > 50:
            self._undo.pop(0)
        self._redo.clear()

    def undo(self):
        if not self._undo:
            return
        self._redo.append((self.base.copy(), copy.deepcopy(self.annos)))
        self.base, self.annos = self._undo.pop()
        self._invalidate_caches()
        self.rebuild()

    def redo(self):
        if not self._redo:
            return
        self._undo.append((self.base.copy(), copy.deepcopy(self.annos)))
        self.base, self.annos = self._redo.pop()
        self._invalidate_caches()
        self.rebuild()

    def _invalidate_caches(self):
        self._blur_cache = None
        self._pixel_cache = None

    def _processed(self, kind) -> QImage:
        cache = self._blur_cache if kind == "blur" else self._pixel_cache
        if cache is not None:
            return cache
        img = self.base.convertToFormat(QImage.Format.Format_BGR888)
        h, w = img.height(), img.width()
        arr = np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine())
        arr = np.ascontiguousarray(arr[:, : w * 3].reshape(h, w, 3))
        if kind == "blur":
            k = max(3, (min(w, h) // 60) * 2 + 1)
            arr = cv2.GaussianBlur(arr, (k, k), 0)
        else:
            f = max(2, min(w, h) // 14)
            small = cv2.resize(arr, (max(1, w // f), max(1, h // f)),
                               interpolation=cv2.INTER_AREA)
            arr = cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)
        out = QImage(arr.data, w, h, w * 3, QImage.Format.Format_BGR888)
        cache = out.copy()
        if kind == "blur":
            self._blur_cache = cache
        else:
            self._pixel_cache = cache
        return cache

    # ---------- scene building ----------
    def rebuild(self):
        self._scene.clear()
        self._preview = []
        self._editing_text = None
        self._crop_btns = None
        if self.base is None:
            return
        pm_item = self._scene.addPixmap(QPixmap.fromImage(self.base))
        pm_item.setZValue(0)
        for a in self.annos:
            for it in self._build_items(a):
                it.setZValue(1)
        if self.crop_rect is not None and not self._crop_dragging:
            r = QRectF(self.crop_rect)
            item = self._scene.addRect(r, QPen(QColor("#22c3ae"), 2, Qt.DashLine))
            item.setZValue(2)
            self._show_crop_buttons()
        if self.win.tool == "select" and self._selected is not None \
                and self._selected < len(self.annos):
            bb = self._item_bbox(self.annos[self._selected])
            if bb is not None:
                hi = self._scene.addRect(
                    bb.adjusted(-4, -4, 4, 4),
                    QPen(QColor("#3aa0ff"), 2, Qt.DashLine))
                hi.setZValue(3)
        self._scene.setSceneRect(QRectF(0, 0, self.base.width(), self.base.height()))
        self.win.sync_status()

    def _build_items(self, a):
        c = QColor(a.get("c", "#ff4d5e"))
        w = a.get("w", 4)
        t = a.get("t")
        items = []
        if t in ("pen", "marker"):
            path = QPainterPath()
            pts = a["pts"]
            if pts:
                path.moveTo(QPointF(*pts[0]))
                for pt in pts[1:]:
                    path.lineTo(QPointF(*pt))
            pen = QPen(c, w if t == "pen" else w * 3)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            if t == "marker":
                col = QColor(c)
                col.setAlpha(95)
                pen.setColor(col)
            items.append(self._scene.addPath(path, pen))
        elif t == "line":
            items.append(self._scene.addLine(
                a["p1"][0], a["p1"][1], a["p2"][0], a["p2"][1], QPen(c, w)))
        elif t == "arrow":
            path = QPainterPath()
            p1, p2 = QPointF(*a["p1"]), QPointF(*a["p2"])
            path.moveTo(p1)
            path.lineTo(p2)
            ang = math.atan2(p2.y() - p1.y(), p2.x() - p1.x())
            head = 12 + w * 2
            for off in (2.6, -2.6):
                hx = p2.x() - head * math.cos(ang - off)
                hy = p2.y() - head * math.sin(ang - off)
                path.moveTo(p2)
                path.lineTo(QPointF(hx, hy))
            items.append(self._scene.addPath(path, QPen(c, w)))
        elif t == "rect":
            r = QRectF(*a["r"])
            item = self._scene.addRect(r, QPen(c, w))
            if a.get("f"):
                col = QColor(c)
                col.setAlpha(70)
                item.setBrush(QBrush(col))
            items.append(item)
        elif t == "ellipse":
            r = QRectF(*a["r"])
            item = self._scene.addEllipse(r, QPen(c, w))
            if a.get("f"):
                col = QColor(c)
                col.setAlpha(70)
                item.setBrush(QBrush(col))
            items.append(item)
        elif t == "text":
            item = self._scene.addText(a["s"], self._text_font(a))
            item.setDefaultTextColor(QColor(a["c"]))
            item.setPos(QPointF(*a["p"]))
            item.setTextInteractionFlags(Qt.NoTextInteraction)
            items.append(item)
        elif t == "num":
            p = QPointF(*a["p"])
            rad = 13
            item = self._scene.addEllipse(
                QRectF(p.x() - rad, p.y() - rad, rad * 2, rad * 2),
                QPen(QColor("#ffffff"), 2), QBrush(QColor(a["c"])))
            label = self._scene.addText(str(a["n"]),
                                        QFont(self.font().family(), -1, QFont.Bold))
            label.setFont(self._num_font())
            label.setDefaultTextColor(QColor("#ffffff"))
            br = label.boundingRect()
            label.setPos(p.x() - br.width() / 2, p.y() - br.height() / 2)
            items.extend([item, label])
        elif t in ("blur", "pixel"):
            r = QRect(*[int(v) for v in a["r"]])
            src = self._processed(t)
            r2 = r.intersected(QRect(0, 0, src.width(), src.height()))
            if not r2.isEmpty():
                item = self._scene.addPixmap(QPixmap.fromImage(src.copy(r2)))
                item.setPos(r2.x(), r2.y())
                items.append(item)
        return items

    def _text_font(self, a):
        f = QFont(self.font().family())
        f.setPixelSize(a.get("size", 24))
        return f

    def _num_font(self):
        f = QFont(self.font().family())
        f.setPixelSize(15)
        f.setBold(True)
        return f

    # ---------- select tool ----------
    def _item_bbox(self, a) -> QRectF | None:
        """Axis-aligned bounding box of an annotation (scene coords)."""
        t = a.get("t")
        if t in ("pen", "marker"):
            xs = [p[0] for p in a["pts"]]
            ys = [p[1] for p in a["pts"]]
            if not xs:
                return None
            pad = a.get("w", 4) * 2
            return QRectF(min(xs) - pad, min(ys) - pad,
                          max(xs) - min(xs) + 2 * pad,
                          max(ys) - min(ys) + 2 * pad)
        if t in ("line", "arrow"):
            p1, p2 = QPointF(*a["p1"]), QPointF(*a["p2"])
            return QRectF(p1, p2).normalized().adjusted(
                -8, -8, 8, 8)
        if t in ("rect", "ellipse", "blur", "pixel"):
            r = QRectF(*a["r"])
            return r
        if t == "text":
            size = a.get("size", 24)
            w = max(40.0, len(a["s"]) * size * 0.62)
            return QRectF(a["p"][0], a["p"][1] - size, w, size * 1.5)
        if t == "num":
            return QRectF(a["p"][0] - 16, a["p"][1] - 16, 32, 32)
        return None

    def _hit_item(self, p: QPointF) -> int | None:
        """Topmost annotation under scene point p (select tool)."""
        for i in range(len(self.annos) - 1, -1, -1):
            a = self.annos[i]
            t = a.get("t")
            if t in ("pen", "marker"):
                thresh = max(8, a.get("w", 4) * 2)
                pts = [QPointF(*pt) for pt in a["pts"]]
                for j in range(len(pts)):
                    if (pts[j] - p).manhattanLength() < thresh:
                        return i
                for j in range(1, len(pts)):
                    if self._dist_to_segment(p, pts[j - 1], pts[j]) < thresh:
                        return i
                continue
            if t in ("line", "arrow"):
                if self._dist_to_segment(p, QPointF(*a["p1"]),
                                         QPointF(*a["p2"])) < max(8, a["w"] * 2):
                    return i
                continue
            bb = self._item_bbox(a)
            if bb is not None and bb.contains(p):
                return i
        return None

    @staticmethod
    def _dist_to_segment(p, a, b) -> float:
        import math
        ax, ay = a.x(), a.y()
        bx, by = b.x(), b.y()
        dx, dy = bx - ax, by - ay
        if dx == dy == 0:
            return math.hypot(p.x() - ax, p.y() - ay)
        tt = max(0.0, min(1.0, ((p.x() - ax) * dx + (p.y() - ay) * dy)
                          / (dx * dx + dy * dy)))
        return math.hypot(p.x() - (ax + tt * dx), p.y() - (ay + tt * dy))

    def _move_anno(self, a, dx, dy):
        """Return a copy of annotation `a` shifted by (dx, dy)."""
        import copy as _copy
        out = _copy.deepcopy(a)
        t = out["t"]
        if t in ("pen", "marker"):
            out["pts"] = [(x + dx, y + dy) for x, y in out["pts"]]
        elif t in ("line", "arrow"):
            out["p1"] = (out["p1"][0] + dx, out["p1"][1] + dy)
            out["p2"] = (out["p2"][0] + dx, out["p2"][1] + dy)
        elif t in ("rect", "ellipse", "blur", "pixel"):
            r = out["r"]
            out["r"] = (r[0] + dx, r[1] + dy, r[2], r[3])
        elif t in ("text", "num"):
            out["p"] = (out["p"][0] + dx, out["p"][1] + dy)
        return out

    def _delete_selected(self):
        if self._selected is None or self._selected >= len(self.annos):
            return
        self.push_undo()
        self._dirty = True
        del self.annos[self._selected]
        self._selected = None
        self.rebuild()

    # ---------- interaction ----------
    def _scene_pos(self, e) -> QPointF:
        p = self.mapToScene(e.position().toPoint())
        if self.base is not None:
            p.setX(min(max(0, p.x()), self.base.width() - 1))
            p.setY(min(max(0, p.y()), self.base.height() - 1))
        return p

    def mousePressEvent(self, e):
        if self.base is None:
            super().mousePressEvent(e)
            return
        if e.button() == Qt.RightButton and self.win.tool == "select":
            # right-click deletes the item under the cursor (or selection)
            hit = self._hit_item(self._scene_pos(e))
            target = hit if hit is not None else self._selected
            if target is not None:
                self._selected = target
                self._delete_selected()
            e.accept()
            return
        if e.button() != Qt.LeftButton:
            super().mousePressEvent(e)
            return
        tool = self.win.tool
        p = self._scene_pos(e)
        if self._editing_text is not None:
            self._finalize_text()
            return  # this click just finished text editing — don't start a new one
        if tool in ("pen", "marker"):
            self._drawing = {"t": tool, "pts": [(p.x(), p.y())],
                             "c": self.win.color.name(), "w": self.win.size}
        elif tool in ("line", "arrow", "rect", "ellipse", "blur", "pixel"):
            self._drawing = {"t": tool, "p1": (p.x(), p.y()),
                             "c": self.win.color.name(), "w": self.win.size}
            if tool in ("rect", "ellipse"):
                self._drawing["f"] = getattr(self.win, "fill_shapes", False)
            self._start_pt = p
        elif tool == "text":
            self._start_text(p)
        elif tool == "num":
            n = sum(1 for a in self.annos if a["t"] == "num") + 1
            self._commit({"t": "num", "p": (p.x(), p.y()), "n": n,
                          "c": self.win.color.name()})
        elif tool == "crop":
            self._start_pt = p
            self._crop_dragging = True
            self._cancel_crop_btns()
            self.crop_rect = QRect(p.toPoint(), p.toPoint())
            self.rebuild()
        elif tool == "select":
            hit = self._hit_item(p)
            self._selected = hit
            self._move_start = p if hit is not None else None
            self._move_orig = (copy.deepcopy(self.annos[hit])
                               if hit is not None else None)
            self._moved = False
            self.rebuild()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.win.tool == "select" and self._move_start is not None \
                and self._selected is not None \
                and self._selected < len(self.annos) \
                and e.buttons() & Qt.LeftButton:
            p = self._scene_pos(e)
            dx = p.x() - self._move_start.x()
            dy = p.y() - self._move_start.y()
            if not self._moved and (abs(dx) > 2 or abs(dy) > 2):
                self.push_undo()   # state before the move
                self._moved = True
            if self._moved:
                self.annos[self._selected] = self._move_anno(
                    self._move_orig, dx, dy)
                self._dirty = True
                self.rebuild()
            super().mouseMoveEvent(e)
            return
        if self._drawing and self.base is not None:
            p = self._scene_pos(e)
            t = self._drawing["t"]
            if t in ("pen", "marker"):
                self._drawing["pts"].append((p.x(), p.y()))
                self._draw_preview(self._drawing)
            elif t in ("line", "arrow"):
                self._drawing["p2"] = (p.x(), p.y())
                self._draw_preview(self._drawing)
            elif t in ("rect", "ellipse", "blur", "pixel"):
                r = QRectF(self._start_pt, p).normalized()
                self._drawing["r"] = (r.x(), r.y(), r.width(), r.height())
                self._draw_preview(self._drawing)
            elif t == "crop":
                self.crop_rect = QRect(self._start_pt.toPoint(), p.toPoint()).normalized()
                self.rebuild()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._crop_dragging and e.button() == Qt.LeftButton:
            self._crop_dragging = False
            if self.crop_rect is not None and (
                    self.crop_rect.width() < 8 or self.crop_rect.height() < 8):
                self.crop_rect = None
            self.rebuild()
        if self._drawing and e.button() == Qt.LeftButton:
            d = self._drawing
            self._drawing = None
            self._clear_preview()
            t = d["t"]
            if t in ("pen", "marker"):
                if len(d["pts"]) >= 2:
                    self._commit(d)
            elif t in ("line", "arrow"):
                if "p2" in d and QPointF(*d["p1"]) != QPointF(*d["p2"]):
                    self._commit(d)
            elif t in ("rect", "ellipse"):
                if "r" in d and d["r"][2] >= 4 and d["r"][3] >= 4:
                    self._commit(d)
            elif t in ("blur", "pixel"):
                if "r" in d and d["r"][2] >= 6 and d["r"][3] >= 6:
                    self._commit(d)
        super().mouseReleaseEvent(e)

    def _draw_preview(self, d):
        self._clear_preview()
        for it in self._build_items(d):
            it.setZValue(2)
            it.setOpacity(0.9)
            self._preview.append(it)

    def _clear_preview(self):
        for it in self._preview:
            self._scene.removeItem(it)
        self._preview = []

    def _commit(self, anno: dict):
        self.push_undo()
        self.annos.append(anno)
        self._dirty = True
        self.rebuild()

    # ---------- text editing ----------
    def _start_text(self, p: QPointF):
        a = {"t": "text", "p": (p.x(), p.y()), "s": "",
             "c": self.win.color.name(), "size": max(16, self.win.size * 4)}
        item = self._scene.addText("", self._text_font(a))
        item.setDefaultTextColor(QColor(a["c"]))
        item.setPos(QPointF(*a["p"]))
        item.setTextInteractionFlags(Qt.TextEditorInteraction)
        item.setFocus()
        item.setZValue(2)
        self._editing_text = (item, a)

    def _finalize_text(self):
        if self._editing_text is None:
            return
        item, a = self._editing_text
        txt = item.toPlainText().strip()
        self._editing_text = None
        if txt:
            a["s"] = txt
            self._commit(a)
        else:
            self._scene.removeItem(item)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self._editing_text is not None:
            self._finalize_text()
            return
        if self.win.tool == "select":
            if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
                self._delete_selected()
                e.accept()
                return
            if e.key() == Qt.Key_Escape and self._selected is not None:
                self._selected = None
                self.rebuild()
                e.accept()
                return
        super().keyPressEvent(e)

    # ---------- crop ----------
    def _show_crop_buttons(self):
        if self._crop_btns is not None:
            return
        holder = QWidget(self.viewport())
        lay = QHBoxLayout(holder)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(6)
        apply_b = QToolButton()
        apply_b.setText(tr("editor.crop_apply"))
        apply_b.setStyleSheet(
            f"background:{PALETTES[get_settings().get('theme')]['accent2']};color:#fff;"
            "border-radius:6px;padding:6px 14px;font-weight:600;")
        apply_b.clicked.connect(self.apply_crop)
        cancel_b = QToolButton()
        cancel_b.setText("✕")
        cancel_b.setStyleSheet("color:#ff5c7a;padding:6px 10px;")
        cancel_b.clicked.connect(self.cancel_crop)
        lay.addWidget(apply_b)
        lay.addWidget(cancel_b)
        r = QRectF(self.crop_rect)
        pos = self.mapFromScene(r.bottomLeft())
        holder.adjustSize()
        holder.move(max(0, pos.x()), pos.y() + 6)
        holder.show()
        self._crop_btns = holder

    def apply_crop(self):
        if self.crop_rect is None or self.base is None:
            return
        r = self.crop_rect.intersected(
            QRect(0, 0, self.base.width(), self.base.height()))
        if r.isEmpty():
            return
        self._cancel_crop_btns()
        self._crop_dragging = False
        self.push_undo()
        base = self.base.copy(r)
        dx, dy = -r.x(), -r.y()
        annos = []
        for a in self.annos:
            a = copy.deepcopy(a)
            if "pts" in a:
                a["pts"] = [(x + dx, y + dy) for x, y in a["pts"]]
            if "p1" in a:
                a["p1"] = (a["p1"][0] + dx, a["p1"][1] + dy)
            if "p2" in a:
                a["p2"] = (a["p2"][0] + dx, a["p2"][1] + dy)
            if "p" in a:
                a["p"] = (a["p"][0] + dx, a["p"][1] + dy)
            if "r" in a:
                rx, ry, rw, rh = a["r"]
                a["r"] = (rx + dx, ry + dy, rw, rh)
            annos.append(a)
        self.base, self.annos, self.crop_rect = base, annos, None
        self._dirty = True
        self._invalidate_caches()
        self.rebuild()
        self.fit()

    def cancel_crop(self):
        self.crop_rect = None
        self._crop_dragging = False
        self._cancel_crop_btns()
        self.rebuild()

    def _cancel_crop_btns(self):
        if self._crop_btns is not None:
            self._crop_btns.deleteLater()
            self._crop_btns = None

    # ---------- transforms ----------
    def _map_annos(self, fn_pt, fn_rect=None):
        out = []
        for a in copy.deepcopy(self.annos):
            if "pts" in a:
                a["pts"] = [fn_pt(x, y) for x, y in a["pts"]]
            if "p1" in a:
                a["p1"] = fn_pt(*a["p1"])
            if "p2" in a:
                a["p2"] = fn_pt(*a["p2"])
            if "p" in a:
                a["p"] = fn_pt(*a["p"])
            if "r" in a and fn_rect is not None:
                a["r"] = fn_rect(a["r"])
            out.append(a)
        return out

    def rotate(self, clockwise=True):
        if self.base is None:
            return
        self.push_undo()
        self._dirty = True
        t = QTransform()
        t.rotate(90 if clockwise else -90)
        self.base = self.base.transformed(t, Qt.SmoothTransformation)
        W, H = self.base.width(), self.base.height()
        if clockwise:
            fn = lambda x, y: (H - y, x)
            fn_r = lambda r: (H - r[1] - r[3], r[0], r[3], r[2])
        else:
            fn = lambda x, y: (y, W - x)
            fn_r = lambda r: (r[1], W - r[0] - r[2], r[3], r[2])
        self.annos = self._map_annos(fn, fn_r)
        self._invalidate_caches()
        self.crop_rect = None
        self.rebuild()
        self.fit()

    def flip(self, horizontal=True):
        if self.base is None:
            return
        self.push_undo()
        self._dirty = True
        if horizontal:
            self.base = self.base.mirrored(True, False)
            fn = lambda x, y: (self.base.width() - x, y)
            fn_r = lambda r: (self.base.width() - r[0] - r[2], r[1], r[2], r[3])
        else:
            self.base = self.base.mirrored(False, True)
            fn = lambda x, y: (x, self.base.height() - y)
            fn_r = lambda r: (r[0], self.base.height() - r[1] - r[3], r[2], r[3])
        self.annos = self._map_annos(fn, fn_r)
        self._invalidate_caches()
        self.crop_rect = None
        self.rebuild()

    def scale_image(self, factor: float):
        if self.base is None:
            return
        self.push_undo()
        self._dirty = True
        self.base = self.base.scaled(
            max(1, int(self.base.width() * factor)),
            max(1, int(self.base.height() * factor)),
            Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        self.base = self.base.scaled(self.base.size(), Qt.IgnoreAspectRatio,
                                     Qt.SmoothTransformation)
        fn = lambda x, y: (x * factor, y * factor)
        fn_r = lambda r: (r[0] * factor, r[1] * factor,
                          r[2] * factor, r[3] * factor)
        self.annos = self._map_annos(fn, fn_r)
        self._invalidate_caches()
        self.crop_rect = None
        self.rebuild()
        self.fit()

    def add_border(self, thickness: int, color):
        """Expand the canvas by a uniform border of the given color."""
        if self.base is None or thickness <= 0:
            return
        t = int(thickness)
        img = QImage(self.base.width() + 2 * t, self.base.height() + 2 * t,
                     QImage.Format.Format_ARGB32)
        img.fill(QColor(color))
        p = QPainter(img)
        p.drawImage(t, t, self.base)
        p.end()
        self.push_undo()
        self._dirty = True
        self.base = img
        self.annos = self._map_annos(
            lambda x, y: (x + t, y + t),
            lambda r: (r[0] + t, r[1] + t, r[2], r[3]))
        self._invalidate_caches()
        self.crop_rect = None
        self.rebuild()
        self.fit()

    def append_image(self, img: QImage):
        """Stitch `img` below the current base (overlap auto-detected)."""
        if self.base is None or img is None or img.isNull():
            return False
        from app.utils.stitch import stitch_vertical
        out = stitch_vertical(self.base, img)
        if out is None:
            return False
        self.push_undo()
        self._dirty = True
        self.base = out
        self._invalidate_caches()
        self.crop_rect = None
        self.rebuild()
        self.fit()
        return True

    def _replace_base_np(self, arr, width):
        """Swap the base image for a BGR numpy buffer of the same size
        (annotations keep their coordinates — only pixel data changes)."""
        import cv2
        h = arr.shape[0]
        out = QImage(arr.data, width, h, width * 3,
                     QImage.Format.Format_BGR888).copy()
        self.push_undo()
        self._dirty = True
        self.base = out
        self._invalidate_caches()
        self.rebuild()
        self.fit()

    def auto_enhance(self):
        """CLAHE on luminance + gentle unsharp mask (one-click clarity)."""
        if self.base is None:
            return
        import cv2
        img = self.base.convertToFormat(QImage.Format.Format_BGR888)
        h, w = img.height(), img.width()
        bpl = img.bytesPerLine()
        arr = np.frombuffer(img.constBits(), np.uint8).reshape(h, bpl)
        arr = np.ascontiguousarray(arr[:, : w * 3].reshape(h, w, 3))
        lab = cv2.cvtColor(arr, cv2.COLOR_BGR2LAB)
        lab[:, :, 0] = cv2.createCLAHE(clipLimit=2.0,
                                       tileGridSize=(8, 8)).apply(lab[:, :, 0])
        out = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
        blur = cv2.GaussianBlur(out, (0, 0), 2.0)
        out = cv2.addWeighted(out, 1.35, blur, -0.35, 0)
        self._replace_base_np(out, w)

    def sharpen(self):
        if self.base is None:
            return
        import cv2
        img = self.base.convertToFormat(QImage.Format.Format_BGR888)
        h, w = img.height(), img.width()
        bpl = img.bytesPerLine()
        arr = np.frombuffer(img.constBits(), np.uint8).reshape(h, bpl)
        arr = np.ascontiguousarray(arr[:, : w * 3].reshape(h, w, 3))
        blur = cv2.GaussianBlur(arr, (0, 0), 2.2)
        out = cv2.addWeighted(arr, 1.55, blur, -0.55, 0)
        self._replace_base_np(out, w)

    def grayscale(self):
        if self.base is None:
            return
        import cv2
        img = self.base.convertToFormat(QImage.Format.Format_BGR888)
        h, w = img.height(), img.width()
        bpl = img.bytesPerLine()
        arr = np.frombuffer(img.constBits(), np.uint8).reshape(h, bpl)
        arr = np.ascontiguousarray(arr[:, : w * 3].reshape(h, w, 3))
        out = cv2.cvtColor(cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY),
                           cv2.COLOR_GRAY2BGR)
        self._replace_base_np(out, w)

    # ---------- zoom / export ----------
    def zoom(self, factor: float):
        self.scale(factor, factor)
        self.win.sync_status()

    def fit(self):
        if self.base is None:
            return
        self.resetTransform()
        self.fitInView(self._scene.sceneRect(), Qt.KeepAspectRatio)
        self.win.sync_status()

    def export_image(self) -> QImage | None:
        if self.base is None:
            return None
        self._finalize_text()
        out = QImage(self.base.size(), QImage.Format.Format_ARGB32)
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawImage(0, 0, self.base)
        for a in self.annos:
            c = QColor(a.get("c", "#ff4d5e"))
            w = a.get("w", 4)
            t = a["t"]
            if t in ("pen", "marker"):
                path = QPainterPath()
                pts = a["pts"]
                if pts:
                    path.moveTo(QPointF(*pts[0]))
                    for pt in pts[1:]:
                        path.lineTo(QPointF(*pt))
                pen = QPen(c, w if t == "pen" else w * 3)
                pen.setCapStyle(Qt.RoundCap)
                pen.setJoinStyle(Qt.RoundJoin)
                if t == "marker":
                    cc = QColor(c)
                    cc.setAlpha(95)
                    pen.setColor(cc)
                p.setPen(pen)
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
            elif t == "line":
                p.setPen(QPen(c, w))
                p.drawLine(QPointF(*a["p1"]), QPointF(*a["p2"]))
            elif t == "arrow":
                p.setPen(QPen(c, w))
                p.setBrush(Qt.NoBrush)
                path = QPainterPath()
                p1, p2 = QPointF(*a["p1"]), QPointF(*a["p2"])
                path.moveTo(p1)
                path.lineTo(p2)
                p.drawPath(path)
                ang = math.atan2(p2.y() - p1.y(), p2.x() - p1.x())
                head = 12 + w * 2
                poly = [p2]
                for off in (2.6, -2.6):
                    poly.append(QPointF(p2.x() - head * math.cos(ang - off),
                                        p2.y() - head * math.sin(ang - off)))
                p.setBrush(QBrush(c))
                p.setPen(Qt.NoPen)
                p.drawPolygon(poly)
            elif t == "rect":
                r = QRectF(*a["r"])
                if a.get("f"):
                    cc = QColor(c)
                    cc.setAlpha(70)
                    p.fillRect(r, cc)
                p.setPen(QPen(c, w))
                p.setBrush(Qt.NoBrush)
                p.drawRect(r)
            elif t == "ellipse":
                r = QRectF(*a["r"])
                if a.get("f"):
                    cc = QColor(c)
                    cc.setAlpha(70)
                    p.setBrush(QBrush(cc))
                else:
                    p.setBrush(Qt.NoBrush)
                p.setPen(QPen(c, w))
                p.drawEllipse(r)
            elif t == "text":
                p.setFont(self._text_font(a))
                p.setPen(QPen(QColor(a["c"])))
                p.drawText(QPointF(*a["p"]), a["s"])
            elif t == "num":
                pnt = QPointF(*a["p"])
                p.setPen(QPen(QColor("#ffffff"), 2))
                p.setBrush(QBrush(QColor(a["c"])))
                p.drawEllipse(pnt, 13, 13)
                p.setFont(self._num_font())
                p.setPen(QPen(QColor("#ffffff")))
                p.drawText(QRectF(pnt.x() - 13, pnt.y() - 13, 26, 26),
                           Qt.AlignCenter, str(a["n"]))
            elif t in ("blur", "pixel"):
                src = self._processed(t)
                r = QRect(*[int(v) for v in a["r"]])
                r = r.intersected(QRect(0, 0, src.width(), src.height()))
                if not r.isEmpty():
                    p.drawImage(r.topLeft(), src.copy(r))
        p.end()
        return out

    # ---------- misc ----------
    def refresh_theme(self):
        self.setBackgroundBrush(QBrush(
            QColor(PALETTES[get_settings().get("theme")]["panel"])))
        self._invalidate_caches()
        self.rebuild()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            f = 1.25 if e.angleDelta().y() > 0 else 0.8
            self.zoom(f)
        else:
            super().wheelEvent(e)


class EditorWindow(QMainWindow):
    saved = Signal(str)

    def __init__(self, image: QImage = None, title=f"{APP_NAME} — Editor"):
        super().__init__()
        self.setWindowTitle(title)
        self.resize(1100, 720)
        self.setWindowIcon(icon("md.edit"))
        self.tool = "pen"
        self.color = QColor("#ff4d5e")
        self.size = 4

        self.canvas = Canvas(self)
        self.setCentralWidget(self.canvas)
        self._build_toolbar()
        self._build_side_tools()
        self._shortcuts()
        if image is not None:
            self.canvas.set_base(image)
        self.sync_status()

    # ---------- toolbars ----------
    def _build_toolbar(self):
        tb = QToolBar("Actions")
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)
        self.undo_btn = self._act(tb, "md.undo", tr("editor.undo"),
                                  self.canvas.undo)
        self.redo_btn = self._act(tb, "md.redo", tr("editor.redo"),
                                  self.canvas.redo)
        tb.addSeparator()
        self._act(tb, "md.rotate_left", tr("editor.rotate_l"),
                  lambda: self.canvas.rotate(False))
        self._act(tb, "md.rotate_right", tr("editor.rotate_r"),
                  lambda: self.canvas.rotate(True))
        self._act(tb, "md.flip", tr("editor.flip_h"), lambda: self.canvas.flip(True))
        self._act(tb, "md.flip", tr("editor.flip_v"), lambda: self.canvas.flip(False))
        self._act(tb, "md.aspect_ratio", tr("editor.resize"), self._resize_dialog)
        self._act(tb, "md.photo_library", tr("editor.append_image"),
                  self._append_image)
        self._act(tb, "md.grid_on", tr("editor.border"), self._add_border)
        self._act(tb, "md.auto_fix", tr("editor.enhance"), self.canvas.auto_enhance)
        self._act(tb, "md.auto_fix", tr("editor.sharpen"), self.canvas.sharpen)
        self._act(tb, "md.gray", tr("editor.gray"), self.canvas.grayscale)
        self._act(tb, "md.pdf", tr("editor.pdf"), self._export_pdf)
        self._act(tb, "md.share", tr("editor.share"), self._share_image)
        tb.addSeparator()
        self._act(tb, "md.zoom_out", tr("editor.zoom_out"),
                  lambda: self.canvas.zoom(0.8))
        self._act(tb, "md.fullscreen", tr("editor.fit"), self.canvas.fit)
        self._act(tb, "md.zoom_in", tr("editor.zoom_in"),
                  lambda: self.canvas.zoom(1.25))
        tb.addSeparator()
        self._act(tb, "md.content_copy", tr("editor.copy"), self.copy_image)
        self._act(tb, "md.save", tr("editor.save"), self.save_image)
        self._act(tb, "md.save", tr("editor.save_as"), self.save_image_as)
        self._act(tb, "md.pin", tr("editor.pin"), self.pin_image)
        self._act(tb, "md.content_paste", tr("editor.paste"), self.paste_image)
        self._act(tb, "md.text_recognition", tr("editor.ocr"), self.run_ocr)
        self._act(tb, "md.printer", tr("editor.print"), self.print_image)

        # color swatches in a widget row at right of toolbar
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        for hexc in PRESET_COLORS:
            b = QToolButton()
            b.setFixedSize(24, 24)
            b.setStyleSheet(
                f"background:{hexc};border-radius:12px;border:2px solid #2a2f42;")
            b.setToolTip(hexc)
            b.clicked.connect(lambda _=False, h=hexc: self.set_color(hexc=h))
            tb.addWidget(b)
        custom = QToolButton()
        custom.setText("🎨")
        custom.setToolTip(tr("editor.custom_color"))
        custom.clicked.connect(self._pick_color)
        tb.addWidget(custom)
        self.size_slider = QSlider(Qt.Horizontal)
        self.size_slider.setRange(2, 24)
        self.size_slider.setValue(4)
        self.size_slider.setFixedWidth(120)
        self.size_slider.setToolTip(tr("editor.size_tip"))
        self.size_slider.valueChanged.connect(
            lambda v: setattr(self, "size", v))
        tb.addWidget(self.size_slider)
        filled = QToolButton()
        filled.setText(tr("editor.fill"))
        filled.setCheckable(True)
        filled.setToolTip(tr("editor.fill_tip"))
        filled.toggled.connect(lambda v: setattr(self, "fill_shapes", v))
        self.fill_shapes = False
        tb.addWidget(filled)

    def _build_side_tools(self):
        tb = QToolBar("Tools")
        tb.setMovable(False)
        tb.setIconSize(QSize(20, 20))
        self.addToolBar(Qt.LeftToolBarArea, tb)
        self._tool_actions = {}
        for key, ico, tip_key in TOOLS:
            a = QAction(icon(ico), tr(f"tool.{key}"), self)
            a.setToolTip(tr(tip_key))
            a.setCheckable(True)
            a.triggered.connect(lambda _=False, k=key: self.set_tool(k))
            tb.addAction(a)
            self._tool_actions[key] = a
        self._tool_actions["pen"].setChecked(True)

    def _act(self, tb, ico, tip, fn):
        a = QAction(icon(ico), tip.split("(")[0].strip(), self)
        a.setToolTip(tip)
        a.triggered.connect(fn)
        tb.addAction(a)
        return a

    def _shortcuts(self):
        for seq, fn in [("Ctrl+Z", self.canvas.undo), ("Ctrl+Y", self.canvas.redo),
                        ("Ctrl+Shift+Z", self.canvas.redo),
                        ("Ctrl+S", self.save_image),
                        ("Ctrl+Shift+C", self.copy_image),
                        ("Ctrl+=", lambda: self.canvas.zoom(1.25)),
                        ("Ctrl+-", lambda: self.canvas.zoom(0.8)),
                        ("Ctrl+0", self.canvas.fit)]:
            a = QAction(self)
            a.setShortcut(QKeySequence(seq))
            a.triggered.connect(fn)
            self.addAction(a)

    # ---------- state ----------
    def set_tool(self, key):
        self.tool = key
        for k, a in self._tool_actions.items():
            a.setChecked(k == key)
        self.canvas.setCursor(Qt.ArrowCursor if key == "select"
                              else Qt.CrossCursor)
        if key != "select" and self.canvas._selected is not None:
            self.canvas._selected = None
            self.canvas.rebuild()
        self.sync_status()

    def set_color(self, hexc):
        self.color = QColor(hexc)

    def _pick_color(self):
        col = QColorDialog.getColor(self.color, self, "Pick color")
        if col.isValid():
            self.color = col

    def _resize_dialog(self):
        if self.canvas.base is None:
            return
        w, h = self.canvas.base.width(), self.canvas.base.height()
        pct, ok = QInputDialog.getInt(
            self, tr("editor.resize_title"),
            trf("editor.resize_q", w=w, h=h), 100, 10, 400)
        if ok and pct != 100:
            self.canvas.scale_image(pct / 100.0)

    def _append_image(self):
        if self.canvas.base is None:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, tr("editor.append_pick"), str(paths.screenshots_dir()),
            "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not path:
            return
        img = QImage(path)
        if img.isNull():
            QMessageBox.warning(self, APP_NAME, tr("editor.append_fail"))
            return
        if not self.canvas.append_image(img):
            QMessageBox.warning(self, APP_NAME, tr("editor.append_fail"))
        else:
            self.sync_status()

    def _add_border(self):
        if self.canvas.base is None:
            return
        t, ok = QInputDialog.getInt(
            self, tr("editor.border_title"), tr("editor.border_q"),
            20, 2, 300)
        if ok:
            self.canvas.add_border(t, self.color)
            self.sync_status()

    def _export_pdf(self):
        img = self.canvas.export_image()
        if img is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, tr("editor.pdf"), str(paths.exports_dir()
                                        / f"Snap_{timestamp_str()}.pdf"),
            "PDF (*.pdf)")
        if not path:
            return
        from app.utils.pdf import image_to_pdf
        if image_to_pdf(img, path):
            self.statusBar().showMessage(
                trf("editor.saved", name=Path(path).name), 5000)
        else:
            QMessageBox.warning(self, APP_NAME, tr("editor.pdf_fail"))

    def _share_image(self):
        img = self.canvas.export_image()
        if img is None:
            return
        # share needs a real file — stage the export in the tmp dir
        tmp_png = paths.tmp_dir() / f"share_{timestamp_str()}.png"
        img.save(str(tmp_png), "PNG")
        self.statusBar().showMessage(tr("share.uploading"))
        from app.utils.share import share_file_async

        def done(url, err):
            tmp_png.unlink(missing_ok=True)
            QTimer.singleShot(0, lambda: self._share_done(url, err))
        share_file_async(str(tmp_png), done)

    def _share_done(self, url, err):
        if url:
            copy_text_to_clipboard(url)
            self.statusBar().showMessage(trf("share.link_copied", url=url),
                                         15000)
        else:
            QMessageBox.warning(self, APP_NAME,
                            trf("share.failed", err=err))

    def sync_status(self):
        if self.canvas.base is None:
            self.statusBar().showMessage(tr("editor.no_image"))
            return
        z = self.canvas.transform().m11() * 100
        hint = next((tr(tip_key) for k, _i, tip_key in TOOLS
                     if k == self.tool), "")
        self.statusBar().showMessage(
            f"{self.canvas.base.width()} × {self.canvas.base.height()}   |   "
            f"Zoom {z:.0f}%   |   {hint}")

    # ---------- output ----------
    def copy_image(self):
        img = self.canvas.export_image()
        if img is not None and copy_pixmap_to_clipboard(img):
            self.statusBar().showMessage(tr("editor.copied"), 3000)

    def pin_image(self):
        img = self.canvas.export_image()
        if img is None:
            return
        from app.ui.pin_window import PinWindow
        pin = PinWindow(img)
        pin.show()

    def paste_image(self):
        from PySide6.QtWidgets import QApplication
        cb = QApplication.clipboard()
        img = cb.image()
        if img is None or img.isNull():
            self.statusBar().showMessage(tr("editor.no_image"), 3000)
            return
        w = EditorWindow(img)
        w.saved.connect(self.saved)
        w.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        w.showMaximized()

    # ---------- OCR ----------
    def run_ocr(self):
        from app.core import ocr
        if not ocr.available():
            QMessageBox.information(self, APP_NAME, tr("editor.ocr_unavailable"))
            return
        img = self.canvas.export_image()
        if img is None:
            return
        lang = get_settings().get("ocr_lang", "eng")
        self.statusBar().showMessage(tr("editor.ocr_running"))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        runner = _OcrRunner(img, lang)
        runner.done.connect(self._ocr_done)
        threading.Thread(target=runner.run, daemon=True).start()

    def _ocr_done(self, text):
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage("", 0)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"{APP_NAME} — {tr('editor.ocr_title')}")
        dlg.resize(560, 480)
        v = QVBoxLayout(dlg)
        edit = QPlainTextEdit()
        edit.setReadOnly(True)
        edit.setPlainText(text)
        v.addWidget(edit, 2)
        translated = QPlainTextEdit()
        translated.setReadOnly(True)
        translated.setPlaceholderText(tr("editor.translated_hint"))
        translated.hide()
        v.addWidget(translated, 2)
        row = QHBoxLayout()
        lang_combo = QComboBox()
        lang_combo.addItem(tr("translate.to_ar"), "ar")
        lang_combo.addItem(tr("translate.to_en"), "en")
        row.addWidget(lang_combo)
        tr_b = QPushButton(icon("md.translate"), tr("editor.translate"))
        tr_b.setProperty("variant", "primary")
        row.addWidget(tr_b)
        copy_b = QPushButton(tr("gallery.copy_image"))
        copy_b.clicked.connect(lambda: copy_text_to_clipboard(
            translated.toPlainText() if translated.isVisible() else text))
        close_b = QPushButton("OK")
        close_b.setProperty("variant", "primary")
        close_b.clicked.connect(dlg.accept)
        row.addWidget(copy_b)
        row.addWidget(close_b)
        v.addLayout(row)

        def do_translate():
            tr_b.setEnabled(False)
            tr_b.setText(tr("translate.translating"))
            target = lang_combo.currentData()

            def work():
                from app.utils.translate import translate_text
                out, err = translate_text(text, target=target)
                QTimer.singleShot(0, lambda: _tr_done(out, err))
            threading.Thread(target=work, daemon=True).start()

        def _tr_done(out, err):
            tr_b.setEnabled(True)
            tr_b.setText(tr("editor.translate"))
            if out:
                translated.setPlainText(out)
                translated.show()
            else:
                QMessageBox.warning(dlg, APP_NAME,
                                trf("translate.failed", err=err))

        tr_b.clicked.connect(do_translate)
        dlg.exec()

    # ---------- print ----------
    def print_image(self):
        img = self.canvas.export_image()
        if img is None:
            return
        try:
            from PySide6.QtPrintSupport import QPrinter, QPrintDialog
        except Exception:
            QMessageBox.warning(self, APP_NAME, tr("editor.print_fail"))
            return
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        dlg = QPrintDialog(printer, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        painter = QPainter()
        if not painter.begin(printer):
            QMessageBox.warning(self, APP_NAME, tr("editor.print_fail"))
            return
        pm = QPixmap.fromImage(img)
        area = painter.viewport()
        scaled = pm.scaled(area.size(), Qt.KeepAspectRatio,
                           Qt.SmoothTransformation)
        x = (area.width() - scaled.width()) // 2
        y = (area.height() - scaled.height()) // 2
        painter.drawPixmap(x, y, scaled)
        painter.end()

    def _suggest_path(self):
        fmt = get_settings().get("img_format", "png")
        return paths.screenshots_dir() / f"Snap_{timestamp_str()}.{fmt}"

    def save_image(self):
        img = self.canvas.export_image()
        if img is None:
            return False
        path = self._suggest_path()
        fmt = get_settings().get("img_format", "png")
        ok = img.save(str(path), fmt.upper(),
                      get_settings().get("jpg_quality", 92))
        if ok:
            self.canvas._dirty = False
            self.canvas._undo.clear()
            self.canvas._redo.clear()
            self.setWindowTitle(f"{APP_NAME} — {tr('editor.title')} — {path.name}")
            self.statusBar().showMessage(
                trf("editor.saved", name=path.name), 4000)
            self.saved.emit(str(path))
        else:
            QMessageBox.warning(self, APP_NAME, tr("editor.save_fail"))
        return ok

    def save_image_as(self):
        img = self.canvas.export_image()
        if img is None:
            return False
        suggested = str(self._suggest_path())
        path, _ = QFileDialog.getSaveFileName(
            self, "Save image as", suggested,
            "PNG (*.png);;JPEG (*.jpg);;WebP (*.webp);;BMP (*.bmp)")
        if not path:
            return False
        fmt = path.rsplit(".", 1)[-1].upper()
        q = get_settings().get("jpg_quality", 92)
        if img.save(path, None if fmt in ("PNG", "BMP") else fmt, q):
            self.canvas._dirty = False
            self.canvas._undo.clear()
            self.canvas._redo.clear()
            self.setWindowTitle(f"{APP_NAME} — {tr('editor.title')} — {Path(path).name}")
            self.statusBar().showMessage(
                trf("editor.saved", name=Path(path).name), 4000)
            self.saved.emit(path)
        else:
            QMessageBox.warning(self, APP_NAME, tr("editor.save_fail"))
        return True

    def closeEvent(self, e):
        if self.canvas.is_dirty():
            box = QMessageBox(self)
            box.setWindowTitle(APP_NAME)
            box.setText(tr("editor.close_q"))
            save = box.addButton(QMessageBox.StandardButton.Save)
            discard = box.addButton(QMessageBox.StandardButton.Discard)
            cancel = box.addButton(QMessageBox.StandardButton.Cancel)
            box.exec()
            clicked = box.clickedButton()
            if clicked == cancel:
                e.ignore()
                return
            if clicked == save:
                if not self.save_image():
                    e.ignore()
                    return
        e.accept()
