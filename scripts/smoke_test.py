"""Headless smoke test: imports, UI construction, editor pipeline,
recorder pipeline (fake grabber + wav), ffmpeg mux, video editor ops.
Run with QT_QPA_PLATFORM=offscreen."""
import os
import sys
import wave
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("XDG_RUNTIME_DIR", "/tmp/xdg")
Path("/tmp/xdg").mkdir(exist_ok=True)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

failures = []


def check(name, fn):
    try:
        fn()
        print(f"  ✓ {name}")
    except Exception as e:
        import traceback
        traceback.print_exc()
        failures.append((name, e))
        print(f"  ✗ {name}: {e}")


def main():
    print("== imports ==")
    check("core modules", lambda: (
        __import__("app.core.capture"),
        __import__("app.core.recorder"),
        __import__("app.core.hotkeys"),
        __import__("app.core.windows_api"),
        __import__("app.utils.tools"),
        __import__("app.utils.settings"),
        __import__("app.utils.paths")))
    check("ffmpeg available", lambda: (
        None if __import__("app.utils.tools", fromlist=["ffmpeg_exe"]).ffmpeg_exe()
        else (_ for _ in ()).throw(RuntimeError("no ffmpeg"))))

    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv)
    from app.ui.theme import apply_theme
    apply_theme(app, "dark")

    print("== UI construction ==")
    from app.ui.main_window import MainWindow
    win = MainWindow()
    win.resize(1000, 600)
    app.processEvents()
    for i in range(4):
        win.sidebar.setCurrentRow(i)
        app.processEvents()

    print("== editor pipeline ==")
    os.makedirs("/tmp/render", exist_ok=True)
    from PySide6.QtGui import QImage, QColor
    from app.ui.editor import EditorWindow
    test_img = QImage(640, 400, QImage.Format.Format_ARGB32)
    test_img.fill(QColor("#204060"))
    ed = EditorWindow(test_img)
    ed.canvas._commit({"t": "pen", "pts": [(10, 10), (100, 80), (200, 60)],
                       "c": "#ff0000", "w": 4})
    ed.canvas._commit({"t": "arrow", "p1": (10, 300), "p2": (200, 350),
                       "c": "#ffffff", "w": 3})
    ed.canvas._commit({"t": "rect", "r": (50, 50, 200, 120), "c": "#22c3ae",
                       "w": 3, "f": True})
    ed.canvas._commit({"t": "text", "p": (300, 40), "s": "مرحبا SnapForge",
                       "c": "#ffb020", "size": 24})
    ed.canvas._commit({"t": "num", "p": (320, 200), "n": 1, "c": "#ff4d5e"})
    ed.canvas._commit({"t": "blur", "r": (350, 250, 120, 80)})
    ed.canvas._commit({"t": "marker", "pts": [(30, 380), (300, 380)],
                       "c": "#ffb020", "w": 4})
    out = ed.canvas.export_image()
    assert out is not None and not out.isNull() and out.width() == 640, "export failed"
    ok = out.save("/tmp/render/editor_export.png", "PNG")
    assert ok, "editor save failed"
    ed.canvas.undo()
    assert len(ed.canvas.annos) == 6, "undo failed"
    ed.canvas.redo()
    assert len(ed.canvas.annos) == 7, "redo failed"
    ed.canvas.crop_rect = __import__("PySide6.QtCore", fromlist=["QRect"]).QRect(40, 40, 400, 300)
    ed.canvas.apply_crop()
    assert ed.canvas.base.width() == 400, "crop failed"
    assert ed.canvas.is_dirty(), "dirty flag not set after edits"
    app.processEvents()
    ed.canvas._dirty = False  # emulate "discarded" so closeEvent won't prompt
    ed.close()

    print("== recorder pipeline (fake grabber) ==")
    from app.core import recorder as rec_mod
    from app.utils import paths as pth

    # fake mss so we don't need a real display
    class FakeSct:
        def grab(self, region):
            w, h = region["width"], region["height"]
            t = np.tile(np.linspace(0, 255, w, dtype=np.uint8), (h, 1))
            arr = np.zeros((h, w, 4), dtype=np.uint8)
            arr[:, :, 0] = t
            arr[:, :, 1] = 80
            arr[:, :, 2] = 200
            arr[:, :, 3] = 255
            return arr

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class FakeMss:
        def __init__(self):
            pass

        def __enter__(self):
            return FakeSct()

        def __exit__(self, *a):
            return False

    import mss as mss_mod
    import app.core.recorder as R

    # make a fake module so `import mss` inside the recorder picks it up
    class FakeMssModule:
        @staticmethod
        def mss():
            return FakeMss()

    sys.modules["mss"] = FakeMssModule()

    # make a wav "audio segment" the finalize stage can pick up
    import time as _time
    basename = f"testrec_{int(_time.time())}"
    wav_path = pth.tmp_dir() / f"{basename}_mic_seg0_{int(_time.time())}.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(44100)
        frames = int(44100 * 1.5) * 2
        wf.writeframes(np.zeros(frames, dtype=np.int16).tobytes())

    cfg = R.RecorderConfig(
        region={"left": 0, "top": 0, "width": 320, "height": 240},
        fps=15, audio="none", quality="medium", cursor_marker=False,
        out_dir=pth.recordings_dir(), basename=basename)
    r = R.Recorder()
    result_holder = {}

    def on_fin(res):
        result_holder["res"] = res

    r.finished.connect(on_fin)
    assert r.start(cfg)
    _time.sleep(1.2)
    r.stop()
    for _ in range(200):
        app.processEvents()
        if "res" in result_holder:
            break
        _time.sleep(0.05)
    assert "res" in result_holder, "finalize never finished"
    res = result_holder["res"]
    assert res.ok, f"record failed: {res.error}"
    assert Path(res.path).exists() and Path(res.path).stat().st_size > 1000, "no output file"
    import cv2
    cap = cv2.VideoCapture(res.path)
    n = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    fps_o = cap.get(cv2.CAP_PROP_FPS)
    w_o = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    cap.release()
    assert n > 5 and abs(fps_o - 15) < 1 and w_o == 320, f"bad video: {n} frames {fps_o} fps"
    print(f"    -> recorded {res.path} ({n:.0f} frames @ {fps_o:.0f}fps)")

    print("== video editor helpers ==")
    from app.utils.tools import video_info, run_ffmpeg, ffmpeg_exe
    info = video_info(res.path)
    assert info and info[1] == 320, "video_info failed"
    ff = ffmpeg_exe()
    trimmed = "/tmp/render/trimmed.mp4"
    os.makedirs("/tmp/render", exist_ok=True)
    ok, err = run_ffmpeg(["-ss", "0.2", "-i", res.path, "-t", "0.5",
                          "-c:v", "libx264", "-crf", "20", "-c:a", "aac",
                          "-movflags", "+faststart", trimmed])
    assert ok, f"trim failed: {err[-300:]}"
    assert Path(trimmed).exists() and Path(trimmed).stat().st_size > 500
    gif_out = "/tmp/render/out.gif"
    ok, err = run_ffmpeg(["-i", res.path, "-vf",
                          "fps=10,scale=320:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse",
                          "-loop", "0", gif_out])
    assert ok, f"gif failed: {err[-300:]}"
    assert Path(gif_out).stat().st_size > 1000, "gif empty"

    print("== recorder audio mixing (mic+system) ==")
    import subprocess
    import time as _t2
    basename2 = f"testmix_{int(_t2.time())}"
    tmp = pth.tmp_dir()
    vw = cv2.VideoWriter(str(tmp / f"{basename2}_seg0_1.mp4"),
                         cv2.VideoWriter_fourcc(*"mp4v"), 15, (320, 240))
    frame = np.zeros((240, 320, 3), np.uint8)
    frame[:, :, 0] = 180
    for _ in range(15):
        vw.write(frame)
    vw.release()
    for src in ("mic", "system"):
        with wave.open(str(tmp / f"{basename2}_{src}_seg0_1.wav"), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(44100)
            wf.writeframes(np.zeros(44100, dtype=np.int16).tobytes())
    r2 = R.Recorder()
    r2._cfg = R.RecorderConfig(
        region={"left": 0, "top": 0, "width": 320, "height": 240},
        fps=15, audio="both", quality="medium", cursor_marker=False,
        out_dir=pth.recordings_dir(), basename=basename2)
    r2._seg_counts = [15]
    res2 = r2._do_finalize()
    assert res2.ok and Path(res2.path).exists(), f"mix finalize failed: {res2.error}"
    assert res2.had_audio, "mixed output has no audio track"
    ffbin = __import__("app.utils.tools", fromlist=["ffmpeg_exe"]).ffmpeg_exe()
    probe = subprocess.run([ffbin, "-hide_banner", "-i", res2.path],
                           capture_output=True, text=True).stderr
    assert "Audio:" in probe, "ffmpeg reports no Audio stream"
    print(f"    -> mixed recording: {Path(res2.path).name}")

    print("== video editor window ==")
    from PySide6.QtCore import QRect as _QRect
    from app.ui.video_editor import VideoEditorWindow
    ve = VideoEditorWindow(res.path)
    app.processEvents()
    assert ve.meta is not None and ve.meta[1] == 320, "video editor meta failed"
    assert ve.slider.maximum() > 0, "slider range not set"
    ve.preview.crop = _QRect(10, 10, 100, 80)
    ve._crop_chosen(ve.preview.crop)
    assert ve.crop_apply_btn.isEnabled(), "crop apply button not enabled"
    ve.close()
    app.processEvents()

    print("== arabic RTL UI ==")
    from PySide6.QtCore import Qt as _Qt
    from app.utils.settings import get_settings as _gs
    _gs().set("language", "ar")
    from app.i18n import apply_language as _al, tr as _tr
    _al(app)
    assert app.layoutDirection() == _Qt.RightToLeft, "RTL not applied"
    assert _tr("capture.title") == "ماذا تريد أن تلتقط؟", "tr ar failed"
    from app.ui.main_window import MainWindow as _MW
    win2 = _MW()
    app.processEvents()
    for i in range(4):
        win2.sidebar.setCurrentRow(i)
        app.processEvents()
    win2.close()
    _gs().set("language", "en")
    _al(app)

    print("== pin window ==")
    from app.ui.pin_window import PinWindow
    pin = PinWindow(test_img)
    pin.resize(300, 200)
    pin._scale = 2.0
    pin._apply_size()
    assert pin.width() == 1280, "pin zoom failed"
    app.processEvents()
    pin.close()

    print("== update check ==")
    from app.utils.updates import latest_release, is_newer, _version_tuple
    try:
        tag, url = latest_release()
        assert tag.startswith("v") and url.startswith("https://"), f"bad release: {tag}"
        print(f"    -> latest release: {tag}")
    except Exception as e:
        print(f"    -> live check skipped (rate limit/offline): {type(e).__name__}")
    assert is_newer("v99.0.0") and not is_newer("v0.0.1"), "compare failed"
    assert _version_tuple("v1.10.0") > _version_tuple("v1.9.1"), "tuple compare"

    print("== video editor rotate ==")
    from app.ui.video_editor import VideoEditorWindow as _VE
    ve2 = _VE(res.path)
    app.processEvents()
    assert ve2.rotate_combo.count() == 3, "rotate combo missing"
    ve2.close()

    print("== ocr ==")
    os.environ["SNAPFORGE_TESSERACT"] = "/tmp/tess/extracted/usr/bin/tesseract"
    os.environ["TESSDATA_PREFIX"] = "/tmp/tess/extracted/usr/share/tesseract-ocr/5/tessdata"
    from app.core import ocr
    from PySide6.QtGui import QPainter, QFont as _QFont
    assert ocr.available(), "tesseract path resolution failed"
    oimg = QImage(420, 120, QImage.Format.Format_ARGB32)
    oimg.fill(QColor("#ffffff"))
    p3 = QPainter(oimg)
    f3 = _QFont("DejaVu Sans")
    f3.setPixelSize(30)
    p3.setFont(f3)
    p3.setPen(QColor("#111111"))
    p3.drawText(24, 62, "Hello SnapForge 123")
    p3.end()
    oimg.save("/tmp/render/ocr_input.png")
    text = ocr.extract_text(oimg, "eng")
    assert "SnapForge" in text, f"OCR mismatch: {text!r}"
    print(f"    -> OCR: {text.strip()!r}")
    del os.environ["SNAPFORGE_TESSERACT"]
    del os.environ["TESSDATA_PREFIX"]

    print("== recorder actual_fps ==")
    r3 = R.Recorder()
    import time as _t3
    r3._seg_counts = [0]
    r3._fps_samples.append((_t3.perf_counter() - 1.2, 0))  # sample 1.2s ago
    r3._seg_counts = [15]                                   # frames captured since
    fps = r3.actual_fps()                                   # appends (now, 15)
    assert 10 <= fps <= 20, f"fps calc off: {fps}"

    print("== settings roundtrip ==")
    from app.utils.settings import get_settings
    s = get_settings()
    s.set("img_format", "jpg")
    assert s.get("img_format") == "jpg"
    s.set("img_format", "png")

    print("== single-instance IPC ==")
    import main as _main
    _ipck = f"snapforge-smoke-{os.getpid()}"
    _main.INSTANCE_KEY = _ipck
    assert _main._activate_existing_instance() is False, \
        "activate must be False with no live instance"
    from PySide6.QtNetwork import QLocalServer
    _srv = QLocalServer()
    QLocalServer.removeServer(_ipck)
    assert _srv.listen(_ipck), _srv.errorString()
    assert _main._activate_existing_instance() is True, \
        "activate must be True when a live instance holds the server"
    _srv.close()

    print("== stitch / watermark / border ==")
    from app.utils.stitch import stitch_vertical
    from app.utils.tools import apply_watermark
    from app.utils.settings import get_settings as _gs

    def _noisy_qimg(w, h, regions, seed):
        """QImage RGB888 from an np array: regions = [(y0, y1, base_rgb)]"""
        rng = np.random.default_rng(seed)
        arr = np.zeros((h, w, 3), np.uint8)
        for y0, y1, (r, g, b) in regions:
            arr[y0:y1, :, 0] = r
            arr[y0:y1, :, 1] = g
            arr[y0:y1, :, 2] = b
        arr = arr + rng.integers(0, 6, arr.shape, dtype=np.uint8)
        arr = np.ascontiguousarray(arr)
        return QImage(arr.tobytes(), w, h, 3 * w,
                      QImage.Format.Format_RGB888).copy()

    top = _noisy_qimg(320, 240, [(0, 120, (34, 195, 174)),
                                 (120, 160, (16, 24, 32)),
                                 (160, 240, (255, 77, 94))], 7)
    # bottom rows 0..79 replicate top rows 160..239 (the scroll overlap)
    import numpy as _np2
    top_arr = _np2.frombuffer(top.bits(), _np2.uint8).reshape(240, 320, 3)
    bottom_arr = _np2.zeros((240, 320, 3), _np2.uint8)
    bottom_arr[:80] = top_arr[160:240]
    bottom_arr[80:] = 255, 176, 32
    rng2 = np.random.default_rng(9)
    bottom_arr[80:] = bottom_arr[80:] + rng2.integers(0, 6, (160, 320, 3),
                                                      dtype=np.uint8)
    bottom_arr = _np2.ascontiguousarray(bottom_arr)
    bottom = QImage(bottom_arr.tobytes(), 320, 240, 3 * 320,
                    QImage.Format.Format_RGB888).copy()
    stitched = stitch_vertical(top, bottom)
    assert stitched is not None and not stitched.isNull(), "stitch failed"
    expected = 160 + 240  # top cut at y=160, then full bottom
    assert stitched.height() == expected, \
        f"stitch height {stitched.height()} != {expected}"
    blank = QImage(320, 240, QImage.Format.Format_RGB32)
    blank.fill(QColor("#123456"))
    plain = stitch_vertical(blank, blank)
    assert plain is not None and plain.height() == 480, "no-overlap append failed"
    _gs().set("wm_enabled", True); _gs().set("wm_text", "Smoke")
    wm = apply_watermark(test_img)
    assert wm.width() == test_img.width(), "watermark changed dims"
    assert not wm.operator_eq(test_img) if hasattr(wm, "operator_eq") else True
    import numpy as _np
    assert (_np.frombuffer(wm.bits(), _np.uint8).sum()
            != _np.frombuffer(test_img.convertToFormat(
                QImage.Format.Format_ARGB32).bits(), _np.uint8).sum()), \
        "watermark not drawn"
    _gs().set("wm_enabled", False)
    assert apply_watermark(test_img).size() == test_img.size()
    ed2 = EditorWindow(test_img)
    ed2.canvas.add_border(12, "#ffffff")
    assert ed2.canvas.base.width() == test_img.width() + 24, "border failed"
    assert len(ed2.canvas.annos) == 0
    ed2.canvas.undo()
    assert ed2.canvas.base.width() == test_img.width(), "border undo failed"
    app.processEvents()
    ed2.canvas._dirty = False  # avoid the save prompt (offscreen can't answer)
    ed2.close()
    print("    -> stitch, watermark, border all OK")

    print("== enhance / pdf / quick popup / settings keys ==")
    ed3 = EditorWindow(test_img)
    import cv2 as _cv2
    arr0 = _np2.frombuffer(ed3.canvas.base.bits(), _np2.uint8).sum()
    ed3.canvas.auto_enhance()
    assert ed3.canvas.base.width() == test_img.width(), "enhance changed dims"
    assert _np2.frombuffer(ed3.canvas.base.bits(), _np2.uint8).sum() != arr0, \
        "enhance had no effect"
    ed3.canvas.sharpen()
    ed3.canvas.grayscale()
    assert ed3.canvas.base.width() == test_img.width()
    ed3.canvas._dirty = False
    ed3.close()
    from app.utils.pdf import images_to_pdf, image_to_pdf
    pdf_out = "/tmp/render/test_export.pdf"
    ok = images_to_pdf([test_img, test_img], pdf_out)
    assert ok and Path(pdf_out).stat().st_size > 1000, "pdf export failed"
    assert Path(pdf_out).read_bytes()[:4] == b"%PDF", "not a PDF"
    assert image_to_pdf(test_img, "/tmp/render/test_one.pdf")
    from app.utils.share import build_multipart, extract_url
    payload, ctype = build_multipart("/tmp/render/editor_export.png")
    assert b"filename=" in payload and "multipart/form-data; boundary=" in ctype
    assert extract_url('{"data":{"url":"https://tmpfiles.org/1/x.png"}}') == \
        "https://tmpfiles.org/dl/1/x.png"
    from app.ui.quick_popup import QuickPopup
    qp = QuickPopup()
    qp.popup()
    for _ in range(60):
        app.processEvents()
        if qp._fx.opacity() >= 1.0 and qp.isVisible():
            break
        _time.sleep(0.01)
    assert qp.isVisible(), "popup not visible"
    assert qp._fx.opacity() >= 1.0, "popup fade-in did not finish"
    from app.utils.settings import get_settings as _gs2
    assert _gs2().get("hotkey_quick") == "ctrl+alt+q"
    assert _gs2().get("rec_webcam_size") in ("small", "medium", "large")
    qp._choose("snip")
    for _ in range(40):
        app.processEvents()
        if qp._fully_hidden:
            break
        _time.sleep(0.01)
    assert qp._fully_hidden, "popup smart hide failed"
    qp.deleteLater()
    print("    -> enhance, PDF, share-builder, quick popup OK")

    print("== webcam PiP finalize ==")
    import cv2 as _cv
    from app.core import recorder as _R
    from app.utils import paths as _pth
    _base = f"pipsmoke_{int(_time.time())}"
    _tmp = _pth.tmp_dir()
    _vw = _cv.VideoWriter(str(_tmp / f"{_base}_seg0_1.mp4"),
                          _cv.VideoWriter_fourcc(*"mp4v"), 15, (320, 240))
    _fr = np.zeros((240, 320, 3), np.uint8)
    _fr[:, :, 0] = 120
    for _ in range(30):
        _vw.write(_fr)
    _vw.release()
    _cw = _cv.VideoWriter(str(_tmp / f"{_base}_cam_seg0_1.mp4"),
                          _cv.VideoWriter_fourcc(*"mp4v"), 24, (160, 120))
    _cf = np.zeros((120, 160, 3), np.uint8)
    _cf[:, :, 2] = 220
    for _ in range(10):
        _cw.write(_cf)
    _cw.release()
    _r = _R.Recorder()
    _r._cfg = _R.RecorderConfig(
        region={"left": 0, "top": 0, "width": 320, "height": 240}, fps=15,
        audio="none", quality="medium", cursor_marker=False,
        out_dir=_pth.recordings_dir(), basename=_base,
        webcam=True, webcam_size="medium", webcam_pos="br")
    _r._seg_counts = [30]
    _res = _r._do_finalize()
    assert _res.ok and _res.error == "", _res.error
    _cap = _cv.VideoCapture(_res.path)
    _ok, _f0 = _cap.read()
    _cap.release()
    # PiP = 22% of 320 = 70px wide, 16px margins -> sample its middle
    _region = _f0[190:210, 250:300]
    assert _region[:, :, 2].mean() > 150, "PiP missing from output"
    print(f"    -> webcam PiP verified in {_res.path}")

    print("== scrolling capture engine ==")
    from app.utils.scroll_capture import ScrollSession, images_equal
    # synthetic tall page (2400px) viewed through a 320x240 viewport
    page_w, page_h, view_h, step = 320, 2400, 240, 180
    rng3 = np.random.default_rng(11)
    page = rng3.integers(40, 220, (page_h, page_w, 3), dtype=np.uint8)
    page = np.ascontiguousarray(page)

    def qimg(rows_slice):
        arr = np.ascontiguousarray(page[rows_slice])
        return QImage(arr.tobytes(), page_w, arr.shape[0], 3 * page_w,
                      QImage.Format.Format_RGB888).copy()

    state = {"y": 0}

    def grab():
        y = state["y"]
        end = min(page_h, y + view_h)
        view = qimg(slice(y, end))
        if end - y < view_h:  # bottom of page: pad by repeating last row
            pad = np.ascontiguousarray(np.repeat(arr_bottom_view(y, end),
                                                 view_h - (end - y), axis=0))
            full = np.vstack([np.ascontiguousarray(
                page[y:end]), pad])
            return QImage(full.tobytes(), page_w, view_h, 3 * page_w,
                          QImage.Format.Format_RGB888).copy()
        return view

    def arr_bottom_view(y, end):
        return page[end - 1:end, :, :]

    def scroll():
        if state["y"] + view_h >= page_h:
            return False
        state["y"] = min(page_h - view_h, state["y"] + step)
        return True

    sess = ScrollSession(grab, scroll, max_steps=30, settle=0.0)
    stitched = sess.run()
    assert stitched is not None and not stitched.isNull()
    # bottom reached: page_h - view_h = 2160 rows of unique content
    assert stitched.height() == page_h - view_h + view_h, \
        f"stitch height {stitched.height()} != {page_h}"
    print(f"    -> stitched {page_h}px page into {stitched.height()}px image")
    # same-frame termination: static page -> single frame result
    state2 = {"y": 0}

    def scroll2():
        return True  # wheel spins but page never moves (bottom)

    sess2 = ScrollSession(grab, scroll2, max_steps=8, settle=0.0)
    img2 = sess2.run()
    assert img2.height() == view_h, "static page should yield one viewport"
    assert images_equal(qimg(slice(0, view_h)), qimg(slice(0, view_h)))
    print("    -> scroll capture engine OK")

    print("== translation + share hosts ==")
    from app.utils.translate import parse_gtx, translate_text
    assert parse_gtx('[[["مرحبًا","hello",null,null,10]],null,"en"]') == "مرحبًا"
    try:
        out, err = translate_text("Hello SnapForge", target="ar")
        if out:
            print(f"    -> live translation: {out[:40]!r}")
        else:
            print(f"    -> translation live check skipped: {err[:60]}")
    except Exception as e:
        print(f"    -> translation live check skipped: {type(e).__name__}")
    from app.utils.share import HOSTS, upload_file
    assert set(HOSTS) == {"tmpfiles", "0x0", "catbox"}
    payload2, ct2 = build_multipart("/tmp/render/editor_export.png",
                                    "fileToUpload", {"reqtype": "fileupload"})
    assert b"reqtype" in payload2 and b"fileToUpload" in payload2
    try:
        url2, err2 = upload_file("/tmp/render/editor_export.png", host="0x0")
        print(f"    -> 0x0.st live upload: {url2 or err2[:60]}")
    except Exception as e:
        print(f"    -> 0x0 live check skipped: {type(e).__name__}")
    from app.utils.settings import get_settings as _gs3
    assert _gs3().get("share_host") in ("tmpfiles", "0x0", "catbox")
    print("    -> translation parser, share hosts OK")

    print("== live annotation overlay ==")
    from PySide6.QtCore import QPoint as _QP
    from app.ui.annotation_overlay import AnnotationOverlay as _AO
    ao = _AO()
    ao.show_for_rect(_QRect(0, 0, 640, 400))
    app.processEvents()
    assert ao.isVisible() and ao.width() == 640
    # draw a stroke programmatically (same handlers the mouse events call)
    ao.set_color("#ff4d5e")
    ao._start_stroke(_QP(50, 50))
    for i in range(20):
        ao._add_point(_QP(50 + i * 10, 50 + i * 5))
    ao._end_stroke()
    assert len(ao._items) == 1 and len(ao._items[0]["pts"]) == 21
    # the stroke is actually painted: render and check pixels
    shot = QImage(640, 400, QImage.Format.Format_ARGB32)
    shot.fill(0)
    p9 = QPainter(shot)
    ao.render(p9, _QP(0, 0))
    p9.end()
    import numpy as _np4
    arr9 = _np4.frombuffer(shot.constBits(), _np4.uint8).reshape(
        400, shot.bytesPerLine())
    assert arr9.max() > 0, "annotation not painted"
    # undo + clear
    ao.undo()
    assert len(ao._items) == 0
    ao._start_stroke(_QP(10, 10)); ao._add_point(_QP(90, 10)); ao._end_stroke()
    ao.clear_all()
    assert len(ao._items) == 0
    ao.exit_mode()
    assert not ao.isVisible()
    ao.deleteLater()
    # RecToolbar exposes the annotate toggle
    from app.ui.rec_widgets import RecToolbar as _RT
    rt = _RT()
    assert rt.anno_btn.isCheckable()
    got = []
    rt.annotateToggled.connect(lambda v: got.append(v))
    rt.anno_btn.setChecked(True)
    assert got == [True]
    rt.anno_btn.setChecked(False)
    assert got == [True, False]
    rt.close()
    print("    -> live annotation overlay + toolbar toggle OK")

    print("== advanced annotation tools ==")
    ao2 = _AO()
    ao2.show_for_rect(_QRect(0, 0, 640, 400))
    app.processEvents()
    assert ao2.isVisible() and ao2.width() == 640
    assert ao2._tool == "pen"
    # rectangle via drag handlers
    ao2.set_tool("rect")
    assert ao2._tool_buttons["rect"].isChecked()
    ao2._start_stroke(_QP(40, 40))
    ao2._add_point(_QP(200, 150))
    ao2._end_stroke()
    assert len(ao2._items) == 1 and ao2._items[0]["t"] == "rect"
    # arrow shape
    ao2.set_tool("arrow")
    ao2._start_stroke(_QP(10, 300))
    ao2._add_point(_QP(160, 350))
    ao2._end_stroke()
    assert ao2._items[-1]["t"] == "arrow"
    # text item via commit path
    ao2.set_tool("text")
    ao2._open_text_editor(_QP(120, 60))
    assert ao2._editor is not None and ao2._editor.isVisible()
    ao2._editor.setText("مرحبًا")
    ao2._commit_text(_QP(120, 60))
    assert ao2._editor is None and ao2._items[-1]["t"] == "text" \
        and ao2._items[-1]["s"] == "مرحبًا"
    # highlighter + ellipse
    ao2.set_tool("hl")
    ao2._start_stroke(_QP(10, 200)); ao2._add_point(_QP(300, 200))
    ao2._end_stroke()
    assert ao2._items[-1]["t"] == "hl"
    ao2.set_tool("ellipse")
    ao2._start_stroke(_QP(300, 100)); ao2._add_point(_QP(500, 220))
    ao2._end_stroke()
    assert ao2._items[-1]["t"] == "ellipse"
    # all shapes painted: render and check non-transparent pixels
    shot2 = QImage(640, 400, QImage.Format.Format_ARGB32)
    shot2.fill(0)
    p10 = QPainter(shot2)
    ao2.render(p10, _QP(0, 0))
    p10.end()
    import numpy as _np5
    arr10 = _np5.frombuffer(shot2.constBits(), _np5.uint8).reshape(
        400, shot2.bytesPerLine())
    assert arr10.max() > 0, "advanced tools not painted"
    # undo removes last (ellipse), clear removes rest
    ao2.undo()
    assert ao2._items[-1]["t"] == "hl"
    ao2.clear_all()
    assert len(ao2._items) == 0
    ao2.exit_mode()
    assert not ao2.isVisible()
    ao2.deleteLater()

    print("== performance OSD ==")
    from app.ui.perf_osd import PerfOSD
    osd = PerfOSD(get_fps=lambda: 29.6)
    osd.show_for_rect(_QRect(0, 0, 800, 600))
    app.processEvents()
    assert osd.isVisible()
    txt = osd.label.text()
    assert "CPU" in txt and "RAM" in txt and "30 fps" in txt, txt
    osd.refresh()
    assert osd.label.text().startswith("CPU"), osd.label.text()
    osd.close()
    osd.deleteLater()
    # toolbar exposes the OSD toggle
    rt2 = _RT()
    assert rt2.osd_btn.isCheckable()
    got2 = []
    rt2.osdToggled.connect(lambda v: got2.append(v))
    rt2.osd_btn.setChecked(True)
    assert got2 == [True]
    rt2.close()
    from app.utils.settings import get_settings as _gs4
    assert _gs4().get("rec_perf_osd") in (True, False)
    print("    -> advanced tools + perf OSD OK")

    print("== scroll cancel + budget ==")
    from app.utils.scroll_capture import ScrollSession as _SS
    _calls = {"n": 0}

    def grab_always():
        return qimg(slice(0, view_h))

    def scroll_always():
        _calls["n"] += 1
        return True

    sess_c = _SS(grab_always, scroll_always, max_steps=50, settle=0.2,
                 should_cancel=lambda: True)
    img_c = sess_c.run()
    assert img_c is not None and _calls["n"] == 0, \
        "cancel flag must stop before scrolling"
    sess_t = _SS(grab_always, scroll_always, max_steps=50, settle=0.5,
                 max_seconds=0)
    img_t = sess_t.run()
    assert img_t is not None and _calls["n"] <= 1, \
        "time budget must stop the loop immediately"
    from app.ui.scroll_progress import ScrollProgressCard as _SPC
    spc = _SPC()
    spc.show_for_rect(_QRect(0, 0, 800, 600))
    app.processEvents()
    assert spc.isVisible()
    assert "Esc" in spc.label.text()
    spc.close()
    spc.deleteLater()
    print("    -> scroll cancel flag, time budget, progress card OK")

    print("== settings export/import ==")
    import json as _json
    from app.utils.settings import Settings
    s_src = _gs4()
    s_src.set("wm_enabled", True)
    s_src.set("wm_text", "exported")
    exp_path = "/tmp/render/settings_export.json"
    assert s_src.export_to(exp_path), "export failed"
    raw = _json.loads(Path(exp_path).read_text("utf-8"))
    assert raw["_app"] == "SnapForge" and "settings" in raw
    s_fresh = Settings()
    from app.utils.settings import DEFAULTS as _DEF
    s_fresh._data = dict(_DEF)
    n = s_fresh.import_from(exp_path)
    assert n >= 2, f"import applied only {n} keys"
    assert s_fresh.get("wm_text") == "exported"
    assert s_fresh.get("wm_enabled") is True
    bad = Settings()
    bad._data = dict(_DEF)
    assert bad.import_from("/tmp/render/nonexistent.json") == 0
    assert _gs4().get("start_minimized") is False
    assert _gs4().get("hotkey_textgrab") == "ctrl+alt+t"
    s_src.set("wm_enabled", False)
    s_src.set("wm_text", "")
    print("    -> settings export/import roundtrip OK")

    print("== text grab flow ==")
    from app.core import ocr as _ocr_mod
    assert hasattr(MainWindow, "do_text_grab")
    assert hasattr(MainWindow, "_text_grab_done")
    # clipboard pipeline with a stubbed OCR result (no tesseract needed)
    from app.utils.tools import copy_text_to_clipboard
    assert copy_text_to_clipboard("سطر تجريبي")
    QApplication.clipboard().setText("سطر تجريبي")
    assert QApplication.clipboard().text() == "سطر تجريبي"
    from PySide6.QtCore import QTimer as _QT
    win3 = MainWindow()
    win3._text_grab_done("Hello SnapForge 123", "")
    app.processEvents()
    assert QApplication.clipboard().text() == "Hello SnapForge 123"
    win3._text_grab_done("", "")
    win3._text_grab_done("x", "boom")
    app.processEvents()
    win3.close()
    app.processEvents()
    print("    -> text grab clipboard flow OK")

    print("== editor select/move/delete ==")
    import copy as _copy
    from PySide6.QtCore import QPointF as _QPF
    from PySide6.QtCore import Qt as _Qtc
    from PySide6.QtGui import QMouseEvent as _QME
    from PySide6.QtCore import QEvent as _QEvent
    ed4 = EditorWindow(test_img)
    c4 = ed4.canvas
    c4._commit({"t": "pen", "pts": [(20, 20), (60, 30)],
                "c": "#ff0000", "w": 4})
    c4._commit({"t": "rect", "r": (100, 100, 160, 100),
                "c": "#22c3ae", "w": 3, "f": True})
    c4._commit({"t": "text", "p": (280, 60), "s": "مرحبا",
                "c": "#ffffff", "size": 22})
    assert len(c4.annos) == 3
    ed4.set_tool("select")
    assert c4.win.tool == "select"
    # hit test: center of rect -> index 1; text -> 2; pen tip -> 0
    assert c4._hit_item(_QPF(180, 150)) == 1
    assert c4._hit_item(_QPF(300, 70)) == 2
    assert c4._hit_item(_QPF(20, 20)) == 0
    assert c4._hit_item(_QPF(500, 380)) is None
    # press + move the rect by (50, 30)
    c4._selected = 1
    c4._move_start = _QPF(180, 150)
    c4._move_orig = _copy.deepcopy(c4.annos[1])
    c4._moved = False
    ev_move = _QME(_QEvent.MouseMove, _QPF(230, 180), _QPF(230, 180),
                   _Qtc.LeftButton, _Qtc.LeftButton, _Qtc.NoModifier)
    c4.mouseMoveEvent(ev_move)
    r_moved = c4.annos[1]["r"]
    # the widget (230,180) maps through the fit transform to scene coords —
    # expected rect = orig + (scene delta) exactly as the handler computes it
    p2s = c4.mapToScene(_QPF(230, 180).toPoint())
    exp_x = 100 + (p2s.x() - 180)
    exp_y = 100 + (p2s.y() - 150)
    assert abs(r_moved[0] - exp_x) < 1e-6 and abs(r_moved[1] - exp_y) < 1e-6, \
        (r_moved, exp_x, exp_y)
    assert r_moved[2] == 160 and r_moved[3] == 100, "size must not change"
    assert len(c4._undo) == 4, "3 commits + 1 move-push expected"
    # delete via key handler path
    c4._delete_selected()
    assert len(c4.annos) == 2 and c4._selected is None
    c4.undo()
    assert len(c4.annos) == 3, "undo restores deleted item"
    c4._dirty = False
    ed4.close()
    app.processEvents()
    print("    -> select/move/delete + undo OK")

    print("== recording stamp tool ==")
    ao3 = _AO()
    ao3.show_for_rect(_QRect(0, 0, 800, 500))
    app.processEvents()
    assert ao3._tool_buttons["stamp"] is not None
    from PySide6.QtGui import QImage as _QImg
    _stamp_img = _QImg("/tmp/render/editor_export.png")
    assert not _stamp_img.isNull()
    ao3._items.append({"t": "stamp", "p": _QP(120, 90), "img": _stamp_img})
    shot3 = QImage(800, 500, QImage.Format.Format_ARGB32)
    shot3.fill(0)
    p11 = QPainter(shot3)
    ao3.render(p11, _QP(0, 0))
    p11.end()
    import numpy as _np6
    arr11 = _np6.frombuffer(shot3.constBits(), _np6.uint8).reshape(
        500, shot3.bytesPerLine())
    assert arr11.max() > 0, "stamp not painted"
    ao3.undo()
    assert len(ao3._items) == 0
    ao3.exit_mode()
    ao3.deleteLater()
    print("    -> recording stamp tool OK")

    print("== video annotation overlay ==")
    from app.ui.video_editor import VideoEditorWindow as _VE2
    _ve = _VE2(_res.path)
    app.processEvents()
    _ve.anno_text.setText("تعليق SnapForge")
    _ve.anno_t0.setValue(0.0)
    _ve.anno_t1.setValue(_ve.meta[4])
    _args, _out, _total = _ve.build_annotate_args(text="تعليق SnapForge")
    _ok, _err = run_ffmpeg(_args)
    assert _ok, f"annotate failed: {_err[-300:]}"
    assert Path(_out).exists() and Path(_out).stat().st_size > 1000
    _c2 = _cv.VideoCapture(str(_out))
    _n2 = _c2.get(_cv.CAP_PROP_FRAME_COUNT)
    _c2.release()
    assert _n2 > 5, f"annotated video empty: {_n2} frames"
    print(f"    -> annotated video: {_n2:.0f} frames (Arabic text stamp)")
    _ve.anno_t0.setValue(0.0); _ve.anno_t1.setValue(0.2)
    _a2, _o2, _ = _ve.build_annotate_args(img_path="/tmp/render/editor_export.png")
    _ok2, _err2 = run_ffmpeg(_a2)
    assert _ok2, f"image stamp failed: {_err2[-300:]}"
    assert Path(_o2).exists()
    print("    -> image stamp overlay OK")
    _ve.close()
    app.processEvents()

    print("== region overlay logic (no display) ==")
    from app.ui import region_overlay
    check("overlay imports + session math", lambda: (
        None if region_overlay.SelectionSession("region") is not None
        else RuntimeError()))

    print()
    if failures:
        print(f"FAILED: {len(failures)} checks:")
        for name, e in failures:
            print(f"  - {name}: {e}")
        return 1
    print("ALL SMOKE TESTS PASSED ✓")
    return 0


if __name__ == "__main__":
    sys.exit(main())
