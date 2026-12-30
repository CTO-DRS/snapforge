"""Performance OSD during recording: CPU / RAM / live fps in a tiny
translucent card inside the recorded region. Uses psutil when available
and degrades to fps-only otherwise. Everything on it is captured in the
video like the annotation overlay."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QWidget, QHBoxLayout, QFrame, QLabel

from app.ui.theme import PALETTES


class PerfOSD(QWidget):
    def __init__(self, get_fps=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool
                         | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._get_fps = get_fps
        self._psutil = None
        try:
            import psutil
            self._psutil = psutil
        except Exception:
            self._psutil = None

        box = QFrame(self)
        box.setObjectName("card")
        self.label = QLabel("…")
        f = self.label.font()
        f.setPixelSize(13)
        f.setBold(True)
        self.label.setFont(f)
        self.label.setStyleSheet(f"color:{PALETTES['dark']['accent2']};")
        lay = QHBoxLayout(box)
        lay.setContentsMargins(12, 5, 12, 5)
        lay.addWidget(self.label)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(1000)
        self.adjustSize()

    def show_for_rect(self, rect):
        """Place inside the recorded region, top-left corner."""
        self.adjustSize()
        self.move(rect.x() + 12, rect.y() + 12)
        self.show()
        self.raise_()
        self.refresh()

    def refresh(self):
        parts = []
        cpu = ram = None
        if self._psutil is not None:
            try:
                cpu = int(self._psutil.cpu_percent(interval=None))
                ram = int(self._psutil.virtual_memory().percent)
            except Exception:
                cpu = ram = None
        if cpu is not None:
            parts.append(f"CPU {cpu}%")
        if ram is not None:
            parts.append(f"RAM {ram}%")
        if self._get_fps is not None:
            try:
                fps = self._get_fps()
                if fps > 0.5:
                    parts.append(f"{int(round(fps))} fps")
            except Exception:
                pass
        self.label.setText("  ·  ".join(parts) if parts else "—")
        self.adjustSize()
