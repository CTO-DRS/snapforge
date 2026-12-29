"""Main window: navigation, tray, global hotkeys, capture & record flows."""
from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtGui import QIcon, QAction, QPixmap
from PySide6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
                               QListWidget, QListWidgetItem, QStackedWidget,
                               QSystemTrayIcon, QMenu, QMessageBox, QLabel,
                               QApplication)

from app import APP_NAME, APP_VERSION
from app.core import capture
from app.core.hotkeys import HotkeyManager
from app.core.recorder import Recorder, RecorderConfig
from app.utils import paths
from app.utils.settings import get_settings
from app.utils.tools import copy_pixmap_to_clipboard, open_path
from app.ui.theme import icon, apply_theme
from app.ui.region_overlay import select as select_region_overlay
from app.ui.rec_widgets import RecToolbar, run_countdown
from app.ui.editor import EditorWindow
from app.ui.video_editor import VideoEditorWindow
from app.ui.gallery import GalleryPage
from app.ui.pages import CapturePage, RecordPage, SettingsPage


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.resize(980, 640)
        self.setMinimumSize(860, 560)
        icon_path = paths.asset("icon.png")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.settings = get_settings()
        self.recorder = Recorder()
        self.hotkeys = HotkeyManager()
        self._editors: list[QWidget] = []
        self._rec_toolbar: RecToolbar | None = None

        # ---------- UI ----------
        root = QWidget()
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.setCentralWidget(root)

        nav_col = QVBoxLayout()
        nav_col.setContentsMargins(12, 14, 4, 14)
        logo = QLabel(f"  {APP_NAME}")
        logo.setStyleSheet("font-size:16px; font-weight:800;")
        nav_col.addWidget(logo)
        nav_col.addSpacing(10)
        self.sidebar = QListWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(190)
        for label, ico in (("Capture", "md.photo_camera"),
                           ("Record", "md.videocam"),
                           ("Gallery", "md.photo_library"),
                           ("Settings", "md.settings")):
            it = QListWidgetItem(icon(ico), label)
            it.setSizeHint(QSize(0, 42))
            self.sidebar.addItem(it)
        nav_col.addWidget(self.sidebar, 1)
        self.sidebar.currentRowChanged.connect(self._nav)
        self.sidebar.setCurrentRow(0)

        self.stack = QStackedWidget()
        self.capture_page = CapturePage()
        self.record_page = RecordPage()
        self.gallery_page = GalleryPage(open_image_cb=self.open_image_in_editor,
                                        open_video_cb=self.open_video_in_editor)
        self.settings_page = SettingsPage()
        for pg in (self.capture_page, self.record_page, self.gallery_page,
                   self.settings_page):
            self.stack.addWidget(pg)
        lay.addLayout(nav_col)
        lay.addWidget(self.stack, 1)

        # ---------- tray ----------
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        self._tray_actions = {}
        for label, key in (("New region snip", "snip"),
                           ("Full screen shot", "fullscreen"),
                           ("Capture window", "window"),
                           ("Record screen", "record"),
                           ("Stop recording", "stop_rec")):
            a = menu.addAction(label)
            self._tray_actions[key] = a
            a.triggered.connect(lambda _=False, k=key: self._tray_action(k))
        menu.addSeparator()
        a_open = menu.addAction("Open SnapForge")
        a_open.triggered.connect(self.show_normal)
        a_quit = menu.addAction("Quit")
        a_quit.triggered.connect(self._really_quit)
        self._menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.messageClicked.connect(self.show_normal)
        self.tray.show()

        # ---------- wiring ----------
        self.capture_page.regionRequested.connect(self.do_region_capture)
        self.capture_page.fullscreenRequested.connect(self.do_fullscreen_capture)
        self.capture_page.windowRequested.connect(self.do_window_capture)
        self.capture_page.recordRequested.connect(self._goto_record)
        self.capture_page.recentOpened.connect(self._open_any_file)
        self.record_page.startRequested.connect(self.start_record_from_config)
        self.recorder.stateChanged.connect(self._rec_state)
        self.recorder.error.connect(lambda msg: self._toast(APP_NAME, msg))
        self.recorder.muxProgress.connect(self._mux_progress)
        self.recorder.finished.connect(self._rec_finished)
        self.settings.changed.connect(self._on_setting)

        # ---------- hotkeys ----------
        if self.hotkeys.start():
            self.hotkeys.triggered.connect(self._hotkey)
            self._apply_hotkeys()
        self.statusBar().showMessage(
            "Hotkeys active" if self.hotkeys.available
            else "Global hotkeys unavailable on this system")

    # ---------- navigation ----------
    def _nav(self, row):
        if not hasattr(self, "stack"):
            return
        self.stack.setCurrentIndex(row)
        if row == 2:
            self.gallery_page.refresh()
        elif row == 0:
            self.capture_page.refresh_recent()

    def _goto_record(self):
        self.sidebar.setCurrentRow(1)

    # ---------- capture ----------
    def _capture_busy(self) -> bool:
        if self.recorder.is_active():
            self._toast(APP_NAME, "Stop the recording first.")
            return True
        return False

    def do_region_capture(self):
        if self._capture_busy():
            return
        self.hide() if self.isVisible() else None
        sel = select_region_overlay("region")
        if not sel:
            self.show_normal()
            return
        img = capture.grab_region(sel["rect"])
        self.show_normal()
        self._handle_capture(img)

    def do_fullscreen_capture(self):
        if self._capture_busy():
            return
        self.hide() if self.isVisible() else None
        img = capture.grab_entire_desktop()
        self.show_normal()
        self._handle_capture(img)

    def do_window_capture(self):
        if self._capture_busy():
            return
        self.hide() if self.isVisible() else None
        sel = select_region_overlay("window")
        if not sel:
            self.show_normal()
            return
        img = capture.grab_region(sel["rect"])
        self.show_normal()
        self._handle_capture(img)

    def _handle_capture(self, img):
        if img is None:
            self._toast(APP_NAME, "Capture failed — no screen grab available.")
            return
        if self.settings.get("auto_copy"):
            copy_pixmap_to_clipboard(img)
        if self.settings.get("auto_open_editor", True):
            self.open_image_in_editor(img)
        else:
            fmt = self.settings.get("img_format", "png")
            path = paths.unique_path(paths.screenshots_dir(),
                                     f"Snap_{timestamp_str()}", fmt)
            if img.save(str(path), fmt.upper(),
                        self.settings.get("jpg_quality", 92)):
                self._toast(APP_NAME, f"Screenshot saved — {path.name}")
                self.capture_page.refresh_recent()
                if self.stack.currentIndex() == 2:
                    self.gallery_page.refresh()
            else:
                self._toast(APP_NAME, "Could not save the screenshot.")

    def open_image_in_editor(self, source):
        from PySide6.QtGui import QImage
        if isinstance(source, str):
            img = QImage(source)
            if img.isNull():
                self._toast(APP_NAME, f"Could not open {source}")
                return
        else:
            img = source
        w = EditorWindow(img)
        w.saved.connect(self._on_saved)
        w.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        w.destroyed.connect(lambda *_: self._forget_editor(w))
        self._editors.append(w)
        w.showMaximized()

    def open_video_in_editor(self, path):
        w = VideoEditorWindow(path)
        w.saved.connect(self._on_saved)
        w.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        w.destroyed.connect(lambda *_: self._forget_editor(w))
        self._editors.append(w)
        w.showMaximized()

    def _open_any_file(self, path):
        from pathlib import Path
        ext = Path(path).suffix.lower()
        if ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
            self.open_image_in_editor(path)
        else:
            self.open_video_in_editor(path)

    def _on_saved(self, path):
        self._toast(APP_NAME, f"Saved — {path}")
        self.capture_page.refresh_recent()
        if self.stack.currentIndex() == 2:
            self.gallery_page.refresh()

    def _forget_editor(self, w):
        if w in self._editors:
            self._editors.remove(w)

    # ---------- recording ----------
    def start_record_from_config(self, cfg: dict):
        if self.recorder.is_active():
            self._toast(APP_NAME, "A recording is already in progress.")
            return
        if cfg["source"] == "Selected region":
            sel = select_region_overlay("region")
            if not sel:
                return
            region = sel["physical"]
            logical_rect = sel["rect"]
        else:
            monitors = capture.monitor_list()
            idx = min(cfg.get("monitor", 0), len(monitors) - 1)
            geo = monitors[idx][2] if monitors else None
            if geo is None:
                self._toast(APP_NAME, "No monitor found.")
                return
            region = capture.physical_region(geo)
            logical_rect = geo
        if cfg.get("countdown", 0) > 0:
            screen = capture.screen_for_rect(logical_rect)
            if not run_countdown(int(cfg["countdown"]), screen):
                return
        rcfg = RecorderConfig(
            region=region, fps=int(cfg["fps"]), audio=cfg["audio"],
            quality=cfg["quality"], cursor_marker=bool(cfg["cursor"]),
            out_dir=paths.recordings_dir(), basename="Recording")
        if self.recorder.start(rcfg):
            tb = RecToolbar()
            tb.pauseToggled.connect(self._rec_pause_toggled)
            tb.stopClicked.connect(self.recorder.stop)
            self._rec_toolbar = tb
            tb.place_for_rect(logical_rect)
            tb.show()
            tb.raise_()
            self.tray.setToolTip(f"{APP_NAME} — recording…")
            self._rec_state("recording")
        else:
            self._toast(APP_NAME, "Could not start the recording.")

    def _rec_pause_toggled(self, paused):
        if paused:
            self.recorder.pause()
        else:
            self.recorder.resume()

    def _rec_state(self, state):
        self.record_page.set_state(state, self.recorder.elapsed())
        if state in ("recording", "paused"):
            self._tray_actions["record"].setText("Stop recording")
            self._tray_actions["stop_rec"].setEnabled(True)
        else:
            self._tray_actions["record"].setText("Record screen")
            self._tray_actions["stop_rec"].setEnabled(False)
        if state in ("idle", "processing") and self._rec_toolbar is not None:
            self._rec_toolbar.close()
            self._rec_toolbar = None
            self.tray.setToolTip(APP_NAME)
        if state == "recording":
            self._tray_actions["stop_rec"].setEnabled(True)

    def _mux_progress(self, frac):
        self.record_page.set_state("processing", extra=f"{int(frac * 100)}%")

    def _rec_finished(self, result):
        if result.ok:
            msg = f"Recording saved — {result.path}"
            if result.error:
                msg += f"\n{result.error}"
            self._toast(APP_NAME, msg)
            self._last_recording = result.path
        else:
            self._toast(APP_NAME, f"Recording failed: {result.error}")
        self.record_page.refresh_recent()
        self.capture_page.refresh_recent()
        if self.stack.currentIndex() == 2:
            self.gallery_page.refresh()

    # ---------- hotkeys ----------
    def _apply_hotkeys(self):
        s = self.settings
        self.hotkeys.apply_bindings({
            "snip": s.get("hotkey_snip"),
            "fullscreen": s.get("hotkey_fullscreen"),
            "window": s.get("hotkey_window"),
            "record": s.get("hotkey_record"),
            "stop": s.get("hotkey_stop"),
        })

    def _hotkey(self, action):
        if action == "snip":
            self.do_region_capture()
        elif action == "fullscreen":
            self.do_fullscreen_capture()
        elif action == "window":
            self.do_window_capture()
        elif action == "record":
            if self.recorder.is_active():
                self.recorder.stop()
            else:
                self.record_page.emit_start_request()
        elif action == "stop":
            if self.recorder.is_active():
                self.recorder.stop()

    def _on_setting(self, key):
        if key == "theme":
            apply_theme(QApplication.instance(), self.settings.get("theme"))
            for w in list(self._editors):
                if hasattr(w, "canvas"):
                    w.canvas.refresh_theme()
        elif key.startswith("hotkey_") and self.hotkeys.available:
            self._apply_hotkeys()
        elif key == "autostart":
            set_autostart(bool(self.settings.get("autostart")))

    # ---------- tray ----------
    def _tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_normal()

    def _tray_action(self, key):
        fns = {"snip": self.do_region_capture,
               "fullscreen": self.do_fullscreen_capture,
               "window": self.do_window_capture,
               "record": lambda: self.record_page.emit_start_request(),
               "stop_rec": self.recorder.stop}
        fns.get(key, lambda: None)()

    def _toast(self, title, msg):
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.showMessage(title, msg,
                                  QSystemTrayIcon.MessageIcon.Information, 4000)
        else:
            self.statusBar().showMessage(f"{title}: {msg}", 6000)

    def show_normal(self):
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e):
        if self.settings.get("close_to_tray", True):
            e.ignore()
            self.hide()
            self._toast(APP_NAME,
                        f"{APP_NAME} keeps running in the tray — "
                        "right-click the tray icon to quit.")
            return
        if self.recorder.is_active():
            r = QMessageBox.question(
                self, APP_NAME, "A recording is in progress. Quit anyway?",
                QMessageBox.Yes | QMessageBox.No)
            if r != QMessageBox.Yes:
                e.ignore()
                return
            self.recorder.stop()
        e.accept()

    def _really_quit(self):
        if self.recorder.is_active():
            self.recorder.stop()
        self.settings.get("close_to_tray", True)  # keep settings saved
        QApplication.quit()
