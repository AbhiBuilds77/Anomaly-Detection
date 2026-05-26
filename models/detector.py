"""
models/detector.py — High-Performance Surveillance Detection Engine
────────────────────────────────────────────────────────────────────
Performance upgrades vs old version:
  1. Frame skipping — inference runs every N frames; display runs every frame
     → UI stays at 30fps even when models only run at 10fps
  2. Inference resolution — models run on 320px input (not 640px)
     → ~4x faster per inference call, negligible accuracy loss for detection
  3. Half-precision (FP16) on GPU — 2x speedup if CUDA available
  4. Persistent model inference — avoids re-loading model state each call
  5. Async-friendly locks — detectors hold lock only during model call
  6. Mask heuristic cached — skin check uses tiny ROI, not full frame

Detectors: WEAPON | FIRE | ANOMALY | MASK
Modes:     all | weapon | fire | anomaly | mask
"""

import cv2
import time
import logging
import threading
import numpy as np
from pathlib import Path
from ultralytics import YOLO
import config

logger = logging.getLogger(__name__)

# ── Inference resolution (smaller = faster, does NOT affect display size) ──────
INFER_SIZE = 320          # run models at 320px — ~4x faster than 640px

BOX_COLORS = {
    "weapon":  (0,   0,   255),
    "fire":    (0,   140, 255),
    "anomaly": (0,   255, 255),
    "mask":    (0,   200, 100),   # green  (mask worn = alert)
    "no_mask": (180, 180, 180),   # grey   (bare face = safe)
}

FIRE_LABELS   = {"fire", "flame", "smoke", "wildfire", "burning", "blaze"}
WEAPON_LABELS = {"gun", "pistol", "rifle", "knife", "weapon", "handgun",
                 "firearm", "sword", "blade", "revolver", "shotgun", "assault"}


# ── Base ───────────────────────────────────────────────────────────────────────
class BaseDetector:
    def __init__(self, model_path: str, name: str, conf: float):
        self.name      = name
        self.threshold = conf
        self._lock     = threading.Lock()
        self._last     = _empty_result(name.lower())   # cache last result
        logger.info(f"Loading {name} from {model_path}")
        try:
            if Path(model_path).exists():
                self.model = YOLO(model_path)
                # Use FP16 on GPU for 2x speed, stay FP32 on CPU
                try:
                    import torch
                    if torch.cuda.is_available():
                        self.model.model.half()
                        logger.info(f"  {name}: FP16 GPU mode")
                    else:
                        logger.info(f"  {name}: FP32 CPU mode")
                except Exception:
                    pass
                logger.info(f"  OK {name} | classes: {list(self.model.names.values())}")
            else:
                logger.warning(f"  MISSING {name}: {model_path}")
                self.model = None
        except Exception as e:
            logger.error(f"  FAIL {name}: {e}")
            self.model = None

    def _infer(self, small_frame):
        """Run inference on already-resized frame."""
        if self.model is None:
            return []
        with self._lock:
            return self.model(
                small_frame,
                conf=self.threshold,
                imgsz=INFER_SIZE,
                verbose=False,
            )

    def detect(self, frame):
        raise NotImplementedError


def _scale_box(box, orig_w, orig_h, infer_w, infer_h):
    """Scale box coords from inference resolution back to original resolution."""
    x1, y1, x2, y2 = box
    sx = orig_w / infer_w
    sy = orig_h / infer_h
    return [int(x1*sx), int(y1*sy), int(x2*sx), int(y2*sy)]


# ── Weapon ─────────────────────────────────────────────────────────────────────
class WeaponDetector(BaseDetector):
    def __init__(self):
        super().__init__(config.WEAPON_MODEL_PATH, "Weapon", config.WEAPON_CONF)
        if self.model:
            self._classes        = [v.lower() for v in self.model.names.values()]
            self._gun_only_model = all(
                any(w in c for w in WEAPON_LABELS) for c in self._classes
            ) if self._classes else False
        else:
            self._classes, self._gun_only_model = [], False

    def detect(self, frame, small=None, oh=None, ow=None):
        if small is None:
            oh, ow = frame.shape[:2]
            small  = cv2.resize(frame, (INFER_SIZE, INFER_SIZE))
        dets   = []
        for r in self._infer(small):
            for box in r.boxes:
                label = r.names[int(box.cls[0])].lower()
                conf  = float(box.conf[0])
                if self._gun_only_model or any(w in label for w in WEAPON_LABELS):
                    b = _scale_box(map(int, box.xyxy[0]), ow, oh, INFER_SIZE, INFER_SIZE)
                    dets.append({"label": label, "conf": round(conf, 3),
                                 "box": b, "type": "weapon"})
        return {"type": "weapon", "detected": bool(dets),
                "count": len(dets), "detections": dets, "timestamp": time.time()}


# ── Fire ───────────────────────────────────────────────────────────────────────
class FireDetector(BaseDetector):
    def __init__(self):
        super().__init__(config.FIRE_MODEL_PATH, "Fire", config.FIRE_CONF)

    @staticmethod
    def _hsv_fire(frame) -> bool:
        # Run on 160px thumbnail — very cheap
        small = cv2.resize(frame, (160, 120))
        hsv   = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        mask  = cv2.inRange(hsv, np.array([0, 150, 150]), np.array([30, 255, 255]))
        return cv2.countNonZero(mask) / mask.size > 0.15

    def detect(self, frame, small=None, oh=None, ow=None):
        if small is None:
            oh, ow = frame.shape[:2]
            small  = cv2.resize(frame, (INFER_SIZE, INFER_SIZE))
        dets   = []
        for r in self._infer(small):
            for box in r.boxes:
                label = r.names[int(box.cls[0])].lower()
                conf  = float(box.conf[0])
                if label in FIRE_LABELS or any(f in label for f in FIRE_LABELS):
                    b = _scale_box(map(int, box.xyxy[0]), ow, oh, INFER_SIZE, INFER_SIZE)
                    dets.append({"label": label, "conf": round(conf, 3),
                                 "box": b, "type": "fire"})
        heuristic = self._hsv_fire(frame) if not dets else False
        return {"type": "fire", "detected": bool(dets) or heuristic,
                "count": len(dets), "detections": dets,
                "heuristic": heuristic, "timestamp": time.time()}


# ── Anomaly ────────────────────────────────────────────────────────────────────
class AnomalyDetector(BaseDetector):
    CROWD_NEED  = 8
    MOTION_NEED = 6
    MOTION_PX   = 150

    def __init__(self):
        path = str(Path(config.MODELS_DIR) / "yolov8n.pt")
        if not Path(path).exists():
            path = config.ROBBERY_MODEL_PATH
        super().__init__(path, "Anomaly", config.ROBBERY_CONF)
        self._prev, self._crowd, self._motion = [], 0, 0

    def _speed(self, boxes):
        if not self._prev or not boxes:
            return 0.0
        curr = [((b[0]+b[2])//2, (b[1]+b[3])//2) for b in boxes]
        prev = [((b[0]+b[2])//2, (b[1]+b[3])//2) for b in self._prev]
        return max(((cx-px)**2+(cy-py)**2)**0.5 for cx,cy in curr for px,py in prev)

    def detect(self, frame, small=None, oh=None, ow=None):
        if small is None:
            oh, ow = frame.shape[:2]
            small  = cv2.resize(frame, (INFER_SIZE, INFER_SIZE))
        boxes, dets = [], []
        for r in self._infer(small):
            for box in r.boxes:
                if r.names[int(box.cls[0])].lower() != "person":
                    continue
                conf = float(box.conf[0])
                b    = _scale_box(map(int, box.xyxy[0]), ow, oh, INFER_SIZE, INFER_SIZE)
                boxes.append(b)
                dets.append({"label": "person", "conf": round(conf, 3),
                             "box": b, "type": "anomaly"})

        self._crowd  = (self._crowd  + 1) if len(boxes) >= 3 else 0
        spd          = self._speed(boxes)
        self._motion = (self._motion + 1) if spd > self.MOTION_PX and boxes else 0
        self._prev   = boxes

        alert = (self._crowd >= self.CROWD_NEED or self._motion >= self.MOTION_NEED
                 or len(boxes) > 0)
        return {"type": "anomaly", "detected": alert,
                "count": len(boxes), "detections": dets,
                "persons_detected": len(boxes),
                "crowd_flag":  self._crowd  >= self.CROWD_NEED,
                "motion_flag": self._motion >= self.MOTION_NEED,
                "motion_speed": round(spd, 1), "timestamp": time.time()}


# ── Mask ───────────────────────────────────────────────────────────────────────
class MaskDetector(BaseDetector):
    """
    Two-stage mask detector (no dedicated mask model needed):

    Stage 1 — Face detection
        OpenCV's Haar cascade (haarcascade_frontalface_default.xml) finds actual
        face rectangles in the frame.  This is far more precise than using the
        person bounding box returned by YOLOv8n, which covers the whole body.

    Stage 2 — Lower-face skin check
        For every detected face we crop the lower 40-70 % (nose + mouth area).
        We measure how much of that region is skin-tone in HSV space.
          • High skin ratio  → lower face is bare → NO mask → no alert
          • Low skin ratio   → lower face is covered → MASK ON → ALERT
        Two independent skin-tone ranges are checked (fair and medium/dark skin)
        and the maximum is taken to reduce false positives.

    Fallback
        If the Haar cascade finds zero faces in a frame, we fall back to the old
        person-box heuristic so detection never goes completely silent.
    """

    # Broader skin range covers fair to medium-dark skin tones
    _SKIN_RANGES = [
        (np.array([0,  25,  60], dtype=np.uint8),   # Hue 0-15° (fair/warm)
         np.array([15, 255, 255], dtype=np.uint8)),
        (np.array([0,  40,  40], dtype=np.uint8),   # Wider hue 0-25° (medium)
         np.array([25, 220, 230], dtype=np.uint8)),
    ]
    # Threshold: lower-face region with < MASK_THRESHOLD skin → mask detected
    MASK_THRESHOLD = 0.18

    def __init__(self):
        dedicated = str(Path(config.MODELS_DIR) / "mask_model.pt")
        base      = str(Path(config.MODELS_DIR) / "yolov8n.pt")
        path      = dedicated if Path(dedicated).exists() else base
        super().__init__(path, "Mask", config.MASK_CONF)
        self._has_dedicated = Path(dedicated).exists()

        # Load Haar cascade for face detection
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        self._face_cascade = cv2.CascadeClassifier(cascade_path)
        if self._face_cascade.empty():
            logger.warning("Haar cascade not found — mask detector will use person-box fallback only")
            self._face_cascade = None
        else:
            logger.info("  Mask: Haar face cascade loaded ✓")

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _skin_ratio(self, region) -> float:
        """Return the maximum skin-pixel fraction across all skin-tone ranges."""
        if region is None or region.size == 0:
            return 0.0
        small = cv2.resize(region, (48, 36)) if min(region.shape[:2]) > 36 else region
        hsv   = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        best  = 0.0
        total = hsv.shape[0] * hsv.shape[1]
        for lo, hi in self._SKIN_RANGES:
            count = cv2.countNonZero(cv2.inRange(hsv, lo, hi))
            best  = max(best, count / total)
        return best

    def _detect_faces(self, gray_frame):
        """Return list of (x,y,w,h) face rectangles using Haar cascade."""
        if self._face_cascade is None:
            return []
        # Use raw gray — equalizeHist is expensive and rarely helps at 320px
        faces = self._face_cascade.detectMultiScale(
            gray_frame,
            scaleFactor=1.2,         # 1.2 is faster than 1.1, still robust
            minNeighbors=4,
            minSize=(30, 30),
            flags=cv2.CASCADE_SCALE_IMAGE,
        )
        return list(faces) if len(faces) > 0 else []

    def _classify_face(self, frame, fx, fy, fw, fh):
        """
        Crop the lower 40-70 % of a face box (nose + mouth).
        Returns (wearing_mask: bool, confidence: float).
        """
        ly1 = fy + int(fh * 0.40)
        ly2 = fy + int(fh * 0.72)
        lx1 = max(0, fx)
        lx2 = min(frame.shape[1], fx + fw)
        ly1, ly2 = max(0, ly1), min(frame.shape[0], ly2)

        region = frame[ly1:ly2, lx1:lx2]
        ratio  = self._skin_ratio(region)

        wearing_mask = ratio < self.MASK_THRESHOLD
        if wearing_mask:
            # confidence increases as skin ratio drops toward 0
            conf = round(1.0 - ratio / self.MASK_THRESHOLD, 2)
        else:
            # confidence is how far above the threshold we are (bare face certainty)
            conf = round(min(1.0, ratio / (self.MASK_THRESHOLD * 2)), 2)
        return wearing_mask, max(0.01, conf)

    # ── Main detect ───────────────────────────────────────────────────────────

    def detect(self, frame, small=None, oh=None, ow=None):
        if small is None:
            oh, ow = frame.shape[:2]
            small  = cv2.resize(frame, (INFER_SIZE, INFER_SIZE))
        dets, alert_dets = [], []

        # ── Path A: dedicated mask model (most accurate, use if available) ─────
        if self._has_dedicated and self.model:
            for r in self._infer(small):
                for box in r.boxes:
                    label = r.names[int(box.cls[0])].lower()
                    conf  = float(box.conf[0])
                    b     = _scale_box(map(int, box.xyxy[0]), ow, oh, INFER_SIZE, INFER_SIZE)
                    wearing_mask = ("no" not in label and "without" not in label)
                    dtype = "mask" if wearing_mask else "no_mask"
                    d = {"label": label, "conf": round(conf, 3), "box": b, "type": dtype}
                    dets.append(d)
                    if wearing_mask:
                        alert_dets.append(d)

        # ── Path B: Haar cascade face detection + lower-face skin check ────────
        else:
            # Run Haar on the already-small inference frame (~10x faster than full res)
            gray_small = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            raw_faces  = self._detect_faces(gray_small)
            # Scale face boxes back to original resolution for skin-check crop
            sx = ow / INFER_SIZE
            sy = oh / INFER_SIZE
            faces = [(int(fx*sx), int(fy*sy), int(fw*sx), int(fh*sy))
                     for (fx, fy, fw, fh) in raw_faces]

            if faces:
                # ── Use face boxes — much more precise than person boxes ───────
                for (fx, fy, fw, fh) in faces:
                    wearing_mask, conf = self._classify_face(frame, fx, fy, fw, fh)
                    b     = [fx, fy, fx + fw, fy + fh]
                    dtype = "mask" if wearing_mask else "no_mask"
                    d = {
                        "label": "MASK ON ⚠" if wearing_mask else "no mask",
                        "conf":  conf,
                        "box":   b,
                        "type":  dtype,
                    }
                    dets.append(d)
                    if wearing_mask:
                        alert_dets.append(d)

            else:
                # ── Fallback: no face found → use YOLO person box ─────────────
                # (covers profile faces / partial occlusion that Haar misses)
                for r in self._infer(small):  # reuse already-resized small
                    for box in r.boxes:
                        if r.names[int(box.cls[0])].lower() != "person":
                            continue
                        pb = _scale_box(map(int, box.xyxy[0]), ow, oh, INFER_SIZE, INFER_SIZE)
                        px1, py1, px2, py2 = pb
                        ph = py2 - py1
                        # Estimate face region = top 35 % of person box
                        fh_est = int(ph * 0.35)
                        wearing_mask, conf = self._classify_face(
                            frame, px1, py1, px2 - px1, fh_est
                        )
                        dtype = "mask" if wearing_mask else "no_mask"
                        d = {
                            "label": "MASK ON ⚠" if wearing_mask else "no mask",
                            "conf":  conf,
                            "box":   pb,
                            "type":  dtype,
                        }
                        dets.append(d)
                        if wearing_mask:
                            alert_dets.append(d)

        return {
            "type":         "mask",
            "detected":     bool(alert_dets),
            "count":        len(dets),
            "no_mask_count": len(alert_dets),
            "detections":   dets,
            "timestamp":    time.time(),
        }


# ── Engine ─────────────────────────────────────────────────────────────────────
class DetectionEngine:
    """
    Frame-skip architecture:
      - Camera captures at full FPS (e.g. 30fps)
      - Inference runs every INFER_EVERY frames (~10fps)
      - Display always shows latest camera frame with last known boxes
      → UI appears smooth at full camera FPS
    """

    INFER_EVERY = 3      # run inference every 3rd frame → 30cam/3 = 10 infer/s
                         # increase to 4-5 if CPU is very slow

    def __init__(self):
        logger.info("Initialising Detection Engine …")
        self.weapon  = WeaponDetector()
        self.fire    = FireDetector()
        self.anomaly = AnomalyDetector()
        self.mask    = MaskDetector()
        self._frame_count = 0
        # Cache last detection results so we can re-draw on skipped frames
        self._last_w = _empty("weapon")
        self._last_f = _empty("fire")
        self._last_a = _empty("anomaly")
        self._last_m = _empty("mask")
        logger.info("All detectors ready.")

    def _setting(self, key, default=True):
        try:
            from utils.settings_manager import get as sm_get
            v = sm_get(key, default)
            if isinstance(v, bool):
                return v
            return str(v).lower() in ("true", "1", "yes", "on")
        except Exception:
            return default

    def _setting_str(self, key, default="all"):
        try:
            from utils.settings_manager import get as sm_get
            return str(sm_get(key, default))
        except Exception:
            return default

    def _active(self):
        mode = self._setting_str("detection_mode", "all")
        if mode == "weapon":
            return {"weapon": True,  "fire": False, "anomaly": False, "mask": False}
        elif mode == "fire":
            return {"weapon": False, "fire": True,  "anomaly": False, "mask": False}
        elif mode == "anomaly":
            return {"weapon": False, "fire": False, "anomaly": True,  "mask": False}
        elif mode == "mask":
            return {"weapon": False, "fire": False, "anomaly": False, "mask": True}
        else:
            return {
                "weapon":  self._setting("weapon_enabled",  True),
                "fire":    self._setting("fire_enabled",    True),
                "anomaly": self._setting("anomaly_enabled", True),
                "mask":    self._setting("mask_enabled",    True),
            }

    @staticmethod
    def _draw(frame, results_list):
        annotated = frame.copy()
        for result in results_list:
            for d in result.get("detections", []):
                color = BOX_COLORS.get(d.get("type", result["type"]), (255, 255, 255))
                x1, y1, x2, y2 = d["box"]
                txt = f"{d['label']} {d['conf']:.0%}"
                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
                (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                cv2.rectangle(annotated, (x1, y1-th-6), (x1+tw+4, y1), color, -1)
                cv2.putText(annotated, txt, (x1+2, y1-4),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        return annotated

    @staticmethod
    def _status_bar(frame, w, f, a, m):
        alerts = (["WEAPON"]   if w["detected"] else []) + \
                 (["FIRE"]     if f["detected"] else []) + \
                 (["ANOMALY"]  if a["detected"] else []) + \
                 (["MASK WORN"] if m["detected"] else [])
        if alerts:
            cv2.rectangle(frame, (0, 0), (frame.shape[1], 36), (0, 0, 180), -1)
            cv2.putText(frame, "  ALERT: " + " | ".join(alerts),
                        (8, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)
        else:
            n = a.get("persons_detected", 0)
            cv2.rectangle(frame, (0, 0), (frame.shape[1], 36), (0, 100, 0), -1)
            cv2.putText(frame, f"  MONITORING  |  {n} person(s)  |  CLEAR",
                        (8, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)

    @staticmethod
    def _mode_badge(frame, mode):
        label = {"weapon": "MODE: WEAPON ONLY", "fire": "MODE: FIRE ONLY",
                 "anomaly": "MODE: ANOMALY ONLY", "mask": "MODE: MASK ONLY"
                 }.get(mode, "MODE: ALL DETECTORS")
        color = {"weapon": (0,0,160), "fire": (0,90,180),
                 "anomaly": (0,120,0), "mask": (0,140,70)}.get(mode, (20,50,80))
        h, w = frame.shape[:2]
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.42, 1)
        cv2.rectangle(frame, (w-tw-14, h-th-12), (w, h), color, -1)
        cv2.putText(frame, label, (w-tw-8, h-6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, (200, 230, 255), 1, cv2.LINE_AA)

    def run(self, frame):
        active = self._active()
        mode   = self._setting_str("detection_mode", "all")
        self._frame_count += 1

        # ── Only run inference every INFER_EVERY frames ───────────────────────
        if self._frame_count % self.INFER_EVERY == 0:
            # Resize ONCE and share across all detectors — avoids 4 redundant
            # cv2.resize calls that each cost ~1-2 ms on a 640x480 frame.
            oh, ow = frame.shape[:2]
            small  = cv2.resize(frame, (INFER_SIZE, INFER_SIZE))

            if active["weapon"]:  self._last_w = self.weapon.detect(frame, small, oh, ow)
            if active["fire"]:    self._last_f = self.fire.detect(frame, small, oh, ow)
            if active["anomaly"]: self._last_a = self.anomaly.detect(frame, small, oh, ow)
            if active["mask"]:    self._last_m = self.mask.detect(frame, small, oh, ow)

            # Reset cached results for disabled detectors
            if not active["weapon"]:  self._last_w = _empty("weapon")
            if not active["fire"]:    self._last_f = _empty("fire")
            if not active["anomaly"]: self._last_a = _empty("anomaly")
            if not active["mask"]:    self._last_m = _empty("mask")

        w, f, a, m = self._last_w, self._last_f, self._last_a, self._last_m

        # ── Annotate the LIVE frame (happens every frame = smooth display) ────
        annotated = self._draw(frame, [w, f, a, m])
        self._status_bar(annotated, w, f, a, m)
        self._mode_badge(annotated, mode)

        return annotated, {
            "weapon":    w,
            "fire":      f,
            "robbery":   a,
            "mask":      m,
            "any_alert": w["detected"] or f["detected"] or a["detected"] or m["detected"],
            "mode":      mode,
        }


def _empty(det_type):
    base = {"type": det_type, "detected": False,
            "count": 0, "detections": [], "timestamp": time.time()}
    if det_type == "anomaly":
        base.update({"persons_detected": 0, "crowd_flag": False,
                     "motion_flag": False, "motion_speed": 0.0})
    if det_type == "mask":
        base["no_mask_count"] = 0
    return base


def _empty_result(det_type):
    return _empty(det_type)
