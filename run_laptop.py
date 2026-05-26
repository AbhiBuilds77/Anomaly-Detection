#!/usr/bin/env python3
"""
run_laptop.py — One-command launcher for laptop/desktop testing.

What it does:
  1. Detects available webcams automatically
  2. Copies .env.laptop → .env if no .env exists
  3. Downloads YOLO models if missing
  4. Runs a quick system check
  5. Starts the surveillance server
  6. Opens your browser to the dashboard automatically

Usage:
    python run_laptop.py
    python run_laptop.py --camera 1      # use external webcam
    python run_laptop.py --no-browser    # don't auto-open browser
    python run_laptop.py --check-only    # just run tests, don't start server
"""

import sys
import os
import time
import shutil
import argparse
import threading
import subprocess
from pathlib import Path

# ── Colour helpers ─────────────────────────────────────────────────────────────
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

def ok(msg):   print(f"  {GREEN}✓{RESET}  {msg}")
def err(msg):  print(f"  {RED}✗{RESET}  {msg}")
def warn(msg): print(f"  {YELLOW}⚠{RESET}  {msg}")
def info(msg): print(f"  {CYAN}→{RESET}  {msg}")


def banner():
    print(f"""
{CYAN}{BOLD}╔══════════════════════════════════════════════════╗
║     SecureSight AI — Laptop Mode Launcher        ║
║     Weapon · Fire · Anomaly Detection            ║
╚══════════════════════════════════════════════════╝{RESET}
""")


# ── Step 1: Detect webcams ─────────────────────────────────────────────────────
def detect_cameras() -> list[int]:
    """Returns list of working camera indices."""
    import cv2
    found = []
    for idx in range(5):
        cap = cv2.VideoCapture(idx)
        if cap.isOpened():
            ret, _ = cap.read()
            if ret:
                found.append(idx)
            cap.release()
    return found


# ── Step 2: Setup .env ────────────────────────────────────────────────────────
def setup_env(camera_index: int):
    env_path    = Path(".env")
    laptop_env  = Path(".env.laptop")

    if not env_path.exists():
        if laptop_env.exists():
            shutil.copy(laptop_env, env_path)
            ok(".env created from .env.laptop")
        else:
            # Write minimal default
            env_path.write_text(f"""CAMERA_INDEX={camera_index}
FRAME_WIDTH=640
FRAME_HEIGHT=480
FPS=30
WEAPON_CONFIDENCE=0.45
FIRE_CONFIDENCE=0.40
ROBBERY_CONFIDENCE=0.45
ALERT_COOLDOWN=10
FLASK_HOST=127.0.0.1
FLASK_PORT=5000
SECRET_KEY=laptop-dev-key
SAVE_ALERTS=true
ALERT_CLIPS_DIR=./alert_clips
""")
            ok(".env created with defaults")
    else:
        ok(".env already exists — keeping your settings")

    # Override camera index if specified on command line
    content = env_path.read_text()
    import re
    content = re.sub(r"^CAMERA_INDEX=\d+", f"CAMERA_INDEX={camera_index}", content, flags=re.M)
    env_path.write_text(content)


# ── Step 3: Download models ────────────────────────────────────────────────────
def ensure_models():
    models_dir = Path("models")
    models_dir.mkdir(exist_ok=True)

    base_model = models_dir / "yolov8n.pt"
    needed = [
        models_dir / "yolov8n-weapon.pt",
        models_dir / "yolov8n-fire.pt",
        models_dir / "yolov8n-robbery.pt",
    ]

    if all(m.exists() for m in needed):
        ok("All model files present")
        return

    info("Downloading YOLOv8n base model (≈6 MB) …")
    try:
        from ultralytics import YOLO
        model = YOLO("yolov8n.pt")   # auto-downloads to cache
        # Copy from ultralytics cache to our models dir
        import glob
        cache_hits = glob.glob(str(Path.home() / ".cache/ultralytics/**/*.pt"), recursive=True)
        # ultralytics also saves directly
        if not base_model.exists():
            if Path("yolov8n.pt").exists():
                shutil.move("yolov8n.pt", base_model)
            else:
                # Force save
                model.save(str(base_model))
        ok(f"Base model ready: {base_model}")
    except Exception as e:
        err(f"Model download failed: {e}")
        err("Run manually: python setup_models.py")
        sys.exit(1)

    # Create placeholder copies for weapon/fire/robbery
    for m in needed:
        if not m.exists():
            shutil.copy(base_model, m)
            warn(f"Using base COCO model as placeholder for {m.name}")
            warn("  → For better accuracy, replace with fine-tuned models (see README)")


# ── Step 4: Quick system check ────────────────────────────────────────────────
def run_checks(camera_index: int) -> bool:
    import cv2
    import numpy as np

    print(f"\n{BOLD}[Checks]{RESET}")

    # Camera
    cap = cv2.VideoCapture(camera_index)
    if cap.isOpened():
        ret, frame = cap.read()
        if ret:
            h, w = frame.shape[:2]
            ok(f"Camera {camera_index} — {w}×{h}")
        else:
            err(f"Camera {camera_index} opened but can't read frame")
            cap.release()
            return False
        cap.release()
    else:
        err(f"Camera {camera_index} not found. Available: {detect_cameras()}")
        return False

    # Models
    from ultralytics import YOLO
    dummy = np.zeros((480, 640, 3), dtype=np.uint8)
    for name in ["yolov8n-weapon.pt", "yolov8n-fire.pt", "yolov8n-robbery.pt"]:
        path = Path("models") / name
        if path.exists():
            try:
                m = YOLO(str(path))
                m(dummy, verbose=False)
                ok(f"{name} — inference OK")
            except Exception as e:
                err(f"{name} — {e}")
                return False
        else:
            err(f"{name} missing — run python setup_models.py")
            return False

    # Flask
    try:
        from flask import Flask
        from flask_socketio import SocketIO
        ok("Flask + SocketIO — OK")
    except ImportError as e:
        err(f"Import error: {e}")
        err("Run: pip install -r requirements.txt")
        return False

    return True


# ── Step 5: Open browser ──────────────────────────────────────────────────────
def open_browser(port: int, delay: float = 2.5):
    """Open browser after a short delay to let Flask start."""
    def _open():
        time.sleep(delay)
        import webbrowser
        url = f"http://127.0.0.1:{port}"
        print(f"\n  {GREEN}{BOLD}Opening dashboard: {url}{RESET}\n")
        webbrowser.open(url)
    threading.Thread(target=_open, daemon=True).start()


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    banner()

    parser = argparse.ArgumentParser(description="Laptop launcher for SecureSight AI")
    parser.add_argument("--camera",      type=int, default=None, help="Camera index (default: auto-detect)")
    parser.add_argument("--no-browser",  action="store_true",    help="Don't auto-open browser")
    parser.add_argument("--check-only",  action="store_true",    help="Run checks only, don't start server")
    args = parser.parse_args()

    # ── Detect cameras ────────────────────────────────────────────────────────
    print(f"{BOLD}[1/4] Detecting webcams …{RESET}")
    cams = detect_cameras()

    if not cams:
        err("No webcams found! Make sure your webcam is connected.")
        sys.exit(1)

    if args.camera is not None:
        cam_idx = args.camera
        if cam_idx not in cams:
            warn(f"Camera {cam_idx} not detected. Available: {cams}")
            warn("Trying anyway — might still work.")
    else:
        cam_idx = cams[0]

    ok(f"Found cameras: {cams}  →  using index {cam_idx}")
    if len(cams) > 1:
        info(f"Tip: Use --camera 1 to switch to external webcam")

    # ── Setup .env ────────────────────────────────────────────────────────────
    print(f"\n{BOLD}[2/4] Setting up configuration …{RESET}")
    setup_env(cam_idx)

    # ── Ensure models ─────────────────────────────────────────────────────────
    print(f"\n{BOLD}[3/4] Checking YOLO models …{RESET}")
    ensure_models()

    # ── System checks ─────────────────────────────────────────────────────────
    print(f"\n{BOLD}[4/4] Running system checks …{RESET}")
    ok_flag = run_checks(cam_idx)

    if not ok_flag:
        err("System check failed — fix errors above before starting.")
        sys.exit(1)

    if args.check_only:
        print(f"\n{GREEN}{BOLD}✅ All checks passed! Ready to run.{RESET}")
        print(f"   Start with: python app.py\n")
        sys.exit(0)

    # ── Launch ────────────────────────────────────────────────────────────────
    print(f"""
{GREEN}{BOLD}══════════════════════════════════════════════{RESET}
{GREEN}{BOLD}  ✅ All checks passed — starting server …    {RESET}
{GREEN}{BOLD}══════════════════════════════════════════════{RESET}

  Dashboard: {CYAN}http://127.0.0.1:5000{RESET}
  Press {BOLD}Ctrl+C{RESET} to stop

  {YELLOW}Testing tips:{RESET}
    • Hold a lighter in front of webcam → Fire alert
    • Show a toy/image of a gun → Weapon alert  
    • Have 3+ people in frame → Anomaly alert
    • All alerts saved to ./alert_clips/
""")

    if not args.no_browser:
        open_browser(5000)

    # Import and run app
    os.environ.setdefault("FLASK_ENV", "development")
    from app import start_system, socketio, app, stop_system
    import config

    try:
        start_system()
        socketio.run(app, host=config.FLASK_HOST, port=config.FLASK_PORT,
                     debug=False, use_reloader=False)
    except KeyboardInterrupt:
        print(f"\n{YELLOW}Shutting down …{RESET}")
    finally:
        stop_system()
        print(f"{GREEN}Done. Alert clips saved in ./alert_clips/{RESET}\n")


if __name__ == "__main__":
    main()
