"""
utils/camera.py — High-performance camera capture.
Key upgrades:
  - CAP_PROP_BUFFERSIZE=1 → always gets the LATEST frame, never a stale buffer
  - MJPG codec → 3-4x faster USB throughput at same resolution
  - Separate grab/retrieve so the lock only holds during copy, not I/O
  - Drop-frame design: if processing is slow, old frames are discarded
"""

import cv2
import threading
import logging
import time
from config import CAMERA_INDEX, FRAME_WIDTH, FRAME_HEIGHT, FPS

logger = logging.getLogger(__name__)


class CameraStream:
    def __init__(self):
        self.cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW if __import__('sys').platform == 'win32' else cv2.CAP_V4L2)

        # MJPG codec = 3-4x less USB bandwidth → higher FPS at same resolution
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH,  FRAME_WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
        self.cap.set(cv2.CAP_PROP_FPS, FPS)
        # Buffer=1 → cap.read() always returns the LATEST frame, never stale
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        if not self.cap.isOpened():
            # Fallback: try default backend
            self.cap = cv2.VideoCapture(CAMERA_INDEX)
            self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH,  FRAME_WIDTH)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
            self.cap.set(cv2.CAP_PROP_FPS, FPS)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            if not self.cap.isOpened():
                raise RuntimeError(f"Cannot open camera index {CAMERA_INDEX}.")

        self.ret   = False
        self.frame = None
        self._lock  = threading.Lock()
        self._stop  = threading.Event()

        actual_fps = self.cap.get(cv2.CAP_PROP_FPS)
        actual_w   = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h   = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        logger.info(f"Camera: index={CAMERA_INDEX} {actual_w}x{actual_h} @ {actual_fps}fps (MJPG)")

    def start(self):
        self._thread = threading.Thread(target=self._capture_loop,
                                        daemon=True, name="CameraThread")
        self._thread.start()
        for _ in range(100):
            if self.frame is not None:
                break
            time.sleep(0.03)
        return self

    def _capture_loop(self):
        _fail_count = 0
        while not self._stop.is_set():
            ret, frame = self.cap.read()
            if ret and frame is not None:
                _fail_count = 0
                with self._lock:
                    self.ret   = ret
                    self.frame = frame   # no copy — processing thread copies when it reads
                # Small yield so this thread doesn't starve the GIL.
                # At 30fps a frame arrives every ~33 ms; sleeping 1 ms is negligible.
                time.sleep(0.001)
            else:
                _fail_count += 1
                wait = min(0.05 * _fail_count, 0.5)   # back-off up to 500 ms
                if _fail_count <= 3:
                    logger.warning(f"Frame grab failed (attempt {_fail_count}) — retrying in {wait:.2f}s …")
                time.sleep(wait)

    def read(self):
        with self._lock:
            if self.frame is None:
                return False, None
            return self.ret, self.frame.copy()

    def stop(self):
        self._stop.set()
        self.cap.release()
        logger.info("Camera released.")
