"""Video editor: trim, crop, speed, GIF export, convert, compress,
frame extraction — powered by ffmpeg (bundled via imageio-ffmpeg)."""
import threading
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import Qt, QRect, QTimer, Signal, QObject
from PySide6.QtGui import (QImage, QPixmap, QPainter, QColor, QPen, QFont,
                           QFontMetricsF)
from PySide6.QtWidgets import (QMainWindow, QWidget, QLabel, QVBoxLayout,
                               QHBoxLayout, QSlider, QPushButton, QComboBox,
                               QSpinBox, QDoubleSpinBox, QFrame, QMessageBox,
                               QLineEdit,
                               QProgressBar, QFileDialog, QApplication)

from app import APP_NAME
from app.i18n import tr, trf
from app.utils import paths
from app.utils.tools import (run_ffmpeg, format_duration, format_size,
                             video_info, copy_pixmap_to_clipboard, open_path)
from app.utils.settings import get_settings
from app.ui.theme import icon, PALETTES


class OpRunner(QObject):
    progress = Signal(float)
    done = Signal(bool, str, str)   # ok, output_path, err

    def __init__(self, args, out_path, total):
        super().__init__()
        self.args = args
        self.out_path = out_path
        self.total = total

    def run(self):
        ok, err = run_ffmpeg(self.args, on_progress=self.progress.emit,
                             total_duration=self.total or None)
        self.done.emit(ok, str(self.out_path), err)


class PreviewWidget(QWidget):
    cropSelected = Signal(QRect)

    def __init__(self):
        super().__init__()
        self.img: QImage | None = None
        self.crop: QRect | None = None
        self.crop_mode = False
        self._fit = QRect()
        self._scale = 1.0
        self._drag = None
        self.setMinimumHeight(380)
        self.setMouseTracking(True)

    def set_image(self, img):
        self.img = img
        self.update()

    def _compute_fit(self):
        if self.img is None:
            return QRect()
        aw = self.width() - 16
        ah = self.height() - 16
        s = min(aw / self.img.width(), ah / self.img.height(), 1.0)
        w = int(self.img.width() * s)
        h = int(self.img.height() * s)
        return QRect((self.width() - w) // 2, (self.height() - h) // 2, w, h)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(PALETTES[get_settings().get("theme")]["panel"]))
        if self.img is None:
            p.setPen(QColor(PALETTES[get_settings().get("theme")]["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter, tr("vedit.no_video"))
            p.end()
            return
        self._fit = self._compute_fit()
        self._scale = self._fit.width() / max(1, self.img.width())
        p.drawImage(self._fit, self.img,
                    QRect(0, 0, self.img.width(), self.img.height()))
        if self.crop:
            r = QRect(int(self._fit.x() + self.crop.x() * self._scale),
                      int(self._fit.y() + self.crop.y() * self._scale),
                      int(self.crop.width() * self._scale),
                      int(self.crop.height() * self._scale))
            p.setPen(QPen(QColor("#22c3ae"), 2, Qt.DashLine))
            p.drawRect(r)
        p.setPen(QColor(PALETTES[get_settings().get("theme")]["muted"]))
        p.end()

    def _to_img(self, pos) -> QRect:
        if self.img is None:
            return QRect()
        x = int((pos.x() - self._fit.x()) / max(self._scale, 1e-6))
        y = int((pos.y() - self._fit.y()) / max(self._scale, 1e-6))
        x = min(max(0, x), self.img.width() - 1)
        y = min(max(0, y), self.img.height() - 1)
        return QRect(x, y, 1, 1)

    def mousePressEvent(self, e):
        if self.crop_mode and e.button() == Qt.LeftButton:
            self._drag = self._to_img(e.position().toPoint())
            self.crop = self._drag
            self.update()

    def mouseMoveEvent(self, e):
        if self.crop_mode and self._drag is not None:
            p = self._to_img(e.position().toPoint())
            self.crop = QRect(self._drag.topLeft(), p).normalized()
            self.update()

    def mouseReleaseEvent(self, e):
        if self.crop_mode and self._drag is not None:
            self.crop_mode = False
            self.setCursor(Qt.ArrowCursor)
            if self.crop and self.crop.width() >= 8 and self.crop.height() >= 8:
                self.cropSelected.emit(self.crop)
            self._drag = None
            self.update()


class VideoEditorWindow(QMainWindow):
    saved = Signal(str)

    def __init__(self, path: str = None):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — {tr('vedit.title')}")
        self.resize(1150, 720)
        self.setWindowIcon(icon("md.videocam"))
        self.path: str | None = None
        self.meta = None           # fps, w, h, frames, duration
        self.cap = None
        self._runner = None
        self._op_thread = None

        root = QWidget()
        lay = QHBoxLayout(root)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(14)
        self.setCentralWidget(root)

        # left: preview + controls
        left = QVBoxLayout()
        self.preview = PreviewWidget()
        left.addWidget(self.preview, 1)
        nav = QHBoxLayout()
        self.prev_btn = QPushButton("◀")
        self.next_btn = QPushButton("▶")
        self.play_btn = QPushButton("Play")
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 0)
        self.time_label = QLabel("0:00 / 0:00")
        nav.addWidget(self.prev_btn)
        nav.addWidget(self.play_btn)
        nav.addWidget(self.next_btn)
        nav.addWidget(self.slider, 1)
        nav.addWidget(self.time_label)
        left.addLayout(nav)
        self.crop_btn = QPushButton(tr("vedit.select_crop"))
        self.crop_btn.setCheckable(True)
        left.addWidget(self.crop_btn)
        self.crop_apply_btn = QPushButton(trf("vedit.apply_crop", w="–", h="–"))
        self.crop_apply_btn.setEnabled(False)
        left.addWidget(self.crop_apply_btn)
        lay.addLayout(left, 1)

        # right: actions panel
        right = QVBoxLayout()
        right.setSpacing(10)
        info = QLabel(tr("vedit.no_file"))
        info.setObjectName("muted")
        info.setWordWrap(True)
        self.info_label = info
        right.addWidget(info)

        def card(title):
            f = QFrame()
            f.setObjectName("card")
            v = QVBoxLayout(f)
            v.setContentsMargins(12, 10, 12, 10)
            v.setSpacing(8)
            t = QLabel(title)
            t.setObjectName("cardTitle")
            v.addWidget(t)
            right.addWidget(f)
            return v

        v = card(tr("vedit.trim"))
        row = QHBoxLayout()
        self.in_spin = QDoubleSpinBox()
        self.in_spin.setDecimals(2)
        self.in_spin.setSuffix(" s")
        self.out_spin = QDoubleSpinBox()
        self.out_spin.setDecimals(2)
        self.out_spin.setSuffix(" s")
        set_in = QPushButton(tr("vedit.set_in"))
        set_out = QPushButton(tr("vedit.set_out"))
        set_in.clicked.connect(lambda: self.in_spin.setValue(self._cur_time()))
        set_out.clicked.connect(lambda: self.out_spin.setValue(self._cur_time()))
        for wdg in (self.in_spin, set_in, self.out_spin, set_out):
            row.addWidget(wdg)
        v.addLayout(row)
        self.trim_btn = QPushButton(tr("vedit.apply_trim"))
        self.trim_btn.setProperty("variant", "primary")
        v.addWidget(self.trim_btn)

        v = card(tr("vedit.speed"))
        self.speed_combo = QComboBox()
        self.speed_combo.addItems(["0.5x", "0.75x", "1.25x", "1.5x", "2x"])
        self.speed_apply = QPushButton(tr("vedit.apply_speed"))
        v.addWidget(self.speed_combo)
        v.addWidget(self.speed_apply)

        v = card(tr("vedit.rotate"))
        rot_row = QHBoxLayout()
        self.rotate_combo = QComboBox()
        self.rotate_combo.addItems(["90° CW", "90° CCW", "180°"])
        rot_row.addWidget(self.rotate_combo, 1)
        self.rotate_apply = QPushButton(tr("vedit.apply_rotate"))
        rot_row.addWidget(self.rotate_apply)
        v.addLayout(rot_row)

        v = card(tr("vedit.export"))
        g = QHBoxLayout()
        g.addWidget(QLabel(tr("vedit.gif_fps")))
        self.gif_fps = QSpinBox()
        self.gif_fps.setRange(5, 25)
        self.gif_fps.setValue(12)
        g.addWidget(self.gif_fps)
        g.addWidget(QLabel(tr("vedit.width")))
        self.gif_w = QSpinBox()
        self.gif_w.setRange(160, 1280)
        self.gif_w.setValue(480)
        g.addWidget(self.gif_w)
        v.addLayout(g)
        self.gif_btn = QPushButton(tr("vedit.export_gif"))
        v.addWidget(self.gif_btn)
        self.mute_btn = QPushButton(tr("vedit.mute"))
        v.addWidget(self.mute_btn)
        conv_row = QHBoxLayout()
        self.conv_combo = QComboBox()
        self.conv_combo.addItems(["mp4", "mkv", "webm"])
        conv_row.addWidget(self.conv_combo, 1)
        self.conv_btn = QPushButton(tr("vedit.convert"))
        conv_row.addWidget(self.conv_btn)
        v.addLayout(conv_row)
        comp_row = QHBoxLayout()
        comp_row.addWidget(QLabel(tr("vedit.quality")))
        self.crf_slider = QSlider(Qt.Horizontal)
        self.crf_slider.setRange(16, 34)
        self.crf_slider.setValue(23)
        comp_row.addWidget(self.crf_slider, 1)
        self.comp_btn = QPushButton(tr("vedit.compress"))
        comp_row.addWidget(self.comp_btn)
        v.addLayout(comp_row)

        v = card(tr("vedit.frames"))
        fr = QHBoxLayout()
        self.frame_btn = QPushButton(tr("vedit.extract_frame"))
        self.frame_copy_btn = QPushButton(tr("vedit.copy_frame"))
        fr.addWidget(self.frame_btn)
        fr.addWidget(self.frame_copy_btn)
        v.addLayout(fr)

        v = card(tr("vedit.annotate"))
        self.anno_text = QLineEdit()
        self.anno_text.setPlaceholderText(tr("vedit.anno_hint"))
        v.addWidget(self.anno_text)
        ar = QHBoxLayout()
        ar.addWidget(QLabel(tr("vedit.anno_pos")))
        self.anno_pos = QComboBox()
        for label, data in ((tr("wm.br"), "br"), (tr("wm.bl"), "bl"),
                            (tr("wm.tr"), "tr"), (tr("wm.tl"), "tl"),
                            (tr("vedit.anno_center"), "center")):
            self.anno_pos.addItem(label, data)
        ar.addWidget(self.anno_pos, 1)
        v.addLayout(ar)
        ar2 = QHBoxLayout()
        ar2.addWidget(QLabel(tr("vedit.anno_from")))
        self.anno_t0 = QDoubleSpinBox()
        self.anno_t0.setDecimals(1)
        self.anno_t0.setSuffix(" s")
        ar2.addWidget(self.anno_t0)
        ar2.addWidget(QLabel(tr("vedit.anno_to")))
        self.anno_t1 = QDoubleSpinBox()
        self.anno_t1.setDecimals(1)
        self.anno_t1.setSuffix(" s")
        ar2.addWidget(self.anno_t1)
        v.addLayout(ar2)
        ar3 = QHBoxLayout()
        self.anno_apply = QPushButton(tr("vedit.anno_apply"))
        self.anno_apply.setProperty("variant", "primary")
        ar3.addWidget(self.anno_apply, 1)
        self.anno_img_btn = QPushButton(tr("vedit.anno_img"))
        ar3.addWidget(self.anno_img_btn)
        v.addLayout(ar3)
        self.anno_apply.clicked.connect(
            lambda: self.do_annotate(text=self.anno_text.text().strip()))
        self.anno_img_btn.clicked.connect(self._pick_anno_img)

        self.open_folder_btn = QPushButton(tr("vedit.open_exports"))
        self.open_folder_btn.setProperty("variant", "ghost")
        right.addWidget(self.open_folder_btn)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        right.addWidget(self.progress)
        right.addStretch(1)
        panel = QWidget()
        panel.setLayout(right)
        panel.setFixedWidth(320)
        lay.addWidget(panel)

        # wiring
        self.slider.valueChanged.connect(self._on_slide)
        self.prev_btn.clicked.connect(lambda: self.slider.setValue(self.slider.value() - 1))
        self.next_btn.clicked.connect(lambda: self.slider.setValue(self.slider.value() + 1))
        self.play_btn.clicked.connect(self._toggle_play)
        self.crop_btn.toggled.connect(self._toggle_crop_mode)
        self.crop_apply_btn.clicked.connect(self.do_crop)
        self.preview.cropSelected.connect(self._crop_chosen)
        self.trim_btn.clicked.connect(self.do_trim)
        self.speed_apply.clicked.connect(self.do_speed)
        self.rotate_apply.clicked.connect(self.do_rotate)
        self.gif_btn.clicked.connect(self.do_gif)
        self.mute_btn.clicked.connect(self.do_mute)
        self.conv_btn.clicked.connect(self.do_convert)
        self.comp_btn.clicked.connect(self.do_compress)
        self.frame_btn.clicked.connect(self.extract_frame)
        self.frame_copy_btn.clicked.connect(self.copy_frame)
        self.open_folder_btn.clicked.connect(
            lambda: open_path(paths.exports_dir()))

        self._play_timer = QTimer(self)
        self._play_timer.timeout.connect(self._play_step)
        self._slider_debounce = QTimer(self)
        self._slider_debounce.setSingleShot(True)
        self._slider_debounce.timeout.connect(self._refresh_frame)
        if path:
            self.load(path)

    # ---------- loading ----------
    def load(self, path: str):
        info = video_info(path)
        if not info:
            QMessageBox.warning(self, APP_NAME, trf("vedit.open_failed", path=path))
            return
        self.path = str(path)
        self.meta = info
        fps, w, h, n, dur = info
        self.slider.setRange(0, max(0, n - 1))
        self.slider.setValue(0)
        self.in_spin.setValue(0.0)
        self.out_spin.setValue(dur)
        self.anno_t0.setRange(0, dur)
        self.anno_t1.setRange(0, dur)
        self.anno_t1.setValue(dur)
        import os
        self.info_label.setText(
            f"{Path(path).name}\n{w}×{h} · {fps:.0f} fps · {format_duration(dur)}"
            f" · {format_size(os.path.getsize(path))}")
        self._refresh_frame()

    def _cur_time(self):
        if not self.meta:
            return 0.0
        return self.slider.value() / max(self.meta[0], 1e-6)

    def _on_slide(self, v):
        self.time_label.setText(
            f"{format_duration(self._cur_time())} / "
            f"{format_duration(self.meta[4] if self.meta else 0)}")
        self._slider_debounce.start(60)

    def _refresh_frame(self):
        if not self.cap and self.path:
            self.cap = cv2.VideoCapture(self.path)
        if self.cap is None:
            return
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.slider.value())
        ok, frame = self.cap.read()
        if ok:
            img = QImage(frame.data, frame.shape[1], frame.shape[0],
                         frame.shape[1] * 3, QImage.Format.Format_BGR888).copy()
            self.preview.set_image(img)

    def _toggle_play(self):
        if self._play_timer.isActive():
            self._play_timer.stop()
            self.play_btn.setText("Play")
        else:
            self._play_timer.start(int(1000 / max(self.meta[0], 1) if self.meta else 33))
            self.play_btn.setText("Pause")

    def _play_step(self):
        if not self.meta:
            return
        v = self.slider.value() + 1
        if v > self.slider.maximum():
            v = 0
        self.slider.setValue(v)

    def _toggle_crop_mode(self, on):
        self.preview.crop_mode = on
        if on:
            self.preview.setCursor(Qt.CrossCursor)
            self.crop_btn.setText(tr("vedit.drag_hint"))
        else:
            self.preview.setCursor(Qt.ArrowCursor)
            self.crop_btn.setText(tr("vedit.select_crop"))

    # ---------- ffmpeg operations ----------
    def _start_op(self, name, args, out_path, total):
        if self._runner is not None:
            return
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        self._set_busy(True, name)
        self._runner = OpRunner(args, out_path, total)
        self._runner.progress.connect(self.progress.setValue)
        self._runner.done.connect(self._op_done)
        self._op_thread = threading.Thread(target=self._runner.run, daemon=True)
        self._op_thread.start()

    def _crop_chosen(self, r):
        self.crop_apply_btn.setEnabled(True)
        self.crop_apply_btn.setText(trf("vedit.apply_crop", w=r.width(), h=r.height()))

    def _set_busy(self, busy, name=""):
        for b in (self.trim_btn, self.speed_apply, self.gif_btn, self.conv_btn,
                  self.comp_btn, self.frame_btn, self.frame_copy_btn,
                  self.mute_btn, self.rotate_apply, self.anno_apply,
                  self.anno_img_btn):
            b.setEnabled(not busy)
        self.crop_apply_btn.setEnabled(
            not busy and self.preview.crop is not None
            and self.preview.crop.width() >= 8
            and self.preview.crop.height() >= 8)
        self.progress.setVisible(busy)
        self.progress.setValue(0)
        if busy:
            self.setWindowTitle(trf("vedit.busy", app=APP_NAME, op=name))

    def _op_done(self, ok, out, err):
        self._runner = None
        self._op_thread = None
        self._set_busy(False)
        self.setWindowTitle(f"{APP_NAME} — {tr('vedit.title')}")
        if ok:
            self.statusBar().showMessage(trf("vedit.done", path=out), 6000)
            self.saved.emit(out)
        else:
            QMessageBox.warning(self, APP_NAME, trf("vedit.op_failed", err=err[-800:]))

    def _base_args(self, src):
        return [src]

    # ---------- annotation (text/image stamp overlay) ----------
    def _stamp_png(self, text: str):
        """Render annotation text to a transparent PNG via Qt (proper
        Arabic/RTL shaping — ffmpeg's drawtext cannot shape Arabic)."""
        import time as _time
        w = self.meta[1]
        px = max(24, int(w * 0.055))
        f = QFont()
        f.setPixelSize(px)
        f.setBold(True)
        fm = QFontMetricsF(f)
        pad = px // 2
        img = QImage(int(fm.horizontalAdvance(text)) + 2 * pad,
                     int(px * 1.7), QImage.Format.Format_RGBA8888)
        img.fill(0)
        p = QPainter(img)
        p.setFont(f)
        y = pad + px * 0.95
        col = QColor(255, 255, 255, 235)
        sh = QColor(0, 0, 0, 200)
        for dx, dy in ((2, 2), (-2, 2), (2, -2), (-2, -2)):
            p.setPen(sh)
            p.drawText(pad + dx, y + dy, text)
        p.setPen(col)
        p.drawText(pad, y, text)
        p.end()
        path = paths.tmp_dir() / f"vedit_stamp_{int(_time.time())}.png"
        img.save(str(path), "PNG")
        return path

    def _anno_pos_expr(self):
        m = max(16, int(self.meta[1] * 0.03))
        px = self.anno_pos.currentData()
        return {
            "br": f"main_w-overlay_w-{m}:main_h-overlay_h-{m}",
            "bl": f"{m}:main_h-overlay_h-{m}",
            "tr": f"main_w-overlay_w-{m}:{m}",
            "tl": f"{m}:{m}",
            "center": "(main_w-overlay_w)/2:(main_h-overlay_h)/2",
        }.get(px, f"main_w-overlay_w-{m}:main_h-overlay_h-{m}")

    def do_annotate(self, text: str = "", img_path: str = None):
        if not self.path:
            return
        if not text and not img_path:
            QMessageBox.information(self, APP_NAME, tr("vedit.anno_empty"))
            return
        args, out, total = self.build_annotate_args(text=text,
                                                    img_path=img_path)
        self._start_op(tr("op.annotate"), args, out, total)

    def build_annotate_args(self, text: str = "", img_path: str = None):
        """Build the ffmpeg annotation command (testable standalone).

        Returns (args, out_path, total_duration)."""
        src = Path(self.path)
        stamp = self._stamp_png(text) if text else Path(img_path)
        out = paths.exports_dir() / f"{src.stem}_annotated.mp4"
        w = self.meta[1]
        t0 = max(0.0, min(self.anno_t0.value(), self.anno_t1.value()))
        t1 = min(self.meta[4], max(self.anno_t0.value(),
                                   self.anno_t1.value()))
        if t1 - t0 < 0.1:
            t0, t1 = 0.0, self.meta[4]
        scale = "" if text else f"scale={max(64, int(w * 0.4))}:-2,"
        fc = (f"[1:v]{scale}format=rgba[st];[0:v][st]"
              f"overlay={self._anno_pos_expr()}"
              f":enable='between(t,{t0:.2f},{t1:.2f})'[v]")
        args = ["-i", str(src), "-i", str(stamp), "-filter_complex", fc,
                "-map", "[v]", "-map", "0:a?",
                "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                "-c:a", "aac", "-movflags", "+faststart", str(out)]
        return args, out, self.meta[4]

    def _pick_anno_img(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr("vedit.anno_img"), str(paths.screenshots_dir()),
            "Images (*.png *.jpg *.jpeg *.webp)")
        if path:
            self.do_annotate(img_path=path)

    def do_trim(self):
        if not self.path:
            return
        fps = self.meta[0]
        tin = max(0.0, self.in_spin.value())
        tout = min(self.meta[4], self.out_spin.value())
        if tout - tin < 0.1:
            QMessageBox.information(self, APP_NAME, tr("vedit.trim_short"))
            return
        src = Path(self.path)
        out = paths.exports_dir() / f"{src.stem}_trim.mp4"
        args = ["-ss", f"{tin:.3f}", "-i", src, "-t", f"{tout - tin:.3f}",
                "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                "-c:a", "aac", "-movflags", "+faststart", out]
        self._start_op(tr("op.trimming"), args, out, tout - tin)

    def do_speed(self):
        if not self.path:
            return
        k = float(self.speed_combo.currentText().rstrip("x"))
        src = Path(self.path)
        out = paths.exports_dir() / f"{src.stem}_{self.speed_combo.currentText()}.mp4"
        args = ["-i", src, "-vf", f"setpts=PTS/{k}", "-af", f"atempo={k}",
                "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                "-c:a", "aac", out]
        self._start_op(tr("op.speed"), args, out, self.meta[4])

    def do_crop(self):
        if not self.path:
            return
        crop = self.preview.crop
        if not crop or crop.width() < 8 or crop.height() < 8:
            QMessageBox.information(self, APP_NAME, tr("vedit.select_first"))
            return
        w = crop.width() - crop.width() % 2
        h = crop.height() - crop.height() % 2
        vf = f"crop={max(2, w)}:{max(2, h)}:{crop.x()}:{crop.y()}"
        src = Path(self.path)
        out = paths.exports_dir() / f"{src.stem}_crop.mp4"
        args = ["-i", src, "-vf", vf, "-c:v", "libx264", "-crf", "20",
                "-preset", "veryfast", "-c:a", "aac", out]
        self._start_op(tr("op.crop"), args, out, self.meta[4])

    def do_rotate(self):
        if not self.path:
            return
        mode = self.rotate_combo.currentIndex()
        vf = {0: "transpose=1", 1: "transpose=2",
              2: "transpose=1,transpose=1"}[mode]
        src = Path(self.path)
        tag = self.rotate_combo.currentText().replace(" ", "").replace("°", "")
        out = paths.exports_dir() / f"{src.stem}_rot{tag}.mp4"
        args = ["-i", src, "-vf", vf, "-c:v", "libx264", "-crf", "20",
                "-preset", "veryfast", "-c:a", "aac", out]
        self._start_op(tr("op.rotate"), args, out, self.meta[4])

    def do_mute(self):
        if not self.path:
            return
        src = Path(self.path)
        out = paths.exports_dir() / f"{src.stem}_muted.mp4"
        args = ["-i", src, "-c:v", "copy", "-an", out]
        self._start_op(tr("op.mute"), args, out, self.meta[4])

    def do_gif(self):
        if not self.path:
            return
        fps = int(self.gif_fps.value())
        width = int(self.gif_w.value())
        src = Path(self.path)
        out = paths.exports_dir() / f"{src.stem}.gif"
        vf = (f"fps={fps},scale={width}:-1:flags=lanczos,"
              "split[a][b];[a]palettegen[p];[b][p]paletteuse")
        args = ["-i", src, "-vf", vf, "-loop", "0", out]
        self._start_op(tr("op.gif"), args, out, self.meta[4])

    def do_convert(self):
        if not self.path:
            return
        fmt = self.conv_combo.currentText()
        src = Path(self.path)
        out = paths.exports_dir() / f"{src.stem}.{fmt}"
        if fmt == "mkv":
            args = ["-i", src, "-c", "copy", out]
        elif fmt == "webm":
            args = ["-i", src, "-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0",
                    "-c:a", "libopus", out]
        else:
            args = ["-i", src, "-c:v", "libx264", "-crf", "20",
                    "-preset", "veryfast", "-c:a", "aac",
                    "-movflags", "+faststart", out]
        self._start_op(trf("op.convert", fmt=fmt), args, out, self.meta[4])

    def do_compress(self):
        if not self.path:
            return
        crf = int(self.crf_slider.value())
        src = Path(self.path)
        out = paths.exports_dir() / f"{src.stem}_compressed.mp4"
        args = ["-i", src, "-c:v", "libx264", "-crf", str(crf),
                "-preset", "medium", "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart", out]
        self._start_op(tr("op.compress"), args, out, self.meta[4])

    def extract_frame(self):
        if self.cap is None and self.path:
            self.cap = cv2.VideoCapture(self.path)
        if self.cap is None:
            return
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.slider.value())
        ok, frame = self.cap.read()
        if not ok:
            return
        out = paths.unique_path(paths.exports_dir(),
                                Path(self.path).stem + "_frame", "png")
        cv2.imwrite(str(out), frame)
        self.statusBar().showMessage(trf("vedit.frame_saved", name=out.name), 5000)
        self.saved.emit(str(out))

    def copy_frame(self):
        if self.preview.img is not None:
            copy_pixmap_to_clipboard(self.preview.img)
            self.statusBar().showMessage(tr("vedit.frame_copied"), 3000)

    def closeEvent(self, e):
        if self.cap is not None:
            self.cap.release()
        e.accept()
