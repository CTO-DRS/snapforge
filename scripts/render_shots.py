"""Render real UI screenshots of SnapForge (offscreen Qt rendering).
App windows are genuine renders of the code; the fake desktop content
inside editor/overlay is synthetic because the sandbox has no display."""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = Path("/tmp/render/shots")
OUT.mkdir(parents=True, exist_ok=True)

from PIL import Image, ImageDraw


def fake_desktop(w=1600, h=900, variant=0):
    """Synthetic believable desktop screenshot used as demo content."""
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    c1, c2 = (28, 34, 62), (84, 56, 152)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(
            int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    # taskbar
    d.rectangle([0, h - 44, w, h], fill=(18, 20, 30))
    d.ellipse([12, h - 36, 36, h - 12], fill=(90, 110, 240))
    for i in range(7):
        x = 60 + i * 52
        d.rounded_rectangle([x, h - 36, x + 34, h - 10], 6,
                            fill=(60 + 14 * i, 70, 110))
    d.rounded_rectangle([w - 190, h - 36, w - 14, h - 10], 8,
                        fill=(40, 44, 60))
    # browser window
    bx, by, bw, bh = 120, 90 + (10 if variant else 0), 980, 640
    d.rounded_rectangle([bx, by, bx + bw, by + bh], 12, fill=(244, 246, 252))
    d.rounded_rectangle([bx, by, bx + bw, by + 52], 12, fill=(224, 228, 240))
    d.rectangle([bx, by + 40, bx + bw, by + 52], fill=(224, 228, 240))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([bx + 16 + i * 26, by + 18, bx + 32 + i * 26, by + 34], fill=c)
    d.rounded_rectangle([bx + 110, by + 14, bx + bw - 30, by + 40], 14,
                        fill=(255, 255, 255))
    d.text((bx + 128, by + 20), "https://docs.snapforge.app/getting-started",
           fill=(90, 96, 120))
    d.text((bx + 28, by + 74), "Getting started with SnapForge",
           fill=(30, 34, 48))
    y0 = by + 110
    words = [("Open the Capture page and press ", (70, 76, 96)),
             ("Ctrl+Alt+S", (200, 60, 90)),
             (" to snip any region.", (70, 76, 96))]
    x = bx + 28
    for t, c in words:
        d.text((x, y0), t, fill=c)
        x += d.textlength(t)
    d.rectangle([bx + 24, y0 - 6, x + 8, y0 + 22], fill=(255, 214, 92, 90))
    lines = [
        "1. Choose what you want to capture - region, full screen or a window.",
        "2. Annotate with arrows, text and step numbers.",
        "3. Blur anything private before you share it.",
        "",
        "Reporting account: billing@acme-corp.example  ·  key: 4F2A-99KX",
        "",
        "SnapForge keeps everything local. No cloud, no telemetry.",
    ]
    for i, line in enumerate(lines):
        d.text((bx + 28, y0 + 36 + i * 30), line, fill=(70, 76, 96))
    # code window
    cx, cy = bx + bw - 60, by + 200
    d.rounded_rectangle([cx, cy, cx + 470, cy + 380], 10, fill=(30, 32, 44))
    d.rounded_rectangle([cx, cy, cx + 470, cy + 30], 10, fill=(44, 48, 66))
    d.rectangle([cx, cy + 20, cx + 470, cy + 30], fill=(44, 48, 66))
    code = ["def capture(region):", "    shot = screen.grab(region)",
            "    shot.annotate(step_numbers=True)", "    return shot"]
    for i, line in enumerate(code):
        d.text((cx + 16, cy + 44 + i * 24), line, fill=(140, 200, 160))
    return img


def shot(widget, name, wait=140):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    deadline = time.time() + wait / 1000
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)
    widget.grab().save(str(OUT / name))
    print("shot:", name)


def main():
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QImage, QPixmap, QIcon, QColor
    from PySide6.QtCore import QRect, QPoint, QSize

    app = QApplication.instance() or QApplication(sys.argv)
    from app.ui.theme import apply_theme
    apply_theme(app, "dark")

    # ---- demo content on disk so gallery/recents show thumbnails ----
    shots_dir = Path.home() / "Pictures/SnapForge/Screenshots"
    recs_dir = Path.home() / "Pictures/SnapForge/Recordings"
    shots_dir.mkdir(parents=True, exist_ok=True)
    recs_dir.mkdir(parents=True, exist_ok=True)
    import cv2
    import numpy as np
    for f in recs_dir.glob("test*"):  # clean smoke-test artifacts
        f.unlink(missing_ok=True)
    fake = fake_desktop()
    fake.save(shots_dir / "Snap_20261229_101015.png")
    fake_desktop(variant=1).save(shots_dir / "Snap_20261229_114530.png")
    img2 = fake_desktop(variant=1).crop((0, 0, 900, 620))
    img2.save(shots_dir / "Snap_20261229_140208.png")
    for name, hue in (("Recording_20261229_105812.mp4", 140),
                      ("Recording_20261229_123301.mp4", 12)):
        vw = cv2.VideoWriter(str(recs_dir / name),
                             cv2.VideoWriter_fourcc(*"mp4v"), 15, (640, 400))
        for i in range(45):
            fr = np.zeros((400, 640, 3), np.uint8)
            fr[:, :, 0] = 60 + (i * 3) % 120
            fr[:, :, 2] = hue
            cv2.circle(fr, (80 + i * 10, 200), 40, (255, 255, 255), -1)
            vw.write(fr)
        vw.release()

    # ---- 1) main window — capture page ----
    from app.ui.main_window import MainWindow
    win = MainWindow()
    win.resize(1000, 650)
    win.capture_page.refresh_recent()
    shot(win, "01_capture_home.png")

    # ---- 2) record page ----
    win.sidebar.setCurrentRow(1)
    shot(win, "02_record_page.png")

    # ---- 3) gallery with real thumbnails ----
    win.sidebar.setCurrentRow(2)
    win.gallery_page.refresh()
    for _ in range(40):
        app.processEvents()
        time.sleep(0.05)
    win.resize(1000, 700)
    shot(win, "03_gallery.png")

    # ---- 4) settings ----
    win.sidebar.setCurrentRow(3)
    shot(win, "04_settings.png")

    # ---- 5) editor with annotations over demo shot ----
    from app.ui.editor import EditorWindow
    base = QImage(str(shots_dir / "Snap_20261229_101015.png"))
    ed = EditorWindow(base)
    ed.resize(1240, 760)
    ed.canvas._commit({"t": "marker", "pts": [(146, 172), (500, 172)],
                       "c": "#ffb020", "w": 6})
    ed.canvas._commit({"t": "text", "p": (560, 130),
                       "s": "Click here first", "c": "#ffb020", "size": 30})
    ed.canvas._commit({"t": "num", "p": (128, 250), "n": 1, "c": "#ff4d5e"})
    ed.canvas._commit({"t": "num", "p": (1022, 330), "n": 2, "c": "#ff4d5e"})
    ed.canvas._commit({"t": "arrow", "p1": (640, 600), "p2": (420, 230),
                       "c": "#ff4d5e", "w": 4})
    ed.canvas._commit({"t": "blur", "r": (146, 346, 640, 24)})
    ed.canvas._commit({"t": "text", "p": (800, 332),
                       "s": "hidden for privacy", "c": "#8b91a7", "size": 20})
    ed.canvas._commit({"t": "rect", "r": (1030, 280, 490, 400),
                       "c": "#22c3ae", "w": 3, "f": False})
    ed.set_tool("pen")
    ed.canvas.fit()
    app.processEvents()
    shot(ed, "05_image_editor.png")

    # ---- 6) video editor ----
    from app.ui.video_editor import VideoEditorWindow
    ve = VideoEditorWindow(str(recs_dir / "Recording_20261229_105812.mp4"))
    ve.preview.crop = QRect(60, 60, 420, 260)
    ve._crop_chosen(ve.preview.crop)
    ve.resize(1240, 760)
    shot(ve, "06_video_editor.png")

    # ---- 7) region overlay: selecting (crosshair + magnifier) and confirm ----
    from app.ui.region_overlay import SelectionSession, _Overlay

    def make_overlay():
        s = SelectionSession("region")
        o = _Overlay(s, app.primaryScreen())
        dimg = QImage(str(shots_dir / "Snap_20261229_101015.png"))
        o._frozen = dimg
        o._frozen_pm = QPixmap.fromImage(dimg)
        o._dpr = 1.0
        o.setGeometry(0, 0, 1600, 900)
        s.overlays = [o]
        o.show()
        app.processEvents()
        return s, o

    s1, o1 = make_overlay()
    s1.rect = QRect(360, 200, 760, 440)
    s1.state = "selecting"
    o1.cursor_pos = QPoint(1120, 640)
    app.processEvents()
    shot(o1, "07_region_select.png")
    o1.close()
    s2, o2 = make_overlay()
    s2.rect = QRect(360, 200, 760, 440)
    s2.state = "adjusting"
    o2.cursor_pos = QPoint(740, 420)
    s2._show_bar(o2)
    s2._bar_size.setText("760 × 440")
    s2._place_bar(o2)
    app.processEvents()
    shot(o2, "08_region_confirm.png")
    o2.close()

    # ---- 8) countdown ----
    from app.ui.rec_widgets import CountdownOverlay, RecToolbar
    cd = CountdownOverlay(3)
    cd.setGeometry(0, 0, 1000, 620)
    cd.show()
    app.processEvents()
    shot(cd, "09_countdown.png")
    cd.close()

    # ---- 9) recording toolbar ----
    tb = RecToolbar()
    tb.show()
    app.processEvents()
    shot(tb, "10_rec_toolbar.png")
    tb.close()

    # ---- 10) light theme ----
    apply_theme(app, "light")
    win.sidebar.setCurrentRow(0)
    win.capture_page.refresh_recent()
    shot(win, "11_light_theme.png")
    apply_theme(app, "dark")

    # ---- 12) Arabic RTL UI ----
    from app.utils.settings import get_settings as _gs
    from app.i18n import apply_language
    _gs().set("language", "ar")
    apply_language(app)
    win_ar = MainWindow()
    win_ar.resize(1000, 650)
    win_ar.capture_page.refresh_recent()
    shot(win_ar, "12_ar_capture_home.png")
    win_ar.sidebar.setCurrentRow(1)
    shot(win_ar, "13_ar_record.png")
    win_ar.sidebar.setCurrentRow(3)
    shot(win_ar, "14_ar_settings.png")
    win_ar.close()
    _gs().set("language", "en")
    apply_language(app)

    # ---- 13) pin window over fake desktop ----
    from app.ui.pin_window import PinWindow
    pin = PinWindow(QImage(str(shots_dir / "Snap_20261229_140208.png")))
    pin.move(420, 260)
    pin.show()
    app.processEvents()
    shot(pin, "15_pin_window.png")
    pin.close()

    win.close()
    ed.close()
    ve.close()
    print("done ->", OUT)


if __name__ == "__main__":
    main()
