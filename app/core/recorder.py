"""Screen recorder: threaded frame capture + audio, ffmpeg mux at stop.

Design:
- Video: mss grab loop in a worker thread -> cv2.VideoWriter (mp4v segments).
  A "catch-up" loop duplicates the last frame so output speed always matches
  wall-clock time even if grabs are slower than the target fps.
- Audio: pyaudiowpatch (WASAPI) — mic and/or system loopback — written to wav
  segments. Any audio failure degrades to video-only with an error signal.
- Pause/resume: ends the current video+audio segment; on finalize segments are
  concatenated and transcoded to H.264/AAC mp4 via ffmpeg (imageio-ffmpeg).
"""
import ctypes
import threading
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal

from app.utils import paths
from app.utils.tools import ffmpeg_exe, run_ffmpeg
from app.core.webcam import WEB_SIZES

QUALITY_CRF = {"high": 18, "medium": 23, "low": 28}


@dataclass
class RecorderConfig:
    region: dict                  # mss physical region dict
    fps: int = 30
    audio: str = "none"           # none | mic | system | both
    quality: str = "medium"
    cursor_marker: bool = True
    out_dir: Path = None
    basename: str = "Recording"
    webcam: bool = False          # picture-in-picture camera
    webcam_size: str = "medium"   # small | medium | large
    webcam_pos: str = "br"        # br | bl | tr | tl


@dataclass
class RecorderResult:
    ok: bool = False
    path: str = ""
    duration: float = 0.0
    error: str = ""
    had_audio: bool = False


class Recorder(QObject):
    stateChanged = Signal(str)      # idle | recording | paused | processing
    error = Signal(str)             # non-fatal warnings
    finished = Signal(object)       # RecorderResult
    muxProgress = Signal(float)     # 0..1

    def __init__(self):
        super().__init__()
        self._cfg: RecorderConfig | None = None
        self._running = False
        self._paused = False
        self._state = "idle"
        self._lock = threading.Lock()
        self._video_thread = None
        self._audio_threads = []
        self._audio_fail = False
        self._seg_writers = []
        self._seg_counts = []
        self._paused_total = 0.0
        self._pause_started = None
        self._start_time = None
        from collections import deque
        self._fps_samples = deque(maxlen=8)

    # ---------- public API ----------
    def is_active(self):
        return self._running or self._state == "processing"

    def elapsed(self) -> float:
        if self._start_time is None:
            return 0.0
        now = time.perf_counter()
        extra = 0.0
        if self._pause_started is not None:
            extra = now - self._pause_started
        return max(0.0, now - self._start_time - self._paused_total - extra)

    def actual_fps(self) -> float:
        """Achieved capture fps over recent samples (0 while warming up)."""
        total = sum(self._seg_counts)
        self._fps_samples.append((time.perf_counter(), total))
        if len(self._fps_samples) >= 2:
            (t0, f0), (t1, f1) = self._fps_samples[0], self._fps_samples[-1]
            dt = t1 - t0
            if dt > 0.5:
                return max(0.0, (f1 - f0) / dt)
        return 0.0

    def start(self, cfg: RecorderConfig):
        with self._lock:
            if self.is_active():
                return False
        cfg.region = dict(cfg.region)
        # even dimensions for the encoder
        cfg.region["width"] -= cfg.region["width"] % 2
        cfg.region["height"] -= cfg.region["height"] % 2
        self._cfg = cfg
        self._running = True
        self._paused = False
        self._audio_fail = False
        self._seg_writers = []
        self._seg_counts = []
        self._paused_total = 0.0
        self._pause_started = None
        self._start_time = time.perf_counter()
        self._set_state("recording")
        self._video_thread = threading.Thread(
            target=self._video_loop, name="snapforge-video", daemon=True)
        self._video_thread.start()
        self._webcam = None
        if getattr(cfg, "webcam", False):
            from app.core.webcam import WebcamRecorder, camera_available
            if camera_available():
                self._webcam = WebcamRecorder(cfg.basename)
                self._webcam.failed.connect(lambda _e: self.error.emit("camera"))
                self._webcam.start()
            else:
                self.error.emit("no_webcam")
        if cfg.audio and cfg.audio != "none":
            sources = {"mic": ["mic"], "system": ["system"],
                       "both": ["mic", "system"]}.get(cfg.audio, [])
            for src in sources:
                t = threading.Thread(target=self._audio_loop, args=(src,),
                                     name=f"snapforge-audio-{src}", daemon=True)
                self._audio_threads.append(t)
                t.start()
        return True

    def pause(self):
        if self._running and not self._paused:
            self._paused = True
            self._pause_started = time.perf_counter()
            if self._webcam is not None:
                self._webcam.pause()
            self._set_state("paused")

    def resume(self):
        if self._running and self._paused:
            self._paused_total += time.perf_counter() - self._pause_started
            self._pause_started = None
            self._paused = False
            if self._webcam is not None:
                self._webcam.resume()
            self._set_state("recording")

    def stop(self):
        if not self._running:
            return
        if self._paused:
            self._paused_total += time.perf_counter() - self._pause_started
            self._pause_started = None
        self._running = False
        if self._webcam is not None:
            self._webcam.stop()
            self._webcam = None
        self._set_state("processing")
        threading.Thread(target=self._finalize,
                         name="snapforge-finalize", daemon=True).start()

    @staticmethod
    def _draw_cursor(frame, x, y):
        """Draw a natural pointer-arrow marker at (x, y) in the frame."""
        import cv2
        scale = 1.5
        shape = np.array([
            (0.0, 0.0), (0.0, 16.0), (4.6, 12.2), (8.4, 19.2),
            (11.4, 17.4), (7.6, 10.8), (13.0, 10.8)], dtype=np.float32)
        pts = (shape * scale + np.array([x, y], dtype=np.float32)).astype(np.int32)
        cv2.fillPoly(frame, [pts], (24, 24, 24))
        cv2.polylines(frame, [pts], True, (255, 255, 255), 2, cv2.LINE_AA)

    # ---------- video ----------
    def _cursor_pos_physical(self):
        if not self._cfg.cursor_marker:
            return None, None
        if ctypes.sizeof(ctypes.c_void_p) and hasattr(ctypes, "windll"):
            try:
                class PT(ctypes.Structure):
                    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
                pt = PT()
                ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                return pt.x, pt.y
            except Exception:
                return None, None
        return None, None

    def _video_loop(self):
        import cv2
        import mss

        cfg = self._cfg
        fps = max(1, cfg.fps)
        target_dt = 1.0 / fps
        out_tmp = paths.tmp_dir()
        last_frame = None
        written = 0
        writer = None
        seg_index = 0
        start = time.perf_counter()

        def seg_path():
            return out_tmp / f"{cfg.basename}_seg{seg_index}_{int(time.time())}.mp4"

        try:
            with mss.mss() as sct:
                while self._running:
                    if self._paused:
                        if writer is not None:
                            writer.release()
                            writer = None
                        while self._paused and self._running:
                            time.sleep(0.05)
                        continue
                    if writer is None:
                        writer = cv2.VideoWriter(
                            str(seg_path()), cv2.VideoWriter_fourcc(*"mp4v"),
                            fps, (cfg.region["width"], cfg.region["height"]))
                        self._seg_counts.append(0)
                    t0 = time.perf_counter()
                    try:
                        raw = sct.grab(cfg.region)
                        frame = np.ascontiguousarray(np.asarray(raw)[:, :, :3])
                    except Exception:
                        time.sleep(target_dt)
                        continue
                    if cfg.cursor_marker:
                        cx, cy = self._cursor_pos_physical()
                        if cx is not None:
                            x = cx - cfg.region["left"]
                            y = cy - cfg.region["top"]
                            if 0 <= x < cfg.region["width"] and 0 <= y < cfg.region["height"]:
                                self._draw_cursor(frame, x, y)
                    last_frame = frame
                    writer.write(frame)
                    written += 1
                    self._seg_counts[-1] += 1
                    # keep wall-clock speed: duplicate frames if we lag
                    elapsed = time.perf_counter() - start - self._paused_total
                    expected = int(elapsed * fps)
                    while written < expected and last_frame is not None and not self._paused:
                        writer.write(last_frame)
                        written += 1
                        self._seg_counts[-1] += 1
                    delay = target_dt - (time.perf_counter() - t0)
                    if delay > 0:
                        time.sleep(delay)
        except Exception as e:
            self.error.emit(f"Video capture error: {e}")
        finally:
            if writer is not None:
                writer.release()

    # ---------- audio ----------
    def _audio_loop(self, source: str):
        try:
            import pyaudiowpatch as pw
        except Exception:
            self._audio_fail = True
            self.error.emit("Audio module unavailable — recording video only.")
            return
        try:
            p = pw.PyAudioWPatch()
            if source == "mic":
                try:
                    dev = p.get_default_input_device_info()
                except Exception:
                    raise RuntimeError("No microphone found")
                is_loopback = False
            else:
                try:
                    dev = p.get_default_wasapi_loopback()
                except Exception:
                    raise RuntimeError("System audio (loopback) unavailable")
                is_loopback = True
            channels = int(min(int(dev.get("maxInputChannels", 2)), 2)) or 2
            rate = int(dev.get("defaultSampleRate", 44100))
            frames_per_buffer = 1024
            out_tmp = paths.tmp_dir()
            seg_index = 0
            while self._running:
                if self._paused:
                    while self._paused and self._running:
                        time.sleep(0.05)
                    continue
                wav_path = out_tmp / f"{self._cfg.basename}_{source}_seg{seg_index}_{int(time.time())}.wav"
                seg_index += 1
                wf = wave.open(str(wav_path), "wb")
                wf.setnchannels(channels)
                wf.setsampwidth(2)
                wf.setframerate(rate)
                stream = p.open(
                    format=pw.paInt16, channels=channels, rate=rate,
                    input=True, input_device_index=int(dev["index"]),
                    frames_per_buffer=frames_per_buffer)
                try:
                    while self._running and not self._paused:
                        try:
                            data = stream.read(frames_per_buffer, exception_on_overflow=False)
                        except Exception:
                            break
                        wf.writeframes(data)
                finally:
                    try:
                        stream.stop_stream()
                        stream.close()
                    except Exception:
                        pass
                    wf.close()
            p.terminate()
        except Exception as e:
            self._audio_fail = True
            self.error.emit(f"Audio error ({source}): {e}")

    # ---------- finalize ----------
    def _finalize(self):
        try:
            result = self._do_finalize()
        except Exception as e:
            result = RecorderResult(ok=False, error=f"Processing failed: {e}")
        self._set_state("idle")
        self.finished.emit(result)

    def _do_finalize(self) -> RecorderResult:
        cfg = self._cfg
        out_dir = Path(cfg.out_dir or paths.recordings_dir())
        out_dir.mkdir(parents=True, exist_ok=True)
        final = paths.unique_path(out_dir, cfg.basename, "mp4")
        tmp = paths.tmp_dir()
        import shutil
        videos = sorted(tmp.glob(f"{cfg.basename}_seg*.mp4"))
        audios = [] if self._audio_fail else sorted(
            tmp.glob(f"{cfg.basename}_*_seg*.wav"))
        total_frames = sum(self._seg_counts)
        duration = total_frames / max(1, cfg.fps)
        crf = QUALITY_CRF.get(cfg.quality, 23)
        ff = ffmpeg_exe()
        if not ff:
            # no ffmpeg: fall back to the raw capture of the first segment
            if videos:
                final2 = paths.unique_path(out_dir, cfg.basename, "mp4")
                shutil.move(str(videos[0]), str(final2))
                return RecorderResult(ok=True, path=str(final2), duration=duration,
                                      error="ffmpeg unavailable — saved raw capture.")
            return RecorderResult(ok=False, error="Nothing was recorded.")

        # prepare ONE audio track: concat segments per source, then mix sources
        audio_track = self._prepare_audio_track(tmp, cfg.basename, audios)

        # webcam picture-in-picture (optional)
        cam_segs = sorted(tmp.glob(f"{cfg.basename}_cam_seg*.mp4"))
        cam_list = None
        if cam_segs:
            cam_list = tmp / f"{cfg.basename}_cam_list.txt"
            cam_list.write_text(
                "\n".join(f"file '{c.as_posix()}'" for c in cam_segs), "utf-8")

        enc = ["-c:v", "libx264", "-crf", str(crf), "-preset", "veryfast",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        if len(videos) == 1:
            args = ["-i", videos[0]]
        else:
            vlist = tmp / f"{cfg.basename}_vlist.txt"
            vlist.write_text("\n".join(f"file '{v.as_posix()}'" for v in videos),
                             "utf-8")
            args = ["-f", "concat", "-safe", "0", "-i", vlist]
        if cam_list is not None:
            args += ["-f", "concat", "-safe", "0", "-i", cam_list]
        if audio_track is not None:
            args += ["-i", audio_track]
        if cam_list is not None:
            pip_w = max(64, int(cfg.region["width"]
                               * WEB_SIZES.get(cfg.webcam_size, 0.22)))
            pw = pip_w // 2 * 2
            mx = max(16, int(cfg.region["width"] * 0.02))
            my = max(16, int(cfg.region["height"] * 0.03))
            pos = {
                "br": f"main_w-overlay_w-{mx}:main_h-overlay_h-{my}",
                "bl": f"{mx}:main_h-overlay_h-{my}",
                "tr": f"main_w-overlay_w-{mx}:{my}",
                "tl": f"{mx}:{my}",
            }.get(cfg.webcam_pos, f"main_w-overlay_w-{mx}:main_h-overlay_h-{my}")
            fc = (f"[1:v]scale={pw}:-2[cam];"
                  f"[0:v][cam]overlay={pos}:shortest=0[v]")
            args += ["-filter_complex", fc, "-map", "[v]"]
            if audio_track is not None:
                args += ["-map", "2:a:0", *enc, "-c:a", "aac", "-b:a", "160k",
                         "-shortest"]
            else:
                args += [*enc, "-an"]
        elif audio_track is not None:
            args += ["-map", "0:v:0", "-map", "1:a:0",
                     *enc, "-c:a", "aac", "-b:a", "160k", "-shortest"]
        else:
            args += [*enc, "-an"]
        args += [final]
        ok, err = run_ffmpeg(args, on_progress=self.muxProgress.emit,
                             total_duration=duration)
        if not ok:
            # graceful fallback: keep the raw first segment so nothing is lost
            fallback = paths.unique_path(out_dir, cfg.basename, "mp4")
            shutil.move(str(videos[0]), str(fallback))
            self._cleanup_tmp(cfg.basename)
            return RecorderResult(ok=True, path=str(fallback), duration=duration,
                                  error=f"Muxing failed, raw capture saved. {err[-300:]}")
        self._cleanup_tmp(cfg.basename)
        return RecorderResult(ok=True, path=str(final), duration=duration,
                              had_audio=audio_track is not None)

    def _prepare_audio_track(self, tmp, basename, audios):
        """Return one wav path combining all audio segments, or None.

        - one source  -> segments concatenated sequentially
        - two sources -> each source concatenated, then both mixed (amix)
        """
        import shutil
        if not audios:
            return None

        def src_of(p: Path) -> str:
            if "_mic_" in p.name:
                return "mic"
            if "_system_" in p.name:
                return "system"
            return "audio"

        groups: dict[str, list] = {}
        for a in audios:
            groups.setdefault(src_of(a), []).append(a)

        def concat(files, tag):
            if len(files) == 1:
                return files[0]
            if not files:
                return None
            lst = tmp / f"{basename}_{tag}_list.txt"
            lst.write_text("\n".join(f"file '{f.as_posix()}'" for f in files),
                           "utf-8")
            out = tmp / f"{basename}_{tag}_joined.wav"
            ok, _ = run_ffmpeg(["-f", "concat", "-safe", "0", "-i", lst,
                                "-c:a", "pcm_s16le", out])
            return out if ok else None

        if len(groups) == 1:
            files = list(groups.values())[0]
            return concat(files, src_of(files[0]))

        mic = concat(groups.get("mic", []), "mic")
        sysd = concat(groups.get("system", []), "system")
        if mic and sysd:
            mixed = tmp / f"{basename}_mixed.wav"
            ok, _ = run_ffmpeg([
                "-i", mic, "-i", sysd, "-filter_complex",
                "amix=inputs=2:duration=longest:normalize=0",
                "-c:a", "pcm_s16le", mixed])
            if ok:
                return mixed
        return mic or sysd

    def _cleanup_tmp(self, basename):
        for f in paths.tmp_dir().glob(f"{basename}_*"):
            try:
                f.unlink()
            except Exception:
                pass

    def _set_state(self, s):
        self._state = s
        self.stateChanged.emit(s)
