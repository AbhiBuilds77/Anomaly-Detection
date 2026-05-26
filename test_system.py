#!/usr/bin/env python3
"""
test_system.py — Quick sanity-check before running the full app.
Tests camera connection and all three models.
"""

import cv2
import sys
import time
import numpy as np

print("\n══════════════════════════════════════════")
print("  Surveillance System — System Test")
print("══════════════════════════════════════════\n")

PASS = "  ✓"
FAIL = "  ✗"

# ── Test 1: Camera ────────────────────────────────────────
print("[TEST 1] Camera Access …")
try:
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print(f"{FAIL} Camera not found at index 0. Try index 1 or check USB.")
        sys.exit(1)
    ret, frame = cap.read()
    if not ret:
        print(f"{FAIL} Camera opened but could not read frame.")
        sys.exit(1)
    h, w = frame.shape[:2]
    print(f"{PASS} Camera OK — {w}x{h}")
    cap.release()
except Exception as e:
    print(f"{FAIL} Camera error: {e}")
    sys.exit(1)

# ── Test 2: YOLO / Ultralytics ────────────────────────────
print("\n[TEST 2] YOLO Models …")
try:
    from ultralytics import YOLO
    from pathlib import Path

    models_dir = Path("models")
    for mname in ["yolov8n.pt", "yolov8n-weapon.pt",
                  "yolov8n-fire.pt", "yolov8n-robbery.pt"]:
        mpath = models_dir / mname
        if mpath.exists():
            m = YOLO(str(mpath))
            # Run on a blank frame
            dummy = np.zeros((480, 640, 3), dtype=np.uint8)
            _ = m(dummy, verbose=False)
            print(f"{PASS} {mname} loaded and ran inference OK")
        else:
            print(f"  ⚠  {mname} not found — run setup_models.py first")
except Exception as e:
    print(f"{FAIL} YOLO error: {e}")

# ── Test 3: Flask import ──────────────────────────────────
print("\n[TEST 3] Flask + SocketIO …")
try:
    from flask import Flask
    from flask_socketio import SocketIO
    print(f"{PASS} Flask and SocketIO imported OK")
except ImportError as e:
    print(f"{FAIL} {e}")

# ── Test 4: .env ──────────────────────────────────────────
print("\n[TEST 4] Configuration …")
from pathlib import Path
if Path(".env").exists():
    print(f"{PASS} .env file found")
else:
    print(f"  ⚠  .env not found — copy .env.example to .env and fill it in")

# ── Summary ───────────────────────────────────────────────
print("\n══════════════════════════════════════════")
print("  Test complete. If all checks passed:")
print("    python app.py")
print("══════════════════════════════════════════\n")
