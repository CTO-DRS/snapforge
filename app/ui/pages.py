"""Main app pages: Capture home, Recorder, Settings."""
import os
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QComboBox, QSpinBox, QCheckBox,
                               QFrame, QListWidget, QListWidgetItem, QGridLayout,
                               QLineEdit, QFileDialog, QKeySequenceEdit,
                               QSlider, QMessageBox, QScrollArea)

from app import APP_NAME, APP_VERSION
from app.core import capture
from app.utils import paths
from app.utils.settings import get_settings
from app.utils.tools import format_duration, format_size
from app.ui.theme import icon

IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VID_EXTS = {".mp4", ".mkv", ".webm"}


def _card() -> QFrame:
    f = QFrame()
    f.setObjectName("card")
    return f


class CapturePage(QWidget):
    regionRequested = Signal()
    fullscreenRequested = Signal()
    windowRequested = Signal()
    recordRequested = Signal()
    recentOpened = Signal(str)

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 14)
        lay.setSpacing(14)

        t = QLabel("What do you want to capture?")
        t.setObjectName("heroTitle")
        s = QLabel(f"Press a hotkey anytime — even when {APP_NAME} is in the tray.")
        s.setObjectName("muted")
        lay.addWidget(t)
        lay.addWidget(s)

        grid = QGridLayout()
        grid.setSpacing(12)
        s = get_settings()
        cards = [
            (icon("md.crop_free"), "Region snip", "Drag to select any area",
             str(s.get("hotkey_snip", "ctrl+alt+s")).title(),
             self.regionRequested),
            (icon("md.fullscreen"), "Full screen", "Capture an entire monitor",
             str(s.get("hotkey_fullscreen", "ctrl+alt+f")).title(),
             self.fullscreenRequested),
            (icon("md.web_asset"), "Window", "Capture the window under the cursor",
             str(s.get("hotkey_window", "ctrl+alt+w")).title(),
             self.windowRequested),
            (icon("md.videocam"), "Record screen", "Region or full-screen video + audio",
             str(s.get("hotkey_record", "ctrl+alt+r")).title(),
             self.recordRequested),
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
            btn = QPushButton("Start")
            btn.setProperty("variant", "primary")
            btn.clicked.connect(sig.emit)
            v.addWidget(btn)
            grid.addWidget(f, i // 2, i % 2)
        lay.addLayout(grid)

        lay.addStretch(1)
        rt = QLabel("Recent captures")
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
        import time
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

        t = QLabel("Record your screen")
        t.setObjectName("heroTitle")
        lay.addWidget(t)

        f = _card()
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 14, 16, 14)
        g = QGridLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(10)

        g.addWidget(QLabel("Source"), 0, 0)
        self.source = QComboBox()
        self.source.addItems(["Full screen", "Selected region"])
        g.addWidget(self.source, 0, 1)
        g.addWidget(QLabel("Monitor"), 0, 2)
        self.monitor = QComboBox()
        for idx, label, geo in capture.monitor_list():
            self.monitor.addItem(label)
        g.addWidget(self.monitor, 0, 3)
        g.addWidget(QLabel("Frame rate"), 1, 0)
        self.fps = QComboBox()
        self.fps.addItems(["15", "24", "30", "60"])
        self.fps.setCurrentText(str(s.get("rec_fps", 30)))
        g.addWidget(self.fps, 1, 1)
        g.addWidget(QLabel("Audio"), 1, 2)
        self.audio = QComboBox()
        self.audio.addItem("No audio", "none")
        self.audio.addItem("Microphone", "mic")
        self.audio.addItem("System sound", "system")
        self.audio.addItem("Mic + System", "both")
        aidx = {"none": 0, "mic": 1, "system": 2, "both": 3}
        self.audio.setCurrentIndex(aidx.get(s.get("rec_audio", "none"), 0))
        g.addWidget(self.audio, 1, 3)
        g.addWidget(QLabel("Quality"), 2, 0)
        self.quality = QComboBox()
        for q_ in ("high", "medium", "low"):
            self.quality.addItem(q_.capitalize(), q_)
        self.quality.setCurrentIndex({"high": 0, "medium": 1, "low": 2}
                                     .get(s.get("rec_quality", "medium"), 1))
        g.addWidget(self.quality, 2, 1)
        g.addWidget(QLabel("Countdown"), 2, 2)
        self.countdown = QSpinBox()
        self.countdown.setRange(0, 10)
        self.countdown.setSuffix(" s")
        self.countdown.setValue(int(s.get("rec_countdown", 3)))
        g.addWidget(self.countdown, 2, 3)
        self.cursor_cb = QCheckBox("Highlight mouse cursor")
        self.cursor_cb.setChecked(bool(s.get("rec_cursor_marker", True)))
        g.addWidget(self.cursor_cb, 3, 0, 1, 2)
        v.addLayout(g)

        self.start_btn = QPushButton("  ●  Start recording")
        self.start_btn.setProperty("variant", "primary")
        self.start_btn.setFixedHeight(44)
        self.start_btn.clicked.connect(self._emit_start)
        v.addWidget(self.start_btn)
        lay.addWidget(f)

        self.state_label = QLabel("Ready")
        self.state_label.setObjectName("muted")
        lay.addWidget(self.state_label)

        lay.addStretch(1)
        rt = QLabel("Recent recordings")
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
        self.startRequested.emit({
            "source": self.source.currentText(),
            "monitor": self.monitor.currentIndex(),
            "fps": int(self.fps.currentText()),
            "audio": self.audio.currentData(),
            "quality": self.quality.currentData(),
            "countdown": int(self.countdown.value()),
            "cursor": self.cursor_cb.isChecked(),
        })

    def set_state(self, state: str, elapsed: float = 0.0, extra: str = ""):
        labels = {
            "idle": "Ready",
            "recording": f"● Recording  {format_duration(elapsed)}",
            "paused": f"⏸ Paused  {format_duration(elapsed)}",
            "processing": "Processing video…",
        }
        self.state_label.setText(labels.get(state, state) + (f"  {extra}" if extra else ""))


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

        t = QLabel("Settings")
        t.setObjectName("heroTitle")
        lay.addWidget(t)

        # ---- general ----
        f = _card()
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(QLabel("General"))
        row = QHBoxLayout()
        row.addWidget(QLabel("Save folder"))
        self.save_dir_edit = QLineEdit(str(s.get("save_dir") or paths.default_save_dir()))
        browse = QPushButton("…")
        browse.setFixedWidth(36)
        browse.clicked.connect(self._browse_dir)
        row.addWidget(self.save_dir_edit, 1)
        row.addWidget(browse)
        v.addLayout(row)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Dark", "dark")
        self.theme_combo.addItem("Light", "light")
        self.theme_combo.setCurrentText(
            "Dark" if s.get("theme") == "dark" else "Light")
        self.theme_combo.currentIndexChanged.connect(self._apply_theme)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Theme"))
        row2.addWidget(self.theme_combo)
        row2.addStretch(1)
        v.addLayout(row2)
        self.tray_cb = QCheckBox("Close button minimizes to tray")
        self.tray_cb.setChecked(bool(s.get("close_to_tray")))
        self.autocopy_cb = QCheckBox("Copy every capture to clipboard automatically")
        self.autocopy_cb.setChecked(bool(s.get("auto_copy")))
        self.autoeditor_cb = QCheckBox("Open editor right after each capture")
        self.autoeditor_cb.setChecked(bool(s.get("auto_open_editor")))
        self.autostart_cb = QCheckBox("Start SnapForge when Windows starts")
        self.autostart_cb.setChecked(bool(s.get("autostart")))
        for cb in (self.tray_cb, self.autocopy_cb, self.autoeditor_cb,
                   self.autostart_cb):
            cb.toggled.connect(self._save_general)
            v.addWidget(cb)
        lay.addWidget(f)

        # ---- screenshots ----
        f = _card()
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(QLabel("Screenshots"))
        row = QHBoxLayout()
        row.addWidget(QLabel("Format"))
        self.fmt_combo = QComboBox()
        self.fmt_combo.addItem("PNG (lossless)", "png")
        self.fmt_combo.addItem("JPEG (smaller)", "jpg")
        self.fmt_combo.setCurrentIndex(0 if s.get("img_format") == "png" else 1)
        self.fmt_combo.currentIndexChanged.connect(self._save_shots)
        row.addWidget(self.fmt_combo)
        row.addWidget(QLabel("JPEG quality"))
        self.jpg_slider = QSlider(Qt.Horizontal)
        self.jpg_slider.setRange(50, 100)
        self.jpg_slider.setValue(int(s.get("jpg_quality", 92)))
        self.jpg_slider.valueChanged.connect(self._save_shots)
        row.addWidget(self.jpg_slider, 1)
        v.addLayout(row)
        lay.addWidget(f)

        # ---- recording ----
        f = _card()
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(QLabel("Recording defaults"))
        g = QGridLayout()
        g.addWidget(QLabel("Frame rate"), 0, 0)
        self.rec_fps = QComboBox()
        self.rec_fps.addItems(["15", "24", "30", "60"])
        self.rec_fps.setCurrentText(str(s.get("rec_fps", 30)))
        self.rec_fps.currentTextChanged.connect(self._save_rec)
        g.addWidget(self.rec_fps, 0, 1)
        g.addWidget(QLabel("Audio"), 0, 2)
        self.rec_audio = QComboBox()
        for label, data in (("No audio", "none"), ("Microphone", "mic"),
                            ("System sound", "system"), ("Mic + System", "both")):
            self.rec_audio.addItem(label, data)
        idx = {v: i for i, v in enumerate(["none", "mic", "system", "both"])}
        self.rec_audio.setCurrentIndex(idx.get(s.get("rec_audio", "none"), 0))
        self.rec_audio.currentIndexChanged.connect(self._save_rec)
        g.addWidget(self.rec_audio, 0, 3)
        g.addWidget(QLabel("Quality"), 1, 0)
        self.rec_quality = QComboBox()
        for q_ in ("high", "medium", "low"):
            self.rec_quality.addItem(q_.capitalize(), q_)
        qi = {"high": 0, "medium": 1, "low": 2}
        self.rec_quality.setCurrentIndex(qi.get(s.get("rec_quality", "medium"), 1))
        self.rec_quality.currentIndexChanged.connect(self._save_rec)
        g.addWidget(self.rec_quality, 1, 1)
        g.addWidget(QLabel("Countdown"), 1, 2)
        self.rec_countdown = QSpinBox()
        self.rec_countdown.setRange(0, 10)
        self.rec_countdown.setSuffix(" s")
        self.rec_countdown.setValue(int(s.get("rec_countdown", 3)))
        self.rec_countdown.valueChanged.connect(self._save_rec)
        g.addWidget(self.rec_countdown, 1, 3)
        self.rec_cursor = QCheckBox("Highlight mouse cursor in recordings")
        self.rec_cursor.setChecked(bool(s.get("rec_cursor_marker", True)))
        self.rec_cursor.toggled.connect(self._save_rec)
        g.addWidget(self.rec_cursor, 2, 0, 1, 2)
        v.addLayout(g)
        lay.addWidget(f)

        # ---- hotkeys ----
        f = _card()
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(QLabel("Global hotkeys (work system-wide on Windows)"))
        self.hotkey_edits = {}
        pairs = [("snip", "Region snip"), ("fullscreen", "Full screen"),
                 ("window", "Window capture"), ("record", "Record"),
                 ("stop", "Stop recording")]
        for key, label in pairs:
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            edit = QKeySequenceEdit()
            from PySide6.QtGui import QKeySequence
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
        v.addWidget(QLabel("About"))
        about = QLabel(
            f"{APP_NAME} {APP_VERSION} — Capture. Record. Edit. All in one.\n"
            "Built with PySide6, OpenCV, mss and ffmpeg.")
        about.setObjectName("muted")
        about.setWordWrap(True)
        v.addWidget(about)
        lay.addWidget(f)
        lay.addStretch(1)

    def _browse_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Choose save folder",
                                             self.save_dir_edit.text() or str(paths.default_save_dir()))
        if d:
            self.save_dir_edit.setText(d)
            get_settings().set("save_dir", d)

    def _apply_theme(self):
        get_settings().set("theme", self.theme_combo.currentData())

    def _save_general(self):
        s = get_settings()
        s.set("save_dir", self.save_dir_edit.text())
        s.set("close_to_tray", self.tray_cb.isChecked())
        s.set("auto_copy", self.autocopy_cb.isChecked())
        s.set("auto_open_editor", self.autoeditor_cb.isChecked())
        s.set("autostart", self.autostart_cb.isChecked())
        if os.name == "nt":
            from app.core.windows_api import set_autostart
            set_autostart(self.autostart_cb.isChecked())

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
