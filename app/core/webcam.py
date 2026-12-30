"""Webcam picture-in-picture capture for screen recordings.

Mirrors the screen segment design: a daemon thread writes mp4v segments
(`{basename}_cam_segN_<ts>.mp4`) into the tmp dir; the recorder's finalize
stage concatenates them and overlays a scaled PiP onto the screen track.

Everything degrades gracefully: no camera / failed open -> the recording
simply continues without the webcam track."""
import threading
import time

from PySide6.QtCore import QObject, Signal

from app.utils import paths


def camera_available() -> bool:
    """Probe the first camera cheaply (result cached for 30 s)."""
    global _probe_cache
    now = time.time()
    if _probe_cache is not None and now - _probe_cache[0] < 30:
        return _probe_cache[1]
    ok = False
    try:
        import cv2
        cap = cv2.VideoCapture(0, cv2.CAP_ANY)
        ok = cap.isOpened()
        if ok:
            ok, _ = cap.read()
        cap.release()
    except Exception:
        ok = False
    _probe_cache = (now, ok)
    return ok


_probe_cache = None

CAM_FPS = 24
WEB_SIZES = {"small": 0.16, "medium": 0.22, "large": 0.30}


class WebcamRecorder(QObject):
    failed = Signal(str)

    def __init__(self, basename: str):
        super().__init__()
        self._basename = basename
        self._running = False
        self._paused = False
        self._thread = None
        self._counts = []

    def is_active(self):
        return self._running

    def start(self):
        if self._running:
            return False
        self._running = True
        self._paused = False
        self._counts = []
        self._thread = threading.Thread(target=self._loop,
                                        name="snapforge-webcam", daemon=True)
        self._thread.start()
        return True

    def pause(self):
        self._paused = True

    def resume(self):
        self._paused = False

    def stop(self):
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None

    def segment_count(self):
        return len(self._counts)

    def _loop(self):
        import cv2
        cap = cv2.VideoCapture(0, cv2.CAP_ANY)
        if not cap.isOpened():
            self.failed.emit("camera")
            self._running = False
            return
        ok, frame = cap.read()
        if not ok:
            self.failed.emit("camera")
            self._running = False
            cap.release()
            return
        h, w = frame.shape[:2]
        tmp = paths.tmp_dir()
        seg = 0
        target_dt = 1.0 / CAM_FPS
        try:
            while self._running:
                if self._paused:
                    while self._paused and self._running:
                        time.sleep(0.05)
                    continue
                path = tmp / f"{self._basename}_cam_seg{seg}_{int(time.time())}.mp4"
                seg += 1
                writer = cv2.VideoWriter(
                    str(path), cv2.VideoWriter_fourcc(*"mp4v"), CAM_FPS,
                    (w, h))
                t_start = time.perf_counter()
                written = 0
                while self._running and not self._paused:
                    t0 = time.perf_counter()
                    ok, frame = cap.read()
                    if not ok:
                        time.sleep(target_dt)
                        frame2 = frame if frame is not None else None
                        if frame2 is None:
                            break
                    else:
                        frame2 = frame
                    writer.write(frame2)
                    written += 1
                    delay = target_dt - (time.perf_counter() - t0)
                    if delay > 0:
                        time.sleep(delay)
                    if time.perf_counter() - t_start > 180:  # segment cap 3 min
                        break
                writer.release()
                self._counts.append(written)
        except Exception as e:
            self.failed.emit(f"webcam: {e}")
        finally:
            cap.release()
            self._running = False
