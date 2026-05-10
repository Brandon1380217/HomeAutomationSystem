"""
Medication package OCR (pilot) for Elderly Home Automation System.

This module provides a minimal pipeline to:
- Capture an image from a camera.
- Run OCR using Tesseract (via pytesseract) for English and Traditional Chinese.
- Parse simple dosage patterns (portion per intake, times per day, interval in hours).
- Create one or more Medication events in the calendar service.

It is intentionally conservative: if OCR or parsing fails, it surfaces the raw text
for manual review and does not create events automatically.

Dependencies (must be installed on the Raspberry Pi for full functionality):
- OpenCV (`opencv-python`) for USB webcam capture and image loading, or optional preprocessing.
- On Raspberry Pi CSI cameras (e.g. Camera Module 3), capture may use `rpicam-still` or
  `libcamera-still` from `rpicam-apps` / `libcamera-apps` when OpenCV cannot open the device.
- Tesseract OCR engine with `eng` and `chi_tra` language packs.
- `pytesseract` Python binding.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, time as dt_time
from typing import List, Optional, Tuple

try:
    import cv2  # type: ignore

    CV2_AVAILABLE = True
except Exception:  # ImportError or runtime issues
    CV2_AVAILABLE = False

try:
    import pytesseract  # type: ignore

    PYTESSERACT_AVAILABLE = True
except Exception:
    PYTESSERACT_AVAILABLE = False

from utils.calendar_service import CalendarService

logger = logging.getLogger(__name__)

# Live preview / auto-capture tuning knobs (used by GUI integration code).
# Keep defaults conservative for Raspberry Pi performance.
OPENCV_PREVIEW_TIMEOUT_SEC = 60
MEDICATION_AUTO_OCR_INTERVAL_MS = 2000
MEDICATION_AUTO_STABLE_COUNT = 2
MEDICATION_CAPTURE_USE_AUTOMATIC = "__MEDICATION_AUTO_CAPTURE__"

# Lookup tables used by the parsing helpers below.
_NUMBER_WORDS = {
    "once": 1,
    "one": 1,
    "twice": 2,
    "two": 2,
    "thrice": 3,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
}

# Common Latin pharmacy abbreviations for "times per day".
# "qd"/"od" = once daily, "bid" = twice, "tid" = thrice, "qid" = four times,
# "qhs"/"hs" = at bedtime (treated as once-daily).
_LATIN_TIMES_PER_DAY = {
    "qd": 1,
    "od": 1,
    "qhs": 1,
    "hs": 1,
    "bid": 2,
    "tid": 3,
    "qid": 4,
}

_ZH_NUMBER_WORDS = {
    "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6,
}

# Normalise dosage-unit abbreviations to a friendly long form for display.
_UNIT_NORMALISE = {
    "tab": "tablet",
    "tabs": "tablets",
    "cap": "capsule",
    "caps": "capsules",
}


class MedicationOCRUnavailableError(RuntimeError):
    """Raised when camera or OCR dependencies are not available."""


class MedicationParseError(RuntimeError):
    """Raised when OCR text cannot be parsed into a schedule.

    Carries the OCR text so callers (e.g. the GUI confirm form) can recover
    and show the recognised text even when structured parsing fails.
    """

    def __init__(self, message: str, raw_text: str = ""):
        super().__init__(message)
        self.raw_text = raw_text


@dataclass
class MedicationSchedule:
    portion_text: Optional[str]
    times_per_day: Optional[int]
    interval_hours: Optional[int]
    raw_text: str


class MedicationOCRService:
    """
    Service for medication package recognition (pilot).

    Typical usage:
        service = MedicationOCRService(calendar_service)
        image_path, ocr_text, schedule = service.scan_label_and_parse()
        event_ids = service.create_events_from_schedule(schedule)
    """

    def __init__(self, calendar_service: CalendarService):
        self.calendar_service = calendar_service

    # ==================== High-level pipeline ====================

    def scan_label_and_parse(self) -> Tuple[str, str, MedicationSchedule]:
        """
        Open the interactive medicine OCR session (live preview + CAPTURE +
        USE RESULT), then parse a schedule from the accepted OCR text.

        Returns:
            (image_path, ocr_text, schedule)

        Raises:
            MedicationOCRUnavailableError: if the capture session helper cannot
                be imported, the camera fails to open, or the user cancels.
            MedicationParseError: if OCR text cannot be parsed into a schedule
                (carries `raw_text` so the GUI can still show the recognised text).
        """
        # Defensive sys.path bootstrap: scan_label_and_parse may be called from
        # contexts (unit tests, ad-hoc scripts) where raspberry_pi/ isn't on
        # sys.path. The GUI launcher already ensures it for the normal path.
        rpi_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if rpi_dir not in sys.path:
            sys.path.insert(0, rpi_dir)
        try:
            from test_medication_ocr import run_capture_session
        except Exception as e:
            raise MedicationOCRUnavailableError(
                f"Medicine capture session unavailable: {e}"
            ) from e

        save_dir = tempfile.mkdtemp(prefix="medication_ocr_")
        try:
            result = run_capture_session(
                backend="auto",
                width=1280,
                height=720,
                lang="eng",
                psm=6,
                upscale=2.0,
                min_confidence=50,
                min_chars=4,
                multi_psm=False,
                enable_accept=True,
                save_dir=save_dir,
                window_title="Scan Medicine - press CAPTURE then USE RESULT",
                # Kiosk mode: take the whole touch display so no UI is clipped.
                fullscreen=True,
            )
        except Exception as e:
            raise MedicationOCRUnavailableError(
                f"Medicine capture session failed: {e}"
            ) from e

        if result is None:
            raise MedicationOCRUnavailableError("User cancelled medicine scan")

        schedule = self._parse_medication_instructions(result.ocr_text)
        return result.image_path, result.ocr_text, schedule

    def process_image_and_parse(self, image_path: str) -> Tuple[str, MedicationSchedule]:
        """
        Run OCR and schedule parsing on an existing image file.

        Returns:
            (ocr_text, schedule)
        """
        ocr_text = self._run_ocr(image_path)
        schedule = self._parse_medication_instructions(ocr_text)
        return ocr_text, schedule

    # ==================== Camera capture and OCR ====================

    def _capture_image_from_camera(self) -> str:
        """
        Capture a single frame and save to a temp file.

        Order:
        1. OpenCV ``VideoCapture(0)`` — works well for USB webcams.
        2. Fallback: ``rpicam-still`` or ``libcamera-still`` — required for many Raspberry Pi
           CSI cameras (e.g. Camera Module 3) because they are not exposed like ``/dev/video0``.
        """
        errors: List[str] = []

        if CV2_AVAILABLE:
            try:
                return self._capture_via_opencv()
            except MedicationOCRUnavailableError as e:
                errors.append(f"OpenCV: {e}")
                logger.info("Medication OCR (pilot): OpenCV capture failed, trying libcamera CLI: %s", e)
        else:
            errors.append("OpenCV (cv2) not installed; skipping VideoCapture.")

        try:
            return self._capture_via_libcamera_cli()
        except MedicationOCRUnavailableError as e:
            errors.append(f"libcamera CLI: {e}")
            raise MedicationOCRUnavailableError(
                "Could not capture an image. Tried OpenCV (device 0), then rpicam-still / "
                "libcamera-still for CSI cameras. Details: "
                + " | ".join(errors)
            ) from e

    def _capture_via_opencv(self) -> str:
        """Capture using OpenCV; grayscale + Otsu threshold for OCR."""
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            cap.release()
            raise MedicationOCRUnavailableError(
                "Unable to open camera (device 0). USB webcam may be missing or busy."
            )

        ret, frame = cap.read()
        cap.release()

        if not ret or frame is None:
            raise MedicationOCRUnavailableError("Failed to read frame from camera.")

        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            _, processed = cv2.threshold(gray, 0, 255, cv2.THRESH_OTSU | cv2.THRESH_BINARY)
        except Exception:
            processed = frame

        tmp_dir = tempfile.gettempdir()
        filename = f"med_label_{int(time.time())}.png"
        image_path = os.path.join(tmp_dir, filename)

        if not cv2.imwrite(image_path, processed):
            raise MedicationOCRUnavailableError(f"Failed to save captured image to {image_path}.")

        logger.info("Medication OCR (pilot): captured image via OpenCV at %s", image_path)
        return image_path

    def _capture_via_libcamera_cli(self) -> str:
        """
        Capture a still using Raspberry Pi OS libcamera apps (CSI camera, e.g. IMX708).
        Tries ``rpicam-still`` first (Bookworm), then ``libcamera-still`` (older naming).
        """
        for cmd_name in ("rpicam-still", "libcamera-still"):
            bin_path = shutil.which(cmd_name)
            if not bin_path:
                continue

            tmp_dir = tempfile.gettempdir()
            image_path = os.path.join(tmp_dir, f"med_label_{int(time.time())}.jpg")

            # -n: no preview window (headless / kiosk friendly)
            # -t: timeout before capture (ms)
            try:
                result = subprocess.run(
                    [bin_path, "-n", "-t", "3000", "-o", image_path],
                    capture_output=True,
                    text=True,
                    timeout=45,
                    check=False,
                )
            except subprocess.TimeoutExpired as e:
                raise MedicationOCRUnavailableError(
                    f"{cmd_name} timed out while capturing."
                ) from e
            except OSError as e:
                logger.warning("Medication OCR (pilot): failed to run %s: %s", cmd_name, e)
                continue

            if result.returncode != 0:
                err = (result.stderr or result.stdout or "").strip()
                logger.warning(
                    "Medication OCR (pilot): %s exited %s: %s",
                    cmd_name,
                    result.returncode,
                    err[:500],
                )
                continue

            if not os.path.isfile(image_path) or os.path.getsize(image_path) < 100:
                logger.warning("Medication OCR (pilot): %s produced no usable image at %s", cmd_name, image_path)
                continue

            logger.info(
                "Medication OCR (pilot): captured image via %s at %s", cmd_name, image_path
            )
            return image_path

        raise MedicationOCRUnavailableError(
            "Neither rpicam-still nor libcamera-still is available or capture failed. "
            "Install: sudo apt install rpicam-apps (or libcamera-apps) on Raspberry Pi."
        )

    def _run_ocr(self, image_path: str) -> str:
        """
        Run Tesseract OCR on the given image using English + Traditional Chinese.
        """
        if not PYTESSERACT_AVAILABLE:
            raise MedicationOCRUnavailableError(
                "pytesseract is not available. Install 'pytesseract' and the Tesseract OCR "
                "engine with 'eng' and 'chi_tra' language packs."
            )

        if not CV2_AVAILABLE:
            raise MedicationOCRUnavailableError(
                "OpenCV (cv2) is required for image loading in this pilot implementation."
            )

        img = cv2.imread(image_path)
        if img is None:
            raise MedicationOCRUnavailableError(f"Unable to load image from {image_path}.")

        try:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        except Exception:
            gray = img

        # Use both English and Traditional Chinese language data
        text = pytesseract.image_to_string(gray, lang="eng+chi_tra")
        cleaned = text.strip()
        logger.info("Medication OCR (pilot): OCR text length=%d", len(cleaned))
        return cleaned

    # ==================== Parsing logic ====================

    def _parse_medication_instructions(self, text: str) -> MedicationSchedule:
        """
        Parse basic dosage information from OCR text.

        Extracts:
            - Portion per intake (e.g. "1 tablet", "5 ml", "每次1粒")
            - Times per day (e.g. "3 times daily", "每日2次")
            - Interval hours (e.g. "every 8 hours", "每8小時")
        """
        if not text:
            raise MedicationParseError("Empty OCR result.", raw_text=text or "")

        portion = self._extract_portion(text)
        times_per_day = self._extract_times_per_day(text)
        interval_hours = self._extract_interval_hours(text)

        if times_per_day is None and interval_hours is None:
            raise MedicationParseError(
                "Could not detect intake frequency (times per day or interval hours) in OCR text.",
                raw_text=text,
            )

        schedule = MedicationSchedule(
            portion_text=portion,
            times_per_day=times_per_day,
            interval_hours=interval_hours,
            raw_text=text,
        )
        logger.info(
            "Medication OCR (pilot): parsed schedule portion=%r, times_per_day=%r, interval_hours=%r",
            portion,
            times_per_day,
            interval_hours,
        )
        return schedule

    def _extract_portion(self, text: str) -> Optional[str]:
        """
        Extract portion per intake (English and Traditional Chinese heuristics).

        Recognises:
            - Digit + unit: "1 tablet", "2 capsules", "5 ml", "1 tab", "2 caps"
            - Spelled-out:  "one tablet", "two pills", "three capsules"
            - Chinese:      "每次1粒", "每次1顆", "每次5毫升"
        """
        lower = text.lower()

        # Digit + unit. Allow common abbreviations (tab, tabs, cap, caps).
        m = re.search(
            r"(\d+)\s*(tablets?|capsules?|pills?|tabs?|caps?|ml)\b", lower
        )
        if m:
            unit = m.group(2)
            unit = _UNIT_NORMALISE.get(unit, unit)
            return f"{m.group(1)} {unit}"

        # Spelled-out number + unit: "take one tablet", "two pills".
        m = re.search(
            r"\b(one|two|three|four|five|six)\s+(tablets?|capsules?|pills?|tabs?|caps?)\b",
            lower,
        )
        if m and m.group(1) in _NUMBER_WORDS:
            unit = _UNIT_NORMALISE.get(m.group(2), m.group(2))
            return f"{_NUMBER_WORDS[m.group(1)]} {unit}"

        # Chinese: "每次1粒", "每次1顆", "每次5毫升".
        m = re.search(r"每?次\s*(\d+)\s*(粒|顆|丸|包|毫升|ml)", text)
        if m:
            return f"每次{m.group(1)}{m.group(2)}"

        return None

    def _extract_times_per_day(self, text: str) -> Optional[int]:
        """
        Extract number of intakes per day.

        Recognises:
            - Digit:        "3 times daily", "2 times a day", "4x/day"
            - Spelled-out:  "once daily", "twice a day", "three times daily"
            - Latin abbrev: "bid", "b.i.d.", "tid", "qid", "qd", "od"
            - Chinese:      "每日3次", "每天2次", "每日三次"
        """
        lower = text.lower()

        # Digit + "times"/"x" + per-day phrase.
        m = re.search(
            r"(\d+)\s*(?:times?|x)\s*(?:a\s*day|per\s*day|daily|/day|/d\b)",
            lower,
        )
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass

        # Spelled-out number + per-day phrase.
        m = re.search(
            r"\b(once|twice|thrice|one|two|three|four|five|six)"
            r"(?:\s*times?)?\s*(?:a\s*day|per\s*day|daily)",
            lower,
        )
        if m and m.group(1) in _NUMBER_WORDS:
            return _NUMBER_WORDS[m.group(1)]

        # Latin pharmacy abbreviations: bid / b.i.d. / tid / qid / qd / od / qhs.
        for abbrev, count in _LATIN_TIMES_PER_DAY.items():
            pattern = r"\b" + r"\.?".join(abbrev) + r"\.?\b"
            if re.search(pattern, lower):
                return count

        # Chinese: "每日3次", "每天2次".
        m = re.search(r"(?:每日|每天)\s*(\d+)\s*次", text)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass

        # Chinese spelled-out: "每日三次".
        m = re.search(r"(?:每日|每天)\s*([一二兩三四五六])\s*次", text)
        if m:
            zh_word = m.group(1)
            if zh_word in _ZH_NUMBER_WORDS:
                return _ZH_NUMBER_WORDS[zh_word]

        # Fallback: bare "daily" / "once daily" / "once a day" implies one dose
        # per day (e.g. "Take one tablet daily" where the frequency word is
        # detached from any explicit count).
        if re.search(r"\b(?:once\s+a\s*day|once\s*daily|daily)\b", lower):
            return 1

        return None

    def _extract_interval_hours(self, text: str) -> Optional[int]:
        """
        Extract interval between intakes in hours.

        Recognises:
            - English:      "every 8 hours", "every 6 hr", "every 12 h"
            - Pharmacy "q": "q6h", "q.6.h.", "q12h"
            - Chinese:      "每8小時", "相隔8小時"
        """
        lower = text.lower()

        # "every N hours/hr/h"
        m = re.search(r"every\s+(\d+)\s*(?:hours?|hrs?|h\b)", lower)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass

        # "q6h" / "q.6.h." / "q 8 h".
        m = re.search(r"\bq\.?\s*(\d{1,2})\s*\.?\s*h\.?\b", lower)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass

        # Chinese: "每8小時" or "相隔8小時".
        m = re.search(r"(?:每|相隔)\s*(\d+)\s*小時", text)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass

        return None

    # ==================== Event creation ====================

    def create_events_from_schedule(
        self,
        schedule: MedicationSchedule,
        days: int = 1,
        start_date: Optional[datetime] = None,
        *,
        medication_name: Optional[str] = None,
        reminder_minutes: int = 60,
    ) -> List[int]:
        """
        Create one or more Medication events from a parsed schedule.

        Args:
            schedule: Parsed MedicationSchedule.
            days: Number of days to create events for (default: 1).
            start_date: Optional start date/time; defaults to today 08:00.
            medication_name: Optional human-friendly medication name from the
                confirm dialog; used in the event title when provided. Falls
                back to the parsed portion text.
            reminder_minutes: Lead time for the reminder (default 60).

        Returns:
            List of created event IDs.
        """
        if start_date is None:
            today = datetime.now().date()
            start_date = datetime.combine(today, dt_time(hour=8, minute=0))

        times_per_day = schedule.times_per_day or 1
        interval_hours = schedule.interval_hours

        event_ids: List[int] = []
        title_portion = schedule.portion_text or "Take medication"
        title_name = (medication_name or "").strip() or title_portion
        event_title = f"Medication: {title_name}"

        for day_offset in range(days):
            day_start = datetime.combine(
                (start_date.date() + timedelta(days=day_offset)),
                start_date.time(),
            )

            daily_times: List[datetime] = []
            if times_per_day <= 1:
                daily_times = [day_start]
            else:
                if interval_hours and times_per_day * interval_hours <= 24:
                    daily_times = [
                        day_start + timedelta(hours=i * interval_hours)
                        for i in range(times_per_day)
                    ]
                else:
                    # Spread doses evenly over a 12-hour window (08:00–20:00) as a fallback.
                    window_hours = 12
                    step = window_hours / max(times_per_day - 1, 1)
                    daily_times = [
                        day_start + timedelta(hours=i * step)
                        for i in range(times_per_day)
                    ]

            for t in daily_times:
                description = (
                    f"Auto-created from medicine label OCR (pilot).\\n"
                    f"Name: {title_name}\\n"
                    f"Portion: {title_portion}\\n"
                    f"Times per day: {times_per_day}\\n"
                    f"Interval (hours): {interval_hours or 'N/A'}\\n\\n"
                    f"Raw label text:\\n{schedule.raw_text[:800]}"
                )
                try:
                    event_id = self.calendar_service.create_event(
                        title=event_title,
                        start_time=t,
                        end_time=t + timedelta(minutes=10),
                        description=description,
                        category="medication",
                        reminder_minutes=reminder_minutes,
                    )
                except Exception as e:
                    logger.error("Failed to create medication event: %s", e, exc_info=True)
                    event_id = None

                if event_id:
                    event_ids.append(event_id)

        logger.info(
            "Medication OCR (pilot): created %d medication event(s) from schedule", len(event_ids)
        )
        return event_ids


__all__ = [
    "MedicationOCRService",
    "MedicationSchedule",
    "MedicationOCRUnavailableError",
    "MedicationParseError",
    "OPENCV_PREVIEW_TIMEOUT_SEC",
    "MEDICATION_AUTO_OCR_INTERVAL_MS",
    "MEDICATION_AUTO_STABLE_COUNT",
    "MEDICATION_CAPTURE_USE_AUTOMATIC",
]

