"""Main window: navigation, tray, global hotkeys, capture & record flows."""
import threading

from PySide6.QtCore import Qt, QSize, QTimer, Signal, QObject
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
                               QListWidget, QListWidgetItem, QStackedWidget,
                               QSystemTrayIcon, QMenu, QMessageBox, QLabel,
                               QApplication)

from app import APP_NAME, APP_VERSION
from app.core import capture
from app.core.hotkeys import HotkeyManager
from app.core.recorder import Recorder, RecorderConfig
from app.core.windows_api import set_autostart
from app.i18n import tr, trf
from app.utils import paths
from app.utils import updates
from app.utils.settings import get_settings
from app.utils.tools import (copy_pixmap_to_clipboard, timestamp_str,
                             open_path)
from app.ui.theme import icon, apply_theme
from app.ui.region_overlay import select as select_region_overlay
from app.ui.rec_widgets import RecToolbar, run_countdown
from app.ui.annotation_overlay import AnnotationOverlay
from app.ui.perf_osd import PerfOSD
from app.ui.scroll_progress import ScrollProgressCard
from app.ui.editor import EditorWindow
from app.ui.video_editor import VideoEditorWindow
from app.ui.pin_window import PinWindow
from app.ui.quick_popup import QuickPopup
from app.ui.gallery import GalleryPage
from app.ui.pages import CapturePage, RecordPage, SettingsPage


class _UpdateToast(QObject):
    """Marshals the update-check thread result to the Qt main thread."""
    newer = Signal(str, str)
    up_to_date = Signal()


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
        self._pins: list[QWidget] = []
        self._rec_toolbar: RecToolbar | None = None
        self._anno_overlay: AnnotationOverlay | None = None
        self._perf_osd: PerfOSD | None = None
        self._rec_region_logical = None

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
        for label_key, ico in (("nav.capture", "md.photo_camera"),
                               ("nav.record", "md.videocam"),
                               ("nav.gallery", "md.photo_library"),
                               ("nav.settings", "md.settings")):
            it = QListWidgetItem(icon(ico), tr(label_key))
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
        for label_key, key in (("tray.snip", "snip"),
                               ("tray.fullscreen", "fullscreen"),
                               ("tray.window", "window"),
                               ("tray.pin", "pin"),
                               ("tray.scroll", "scroll"),
                               ("tray.record", "record"),
                               ("tray.stop", "stop_rec")):
            a = menu.addAction(tr(label_key))
            self._tray_actions[key] = a
            a.triggered.connect(lambda _=False, k=key: self._tray_action(k))
        menu.addSeparator()
        a_open = menu.addAction(tr("tray.open"))
        a_open.triggered.connect(self.show_normal)
        self._tray_autocopy = menu.addAction(tr("tray.autocopy"))
        self._tray_autocopy.setCheckable(True)
        self._tray_autocopy.setChecked(bool(self.settings.get("auto_copy")))
        self._tray_autocopy.toggled.connect(
            lambda v: self.settings.set("auto_copy", v))
        a_folder = menu.addAction(icon("md.folder_open"), tr("tray.open_folder"))
        a_folder.triggered.connect(
            lambda: open_path(paths.save_dir()))
        a_updates = menu.addAction(icon("md.refresh"), tr("tray.check_updates"))
        a_updates.triggered.connect(self._tray_check_updates)
        a_quit = menu.addAction(tr("tray.quit"))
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
        self.capture_page.pinRequested.connect(self.do_region_pin)
        self.capture_page.scrollRequested.connect(self.do_scroll_capture)
        self.capture_page.textGrabRequested.connect(self.do_text_grab)
        self.capture_page.pasteRequested.connect(self._paste_from_clipboard)
        self.capture_page.recordRequested.connect(self._goto_record)
        self.capture_page.recentOpened.connect(self._open_any_file)
        self.record_page.startRequested.connect(self.start_record_from_config)
        self.recorder.stateChanged.connect(self._rec_state)
        self.recorder.error.connect(self._rec_error)
        self.recorder.muxProgress.connect(self._mux_progress)
        self.recorder.finished.connect(self._rec_finished)
        self.settings.changed.connect(self._on_setting)

        # ---------- drag & drop image/video files ----------
        self.setAcceptDrops(True)

        # ---------- quick-capture popup ----------
        self.quick = QuickPopup()
        self.quick.actionChosen.connect(self._quick_action)

        # ---------- hotkeys ----------
        if self.hotkeys.start():
            self.hotkeys.triggered.connect(self._hotkey)
            self._apply_hotkeys()
        self.statusBar().showMessage(
            tr("status.hotkeys_on") if self.hotkeys.available
            else tr("status.hotkeys_off"))

        # ---------- update check (non-blocking, silent on failure) ----------
        self._update_toast = _UpdateToast()
        self._update_toast.newer.connect(self._notify_new_version)
        self._update_toast.up_to_date.connect(
            lambda: self._toast(APP_NAME, trf("updates.up_to_date",
                                             v=APP_VERSION)))
        QTimer.singleShot(5000, lambda: updates.check_async(
            lambda tag, url: self._update_toast.newer.emit(tag, url)))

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

    # ---------- capture helpers ----------
    def _capture_busy(self) -> bool:
        if self.recorder.is_active():
            self._toast(APP_NAME, tr("toast.stop_first"))
            return True
        return False

    def _capture_delay(self):
        """Countdown requested from the capture page (0 = immediate)."""
        try:
            d = int(self.capture_page.delay.value())
        except Exception:
            d = 0
        if d > 0:
            run_countdown(d)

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
        self._capture_delay()
        self.hide() if self.isVisible() else None
        img = capture.grab_entire_desktop()
        self.show_normal()
        self._handle_capture(img)

    def do_window_capture(self):
        if self._capture_busy():
            return
        self._capture_delay()
        self.hide() if self.isVisible() else None
        sel = select_region_overlay("window")
        if not sel:
            self.show_normal()
            return
        img = capture.grab_region(sel["rect"])
        self.show_normal()
        self._handle_capture(img)

    def do_region_pin(self):
        if self._capture_busy():
            return
        self.hide() if self.isVisible() else None
        sel = select_region_overlay("region")
        if not sel:
            self.show_normal()
            return
        img = capture.grab_region(sel["rect"])
        self.show_normal()
        if img is None:
            self._toast(APP_NAME, tr("toast.capture_failed"))
            return
        self._make_pin(img)

    def do_scroll_capture(self):
        """Automatic scrolling capture: select a region, the app scrolls,
        captures and stitches until the page bottom is reached."""
        if self._capture_busy():
            return
        was_visible = self.isVisible()
        self.hide() if was_visible else None
        sel = select_region_overlay("region")
        if not sel:
            self.show_normal()
            return
        # stay hidden while scrolling so nothing covers the page
        card = ScrollProgressCard()
        card.show_for_rect(sel["rect"])

        def work():
            from app.utils.scroll_capture import ScrollSession, scroll_wheel_at
            rect = sel["rect"]
            ph = sel["physical"]
            cx = ph["left"] + ph["width"] // 2
            cy = ph["top"] + ph["height"] // 2

            def grab():
                return capture.grab_region(rect)

            session = ScrollSession(grab, lambda: scroll_wheel_at(cx, cy),
                                    should_cancel=card.cancelled,
                                    progress_cb=lambda _n: card.refresh())
            img = session.run()
            user_cancelled = card.cancelled()
            card.deleteLater()

            def done():
                if user_cancelled:
                    if img is not None and not img.isNull():
                        self.open_image_in_editor(img)
                    return
                self.show_normal()
                if img is None or img.isNull():
                    self._toast(APP_NAME, tr("toast.capture_failed"))
                else:
                    self.open_image_in_editor(img)
            QTimer.singleShot(0, done)
        threading.Thread(target=work, daemon=True).start()

    def do_text_grab(self):
        """Text Grab: select a region -> OCR -> text straight to the
        clipboard (PowerToys-style flow, no editor round-trip)."""
        if self._capture_busy():
            return
        was_visible = self.isVisible()
        self.hide() if was_visible else None
        sel = select_region_overlay("region")
        if not sel:
            self.show_normal()
            return
        img = capture.grab_region(sel["rect"])
        self.show_normal()
        if img is None or img.isNull():
            self._toast(APP_NAME, tr("toast.capture_failed"))
            return
        from app.core import ocr
        if not ocr.available():
            self._toast(APP_NAME, tr("editor.ocr_unavailable"))
            return
        self.statusBar().showMessage(tr("editor.ocr_running"))

        def work():
            from app.utils.settings import get_settings
            lang = get_settings().get("ocr_lang", "eng")
            try:
                text = ocr.extract_text(img, lang) or ""
            except Exception as e:
                text = ""
                err = str(e)[:200]
            else:
                err = ""
            QTimer.singleShot(0, lambda: self._text_grab_done(text, err))
        threading.Thread(target=work, daemon=True).start()

    def _text_grab_done(self, text, err):
        self.statusBar().showMessage("", 0)
        text = (text or "").strip()
        if err:
            self._toast(APP_NAME, trf("editor.ocr_failed", err=err))
            return
        if not text:
            self._toast(APP_NAME, tr("editor.ocr_empty"))
            return
        from app.utils.tools import copy_text_to_clipboard
        copy_text_to_clipboard(text)
        preview = text[:80] + ("…" if len(text) > 80 else "")
        self._toast(APP_NAME, trf("toast.textgrab_done", preview=preview))
        self.statusBar().showMessage(preview, 10000)

    def _make_pin(self, img):
        pin = PinWindow(img)
        pin.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        pin.destroyed.connect(lambda *_: self._forget_pin(pin))
        self._pins.append(pin)
        screen_geo = self.screen().geometry() if self.screen() else None
        if screen_geo:
            pin.move(screen_geo.center().x() - pin.width() // 2,
                     screen_geo.center().y() - pin.height() // 2)
        pin.show()
        pin.raise_()

    def _forget_pin(self, pin):
        if pin in self._pins:
            self._pins.remove(pin)

    def _paste_from_clipboard(self):
        pm = QApplication.clipboard().pixmap()
        if pm is None or pm.isNull():
            self._toast(APP_NAME, tr("toast.clip_empty"))
            return
        self.open_image_in_editor(pm.toImage())

    def _handle_capture(self, img):
        if img is None:
            self._toast(APP_NAME, tr("toast.capture_failed"))
            return
        if self.settings.get("auto_open_editor", True):
            # editor path: hand over the clean image, user decides the output
            if self.settings.get("auto_copy"):
                copy_pixmap_to_clipboard(img)
            self.open_image_in_editor(img)
        else:
            # quick-save path: stamp watermark, then copy + save
            from app.utils.tools import apply_watermark
            img = apply_watermark(img)
            if self.settings.get("auto_copy"):
                copy_pixmap_to_clipboard(img)
            fmt = self.settings.get("img_format", "png")
            path = paths.unique_path(paths.screenshots_dir(),
                                     f"Snap_{timestamp_str()}", fmt)
            if img.save(str(path), fmt.upper(),
                        self.settings.get("jpg_quality", 92)):
                self._toast(APP_NAME,
                            trf("toast.shot_saved", name=path.name))
                self.capture_page.refresh_recent()
                if self.stack.currentIndex() == 2:
                    self.gallery_page.refresh()
            else:
                self._toast(APP_NAME, tr("toast.save_failed"))

    def open_image_in_editor(self, source):
        from PySide6.QtGui import QImage
        if isinstance(source, str):
            img = QImage(source)
            if img.isNull():
                self._toast(APP_NAME, trf("toast.open_failed", path=source))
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
        self._toast(APP_NAME, trf("editor.saved", name=path))
        self.capture_page.refresh_recent()
        if self.stack.currentIndex() == 2:
            self.gallery_page.refresh()

    def _forget_editor(self, w):
        if w in self._editors:
            self._editors.remove(w)

    # ---------- recording ----------
    def _rec_error(self, msg):
        if msg == "camera":
            msg = tr("toast.webcam_stopped")
        elif msg == "no_webcam":
            msg = tr("toast.no_webcam")
        elif msg.startswith("webcam: "):
            msg = trf("toast.webcam_failed", err=msg[8:])
        self._toast(APP_NAME, msg)

    def start_record_from_config(self, cfg: dict):
        if self.recorder.is_active():
            self._toast(APP_NAME, tr("toast.already_rec"))
            return
        if cfg.get("source") == "region":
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
                self._toast(APP_NAME, tr("toast.no_monitor"))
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
            out_dir=paths.recordings_dir(), basename="Recording",
            webcam=bool(cfg.get("webcam", False)),
            webcam_size=cfg.get("webcam_size", "medium"),
            webcam_pos=cfg.get("webcam_pos", "br"))
        if self.recorder.start(rcfg):
            tb = RecToolbar(get_fps=lambda: self.recorder.actual_fps())
            tb.pauseToggled.connect(self._rec_pause_toggled)
            tb.annotateToggled.connect(self._toggle_annotation)
            tb.osdToggled.connect(self._toggle_osd)
            tb.stopClicked.connect(self.recorder.stop)
            self._rec_toolbar = tb
            self._rec_region_logical = logical_rect
            tb.place_for_rect(logical_rect)
            tb.show()
            tb.raise_()
            if self.settings.get("rec_perf_osd", False):
                tb.osd_btn.setChecked(True)
            self.tray.setToolTip(f"{APP_NAME} — {tr('state.recording').format(t='').strip()}")
            self._rec_state("recording")
        else:
            self._toast(APP_NAME, tr("toast.cant_start"))

    def _rec_pause_toggled(self, paused):
        if paused:
            self.recorder.pause()
        else:
            self.recorder.resume()

    def _toggle_annotation(self, on):
        """Live draw mode: transparent overlay over the recorded region —
        what is drawn is captured by the recorder directly."""
        if on and self._rec_toolbar is not None:
            if self._anno_overlay is None:
                self._anno_overlay = AnnotationOverlay()
                self._anno_overlay.closed.connect(self._anno_closed)
            self._anno_overlay.show_for_rect(self._rec_region_logical)
            self._rec_toolbar.raise_()
            self._toast(APP_NAME, tr("rec.annotate_active"))
        elif self._anno_overlay is not None:
            self._anno_overlay.exit_mode()

    def _anno_closed(self):
        if self._rec_toolbar is not None:
            self._rec_toolbar.anno_btn.setChecked(False)

    def _toggle_osd(self, on):
        self.settings.set("rec_perf_osd", bool(on))
        if on and self._rec_toolbar is not None:
            if self._perf_osd is None:
                self._perf_osd = PerfOSD(
                    get_fps=lambda: self.recorder.actual_fps())
            self._perf_osd.show_for_rect(self._rec_region_logical)
            self._rec_toolbar.raise_()
        elif self._perf_osd is not None:
            self._perf_osd.close()
            self._perf_osd = None

    def _rec_state(self, state):
        self.record_page.set_state(state, self.recorder.elapsed())
        if state in ("recording", "paused"):
            self._tray_actions["record"].setText(tr("tray.stop"))
            self._tray_actions["stop_rec"].setEnabled(True)
        else:
            self._tray_actions["record"].setText(tr("tray.record"))
            self._tray_actions["stop_rec"].setEnabled(False)
        if state in ("idle", "processing") and self._rec_toolbar is not None:
            self._rec_toolbar.close()
            self._rec_toolbar = None
            if self._anno_overlay is not None:
                self._anno_overlay.exit_mode()
                self._anno_overlay = None
            if self._perf_osd is not None:
                self._perf_osd.close()
                self._perf_osd = None
            self.tray.setToolTip(APP_NAME)

    def _mux_progress(self, frac):
        self.record_page.set_state("processing", extra=f"{int(frac * 100)}%")

    def _rec_finished(self, result):
        if result.ok:
            msg = trf("toast.rec_saved", path=result.path)
            if result.error:
                msg += f"\n{result.error}"
            self._toast(APP_NAME, msg)
        else:
            self._toast(APP_NAME,
                        trf("toast.rec_failed", err=result.error))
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
            "quick": s.get("hotkey_quick"),
            "textgrab": s.get("hotkey_textgrab"),
        })

    def _hotkey(self, action):
        if action == "snip":
            self.do_region_capture()
        elif action == "fullscreen":
            self.do_fullscreen_capture()
        elif action == "window":
            self.do_window_capture()
        elif action == "quick":
            if self.quick.isVisible() and not self.quick._fully_hidden:
                self.quick.hide_popup()
            else:
                self.quick.popup()
        elif action == "textgrab":
            self.do_text_grab()
        elif action == "record":
            if self.recorder.is_active():
                self.recorder.stop()
            else:
                self.record_page.emit_start_request()
        elif action == "stop":
            if self.recorder.is_active():
                self.recorder.stop()

    def _quick_action(self, key):
        if key == "snip":
            self.do_region_capture()
        elif key == "fullscreen":
            self.do_fullscreen_capture()
        elif key == "window":
            self.do_window_capture()
        elif key == "pin":
            self.do_region_pin()
        elif key == "paste":
            self._paste_from_clipboard()
        elif key == "record":
            self.record_page.emit_start_request()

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
        elif key == "auto_copy" and hasattr(self, "_tray_autocopy"):
            self._tray_autocopy.setChecked(bool(self.settings.get("auto_copy")))

    # ---------- updates ----------
    def _notify_new_version(self, tag, url):
        self._toast(APP_NAME, trf("toast.new_version", v=tag, url=url))
        self.statusBar().showMessage(f"{tag} — {url}", 15000)

    def _tray_check_updates(self):
        self._toast(APP_NAME, tr("updates.checking"))

        def work():
            try:
                tag, url = updates.latest_release()
                if updates.is_newer(tag):
                    self._update_toast.newer.emit(tag, url)
                else:
                    self._up_to_date_toast.emit()
            except Exception:
                self._toast(APP_NAME, tr("updates.check_failed"))
        threading.Thread(target=work, daemon=True).start()

    # ---------- tray ----------
    def _tray_activated(self, reason):
        # left-click or double-click both open the window (Windows convention)
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_normal()

    def _tray_action(self, key):
        fns = {"snip": self.do_region_capture,
               "fullscreen": self.do_fullscreen_capture,
               "window": self.do_window_capture,
               "pin": self.do_region_pin,
               "scroll": self.do_scroll_capture,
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
        # activation from another process needs a second pass on Windows
        QTimer.singleShot(60, self.activateWindow)

    # ---------- drag & drop ----------
    _IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
    _VID_EXT = {".mp4", ".mkv", ".webm"}

    def dragEnterEvent(self, e):
        ok = False
        for url in e.mimeData().urls():
            from pathlib import Path
            ext = Path(url.toLocalFile()).suffix.lower()
            if ext in self._IMG_EXT | self._VID_EXT:
                ok = True
                break
        if ok:
            e.acceptProposedAction()

    def dropEvent(self, e):
        from pathlib import Path
        for url in e.mimeData().urls():
            path = url.toLocalFile()
            ext = Path(path).suffix.lower()
            if ext in self._IMG_EXT:
                self.open_image_in_editor(path)
                break
            if ext in self._VID_EXT:
                self.open_video_in_editor(path)
                break

    def closeEvent(self, e):
        if self.settings.get("close_to_tray", True):
            e.ignore()
            self.hide()
            self._toast(APP_NAME, trf("toast.tray_hint", app=APP_NAME))
            return
        if self.recorder.is_active():
            r = QMessageBox.question(
                self, APP_NAME, tr("toast.quit_q"),
                QMessageBox.Yes | QMessageBox.No)
            if r != QMessageBox.Yes:
                e.ignore()
                return
            self.recorder.stop()
        e.accept()

    def _really_quit(self):
        if self.recorder.is_active():
            self.recorder.stop()
        QApplication.quit()
