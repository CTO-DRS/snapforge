"""SnapForge entry point.

Single-instance handling: a second launch connects to a local IPC server
and asks the running instance to show its window, then exits silently —
no "already running" dialog, and no stale-lock false positives after a
crash (QLockFile is no longer used).
"""
import getpass
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app import APP_NAME, ORG_NAME, APP_VERSION
from app.utils import paths

# per-user pipe/socket name so different Windows accounts don't collide
INSTANCE_KEY = f"snapforge-{getpass.getuser()}"


def _activate_existing_instance() -> bool:
    """If another SnapForge instance is already running, ask it to show its
    window and return True (the caller must exit silently)."""
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE_KEY)
    if not sock.waitForConnected(300):
        return False  # no live instance (dead sockets are cleaned below)
    sock.write(b"activate\n")
    sock.flush()
    sock.waitForBytesWritten(300)
    sock.disconnectFromServer()
    return True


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

    # ---- single instance: second launch just opens the running window ----
    if _activate_existing_instance():
        return 0
    QLocalServer.removeServer(INSTANCE_KEY)  # stale socket from a crash
    server = QLocalServer()
    if not server.listen(INSTANCE_KEY):
        # another instance may have grabbed the name in a startup race —
        # try to activate it; if that fails too, just keep running normally
        if _activate_existing_instance():
            return 0
        server = None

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
    if settings.get("start_minimized", False):
        # tray icon is live; the window opens via the tray / second launch
        win.hide()
    else:
        win.show()

    # second launches land here: any incoming IPC = "show the window"
    if server is not None:
        def _on_conn():
            while True:
                conn = server.nextPendingConnection()
                if conn is None:
                    break
                conn.readyRead.connect(lambda c=conn: c.readAll())
                # a bare connection is already a reliable activation signal;
                # defer so the payload (if any) is drained first
                QTimer.singleShot(80, win.show_normal)
        server.newConnection.connect(_on_conn)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
