"""Main app pages: Capture home, Recorder, Settings — fully translated."""
import os
import threading
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QSize, QTimer
from PySide6.QtGui import QIcon, QPixmap, QKeySequence
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QComboBox, QSpinBox, QCheckBox,
                               QFrame, QListWidget, QListWidgetItem, QGridLayout,
                               QLineEdit, QFileDialog, QKeySequenceEdit,
                               QSlider, QMessageBox, QScrollArea)

from app import APP_NAME, APP_VERSION
from app.core import capture
from app.i18n import tr, trf
from app.utils import paths, updates
from app.utils.settings import get_settings
from app.utils.tools import format_size
from app.ui.theme import icon

IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _card() -> QFrame:
    f = QFrame()
    f.setObjectName("card")
    return f


class CapturePage(QWidget):
    regionRequested = Signal()
    fullscreenRequested = Signal()
    windowRequested = Signal()
    recordRequested = Signal()
    pinRequested = Signal()
    pasteRequested = Signal()
    scrollRequested = Signal()
    textGrabRequested = Signal()
    recentOpened = Signal(str)

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 14)
        lay.setSpacing(14)

        t = QLabel(tr("capture.title"))
        t.setObjectName("heroTitle")
        s = QLabel(trf("capture.subtitle", app=APP_NAME))
        s.setObjectName("muted")
        lay.addWidget(t)
        lay.addWidget(s)

        delay_row = QHBoxLayout()
        delay_row.addWidget(QLabel(tr("capture.delay")))
        self.delay = QSpinBox()
        self.delay.setRange(0, 10)
        self.delay.setSuffix(" s")
        self.delay.setToolTip(tr("capture.delay"))
        delay_row.addWidget(self.delay)
        paste_btn = QPushButton(icon("md.content_paste"), tr("capture.paste_clip"))
        paste_btn.clicked.connect(self.pasteRequested.emit)
        delay_row.addWidget(paste_btn)
        delay_row.addStretch(1)
        lay.addLayout(delay_row)

        grid = QGridLayout()
        grid.setSpacing(12)
        st = get_settings()
        cards = [
            (icon("md.crop_free"), tr("capture.region"),
             tr("capture.region.desc"),
             str(st.get("hotkey_snip", "ctrl+alt+s")).title(),
             self.regionRequested),
            (icon("md.fullscreen"), tr("capture.fullscreen"),
             tr("capture.fullscreen.desc"),
             str(st.get("hotkey_fullscreen", "ctrl+alt+f")).title(),
             self.fullscreenRequested),
            (icon("md.web_asset"), tr("capture.window"),
             tr("capture.window.desc"),
             str(st.get("hotkey_window", "ctrl+alt+w")).title(),
             self.windowRequested),
            (icon("md.videocam"), tr("capture.record"),
             tr("capture.record.desc"),
             str(st.get("hotkey_record", "ctrl+alt+r")).title(),
             self.recordRequested),
            (icon("md.pin"), tr("capture.pin"),
             tr("capture.pin.desc"), "—", self.pinRequested),
            (icon("md.swap_vertical"), tr("capture.scroll"),
             tr("capture.scroll.desc"), "—", self.scrollRequested),
            (icon("md.text_recognition"), tr("capture.textgrab"),
             tr("capture.textgrab.desc"),
             str(st.get("hotkey_textgrab", "ctrl+alt+t")).title(),
             self.textGrabRequested),
        ]
        for i, (ic, title, sub, hotkey, sig) in enumerate(cards):
            f = _card()
            v = QVBoxLayout(f)
            v.setContentsMargins(16, 14, 16, 14)
            v.setSpacing(6)
            row = QHBoxLayout()
            ic_label = QLabel()
            ic_label.setPixmap(ic.pixmap(30, 30))
            row.addWidget(ic_label)
            tt = QLabel(title)
            tt.setObjectName("cardTitle")
            row.addWidget(tt)
            row.addStretch(1)
            hk = QLabel(hotkey)
            hk.setObjectName("muted")
            row.addWidget(hk)
            v.addLayout(row)
            ss = QLabel(sub)
            ss.setObjectName("muted")
            ss.setWordWrap(True)
            v.addWidget(ss)
            btn = QPushButton(tr("common.start"))
            btn.setProperty("variant", "primary")
            btn.clicked.connect(sig.emit)
            v.addWidget(btn)
            grid.addWidget(f, i // 2, i % 2)
        lay.addLayout(grid)

        lay.addStretch(1)
        rt = QLabel(tr("capture.recent"))
        rt.setObjectName("cardTitle")
        lay.addWidget(rt)
        self.recent = QListWidget()
        self.recent.setViewMode(QListWidget.ViewMode.IconMode)
        self.recent.setIconSize(QSize(110, 78))
        self.recent.setFixedHeight(140)
        self.recent.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.recent.setWordWrap(True)
        self.recent.itemDoubleClicked.connect(
            lambda it: self.recentOpened.emit(it.data(Qt.ItemDataRole.UserRole)))
        lay.addWidget(self.recent)

    def refresh_recent(self):
        files = []
        for root in (paths.screenshots_dir(), paths.recordings_dir(),
                     paths.exports_dir()):
            if root.exists():
                files += list(root.iterdir())
        files = sorted(files, key=lambda p: p.stat().st_mtime if p.exists() else 0,
                       reverse=True)[:10]
        self.recent.clear()
        for f in files:
            it = QListWidgetItem(f.name)
            it.setData(Qt.ItemDataRole.UserRole, str(f))
            it.setToolTip(str(f))
            ext = f.suffix.lower()
            try:
                if ext in IMG_EXTS:
                    pm = QPixmap(str(f)).scaled(110, 78, Qt.KeepAspectRatio,
                                                Qt.SmoothTransformation)
                    it.setIcon(QIcon(pm))
                else:
                    it.setIcon(icon("md.videocam"))
            except Exception:
                it.setIcon(icon("md.insert_drive_file"))
            self.recent.addItem(it)


class RecordPage(QWidget):
    startRequested = Signal(dict)

    def __init__(self):
        super().__init__()
        s = get_settings()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 14)
        lay.setSpacing(12)

        t = QLabel(tr("record.title"))
        t.setObjectName("heroTitle")
        lay.addWidget(t)

        f = _card()
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 14, 16, 14)
        g = QGridLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(10)

        g.addWidget(QLabel(tr("record.source")), 0, 0)
        self.source = QComboBox()
        self.source.addItem(tr("record.source.full"))
        self.source.addItem(tr("record.source.region"))
        g.addWidget(self.source, 0, 1)
        g.addWidget(QLabel(tr("record.monitor")), 0, 2)
        self.monitor = QComboBox()
        for idx, label, geo in capture.monitor_list():
            self.monitor.addItem(label)
        g.addWidget(self.monitor, 0, 3)
        g.addWidget(QLabel(tr("record.fps")), 1, 0)
        self.fps = QComboBox()
        self.fps.addItems(["15", "24", "30", "60"])
        self.fps.setCurrentText(str(s.get("rec_fps", 30)))
        g.addWidget(self.fps, 1, 1)
        g.addWidget(QLabel(tr("record.audio")), 1, 2)
        self.audio = QComboBox()
        self.audio.addItem(tr("audio.none"), "none")
        self.audio.addItem(tr("audio.mic"), "mic")
        self.audio.addItem(tr("audio.system"), "system")
        self.audio.addItem(tr("audio.both"), "both")
        aidx = {"none": 0, "mic": 1, "system": 2, "both": 3}
        self.audio.setCurrentIndex(aidx.get(s.get("rec_audio", "none"), 0))
        g.addWidget(self.audio, 1, 3)
        g.addWidget(QLabel(tr("record.quality")), 2, 0)
        self.quality = QComboBox()
        for q_ in ("high", "medium", "low"):
            self.quality.addItem(tr(f"quality.{q_}"), q_)
        self.quality.setCurrentIndex({"high": 0, "medium": 1, "low": 2}
                                     .get(s.get("rec_quality", "medium"), 1))
        g.addWidget(self.quality, 2, 1)
        g.addWidget(QLabel(tr("record.countdown")), 2, 2)
        self.countdown = QSpinBox()
        self.countdown.setRange(0, 10)
        self.countdown.setSuffix(" s")
        self.countdown.setValue(int(s.get("rec_countdown", 3)))
        g.addWidget(self.countdown, 2, 3)
        self.cursor_cb = QCheckBox(tr("record.cursor"))
        self.cursor_cb.setChecked(bool(s.get("rec_cursor_marker", True)))
        g.addWidget(self.cursor_cb, 3, 0, 1, 2)
        self.webcam_cb = QCheckBox(tr("record.webcam"))
        self.webcam_cb.setChecked(bool(s.get("rec_webcam", False)))
        g.addWidget(self.webcam_cb, 3, 2, 1, 1)
        self.webcam_size = QComboBox()
        for label, data in ((tr("webcam.small"), "small"),
                            (tr("webcam.medium"), "medium"),
                            (tr("webcam.large"), "large")):
            self.webcam_size.addItem(label, data)
        self.webcam_size.setCurrentIndex(
            {"small": 0, "medium": 1, "large": 2}.get(
                s.get("rec_webcam_size", "medium"), 1))
        self.webcam_size.setToolTip(tr("record.webcam"))
        g.addWidget(self.webcam_size, 3, 3, 1, 1)
        v.addLayout(g)

        pos_row = QHBoxLayout()
        pos_row.addWidget(QLabel(tr("record.webcam_pos")))
        self.webcam_pos = QComboBox()
        for label, data in ((tr("wm.br"), "br"), (tr("wm.bl"), "bl"),
                            (tr("wm.tr"), "tr"), (tr("wm.tl"), "tl")):
            self.webcam_pos.addItem(label, data)
        self.webcam_pos.setCurrentIndex(
            {"br": 0, "bl": 1, "tr": 2, "tl": 3}.get(
                s.get("rec_webcam_pos", "br"), 0))
        pos_row.addWidget(self.webcam_pos)
        pos_row.addStretch(1)
        v.addLayout(pos_row)

        self.start_btn = QPushButton(tr("record.start"))
        self.start_btn.setProperty("variant", "primary")
        self.start_btn.setFixedHeight(44)
        self.start_btn.clicked.connect(self._emit_start)
        v.addWidget(self.start_btn)
        lay.addWidget(f)

        self.state_label = QLabel(tr("state.ready"))
        self.state_label.setObjectName("muted")
        lay.addWidget(self.state_label)

        lay.addStretch(1)
        rt = QLabel(tr("record.recent"))
        rt.setObjectName("cardTitle")
        lay.addWidget(rt)
        self.recent = QListWidget()
        self.recent.setWordWrap(True)
        lay.addWidget(self.recent, 1)
        self.refresh_recent()

    def refresh_recent(self):
        d = paths.recordings_dir()
        files = []
        if d.exists():
            files = sorted(d.iterdir(), key=lambda p: p.stat().st_mtime,
                           reverse=True)[:8]
        self.recent.clear()
        for f in files:
            info = f"{f.name}  ·  {format_size(self._size(f))}"
            it = QListWidgetItem(icon("md.videocam"), info)
            it.setToolTip(str(f))
            self.recent.addItem(it)

    def _size(self, p: Path) -> int:
        try:
            return p.stat().st_size
        except OSError:
            return 0

    def emit_start_request(self):
        self._emit_start()

    def _emit_start(self):
        s = get_settings()
        s.set("rec_fps", int(self.fps.currentText()))
        s.set("rec_audio", self.audio.currentData())
        s.set("rec_quality", self.quality.currentData())
        s.set("rec_countdown", int(self.countdown.value()))
        s.set("rec_cursor_marker", self.cursor_cb.isChecked())
        s.set("rec_webcam", self.webcam_cb.isChecked())
        s.set("rec_webcam_size", self.webcam_size.currentData())
        s.set("rec_webcam_pos", self.webcam_pos.currentData())
        self.startRequested.emit({
            "source": "full" if self.source.currentIndex() == 0 else "region",
            "monitor": self.monitor.currentIndex(),
            "fps": int(self.fps.currentText()),
            "audio": self.audio.currentData(),
            "quality": self.quality.currentData(),
            "countdown": int(self.countdown.value()),
            "cursor": self.cursor_cb.isChecked(),
            "webcam": self.webcam_cb.isChecked(),
            "webcam_size": self.webcam_size.currentData(),
            "webcam_pos": self.webcam_pos.currentData(),
        })

    def set_state(self, state: str, elapsed: float = 0.0, extra: str = ""):
        if state == "recording":
            self.state_label.setText(trf("state.recording",
                                         t=_fmt_time(elapsed)))
        elif state == "paused":
            self.state_label.setText(trf("state.paused", t=_fmt_time(elapsed)))
        elif state == "processing":
            self.state_label.setText(tr("state.processing")
                                     + (f"  {extra}" if extra else ""))
        else:
            self.state_label.setText(tr("state.ready"))


def _fmt_time(seconds: float) -> str:
    s = max(0, int(seconds))
    m, sec = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


class SettingsPage(QWidget):
    def __init__(self):
        super().__init__()
        s = get_settings()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        scroll.setWidget(body)

        t = QLabel(tr("settings.title"))
        t.setObjectName("heroTitle")
        lay.addWidget(t)

        # ---- general ----
        f = _card()
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(QLabel(tr("settings.general")))
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("settings.savefolder")))
        self.save_dir_edit = QLineEdit(str(s.get("save_dir") or paths.default_save_dir()))
        browse = QPushButton("…")
        browse.setFixedWidth(36)
        browse.clicked.connect(self._browse_dir)
        row.addWidget(self.save_dir_edit, 1)
        row.addWidget(browse)
        v.addLayout(row)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel(tr("settings.language")))
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("English", "en")
        self.lang_combo.addItem("العربية", "ar")
        self.lang_combo.setCurrentIndex(0 if s.get("language") == "en" else 1)
        self.lang_combo.currentIndexChanged.connect(self._change_language)
        row2.addWidget(self.lang_combo)
        row2.addStretch(1)
        v.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel(tr("settings.theme")))
        self.theme_combo = QComboBox()
        self.theme_combo.addItem(tr("theme.dark"), "dark")
        self.theme_combo.addItem(tr("theme.light"), "light")
        self.theme_combo.setCurrentIndex(0 if s.get("theme") == "dark" else 1)
        self.theme_combo.currentIndexChanged.connect(self._apply_theme)
        row3.addWidget(self.theme_combo)
        row3.addStretch(1)
        v.addLayout(row3)
        self.tray_cb = QCheckBox(tr("settings.tray"))
        self.tray_cb.setChecked(bool(s.get("close_to_tray")))
        self.autocopy_cb = QCheckBox(tr("settings.autocopy"))
        self.autocopy_cb.setChecked(bool(s.get("auto_copy")))
        self.autoeditor_cb = QCheckBox(tr("settings.autoeditor"))
        self.autoeditor_cb.setChecked(bool(s.get("auto_open_editor")))
        self.autostart_cb = QCheckBox(tr("settings.autostart"))
        self.autostart_cb.setChecked(bool(s.get("autostart")))
        self.startmin_cb = QCheckBox(tr("settings.start_minimized"))
        self.startmin_cb.setChecked(bool(s.get("start_minimized")))
        for cb in (self.tray_cb, self.autocopy_cb, self.autoeditor_cb,
                   self.autostart_cb, self.startmin_cb):
            cb.toggled.connect(self._save_general)
            v.addWidget(cb)
        io_row = QHBoxLayout()
        exp_b = QPushButton(icon("md.save"), tr("settings.export"))
        exp_b.clicked.connect(self._export_settings)
        imp_b = QPushButton(icon("md.folder_open"), tr("settings.import"))
        imp_b.clicked.connect(self._import_settings)
        io_row.addWidget(exp_b)
        io_row.addWidget(imp_b)
        io_row.addStretch(1)
        v.addLayout(io_row)
        lay.addWidget(f)

        # ---- screenshots ----
        f = _card()
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(QLabel(tr("settings.screenshots")))
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("settings.format")))
        self.fmt_combo = QComboBox()
        self.fmt_combo.addItem(tr("fmt.png"), "png")
        self.fmt_combo.addItem(tr("fmt.jpg"), "jpg")
        self.fmt_combo.setCurrentIndex(0 if s.get("img_format") == "png" else 1)
        self.fmt_combo.currentIndexChanged.connect(self._save_shots)
        row.addWidget(self.fmt_combo)
        row.addWidget(QLabel(tr("settings.jpgq")))
        self.jpg_slider = QSlider(Qt.Horizontal)
        self.jpg_slider.setRange(50, 100)
        self.jpg_slider.setValue(int(s.get("jpg_quality", 92)))
        self.jpg_slider.valueChanged.connect(self._save_shots)
        row.addWidget(self.jpg_slider, 1)
        v.addLayout(row)
        orow = QHBoxLayout()
        orow.addWidget(QLabel(tr("ocr.language")))
        self.ocr_combo = QComboBox()
        self.ocr_combo.addItem(tr("ocr.eng"), "eng")
        self.ocr_combo.addItem(tr("ocr.ara"), "ara")
        self.ocr_combo.addItem(tr("ocr.both"), "eng+ara")
        oidx = {"eng": 0, "ara": 1, "eng+ara": 2}
        self.ocr_combo.setCurrentIndex(
            oidx.get(s.get("ocr_lang", "eng"), 0))
        self.ocr_combo.currentIndexChanged.connect(
            lambda: get_settings().set("ocr_lang", self.ocr_combo.currentData()))
        orow.addWidget(self.ocr_combo)
        orow.addStretch(1)
        v.addLayout(orow)
        hrow = QHBoxLayout()
        hrow.addWidget(QLabel(tr("settings.share_host")))
        self.host_combo = QComboBox()
        for label, data in ((tr("host.tmpfiles"), "tmpfiles"),
                            (tr("host.0x0"), "0x0"),
                            (tr("host.catbox"), "catbox")):
            self.host_combo.addItem(label, data)
        self.host_combo.setCurrentIndex(
            {"tmpfiles": 0, "0x0": 1, "catbox": 2}.get(
                s.get("share_host", "tmpfiles"), 0))
        self.host_combo.currentIndexChanged.connect(
            lambda: get_settings().set("share_host",
                                       self.host_combo.currentData()))
        hrow.addWidget(self.host_combo)
        hrow.addStretch(1)
        v.addLayout(hrow)
        lay.addWidget(f)

        # ---- watermark ----
        f = _card()
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(QLabel(tr("settings.watermark")))
        self.wm_cb = QCheckBox(tr("settings.wm_enable"))
        self.wm_cb.setChecked(bool(s.get("wm_enabled")))
        self.wm_cb.toggled.connect(
            lambda c: get_settings().set("wm_enabled", c))
        v.addWidget(self.wm_cb)
        wm_row = QHBoxLayout()
        wm_row.addWidget(QLabel(tr("settings.wm_text")))
        self.wm_text = QLineEdit(str(s.get("wm_text", "")))
        self.wm_text.setPlaceholderText("SnapForge")
        self.wm_text.setFixedWidth(220)
        self.wm_text.editingFinished.connect(
            lambda: get_settings().set("wm_text", self.wm_text.text().strip()))
        wm_row.addWidget(self.wm_text)
        wm_row.addWidget(QLabel(tr("settings.wm_corner")))
        self.wm_corner = QComboBox()
        for label, data in ((tr("wm.br"), "br"), (tr("wm.bl"), "bl"),
                            (tr("wm.tr"), "tr"), (tr("wm.tl"), "tl")):
            self.wm_corner.addItem(label, data)
        self.wm_corner.setCurrentIndex(
            {"br": 0, "bl": 1, "tr": 2, "tl": 3}.get(s.get("wm_corner", "br"), 0))
        self.wm_corner.currentIndexChanged.connect(
            lambda: get_settings().set("wm_corner", self.wm_corner.currentData()))
        wm_row.addWidget(self.wm_corner)
        wm_row.addWidget(QLabel(tr("settings.wm_opacity")))
        self.wm_op = QSlider(Qt.Horizontal)
        self.wm_op.setRange(10, 90)
        self.wm_op.setValue(int(s.get("wm_opacity", 50)))
        self.wm_op.setFixedWidth(120)
        self.wm_op.valueChanged.connect(
            lambda val: get_settings().set("wm_opacity", int(val)))
        wm_row.addWidget(self.wm_op)
        wm_row.addStretch(1)
        v.addLayout(wm_row)
        lay.addWidget(f)

        # ---- recording ----
        f = _card()
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(QLabel(tr("settings.recdefaults")))
        g = QGridLayout()
        g.addWidget(QLabel(tr("record.fps")), 0, 0)
        self.rec_fps = QComboBox()
        self.rec_fps.addItems(["15", "24", "30", "60"])
        self.rec_fps.setCurrentText(str(s.get("rec_fps", 30)))
        self.rec_fps.currentTextChanged.connect(self._save_rec)
        g.addWidget(self.rec_fps, 0, 1)
        g.addWidget(QLabel(tr("record.audio")), 0, 2)
        self.rec_audio = QComboBox()
        for label, data in ((tr("audio.none"), "none"), (tr("audio.mic"), "mic"),
                            (tr("audio.system"), "system"),
                            (tr("audio.both"), "both")):
            self.rec_audio.addItem(label, data)
        aidx = {"none": 0, "mic": 1, "system": 2, "both": 3}
        self.rec_audio.setCurrentIndex(aidx.get(s.get("rec_audio", "none"), 0))
        self.rec_audio.currentIndexChanged.connect(self._save_rec)
        g.addWidget(self.rec_audio, 0, 3)
        g.addWidget(QLabel(tr("record.quality")), 1, 0)
        self.rec_quality = QComboBox()
        for q_ in ("high", "medium", "low"):
            self.rec_quality.addItem(tr(f"quality.{q_}"), q_)
        qi = {"high": 0, "medium": 1, "low": 2}
        self.rec_quality.setCurrentIndex(qi.get(s.get("rec_quality", "medium"), 1))
        self.rec_quality.currentIndexChanged.connect(self._save_rec)
        g.addWidget(self.rec_quality, 1, 1)
        g.addWidget(QLabel(tr("record.countdown")), 1, 2)
        self.rec_countdown = QSpinBox()
        self.rec_countdown.setRange(0, 10)
        self.rec_countdown.setSuffix(" s")
        self.rec_countdown.setValue(int(s.get("rec_countdown", 3)))
        self.rec_countdown.valueChanged.connect(self._save_rec)
        g.addWidget(self.rec_countdown, 1, 3)
        self.rec_cursor = QCheckBox(tr("record.cursor"))
        self.rec_cursor.setChecked(bool(s.get("rec_cursor_marker", True)))
        self.rec_cursor.toggled.connect(self._save_rec)
        g.addWidget(self.rec_cursor, 2, 0, 1, 2)
        v.addLayout(g)
        lay.addWidget(f)

        # ---- hotkeys ----
        f = _card()
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(QLabel(tr("settings.hotkeys")))
        self.hotkey_edits = {}
        pairs = [("snip", "hotkey.snip"), ("fullscreen", "hotkey.fullscreen"),
                 ("window", "hotkey.window"), ("record", "hotkey.record"),
                 ("stop", "hotkey.stop"), ("quick", "hotkey.quick"),
                 ("textgrab", "hotkey.textgrab")]
        for key, label_key in pairs:
            row = QHBoxLayout()
            row.addWidget(QLabel(tr(label_key)))
            edit = QKeySequenceEdit()
            edit.setKeySequence(QKeySequence(str(s.get(f"hotkey_{key}", ""))))
            edit.editingFinished.connect(
                lambda k=key, e=edit: self._save_hotkey(k, e))
            row.addWidget(edit)
            row.addStretch(1)
            v.addLayout(row)
            self.hotkey_edits[key] = edit
        lay.addWidget(f)

        # ---- about ----
        f = _card()
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(QLabel(tr("settings.about")))
        about = QLabel(trf("about.text", app=APP_NAME, v=APP_VERSION))
        about.setObjectName("muted")
        about.setWordWrap(True)
        v.addWidget(about)
        self.check_updates_btn = QPushButton(tr("updates.check_now"))
        self.check_updates_btn.clicked.connect(self._check_updates)
        v.addWidget(self.check_updates_btn)
        lay.addWidget(f)
        lay.addStretch(1)
        self._upd_running = False

    def _check_updates(self):
        if self._upd_running:
            return
        self._upd_running = True
        self.check_updates_btn.setText(tr("updates.checking"))
        self.check_updates_btn.setEnabled(False)

        def work():
            try:
                tag, url = updates.latest_release()
                if updates.is_newer(tag):
                    msg = trf("updates.new_avail", v=tag, url=url)
                else:
                    msg = trf("updates.up_to_date", v=APP_VERSION)
            except Exception:
                msg = tr("updates.check_failed")
            QTimer.singleShot(0, lambda: self._upd_done(msg))

        threading.Thread(target=work, daemon=True).start()

    def _upd_done(self, msg):
        self._upd_running = False
        self.check_updates_btn.setEnabled(True)
        self.check_updates_btn.setText(tr("updates.check_now"))
        QMessageBox.information(self, APP_NAME, msg)

    def _browse_dir(self):
        d = QFileDialog.getExistingDirectory(self, tr("settings.savefolder"),
                                             self.save_dir_edit.text()
                                             or str(paths.default_save_dir()))
        if d:
            self.save_dir_edit.setText(d)
            get_settings().set("save_dir", d)

    def _change_language(self):
        s = get_settings()
        lang = self.lang_combo.currentData()
        if lang == s.get("language"):
            return
        s.set("language", lang)
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Question)
        box.setText(tr("settings.restart_q"))
        now_btn = box.addButton(tr("settings.restart_now"),
                                QMessageBox.AcceptRole)
        box.addButton(tr("settings.restart_later"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is now_btn:
            from app.utils.tools import restart_app
            restart_app()

    def _apply_theme(self):
        get_settings().set("theme", self.theme_combo.currentData())

    def _save_general(self):
        s = get_settings()
        s.set("save_dir", self.save_dir_edit.text())
        s.set("close_to_tray", self.tray_cb.isChecked())
        s.set("auto_copy", self.autocopy_cb.isChecked())
        s.set("auto_open_editor", self.autoeditor_cb.isChecked())
        s.set("autostart", self.autostart_cb.isChecked())
        s.set("start_minimized", self.startmin_cb.isChecked())
        if os.name == "nt":
            from app.core.windows_api import set_autostart
            set_autostart(self.autostart_cb.isChecked())

    def _export_settings(self):
        path, _ = QFileDialog.getSaveFileName(
            self, tr("settings.export"), str(Path.home()
                                            / "snapforge_settings.json"),
            "JSON (*.json)")
        if not path:
            return
        if get_settings().export_to(path):
            QMessageBox.information(self, APP_NAME,
                                tr("settings.export_done"))
        else:
            QMessageBox.warning(self, APP_NAME, tr("settings.io_fail"))

    def _import_settings(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr("settings.import"), str(Path.home()),
            "JSON (*.json)")
        if not path:
            return
        n = get_settings().import_from(path)
        if n:
            box = QMessageBox(self)
            box.setWindowTitle(APP_NAME)
            box.setIcon(QMessageBox.Information)
            box.setText(trf("settings.import_done", n=n))
            now_btn = box.addButton(tr("settings.restart_now"),
                                    QMessageBox.AcceptRole)
            box.addButton(tr("settings.restart_later"),
                          QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is now_btn:
                from app.utils.tools import restart_app
                restart_app()
        else:
            QMessageBox.warning(self, APP_NAME, tr("settings.io_fail"))

    def _save_shots(self):
        s = get_settings()
        s.set("img_format", self.fmt_combo.currentData())
        s.set("jpg_quality", int(self.jpg_slider.value()))

    def _save_rec(self):
        s = get_settings()
        s.set("rec_fps", int(self.rec_fps.currentText()))
        s.set("rec_audio", self.rec_audio.currentData())
        s.set("rec_quality", self.rec_quality.currentData())
        s.set("rec_countdown", int(self.rec_countdown.value()))
        s.set("rec_cursor_marker", self.rec_cursor.isChecked())

    def _save_hotkey(self, key, edit: QKeySequenceEdit):
        seq = edit.keySequence().toString().lower()
        if seq:
            get_settings().set(f"hotkey_{key}", seq)
