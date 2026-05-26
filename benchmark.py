#!/usr/bin/env python3
"""
benchmark.py — Measures real inference speed on Raspberry Pi 5.
Run this before deployment to know your actual FPS.
"""

import cv2
import time
import numpy as np
from pathlib import Path

print("\n══════════════════════════════════════════")
print("  Surveillance System — Benchmark")
print("══════════════════════════════════════════\n")

MODELS_DIR   = Path(__file__).parent / "models"
DUMMY_FRAME  = np.zeros((480, 640, 3), dtype=np.uint8)
WARMUP_RUNS  = 3
BENCH_RUNS   = 20


def bench_model(model_path: str, name: str):
    """Returns avg ms per inference."""
    from ultralytics import YOLO
    if not Path(model_path).exists():
        print(f"  ⚠  {name}: model file not found — skipping")
        return None

    model = YOLO(model_path)
    # Warm-up
    for _ in range(WARMUP_RUNS):
        model(DUMMY_FRAME, verbose=False)

    # Benchmark
    times = []
    for _ in range(BENCH_RUNS):
        t0 = time.perf_counter()
        model(DUMMY_FRAME, verbose=False)
        times.append((time.perf_counter() - t0) * 1000)

    avg = sum(times) / len(times)
    mn  = min(times)
    mx  = max(times)
    print(f"  {name:20s}  avg={avg:6.1f}ms  min={mn:5.1f}ms  max={mx:5.1f}ms")
    return avg


def bench_camera():
    """Measures raw camera capture FPS."""
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("  ⚠  Camera not found")
        return None
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    t0 = time.perf_counter()
    for _ in range(30):
        cap.read()
    elapsed = time.perf_counter() - t0
    fps = 30 / elapsed
    cap.release()
    print(f"  Camera raw capture FPS: {fps:.1f}")
    return fps


# ── Camera ──────────────────────────────────────────────────────────────────
print("[1] Camera Speed")
cam_fps = bench_camera()

# ── Models ──────────────────────────────────────────────────────────────────
print("\n[2] Model Inference Speed")
model_paths = {
    "Weapon":  str(MODELS_DIR / "yolov8n-weapon.pt"),
    "Fire":    str(MODELS_DIR / "yolov8n-fire.pt"),
    "Robbery": str(MODELS_DIR / "yolov8n-robbery.pt"),
}

total_ms = 0
for name, path in model_paths.items():
    ms = bench_model(path, name)
    if ms:
        total_ms += ms

# ── Pipeline estimate ────────────────────────────────────────────────────────
print("\n[3] Full Pipeline Estimate")
if total_ms > 0:
    pipeline_fps = 1000 / total_ms
    with_cam = min(pipeline_fps, cam_fps or pipeline_fps)
    print(f"  3 models combined:    {total_ms:.0f}ms  →  ~{pipeline_fps:.1f} FPS")
    print(f"  Camera-limited FPS:   ~{with_cam:.1f} FPS")

    print("\n  Recommendations:")
    if pipeline_fps < 5:
        print("  • Use YOLOv8n-p2 (even smaller) or run at 320×240")
        print("  • Disable one detector to improve FPS")
    elif pipeline_fps < 10:
        print("  • FPS is acceptable for surveillance (5-10 fps is fine)")
    else:
        print("  • Good FPS — system should run smoothly")

print("\n══════════════════════════════════════════\n")
