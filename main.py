"""SnapForge entry point."""
import sys

from PySide6.QtCore import Qt, QLockFile
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from app import APP_NAME, ORG_NAME, APP_VERSION
from app.utils import paths


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationVersion(APP_VERSION)
    icon_path = paths.asset("icon.png")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    lock = QLockFile(str(paths.lock_file()))
    if not lock.tryLock(200):
        QMessageBox.information(
            None, APP_NAME,
            f"{APP_NAME} is already running — check the system tray.")
        return 0

    # clean stale temp files from any previous crashed session (>24h old)
    import time as _time
    for _f in paths.tmp_dir().glob("*"):
        try:
            if _f.is_file() and _f.stat().st_mtime < _time.time() - 86400:
                _f.unlink()
        except Exception:
            pass

    from app.utils.settings import get_settings
    from app.ui.theme import apply_theme
    from app.i18n import apply_language
    settings = get_settings()
    apply_theme(app, settings.get("theme"))
    apply_language(app)

    from app.ui.main_window import MainWindow
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
