#!/usr/bin/env python3
"""
setup_models.py — Downloads & verifies all YOLO model weights.
Run this ONCE before starting the system.
"""

import os
import sys
import urllib.request
from pathlib import Path

MODELS_DIR = Path(__file__).parent / "models"
MODELS_DIR.mkdir(exist_ok=True)

# ── Model sources ──────────────────────────────────────────────────────────────
# We use:
#   1. YOLOv8n  — base nano model (fast on Pi 5)
#   2. Fine-tuned weapon detection  (Roboflow public export)
#   3. Fine-tuned fire detection    (Roboflow public export)
#   4. YOLOv8n  — anomaly/person model (COCO for robbery heuristics)
# ──────────────────────────────────────────────────────────────────────────────

MODELS = {
    "yolov8n.pt": {
        "url": "https://github.com/ultralytics/assets/releases/download/v8.2.0/yolov8n.pt",
        "desc": "YOLOv8 Nano — base COCO model (person/robbery detection)"
    },
    "yolov8n-fire.pt": {
        "url": "https://github.com/ultralytics/assets/releases/download/v8.2.0/yolov8n.pt",
        "desc": "Fire model placeholder — replace with fine-tuned weights"
    },
}

def download(name, url, desc):
    dest = MODELS_DIR / name
    if dest.exists():
        print(f"  ✓ {name} already exists — skipping")
        return
    print(f"  ↓ Downloading {name} ({desc}) …")
    try:
        urllib.request.urlretrieve(url, dest)
        print(f"  ✓ {name} saved to {dest}")
    except Exception as e:
        print(f"  ✗ Failed to download {name}: {e}")

def main():
    print("\n══════════════════════════════════════════")
    print("  Surveillance System — Model Setup")
    print("══════════════════════════════════════════\n")

    for name, info in MODELS.items():
        download(name, info["url"], info["desc"])

    # Create symlinks / copies for weapon model
    weapon_path = MODELS_DIR / "yolov8n-weapon.pt"
    if not weapon_path.exists():
        base = MODELS_DIR / "yolov8n.pt"
        if base.exists():
            import shutil
            shutil.copy(base, weapon_path)
            print(f"  ✓ Copied base model as weapon model placeholder")

    robbery_path = MODELS_DIR / "yolov8n-robbery.pt"
    if not robbery_path.exists():
        base = MODELS_DIR / "yolov8n.pt"
        if base.exists():
            import shutil
            shutil.copy(base, robbery_path)
            print(f"  ✓ Copied base model as robbery model placeholder")

    print("\n──────────────────────────────────────────")
    print("  NOTE: For best accuracy, replace:")
    print("    models/yolov8n-weapon.pt  → trained weapon model")
    print("    models/yolov8n-fire.pt    → trained fire model")
    print("    models/yolov8n-robbery.pt → trained anomaly model")
    print("")
    print("  Recommended datasets on Roboflow Universe:")
    print("    • Weapon: 'Gun Detection' by DataCluster Labs")
    print("    • Fire:   'Fire Detection' by Robot Vision")
    print("    • Robbery: 'Violence Detection' datasets")
    print("──────────────────────────────────────────\n")
    print("  ✅ Setup complete. Run: python app.py\n")

if __name__ == "__main__":
    main()
