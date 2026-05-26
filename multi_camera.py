"""
multi_camera.py — Multi-camera surveillance launcher.

Runs the same detection pipeline on multiple USB cameras simultaneously,
each in its own thread. All alerts feed into the same alert_manager.

Usage:
    python multi_camera.py --cameras 0 1 2

Each camera gets its own:
  - CameraStream thread
  - DetectionEngine instance
  - MJPEG feed at /video_feed/0, /video_feed/1 …

NOTE: On Raspberry Pi 5 with 3 cameras + 3 YOLOv8n models, expect ~2-4 FPS
per camera. For more cameras, lower resolution or use a single shared model.
"""

import cv2
import time
import logging
import threading
import argparse
from datetime import datetime
from flask import Flask, render_template, Response, jsonify
from flask_socketio import SocketIO

import config
from utils.camera import CameraStream
from utils.recorder import VideoRecorder
from models.detector import DetectionEngine
from alerts.alert_manager import handle_alert, get_alert_history

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("multi_camera")

app      = Flask(__name__)
app.config["SECRET_KEY"] = config.SECRET_KEY
socketio = SocketIO(app, async_mode="eventlet", cors_allowed_origins="*")

# ── Per-camera state ───────────────────────────────────────────────────────────
_cameras: dict[int, dict] = {}   # {cam_id: {camera, engine, latest_frame, stats}}
_running = False


def camera_loop(cam_id: int):
    """Processing loop for one camera."""
    state   = _cameras[cam_id]
    camera  = state["camera"]
    engine  = state["engine"]

    prev_time   = time.time()
    frame_count = 0

    while _running:
        ret, frame = camera.read()
        if not ret or frame is None:
            time.sleep(0.05)
            continue

        annotated, results = engine.run(frame)
        state["latest"] = annotated
        state["results"] = results

        frame_count += 1
        now = time.time()
        if now - prev_time >= 1.0:
            state["fps"]    = round(frame_count / (now - prev_time), 1)
            frame_count     = 0
            prev_time       = now

        if results.get("any_alert"):
            payload = {
                "camera":  cam_id,
                "weapon":  results["weapon"]["detected"],
                "fire":    results["fire"]["detected"],
                "robbery": results["robbery"]["detected"],
                "ts":      datetime.now().strftime("%H:%M:%S"),
            }
            socketio.emit("alert", payload)

            for atype in ["weapon", "fire", "robbery"]:
                if results[atype]["detected"]:
                    handle_alert(annotated, f"cam{cam_id}_{atype}", results[atype])

        time.sleep(0.01)


def mjpeg_generator(cam_id: int):
    while True:
        state = _cameras.get(cam_id, {})
        frame = state.get("latest")
        if frame is None:
            time.sleep(0.05)
            continue
        ret, jpeg = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
        if not ret:
            continue
        yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" +
               jpeg.tobytes() + b"\r\n")
        time.sleep(1 / 20)


# ── Routes ─────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    cam_ids = list(_cameras.keys())
    return render_template("multi_dashboard.html", cam_ids=cam_ids)

@app.route("/video_feed/<int:cam_id>")
def video_feed(cam_id: int):
    if cam_id not in _cameras:
        return "Camera not found", 404
    return Response(mjpeg_generator(cam_id),
                    mimetype="multipart/x-mixed-replace; boundary=frame")

@app.route("/api/status")
def api_status():
    return jsonify({
        cam_id: {"fps": state.get("fps", 0),
                 "any_alert": state.get("results", {}).get("any_alert", False)}
        for cam_id, state in _cameras.items()
    })


# ── Startup ────────────────────────────────────────────────────────────────────
def start_system(camera_indices: list[int]):
    global _running
    _running = True

    for idx in camera_indices:
        logger.info(f"Initialising camera {idx} …")
        try:
            cam = CameraStream.__new__(CameraStream)
            # Override index
            import cv2 as _cv2
            cam.cap = _cv2.VideoCapture(idx)
            cam.cap.set(_cv2.CAP_PROP_FRAME_WIDTH,  config.FRAME_WIDTH)
            cam.cap.set(_cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)
            cam.cap.set(_cv2.CAP_PROP_FPS,          config.FPS)
            if not cam.cap.isOpened():
                logger.warning(f"  Camera {idx} not found — skipping")
                continue
            import threading as _t
            cam.ret   = False
            cam.frame = None
            cam.lock  = _t.Lock()
            cam._stop = _t.Event()
            cam._thread = _t.Thread(target=cam._capture_loop, daemon=True)
            cam._thread.start()
            time.sleep(0.3)

            _cameras[idx] = {
                "camera":  cam,
                "engine":  DetectionEngine(),
                "latest":  None,
                "results": {},
                "fps":     0,
            }
            t = threading.Thread(target=camera_loop, args=(idx,),
                                 daemon=True, name=f"Cam{idx}")
            t.start()
            logger.info(f"  ✓ Camera {idx} running")

        except Exception as e:
            logger.error(f"  Camera {idx} error: {e}")

    if not _cameras:
        logger.error("No cameras started — exiting.")
        return False
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cameras", nargs="+", type=int, default=[0],
                        help="Camera indices to use (e.g. --cameras 0 1 2)")
    args = parser.parse_args()

    logger.info(f"Starting multi-camera system with cameras: {args.cameras}")
    if start_system(args.cameras):
        logger.info(f"Dashboard: http://0.0.0.0:{config.FLASK_PORT}")
        socketio.run(app, host=config.FLASK_HOST,
                     port=config.FLASK_PORT, debug=False, use_reloader=False)
