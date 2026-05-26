"""
app.py — High-Performance Surveillance System
Architecture:
  - CameraStream thread: grabs frames at full camera FPS, always latest
  - ProcessingLoop thread: runs inference + annotation, no sleep throttle
  - MJPEG stream: serves latest annotated frame, independent of processing speed
  - Result: display FPS = camera FPS, inference FPS = as fast as models allow
"""

import cv2
import time
import logging
import threading
from datetime import datetime
from flask import Flask, render_template, Response, jsonify, request, send_file
from flask_socketio import SocketIO, emit

import config
from utils.camera import CameraStream
from utils.recorder import VideoRecorder
from utils.settings_manager import get as setting, get_all as all_settings, update_many, set as set_setting
from models.detector import DetectionEngine
from alerts.alert_manager import handle_alert, get_alert_history

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
                    datefmt="%H:%M:%S")
logger = logging.getLogger("app")

app      = Flask(__name__)
app.config["SECRET_KEY"] = config.SECRET_KEY
socketio = SocketIO(app, async_mode="threading", cors_allowed_origins="*",
                    logger=False, engineio_logger=False)

camera   = None
engine   = None
recorder = None

_latest_frame   = None
_latest_results = {}
_frame_lock     = threading.Lock()
_frame_ready    = threading.Event()   # signals generate_frames when new frame is ready
_running        = False

_stats = {
    "fps":          0,
    "infer_fps":    0,
    "frames_total": 0,
    "alerts_today": {"weapon": 0, "fire": 0, "robbery": 0, "mask": 0},
    "uptime_start": datetime.now().isoformat()
}

# Separate FPS counters for display vs inference
_display_fps_counter = {"count": 0, "t": time.time()}
_infer_fps_counter   = {"count": 0, "t": time.time()}


def _tick_fps(counter, stat_key):
    counter["count"] += 1
    now = time.time()
    if now - counter["t"] >= 1.0:
        _stats[stat_key] = round(counter["count"] / (now - counter["t"]), 1)
        counter["count"] = 0
        counter["t"]     = now


def processing_loop():
    global _latest_frame, _latest_results, _running
    ws_throttle = 0      # limit WS emit rate
    _target_dt  = 1.0 / 25   # target ~25 fps — leaves CPU headroom for Flask/SocketIO
    _last_t     = time.time()

    while _running:
        ret, frame = camera.read()
        if not ret or frame is None:
            time.sleep(0.01)
            continue

        if recorder:
            recorder.push_frame(frame)

        annotated, results = engine.run(frame)

        with _frame_lock:
            _latest_frame   = annotated
            _latest_results = results
        _frame_ready.set()   # wake generate_frames

        _stats["frames_total"] += 1
        _tick_fps(_display_fps_counter, "fps")

        # Emit WS at ~5fps max — no point spamming at 30fps
        now = time.time()
        if now - ws_throttle >= 0.2:
            ws_throttle = now
            mode = results.get("mode", "all")
            if results.get("any_alert"):
                socketio.emit("alert", {
                    "weapon":  results["weapon"]["detected"],
                    "fire":    results["fire"]["detected"],
                    "robbery": results["robbery"]["detected"],
                    "mask":    results["mask"]["detected"],
                    "ts":      datetime.now().strftime("%H:%M:%S"),
                    "counts":  dict(_stats["alerts_today"]),
                    "mode":    mode,
                })
                for atype in ["weapon", "fire", "robbery", "mask"]:
                    if results[atype]["detected"]:
                        triggered = handle_alert(annotated, atype, results[atype])
                        if triggered:
                            _stats["alerts_today"][atype] += 1
                            if setting("auto_record", True) and recorder:
                                recorder.start_clip(atype)
            else:
                socketio.emit("status_update", {
                    "weapon": False, "fire": False, "robbery": False, "mask": False,
                    "fps":    _stats["fps"],
                    "frames": _stats["frames_total"],
                    "counts": dict(_stats["alerts_today"]),
                    "mode":   mode,
                })

        # Adaptive sleep: yield CPU so Flask/SocketIO threads stay responsive.
        # If inference was already slow we skip sleep entirely.
        elapsed = time.time() - _last_t
        sleep_t = _target_dt - elapsed
        if sleep_t > 0.001:
            time.sleep(sleep_t)
        _last_t = time.time()


def generate_frames():
    """
    MJPEG stream — event-driven, no busy-loop.
    Wakes only when a new frame is ready, then caps delivery at 25fps.
    """
    TARGET_FPS      = 25
    target_interval = 1.0 / TARGET_FPS
    last_sent       = 0.0

    while True:
        # Block until processing_loop signals a new frame (0.1s safety timeout)
        _frame_ready.wait(timeout=0.1)
        _frame_ready.clear()

        now = time.time()
        if now - last_sent < target_interval:
            continue   # new frame ready but too soon — skip it

        with _frame_lock:
            frame = _latest_frame.copy() if _latest_frame is not None else None

        if frame is None:
            continue

        ret, jpeg = cv2.imencode(
            ".jpg", frame,
            [cv2.IMWRITE_JPEG_QUALITY, 70,
             cv2.IMWRITE_JPEG_OPTIMIZE, 1]
        )
        if not ret:
            continue

        last_sent = now
        yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" +
               jpeg.tobytes() + b"\r\n")


# ── Routes ─────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("dashboard.html")

@app.route("/video_feed")
def video_feed():
    return Response(generate_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")

@app.route("/api/status")
def api_status():
    with _frame_lock:
        results = dict(_latest_results)
    return jsonify({
        "fps":          _stats["fps"],
        "frames_total": _stats["frames_total"],
        "alerts_today": dict(_stats["alerts_today"]),
        "uptime_start": _stats["uptime_start"],
        "camera_ok":    camera is not None,
        "recording":    recorder.is_recording if recorder else False,
        "mode":         setting("detection_mode", "all"),
        "current": {
            "weapon":  results.get("weapon",  {}).get("detected", False),
            "fire":    results.get("fire",    {}).get("detected", False),
            "robbery": results.get("robbery", {}).get("detected", False),
            "mask":    results.get("mask",    {}).get("detected", False),
        }
    })

@app.route("/api/mode", methods=["POST"])
def api_set_mode():
    data = request.get_json(force=True)
    mode = data.get("mode", "all")
    if mode not in ("all", "weapon", "fire", "anomaly", "mask"):
        return jsonify({"error": f"Invalid mode: {mode}"}), 400
    set_setting("detection_mode", mode)
    socketio.emit("mode_changed", {"mode": mode})
    return jsonify({"mode": mode, "ok": True})

@app.route("/api/mode", methods=["GET"])
def api_get_mode():
    return jsonify({"mode": setting("detection_mode", "all")})

@app.route("/api/alerts")
def api_alerts():
    return jsonify(get_alert_history(100))

@app.route("/api/alerts/snapshot/<path:filename>")
def serve_snapshot(filename):
    path = config.ALERT_CLIPS_DIR / filename
    if path.exists():
        return send_file(str(path), mimetype="image/jpeg")
    return "Not found", 404

@app.route("/api/snapshot", methods=["POST"])
def api_snapshot():
    with _frame_lock:
        frame = _latest_frame.copy() if _latest_frame is not None else None
    if frame is None:
        return jsonify({"error": "No frame available"}), 503
    ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = config.ALERT_CLIPS_DIR / f"snapshot_{ts}.jpg"
    cv2.imwrite(str(path), frame)
    return jsonify({"path": str(path), "ts": ts})

@app.route("/api/recording/start", methods=["POST"])
def api_rec_start():
    if not recorder:
        return jsonify({"error": "Recorder not initialised"}), 500
    path = recorder.start_clip("manual")
    return jsonify({"recording": recorder.is_recording, "path": path})

@app.route("/api/recording/stop", methods=["POST"])
def api_rec_stop():
    if not recorder:
        return jsonify({"error": "Recorder not initialised"}), 500
    path = recorder.stop_clip()
    return jsonify({"recording": recorder.is_recording, "saved": path})

@app.route("/api/settings", methods=["GET"])
def api_settings_get():
    return jsonify(all_settings())

@app.route("/api/settings", methods=["POST"])
def api_settings_post():
    payload = request.get_json(force=True)
    return jsonify({"updated": update_many(payload)})

@app.route("/api/reset_counts", methods=["POST"])
def api_reset_counts():
    _stats["alerts_today"] = {"weapon": 0, "fire": 0, "robbery": 0, "mask": 0}
    return jsonify({"reset": True})


@socketio.on("connect")
def on_connect():
    emit("status", {"message": "Connected", "mode": setting("detection_mode", "all")})

@socketio.on("disconnect")
def on_disconnect():
    pass


def start_system():
    global camera, engine, recorder, _running
    logger.info("Starting Surveillance System …")
    camera   = CameraStream().start()
    engine   = DetectionEngine()
    recorder = VideoRecorder(fps=config.FPS, width=config.FRAME_WIDTH, height=config.FRAME_HEIGHT)
    _running = True
    t = threading.Thread(target=processing_loop, daemon=True, name="ProcessingLoop")
    t.start()
    logger.info(f"System running — dashboard: http://{config.FLASK_HOST}:{config.FLASK_PORT}")

def stop_system():
    global _running
    _running = False
    if recorder and recorder.is_recording:
        recorder.stop_clip()
    if camera:
        camera.stop()
    logger.info("System stopped.")


if __name__ == "__main__":
    try:
        start_system()
        socketio.run(app, host=config.FLASK_HOST, port=config.FLASK_PORT,
                     debug=False, use_reloader=False, allow_unsafe_werkzeug=True)
    except KeyboardInterrupt:
        logger.info("Shutting down …")
    finally:
        stop_system()
