"""
Real-time medication package OCR tester (Raspberry Pi 4B + Camera Module 3 NoIR Wide).

Architecture:
1) Main video thread captures/displays frames at high rate (target 30 FPS) and
   draws the centered target box plus an on-screen CAPTURE button.
2) When the user clicks the CAPTURE button (or presses SPACE), the current ROI
   crop is dispatched to a one-shot OCR worker thread via a queue.
3) The worker runs Tesseract once per request and writes the result back to
   shared state; the main thread overlays it on the live preview.

Press 'q' or ESC to exit.
"""

from __future__ import annotations

import argparse
import logging
import os
import queue
import tempfile
import threading
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2
import pytesseract

_PICAMERA2_IMPORT_ERROR: Optional[str] = None
try:
    from picamera2 import Picamera2

    PICAMERA2_AVAILABLE = True
except Exception as e:
    PICAMERA2_AVAILABLE = False
    Picamera2 = None  # type: ignore
    _PICAMERA2_IMPORT_ERROR = str(e)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(threadName)s - %(message)s",
)
logger = logging.getLogger(__name__)


def _detect_screen_for_preview() -> Tuple[int, int]:
    """Return the host screen size in pixels for sizing the OpenCV preview.

    Uses the existing Tk default root if one already exists (typical when
    invoked from the Tk GUI), so we avoid creating a second Tk interpreter
    which can deadlock when the caller is also a Tk app. Falls back to a
    safe default that fits the Raspberry Pi 7" official touchscreen.
    """
    try:
        import tkinter as tk
        root = getattr(tk, "_default_root", None)
        if root is not None:
            try:
                sw = int(root.winfo_screenwidth())
                sh = int(root.winfo_screenheight())
                if sw > 0 and sh > 0:
                    return (sw, sh)
            except Exception:
                pass
    except Exception:
        pass
    return (1024, 600)


def _scale_frame_for_display(frame, max_w: int, max_h: int, *, exact: bool = False):
    """Return a copy of ``frame`` sized for the cv2 preview window.

    * ``exact=False`` (default, windowed mode): shrink-to-fit within
      ``max_w x max_h`` while preserving aspect ratio; never upscales.
    * ``exact=True`` (fullscreen mode): resize to exactly
      ``max_w x max_h`` so mouse-click coordinates from
      ``cv2.setMouseCallback`` map 1:1 to the displayed pixels.

    The source frame is NOT mutated; the returned display frame is what
    the cv2 window shows. ROI extraction stays on the source frame so OCR
    keeps the high-resolution capture.
    """
    if frame is None:
        return frame
    h, w = frame.shape[:2]
    if w <= 0 or h <= 0 or max_w <= 0 or max_h <= 0:
        return frame.copy()
    if exact:
        if (w, h) == (max_w, max_h):
            return frame.copy()
        return cv2.resize(frame, (max_w, max_h), interpolation=cv2.INTER_AREA)
    scale = min(max_w / w, max_h / h)
    if scale >= 1.0:
        return frame.copy()
    new_w = max(1, int(w * scale))
    new_h = max(1, int(h * scale))
    return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)


def _log_picamera2_hint() -> None:
    """Explain why Picamera2 may be missing inside a venv on Raspberry Pi OS."""
    if PICAMERA2_AVAILABLE:
        return
    err = (_PICAMERA2_IMPORT_ERROR or "unknown error").strip()
    logger.warning(
        "Picamera2 is not importable (%s). CSI Camera Module 3 needs Picamera2; "
        "OpenCV on /dev/video0 often times out.",
        err,
    )
    el = err.lower()
    if "binary incompatibility" in el or "numpy.dtype" in el or "expected 96" in el:
        logger.error(
            "NumPy ABI mismatch: the NumPy in this environment does not match the "
            "binary extensions Picamera2/OpenCV were built against (common with pip NumPy 2.x in a venv)."
        )
        logger.error(
            "Try, inside the activated venv: "
            "pip install 'numpy<2' --force-reinstall  "
            "OR  pip uninstall -y numpy  (if venv uses --system-site-packages, use system NumPy)  "
            "OR  recreate: python3 -m venv --system-site-packages .venv && pip install pytesseract"
        )
    else:
        logger.warning(
            "Fix (pick one): (1) sudo apt install python3-picamera2 && recreate venv with "
            "python3 -m venv --system-site-packages .venv "
            "(2) pip install picamera2 inside the venv "
            "(3) run with system python3 after: sudo apt install python3-picamera2",
        )


def _probe_opencv_first_frame(cap, timeout_sec: float = 2.0) -> bool:
    """Return True if a non-empty frame arrives within timeout (avoids long V4L2 hangs)."""
    out: dict = {"ok": False, "done": False}

    def _work() -> None:
        try:
            ok, frm = cap.read()
            if ok and frm is not None and getattr(frm, "size", 0) > 0:
                out["ok"] = True
        finally:
            out["done"] = True

    th = threading.Thread(target=_work, daemon=True)
    th.start()
    th.join(timeout=timeout_sec)
    if not out["done"]:
        try:
            cap.release()
        except Exception:
            pass
        return False
    return out["ok"]


@dataclass
class SharedState:
    last_ocr_text: str = ""
    last_ocr_latency_ms: float = 0.0
    last_ocr_ts: float = 0.0
    last_ocr_conf: float = 0.0
    ocr_in_progress: bool = False
    last_capture_ts: float = 0.0


@dataclass
class CaptureResult:
    """Outcome of an interactive capture session when the user accepts an OCR result."""

    image_path: str
    ocr_text: str
    mean_confidence: float


class CameraReader:
    """Camera abstraction: Picamera2 first, fallback to OpenCV webcam."""

    def __init__(
        self,
        backend: str,
        width: int,
        height: int,
        camera_index: int,
        opencv_indices: List[int],
    ) -> None:
        self.backend = backend
        self.width = width
        self.height = height
        self.camera_index = camera_index
        self.opencv_indices = opencv_indices
        self.picam2 = None
        self.cap = None
        self.active_backend = None
        self._opencv_index_used: Optional[int] = None

    def open(self) -> None:
        if self.backend in ("auto", "picamera2"):
            if PICAMERA2_AVAILABLE and Picamera2 is not None:
                try:
                    self.picam2 = Picamera2()
                    config = self.picam2.create_preview_configuration(
                        main={"size": (self.width, self.height), "format": "RGB888"}
                    )
                    self.picam2.configure(config)
                    self.picam2.start()
                    self.active_backend = "picamera2"
                    logger.info("Camera backend: Picamera2 (libcamera / CSI)")
                    self._enable_continuous_af()
                    return
                except Exception as e:
                    logger.warning("Picamera2 open failed: %s", e)
                    if self.picam2 is not None:
                        try:
                            self.picam2.close()
                        except Exception:
                            pass
                    self.picam2 = None
                    if self.backend == "picamera2":
                        raise RuntimeError(
                            "Picamera2 was requested but failed to start. "
                            "Check camera cable, enable camera in raspi-config, "
                            "and ensure no other app is using the camera."
                        ) from e
            elif self.backend == "picamera2":
                _log_picamera2_hint()
                raise RuntimeError(
                    "Picamera2 requested but not importable. "
                    + (_PICAMERA2_IMPORT_ERROR or "module not found")
                )

        # OpenCV fallback — only for --backend auto or opencv (not after explicit picamera2 failure above)
        if self.backend in ("auto", "opencv"):
            _log_picamera2_hint()
            v4l2 = getattr(cv2, "CAP_V4L2", cv2.CAP_ANY)
            indices = self.opencv_indices if self.opencv_indices else [self.camera_index]
            for idx in indices:
                cap = None
                try:
                    cap = cv2.VideoCapture(idx, v4l2)
                except Exception as e:
                    logger.debug("OpenCV VideoCapture(%s): %s", idx, e)
                    continue
                if not cap.isOpened():
                    try:
                        cap.release()
                    except Exception:
                        pass
                    continue
                try:
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                    cap.set(cv2.CAP_PROP_FPS, 30)
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                except Exception:
                    pass
                if _probe_opencv_first_frame(cap, timeout_sec=2.5):
                    self.cap = cap
                    self._opencv_index_used = idx
                    self.active_backend = "opencv"
                    logger.info(
                        "Camera backend: OpenCV (index %s). "
                        "If preview is black or slow on Pi CSI, use Picamera2.",
                        idx,
                    )
                    return
                try:
                    cap.release()
                except Exception:
                    pass

            raise RuntimeError(
                "OpenCV could not capture frames from any index in "
                f"{indices}. On Raspberry Pi with Camera Module 3, install Picamera2 "
                "(see log above) and use --backend picamera2 or fix your venv."
            )

        raise RuntimeError(f"Unsupported backend: {self.backend}")

    def _enable_continuous_af(self) -> None:
        """Best-effort: enable continuous autofocus on Camera Module 3.

        Out-of-focus frames are the most common cause of "Tesseract returns
        garbage" on close-up medicine labels. We swallow any exception because
        not every libcamera build exposes the same control set.
        """
        if self.picam2 is None:
            return
        try:
            from libcamera import controls  # type: ignore
        except Exception as e:
            logger.warning("Continuous AF unavailable (libcamera import): %s", e)
            return
        controls_to_set = {}
        af_mode = getattr(getattr(controls, "AfModeEnum", None), "Continuous", None)
        if af_mode is not None:
            controls_to_set["AfMode"] = af_mode
        af_speed = getattr(getattr(controls, "AfSpeedEnum", None), "Fast", None)
        if af_speed is not None:
            controls_to_set["AfSpeed"] = af_speed
        if not controls_to_set:
            logger.warning("Continuous AF unavailable: no AfMode/AfSpeed enums in libcamera")
            return
        try:
            self.picam2.set_controls(controls_to_set)
            logger.info("Picamera2: continuous autofocus enabled (%s)", list(controls_to_set))
        except Exception as e:
            logger.warning("Continuous AF set_controls failed: %s", e)

    def read(self):
        if self.active_backend == "picamera2" and self.picam2 is not None:
            arr = self.picam2.capture_array()  # RGB
            return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        if self.active_backend == "opencv" and self.cap is not None:
            ok, frame = self.cap.read()
            return frame if ok else None
        return None

    def close(self) -> None:
        if self.picam2 is not None:
            try:
                self.picam2.stop()
                self.picam2.close()
            except Exception:
                pass
            self.picam2 = None
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None


def compute_target_box(
    frame_shape, width_ratio: float = 0.58, height_ratio: float = 0.38
) -> Tuple[int, int, int, int]:
    """Return centered ROI box for medicine package reading."""
    h, w = frame_shape[:2]
    bw = int(w * width_ratio)
    bh = int(h * height_ratio)
    x1 = (w - bw) // 2
    y1 = (h - bh) // 2
    x2 = x1 + bw
    y2 = y1 + bh
    return x1, y1, x2, y2


def compute_capture_button_box(
    frame_shape,
    button_w: int = 220,
    button_h: int = 64,
    bottom_margin: int = 56,
) -> Tuple[int, int, int, int]:
    """Return a bottom-center CAPTURE button rectangle in frame coords.

    Sized for fingertip touch on the Pi 7" touchscreen while leaving room
    for the FPS / latency status line below it.
    """
    h, w = frame_shape[:2]
    button_w = min(button_w, max(120, w - 40))
    button_h = min(button_h, max(40, h // 6))
    x1 = (w - button_w) // 2
    y2 = h - bottom_margin
    y1 = y2 - button_h
    x2 = x1 + button_w
    return x1, y1, x2, y2


def point_in_box(px: int, py: int, box: Tuple[int, int, int, int]) -> bool:
    """Return True if (px, py) is inside the (x1, y1, x2, y2) rectangle."""
    x1, y1, x2, y2 = box
    return x1 <= px <= x2 and y1 <= py <= y2


def preprocess_for_ocr(crop_bgr, upscale: float = 2.0):
    """
    Preprocess for glossy medicine packages:
      1. Upscale via INTER_CUBIC (raises effective DPI to ~600 from a 720p crop;
         Tesseract performs best when characters are roughly 30-40 px tall).
      2. Grayscale.
      3. CLAHE (clipLimit=2.0, tileGridSize=8x8) to even out glossy/uneven lighting.
      4. 3x3 GaussianBlur to suppress fine speckle from sensor noise.
      5. Adaptive threshold (block 35, C=10) for binary output robust to glare.

    Returns a single-channel uint8 image suitable for pytesseract.
    """
    if upscale and upscale > 1.0:
        new_w = int(crop_bgr.shape[1] * upscale)
        new_h = int(crop_bgr.shape[0] * upscale)
        crop_bgr = cv2.resize(crop_bgr, (new_w, new_h), interpolation=cv2.INTER_CUBIC)
    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    gray = clahe.apply(gray)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    processed = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        35,
        10,
    )
    return processed


def run_tesseract_with_conf(
    img,
    lang: str,
    psm: int,
    min_conf: int,
) -> Tuple[str, float]:
    """Run Tesseract via image_to_data and return (text, mean_word_confidence).

    Words below `min_conf` are dropped before forming the output string. Tesseract
    uses confidence values in the [0, 100] range, with -1 meaning "no confidence
    reported" - we always discard those.
    """
    cfg = f"--psm {psm}"
    data = pytesseract.image_to_data(
        img, lang=lang, config=cfg, output_type=pytesseract.Output.DICT
    )
    words: List[str] = []
    confs: List[float] = []
    for tok, conf in zip(data.get("text", []), data.get("conf", [])):
        if not tok or not str(tok).strip():
            continue
        try:
            c = float(conf)
        except (TypeError, ValueError):
            continue
        if c < 0:  # "no confidence" sentinel
            continue
        if c < min_conf:
            continue
        words.append(str(tok))
        confs.append(c)
    text = " ".join(words)
    mean_conf = (sum(confs) / len(confs)) if confs else 0.0
    return text, mean_conf


# PSM modes tried (in order) when --multi-psm is enabled. Picked to span:
#   6  = single uniform block (default, dense labels)
#   4  = single column of variable-size text (bilingual stacked layouts)
#   11 = sparse text, no particular order (scattered dosage hints)
MULTI_PSM_MODES: Tuple[int, ...] = (6, 4, 11)


def ocr_worker(
    shared: SharedState,
    lock: threading.Lock,
    job_q: "queue.Queue",
    min_chars: int,
    lang: str,
    psm: int,
    upscale: float,
    min_confidence: int,
    multi_psm: bool,
) -> None:
    """One-shot OCR worker: process each ROI crop pushed onto job_q.

    A `None` sentinel on the queue tells the worker to exit cleanly.
    """
    while True:
        crop = job_q.get()
        if crop is None:
            return

        t0 = time.perf_counter()
        text = ""
        mean_conf = 0.0
        chosen_psm = psm
        try:
            prep = preprocess_for_ocr(crop, upscale=upscale)
            if multi_psm:
                best_text, best_conf, best_psm = "", -1.0, psm
                for candidate in MULTI_PSM_MODES:
                    t_psm, c_psm = run_tesseract_with_conf(
                        prep, lang=lang, psm=candidate, min_conf=min_confidence
                    )
                    if c_psm > best_conf:
                        best_text, best_conf, best_psm = t_psm, c_psm, candidate
                text, mean_conf, chosen_psm = best_text, max(best_conf, 0.0), best_psm
            else:
                text, mean_conf = run_tesseract_with_conf(
                    prep, lang=lang, psm=psm, min_conf=min_confidence
                )
            text = " ".join(text.split())
        except Exception as e:
            text = ""
            mean_conf = 0.0
            logger.warning("OCR error: %s", e)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        if len(text) < min_chars:
            text = ""
            mean_conf = 0.0

        with lock:
            shared.last_ocr_text = text
            shared.last_ocr_latency_ms = latency_ms
            shared.last_ocr_ts = time.time()
            shared.last_ocr_conf = mean_conf
            shared.ocr_in_progress = False
        logger.info(
            "OCR latency: %.1f ms | text_len=%d | conf=%.1f%% | psm=%d | lang=%s",
            latency_ms,
            len(text),
            mean_conf,
            chosen_psm,
            lang,
        )


def put_multiline_text(frame, text: str, x: int, y: int, color=(50, 220, 50)) -> None:
    if not text:
        return
    lines = []
    max_chars = 52
    for chunk in text.split():
        if not lines or len(lines[-1]) + len(chunk) + 1 > max_chars:
            lines.append(chunk)
        else:
            lines[-1] = f"{lines[-1]} {chunk}"
    for i, line in enumerate(lines[:3]):
        cv2.putText(
            frame,
            line,
            (x, y + i * 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.58,
            color,
            2,
            cv2.LINE_AA,
        )


def _compute_action_buttons(
    frame_shape, enable_accept: bool
) -> Tuple[Tuple[int, int, int, int], Optional[Tuple[int, int, int, int]]]:
    """Return (capture_box, use_result_box).

    When `enable_accept` is False, `use_result_box` is None and CAPTURE stays
    centered exactly like the standalone tester. When True, CAPTURE shifts
    left-of-center and a USE RESULT button is added right-of-center, matching
    widths.
    """
    h, w = frame_shape[:2]
    button_w_default = 220
    button_h_default = 64
    bottom_margin = 56
    button_h = min(button_h_default, max(40, h // 6))
    y2 = h - bottom_margin
    y1 = y2 - button_h
    if not enable_accept:
        button_w = min(button_w_default, max(120, w - 40))
        x1 = (w - button_w) // 2
        return (x1, y1, x1 + button_w, y2), None
    gap = 24
    button_w = min(button_w_default, max(120, (w - 80 - gap) // 2))
    total = button_w * 2 + gap
    start_x = (w - total) // 2
    cap_box = (start_x, y1, start_x + button_w, y2)
    use_box = (start_x + button_w + gap, y1, start_x + button_w + gap + button_w, y2)
    return cap_box, use_box


def run_capture_session(
    backend: str = "auto",
    width: int = 1280,
    height: int = 720,
    camera_index: int = 0,
    opencv_indices: Optional[List[int]] = None,
    lang: str = "eng",
    psm: int = 6,
    upscale: float = 2.0,
    min_confidence: int = 50,
    min_chars: int = 4,
    multi_psm: bool = False,
    enable_accept: bool = False,
    save_dir: Optional[str] = None,
    window_title: str = "Medicine OCR Test (q to quit)",
    display_max_width: Optional[int] = None,
    display_max_height: Optional[int] = None,
    fullscreen: bool = True,
) -> Optional[CaptureResult]:
    """Run an interactive medicine OCR session.

    Always shows the live preview with the centered target box and a CAPTURE
    button. When ``enable_accept`` is True, an additional USE RESULT button is
    drawn (greyed-out until OCR has produced text); clicking it (or pressing
    ENTER) ends the session and returns a :class:`CaptureResult` with the
    cropped ROI saved to ``save_dir``.

    Returns ``None`` when the user cancels (q / ESC), when the camera fails
    to open, or when ``enable_accept`` is False (the tester mode).
    """
    if not opencv_indices:
        opencv_indices = [camera_index]

    camera = CameraReader(
        backend=backend,
        width=width,
        height=height,
        camera_index=camera_index,
        opencv_indices=list(opencv_indices),
    )

    shared = SharedState()
    lock = threading.Lock()
    job_q: "queue.Queue" = queue.Queue(maxsize=1)
    ocr_thread = threading.Thread(
        target=ocr_worker,
        name="OCR-Thread",
        args=(
            shared,
            lock,
            job_q,
            max(min_chars, 0),
            lang,
            max(0, min(13, psm)),
            max(1.0, upscale),
            max(0, min(100, min_confidence)),
            bool(multi_psm),
        ),
        daemon=True,
    )

    try:
        camera.open()
    except Exception as e:
        logger.error("Failed to open camera: %s", e)
        return None

    ocr_thread.start()
    if enable_accept:
        logger.info(
            "Starting capture. Click CAPTURE (or SPACE) to OCR. "
            "Click USE RESULT (or ENTER) to accept. Press 'q' or ESC to cancel."
        )
    else:
        logger.info(
            "Starting preview. Click CAPTURE (or press SPACE) to OCR. Press 'q' or ESC to quit."
        )

    # Mutable holder visible to the mouse callback. The main loop refreshes
    # geometry/ROI every frame so the callback always sees the latest values
    # without holding the OCR lock.
    ui_state: dict = {
        "button_box": (0, 0, 0, 0),
        "use_result_box": (0, 0, 0, 0),
        "current_roi": None,
    }

    accept_state: dict = {
        "accepted": False,
        "captured_text": "",
        "captured_conf": 0.0,
        "captured_roi": None,
    }

    def _enqueue_capture() -> None:
        roi = ui_state.get("current_roi")
        if roi is None:
            return
        with lock:
            if shared.ocr_in_progress:
                return
            shared.ocr_in_progress = True
            shared.last_capture_ts = time.time()
        try:
            job_q.put_nowait(roi.copy())
        except queue.Full:
            with lock:
                shared.ocr_in_progress = False

    def _try_accept_result() -> bool:
        if not enable_accept:
            return False
        with lock:
            if shared.ocr_in_progress:
                return False
            text = shared.last_ocr_text
            conf = shared.last_ocr_conf
        if not text:
            return False
        roi = ui_state.get("current_roi")
        if roi is None:
            return False
        accept_state["accepted"] = True
        accept_state["captured_text"] = text
        accept_state["captured_conf"] = conf
        accept_state["captured_roi"] = roi.copy()
        return True

    # One-shot click diagnostic so the user can verify coordinate alignment
    # if the buttons feel unresponsive on a particular display backend.
    click_diag = {"logged": False}

    def _on_mouse(event, x, y, flags, _param) -> None:
        if event != cv2.EVENT_LBUTTONDOWN:
            return

        cap_box = ui_state.get("button_box") or (0, 0, 0, 0)
        use_box = ui_state.get("use_result_box") or (0, 0, 0, 0)

        if not click_diag["logged"]:
            click_diag["logged"] = True
            logger.info(
                "Click diagnostic - first click at (%d, %d). "
                "CAPTURE box=%s, USE_RESULT box=%s",
                x, y, cap_box, use_box,
            )

        # Primary hit-test: image-pixel coords (matches the display frame
        # we draw onto). On every reasonable OpenCV backend with a
        # WINDOW_GUI_NORMAL window whose size equals the image, this is
        # what the callback delivers.
        if point_in_box(x, y, cap_box):
            _enqueue_capture()
            return
        if enable_accept and point_in_box(x, y, use_box):
            _try_accept_result()
            return

        # Defensive fallback: a few backends report click coords in
        # screen-pixel space rather than image-pixel space. If the image
        # was scaled to a different size than the screen, remap the click
        # before the second hit-test. This keeps the buttons reachable
        # even when the backend's coord convention doesn't match.
        det_w, det_h = ui_state.get("screen_size", (0, 0))
        img_h, img_w = ui_state.get("display_shape", (0, 0))
        if det_w > 0 and det_h > 0 and img_w > 0 and img_h > 0 and (
            (det_w, det_h) != (img_w, img_h)
        ):
            rx = int(x * img_w / det_w)
            ry = int(y * img_h / det_h)
            if point_in_box(rx, ry, cap_box):
                logger.info("Click remapped (%d,%d)->(%d,%d) hit CAPTURE", x, y, rx, ry)
                _enqueue_capture()
                return
            if enable_accept and point_in_box(rx, ry, use_box):
                logger.info("Click remapped (%d,%d)->(%d,%d) hit USE RESULT", x, y, rx, ry)
                _try_accept_result()
                return

    frame_count = 0
    fps_window_start = time.perf_counter()
    preview_name = window_title
    last_no_frame_log = 0.0
    no_frame_streak = 0
    mouse_cb_registered = False
    cancelled = False

    # Decide the display size and where to position the preview window
    # on screen. We deliberately use a plain WM-managed window (not cv2
    # hardware fullscreen) because mixing cv2 fullscreen with subsequent
    # Tk Toplevel creation can crash the Pi's display server. Margins
    # leave room for the WM title bar / borders so the window fits fully
    # on a small touch panel like the Pi 7" 1024x600.
    det_w, det_h = _detect_screen_for_preview()
    # Reserve ~32 px horizontally (~16 px each side for window borders)
    # and ~90 px vertically (~30 px title bar + ~60 px bottom buffer for
    # the FPS / hint line). These values keep the entire image region
    # clearly visible on a 1024x600 panel.
    chrome_w = 32
    chrome_h = 90
    if display_max_width is None:
        display_max_width = max(640, det_w - chrome_w)
    if display_max_height is None:
        display_max_height = max(360, det_h - chrome_h)
    # Center the window inside the screen so the preview is clearly
    # visible (rather than pinned to the top-left where part of it would
    # fall behind a taskbar or off the bottom edge).
    win_x = max(0, (det_w - display_max_width) // 2)
    win_y = max(0, (det_h - display_max_height) // 2)
    logger.info(
        "Preview display=%dx%d at (%d,%d) (source frames %dx%d, fullscreen_requested=%s)",
        display_max_width, display_max_height, win_x, win_y,
        width, height, fullscreen,
    )

    # Use the safest possible cv2 window configuration: AUTOSIZE means
    # the window matches the image we hand it via imshow (so mouse-click
    # coords line up 1:1 with what we draw), and we never touch the
    # fullscreen / GUI-flag properties that tend to destabilise the X
    # server when followed by a Tk Toplevel.
    try:
        cv2.namedWindow(preview_name, cv2.WINDOW_AUTOSIZE)
        try:
            cv2.moveWindow(preview_name, win_x, win_y)
        except Exception:
            pass
    except Exception as e:
        logger.debug("Window setup skipped: %s", e)

    try:
        while True:
            frame = camera.read()
            if frame is None:
                no_frame_streak += 1
                now = time.time()
                if now - last_no_frame_log >= 5.0:
                    last_no_frame_log = now
                    logger.warning(
                        "No frame from camera (streak=%s). If using CSI camera on Pi, "
                        "use Picamera2: sudo apt install python3-picamera2 && "
                        "python3 -m venv --system-site-packages .venv",
                        no_frame_streak,
                    )
                time.sleep(0.02)
                continue
            no_frame_streak = 0

            # ROI is extracted from the SOURCE frame so OCR keeps the full
            # capture resolution; the display frame is only for the cv2
            # preview and is sized to fit the screen.
            sx1, sy1, sx2, sy2 = compute_target_box(frame.shape)
            crop = frame[sy1:sy2, sx1:sx2].copy()
            ui_state["current_roi"] = crop

            display_frame = _scale_frame_for_display(
                frame, display_max_width, display_max_height,
                exact=False,
            )

            with lock:
                ocr_text = shared.last_ocr_text
                ocr_latency = shared.last_ocr_latency_ms
                ocr_busy = shared.ocr_in_progress
                ocr_conf = shared.last_ocr_conf

            # All UI overlays use the DISPLAY frame's coordinate system so
            # that the mouse callback (which receives window-pixel coords =
            # display-frame coords) lines up with the drawn buttons.
            dx1, dy1, dx2, dy2 = compute_target_box(display_frame.shape)

            cv2.rectangle(display_frame, (dx1, dy1), (dx2, dy2), (0, 220, 255), 2)
            cv2.putText(
                display_frame,
                "Target OCR Box",
                (dx1, max(24, dy1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (0, 220, 255),
                2,
                cv2.LINE_AA,
            )

            # OCR overlay.
            if ocr_busy:
                ocr_overlay = "OCR: Processing..."
            elif ocr_text:
                ocr_overlay = f"OCR (conf {ocr_conf:.0f}%): {ocr_text}"
            else:
                ocr_overlay = "OCR: (press CAPTURE to scan)"
            put_multiline_text(
                display_frame,
                ocr_overlay,
                dx1,
                min(display_frame.shape[0] - 20, dy2 + 28),
            )

            # Action buttons - in DISPLAY coords so click hit-tests match.
            cap_box, use_box = _compute_action_buttons(
                display_frame.shape, enable_accept
            )
            ui_state["button_box"] = cap_box
            ui_state["use_result_box"] = use_box if use_box is not None else (0, 0, 0, 0)
            ui_state["display_shape"] = display_frame.shape[:2]  # (h, w)
            ui_state["screen_size"] = (det_w, det_h)

            # CAPTURE button (always shown).
            bx1, by1, bx2, by2 = cap_box
            cap_fill = (90, 90, 90) if ocr_busy else (40, 160, 60)
            cap_border = (200, 200, 200) if ocr_busy else (255, 255, 255)
            cv2.rectangle(display_frame, (bx1, by1), (bx2, by2), cap_fill, thickness=cv2.FILLED)
            cv2.rectangle(display_frame, (bx1, by1), (bx2, by2), cap_border, thickness=2)
            cap_label = "Processing..." if ocr_busy else "CAPTURE"
            (tw, th), _ = cv2.getTextSize(cap_label, cv2.FONT_HERSHEY_SIMPLEX, 0.85, 2)
            cv2.putText(
                display_frame,
                cap_label,
                (bx1 + (bx2 - bx1 - tw) // 2, by1 + (by2 - by1 + th) // 2),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.85,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

            # USE RESULT button (only when enable_accept; greyed until text is ready).
            if use_box is not None:
                ux1, uy1, ux2, uy2 = use_box
                use_ready = (not ocr_busy) and bool(ocr_text)
                use_fill = (50, 110, 200) if use_ready else (70, 70, 70)
                use_border = (255, 255, 255) if use_ready else (160, 160, 160)
                cv2.rectangle(display_frame, (ux1, uy1), (ux2, uy2), use_fill, thickness=cv2.FILLED)
                cv2.rectangle(display_frame, (ux1, uy1), (ux2, uy2), use_border, thickness=2)
                use_label = "USE RESULT" if use_ready else "USE RESULT (n/a)"
                (utw, uth), _ = cv2.getTextSize(use_label, cv2.FONT_HERSHEY_SIMPLEX, 0.75, 2)
                use_text_color = (255, 255, 255) if use_ready else (200, 200, 200)
                cv2.putText(
                    display_frame,
                    use_label,
                    (ux1 + (ux2 - ux1 - utw) // 2, uy1 + (uy2 - uy1 + uth) // 2),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.75,
                    use_text_color,
                    2,
                    cv2.LINE_AA,
                )

            hint = (
                "Click CAPTURE (SPACE) | USE RESULT (ENTER) | q/ESC cancel"
                if enable_accept
                else "Click CAPTURE (or press SPACE) | q/ESC quit"
            )
            cv2.putText(
                display_frame,
                f"OCR latency: {ocr_latency:.1f} ms | {hint}",
                (14, display_frame.shape[0] - 16),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

            cv2.imshow(preview_name, display_frame)
            if not mouse_cb_registered:
                try:
                    cv2.setMouseCallback(preview_name, _on_mouse)
                    mouse_cb_registered = True
                except Exception as e:
                    logger.warning(
                        "Mouse callback unavailable (%s). Use keyboard shortcuts.", e
                    )

            if accept_state["accepted"]:
                break

            key = cv2.waitKey(1) & 0xFF
            if key in (27, ord("q")):
                cancelled = True
                break
            if key == ord(" "):
                _enqueue_capture()
            if enable_accept and key in (10, 13):  # LF / CR
                if _try_accept_result():
                    break

            frame_count += 1
            now = time.perf_counter()
            elapsed = now - fps_window_start
            if elapsed >= 1.0:
                fps = frame_count / elapsed
                logger.info("Preview FPS: %.1f", fps)
                frame_count = 0
                fps_window_start = now
    finally:
        # 1. Signal the OCR worker to exit and wait briefly. We do this
        #    BEFORE touching cv2 so the worker isn't mid-Tesseract when
        #    the main thread starts tearing down the GUI.
        try:
            job_q.put_nowait(None)
        except queue.Full:
            try:
                job_q.get_nowait()
            except queue.Empty:
                pass
            try:
                job_q.put_nowait(None)
            except queue.Full:
                pass
        try:
            ocr_thread.join(timeout=2.0)
        except Exception:
            pass

        # 2. Destroy only OUR named window (gentler on the X11 connection
        #    than destroyAllWindows()), then pump the GUI event loop a
        #    few times so the X server / compositor actually processes
        #    the unmap+destroy events before any subsequent Tk Toplevel
        #    is created. Without this flush, the cv2 -> Tk handover races
        #    and can crash the display server on the Pi.
        try:
            cv2.destroyWindow(preview_name)
        except Exception:
            try:
                cv2.destroyAllWindows()
            except Exception:
                pass
        for _ in range(5):
            try:
                cv2.waitKey(1)
            except Exception:
                break

        # 3. Close the camera last so cv2 has fully released the window
        #    before any V4L2 / picamera2 tear-down begins.
        try:
            camera.close()
        except Exception:
            logger.debug("camera.close() raised during teardown", exc_info=True)

    if cancelled or not accept_state["accepted"]:
        return None
    if accept_state["captured_roi"] is None:
        return None

    target_dir = save_dir or tempfile.gettempdir()
    try:
        os.makedirs(target_dir, exist_ok=True)
    except Exception as e:
        logger.warning("Could not create save_dir %s: %s", target_dir, e)
        target_dir = tempfile.gettempdir()
    ts = time.strftime("%Y%m%d_%H%M%S")
    save_path = os.path.join(target_dir, f"medication_capture_{ts}.png")
    try:
        cv2.imwrite(save_path, accept_state["captured_roi"])
    except Exception as e:
        logger.warning("Failed to save capture image to %s: %s", save_path, e)
        return None

    return CaptureResult(
        image_path=save_path,
        ocr_text=accept_state["captured_text"],
        mean_confidence=float(accept_state["captured_conf"]),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Real-time video OCR tester.")
    parser.add_argument(
        "--backend",
        choices=("auto", "picamera2", "opencv"),
        default="auto",
        help="Camera backend. Use 'opencv' to test on PC webcam.",
    )
    parser.add_argument(
        "--camera-index",
        type=int,
        default=0,
        help="Preferred OpenCV index when --opencv-indices is not used.",
    )
    parser.add_argument(
        "--opencv-indices",
        type=str,
        default="0,1,2,3,4,5",
        help="Comma-separated OpenCV indices to try (auto/opencv fallback).",
    )
    parser.add_argument("--width", type=int, default=1280, help="Capture width.")
    parser.add_argument("--height", type=int, default=720, help="Capture height.")
    parser.add_argument(
        "--min-chars",
        type=int,
        default=4,
        help="Minimum text length to display OCR result.",
    )
    parser.add_argument(
        "--lang",
        type=str,
        default="eng",
        help="Tesseract languages, e.g. 'eng', 'chi_tra', 'eng+chi_tra'.",
    )
    parser.add_argument(
        "--psm",
        type=int,
        default=6,
        help="Tesseract page segmentation mode (default 6 = single block of text).",
    )
    parser.add_argument(
        "--upscale",
        type=float,
        default=2.0,
        help="ROI upscale factor before OCR (1.0 disables; 2.0 recommended for fine print).",
    )
    parser.add_argument(
        "--min-confidence",
        type=int,
        default=50,
        help="Drop words with Tesseract confidence below this value (0-100).",
    )
    parser.add_argument(
        "--multi-psm",
        action="store_true",
        help="Try PSM modes 6, 4, 11 per capture and keep the highest-confidence result (~3x latency).",
    )
    parser.add_argument(
        "--no-fullscreen",
        action="store_true",
        help="Run the preview in a windowed cv2 window instead of fullscreen "
             "(useful on a desktop with multiple monitors).",
    )
    args = parser.parse_args()

    opencv_indices: List[int] = []
    for part in args.opencv_indices.replace(" ", "").split(","):
        if not part:
            continue
        try:
            opencv_indices.append(int(part))
        except ValueError:
            logger.warning("Ignoring bad opencv index %r", part)
    if not opencv_indices:
        opencv_indices = [args.camera_index]

    run_capture_session(
        backend=args.backend,
        width=args.width,
        height=args.height,
        camera_index=args.camera_index,
        opencv_indices=opencv_indices,
        lang=args.lang,
        psm=args.psm,
        upscale=args.upscale,
        min_confidence=args.min_confidence,
        min_chars=args.min_chars,
        multi_psm=bool(args.multi_psm),
        enable_accept=False,
        fullscreen=not args.no_fullscreen,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

