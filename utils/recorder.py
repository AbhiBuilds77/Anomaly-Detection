"""
utils/recorder.py — Circular-buffer video recorder.
Keeps a 60-frame pre-roll buffer so clips include 2s before the alert.
"""

import cv2
import threading
import logging
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import config

logger = logging.getLogger(__name__)

CLIPS_DIR = config.ALERT_CLIPS_DIR
CLIPS_DIR.mkdir(exist_ok=True)


class VideoRecorder:
    """
    Always keeps a rolling 60-frame buffer.
    When triggered, writes: [pre-roll 60 frames] + [live frames until stop()].
    """

    FOURCC   = cv2.VideoWriter_fourcc(*"mp4v")
    PRE_ROLL = 60       # frames saved before the alert
    MAX_POST = 150      # max frames after trigger (5s @ 30fps)

    def __init__(self, fps: int = 20, width: int = 640, height: int = 480):
        self.fps    = fps
        self.width  = width
        self.height = height

        self._buffer: deque = deque(maxlen=self.PRE_ROLL)
        self._recording   = False
        self._writer      = None
        self._post_count  = 0
        self._lock        = threading.Lock()
        self._current_path: str | None = None

    # ── Public API ────────────────────────────────────────────────────────
    def push_frame(self, frame):
        """Call this every frame from the processing loop."""
        with self._lock:
            self._buffer.append(frame.copy())
            if self._recording and self._writer:
                self._writer.write(frame)
                self._post_count += 1
                if self._post_count >= self.MAX_POST:
                    self._finish_recording()

    def start_clip(self, alert_type: str) -> str | None:
        """Trigger a new recording. Returns file path or None."""
        with self._lock:
            if self._recording:
                return self._current_path   # Already recording

            ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = CLIPS_DIR / f"{alert_type}_{ts}.mp4"
            self._writer = cv2.VideoWriter(
                str(path), self.FOURCC, self.fps, (self.width, self.height)
            )
            if not self._writer.isOpened():
                logger.error("VideoWriter failed to open")
                self._writer = None
                return None

            # Write pre-roll buffer first
            for f in self._buffer:
                self._writer.write(f)

            self._recording    = True
            self._post_count   = 0
            self._current_path = str(path)
            logger.info(f"Recording started: {path}")
            return self._current_path

    def stop_clip(self) -> str | None:
        """Stop recording early. Returns saved file path."""
        with self._lock:
            return self._finish_recording()

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def current_path(self) -> str | None:
        return self._current_path

    # ── Internal ──────────────────────────────────────────────────────────
    def _finish_recording(self) -> str | None:
        if not self._recording or not self._writer:
            return None
        self._writer.release()
        self._writer    = None
        self._recording = False
        path = self._current_path
        logger.info(f"Recording saved: {path}")
        return path
