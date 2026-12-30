"""Gallery: browse screenshots & recordings with thumbnails and actions."""
import os
import threading
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QObject, QSize, QTimer
from PySide6.QtGui import QImage, QPixmap, QAction, QIcon
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QComboBox,
                               QLineEdit, QPushButton, QMenu, QMessageBox,
                               QInputDialog, QApplication, QAbstractItemView)

from app import APP_NAME
from app.utils import paths
from app.i18n import tr, trf
from app.utils.tools import format_size, copy_pixmap_to_clipboard
from app.utils.settings import get_settings
from app.ui.theme import icon

IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VID_EXTS = {".mp4", ".mkv", ".webm"}


class _LoaderSignals(QObject):
    thumb = Signal(str, QImage)


class _ThumbLoader(threading.Thread):
    def __init__(self, paths_list, signals):
        super().__init__(daemon=True)
        self.paths_list = paths_list
        self.signals = signals
        self.stop_flag = False

    def run(self):
        import cv2
        for path in self.paths_list:
            if self.stop_flag:
                return
            img = None
            ext = Path(path).suffix.lower()
            try:
                if ext in IMG_EXTS:
                    from PIL import Image
                    im = Image.open(path)
                    im.thumbnail((160, 160))
                    img = QImage(im.tobytes(), im.width, im.height,
                                 im.width * (len(im.getbands())),
                                 QImage.Format.Format_RGB888
                                 if im.mode == "RGB" else QImage.Format.Format_RGBA8888)
                elif ext in VID_EXTS:
                    cap = cv2.VideoCapture(path)
                    ok, frame = cap.read()
                    cap.release()
                    if ok:
                        h, w, ch = frame.shape
                        img = QImage(frame.data, w, h, ch * w,
                                     QImage.Format.Format_BGR888).copy()
            except Exception:
                img = None
            if img is not None and not img.isNull():
                try:
                    self.signals.thumb.emit(path, img)
                except RuntimeError:
                    return  # page was destroyed while loading


class GalleryPage(QWidget):
    def __init__(self, open_image_cb=None, open_video_cb=None):
        super().__init__()
        self.open_image_cb = open_image_cb
        self.open_video_cb = open_video_cb
        self._loader = None
        self._loader_signals = None
        self._files = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        top = QHBoxLayout()
        title = QLabel(tr("gallery.title"))
        title.setObjectName("heroTitle")
        top.addWidget(title)
        top.addStretch(1)
        s = get_settings()
        top.addWidget(QLabel(tr("gallery.sort")))
        self.sort_combo = QComboBox()
        for label, data in ((tr("sort.newest"), "newest"), (tr("sort.name"), "name"),
                            (tr("sort.size"), "size")):
            self.sort_combo.addItem(label, data)
        self.sort_combo.setCurrentIndex(
            {"newest": 0, "name": 1, "size": 2}.get(s.get("gallery_sort", "newest"), 0))
        self.sort_combo.currentIndexChanged.connect(
            lambda: (get_settings().set("gallery_sort",
                                        self.sort_combo.currentData()),
                     self.refresh()))
        top.addWidget(self.sort_combo)
        self.filter = QComboBox()
        self.filter.addItems([tr("filter.all"), tr("filter.screenshots"),
                              tr("filter.recordings"), tr("filter.exports")])
        self.filter.currentIndexChanged.connect(self.refresh)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("gallery.search"))
        self.search.setFixedWidth(200)
        self.search.textChanged.connect(self.refresh)
        self.refresh_btn = QPushButton(icon("md.refresh"), tr("gallery.refresh"))
        self.refresh_btn.clicked.connect(self.refresh)
        self.folder_btn = QPushButton(icon("md.folder_open"), tr("gallery.open_folder"))
        self.folder_btn.clicked.connect(self._open_folder)
        for w in (self.filter, self.search, self.refresh_btn, self.folder_btn):
            top.addWidget(w)
        lay.addLayout(top)

        self.list = QListWidget()
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setIconSize(QSize(140, 100))
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setSpacing(10)
        self.list.setWordWrap(True)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.itemDoubleClicked.connect(self._open_item)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        lay.addWidget(self.list, 1)

        self.status = QLabel("")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)

    # ---------- loading ----------
    def refresh(self):
        if self._loader is not None:
            self._loader.stop_flag = True
            self._loader = None
        roots_by_index = [
            [paths.screenshots_dir(), paths.recordings_dir(),
             paths.exports_dir()],
            [paths.screenshots_dir()],
            [paths.recordings_dir()],
            [paths.exports_dir()],
        ]
        roots = roots_by_index[self.filter.currentIndex()]
        q = self.search.text().strip().lower()
        files = []
        for root in roots:
            if not root.exists():
                continue
            for f in sorted(root.iterdir(),
                            key=lambda p: self._mtime(p), reverse=True):
                if f.suffix.lower() in IMG_EXTS | VID_EXTS:
                    if q and q not in f.name.lower():
                        continue
                    files.append(f)
        mode = self.sort_combo.currentData() or "newest"
        if mode == "name":
            files.sort(key=lambda p: p.name.lower())
        elif mode == "size":
            files.sort(key=lambda p: self._size(p), reverse=True)
        else:
            files.sort(key=lambda p: self._mtime(p), reverse=True)
        self._files = files
        self.list.clear()
        for f in files[:400]:
            it = QListWidgetItem(icon("md.insert_drive_file"), f.name)
            it.setData(Qt.ItemDataRole.UserRole, str(f))
            it.setToolTip(f"{f.name}\n{format_size(self._size(f))}")
            self.list.addItem(it)
        total = sum(self._size(f) for f in files)
        self.status.setText(trf("gallery.files", n=len(files),
                                size=format_size(total)))
        if files:
            self._loader_signals = _LoaderSignals()
            self._loader_signals.thumb.connect(self._set_thumb)
            self._loader = _ThumbLoader([str(f) for f in files[:120]],
                                        self._loader_signals)
            self._loader.start()

    def _mtime(self, p: Path) -> float:
        try:
            return p.stat().st_mtime
        except OSError:
            return 0.0

    def _size(self, f: Path) -> int:
        try:
            return f.stat().st_size
        except OSError:
            return 0

    def _set_thumb(self, path, img: QImage):
        for it in self.list.findItems(Path(path).name, Qt.MatchExactly):
            pm = QPixmap.fromImage(img)
            if pm.width() > 140 or pm.height() > 100:
                pm = pm.scaled(140, 100, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            it.setIcon(QIcon(pm))

    # ---------- actions ----------
    def _current_path(self):
        it = self.list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def _open_item(self, item):
        path = item.data(Qt.ItemDataRole.UserRole)
        ext = Path(path).suffix.lower()
        if ext in IMG_EXTS and self.open_image_cb:
            self.open_image_cb(path)
        elif ext in VID_EXTS and self.open_video_cb:
            self.open_video_cb(path)
        else:
            from app.utils.tools import open_path
            open_path(path)

    def _menu(self, pos):
        path = self._current_path()
        if not path:
            return
        menu = QMenu(self)
        ext = Path(path).suffix.lower()
        a_open = menu.addAction(icon("md.open_in_new"), tr("gallery.open"))
        if ext in IMG_EXTS and self.open_image_cb:
            a_edit = menu.addAction(icon("md.edit"), tr("gallery.edit_editor"))
        if ext in VID_EXTS and self.open_video_cb:
            a_vedit = menu.addAction(icon("md.videocam"), tr("gallery.open_veditor"))
        if ext in IMG_EXTS:
            a_copy = menu.addAction(icon("md.content_copy"), tr("gallery.copy_image"))
        a_reveal = menu.addAction(icon("md.folder"), tr("gallery.reveal"))
        a_rename = menu.addAction(icon("md.edit"), tr("gallery.rename"))
        a_cpath = menu.addAction(icon("md.link"), tr("gallery.copy_path"))
        a_share = menu.addAction(icon("md.share"), tr("gallery.share"))
        multi_imgs = all(
            Path(p).suffix.lower() in IMG_EXTS
            for p in self._selected_paths()) and len(self.list.selectedItems()) > 1
        a_pdfm = menu.addAction(icon("md.pdf"), tr("gallery.pdf_multi"))
        a_pdfm.setVisible(multi_imgs)
        menu.addSeparator()
        multi = len(self.list.selectedItems()) > 1
        a_del = menu.addAction(icon("md.delete"), tr("gallery.delete"))
        a_delm = None
        if multi:
            a_delm = menu.addAction(icon("md.delete"),
                                    tr("gallery.delete_multi"))
        chosen = menu.exec(self.list.mapToGlobal(pos))
        if chosen is None:
            return
        if chosen == a_open:
            from app.utils.tools import open_path
            open_path(path)
        elif chosen.name == tr("gallery.edit_editor"):
            self.open_image_cb(path)
        elif chosen.name == tr("gallery.open_veditor"):
            self.open_video_cb(path)
        elif chosen.name == tr("gallery.copy_image"):
            from app.utils.tools import load_pixmap
            pm = load_pixmap(path)
            if pm:
                copy_pixmap_to_clipboard(pm)
        elif chosen.name == tr("gallery.reveal"):
            from app.utils.tools import reveal_in_explorer
            reveal_in_explorer(path)
        elif chosen.name == tr("gallery.copy_path"):
            QApplication.clipboard().setText(path)
        elif chosen == a_share:
            self._share(path)
        elif chosen == a_pdfm:
            self._pdf_multi()
        elif chosen.name == tr("gallery.rename"):
            self._rename(path)
        elif chosen.name == tr("gallery.delete"):
            self._delete([path])
        elif a_delm is not None and chosen == a_delm:
            self._delete(self._selected_paths())

    def _rename(self, path):
        old = Path(path)
        name, ok = QInputDialog.getText(self, tr("gallery.rename"),
                                        tr("gallery.new_name"), text=old.name)
        if ok and name and name != old.name:
            try:
                new = old.with_name(name)
                old.rename(new)
                self.refresh()
            except Exception as ex:
                QMessageBox.warning(self, APP_NAME,
                                trf("gallery.rename_failed", err=ex))

    def _selected_paths(self):
        return [it.data(Qt.ItemDataRole.UserRole)
                for it in self.list.selectedItems()]

    def _share(self, path):
        self.status.setText(tr("share.uploading"))
        from app.utils.share import share_file_async

        def done(url, err):
            QTimer.singleShot(0, lambda: self._share_done(url, err))
        share_file_async(path, done)

    def _share_done(self, url, err):
        if url:
            QApplication.clipboard().setText(url)
            self.status.setText(trf("share.link_copied", url=url))
        else:
            self.status.setText(trf("share.failed", err=err))

    def _pdf_multi(self):
        from PySide6.QtGui import QImage
        from PySide6.QtWidgets import QFileDialog
        imgs = []
        for p in self._selected_paths():
            im = QImage(p)
            if not im.isNull():
                imgs.append(im)
        if not imgs:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, tr("gallery.pdf_multi"),
            str(paths.exports_dir() / "SnapForge.pdf"), "PDF (*.pdf)")
        if not path:
            return
        from app.utils.pdf import images_to_pdf
        if images_to_pdf(imgs, path):
            self.status.setText(trf("editor.saved", name=Path(path).name))
        else:
            QMessageBox.warning(self, APP_NAME, tr("editor.pdf_fail"))

    def _delete(self, paths):
        paths = [p for p in paths if p]
        if not paths:
            return
        if len(paths) == 1:
            msg = trf("gallery.delete_q", name=Path(paths[0]).name)
        else:
            msg = trf("gallery.delete_multi_q", n=len(paths))
        r = QMessageBox.question(
            self, APP_NAME, msg, QMessageBox.Yes | QMessageBox.No)
        if r != QMessageBox.Yes:
            return
        from app.core.windows_api import recycle_file
        errors = []
        for p in paths:
            try:
                # recycle bin first (recoverable); permanent delete as fallback
                if not recycle_file(p):
                    os.unlink(p)
            except Exception as ex:
                errors.append(f"{Path(p).name}: {ex}")
        self.refresh()
        if errors:
            QMessageBox.warning(self, APP_NAME,
                            trf("gallery.delete_failed", err="\n".join(errors[:5])))

    def _open_folder(self):
        from app.utils.tools import open_path
        open_path(paths.save_dir())

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()
