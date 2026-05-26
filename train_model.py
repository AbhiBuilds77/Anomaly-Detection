#!/usr/bin/env python3
"""
train_model.py — Guide + script to fine-tune YOLOv8 for all 3 detectors.

Usage:
    python train_model.py --model weapon
    python train_model.py --model fire
    python train_model.py --model robbery
    python train_model.py --model all

Fine-tuning SIGNIFICANTLY improves accuracy vs base COCO model.
Recommended: Train on a GPU machine, copy .pt file to Pi.
"""

import argparse
import subprocess
import sys
from pathlib import Path

# ── Roboflow dataset URLs ──────────────────────────────────────────────────────
# These are FREE public datasets — export as YOLOv8 format from Roboflow
DATASETS = {
    "weapon": {
        "name":    "Weapon Detection",
        "source":  "https://universe.roboflow.com/datacluster-labs/gun-and-knife-detection",
        "classes": ["gun", "knife", "pistol", "rifle"],
        "output":  "models/yolov8n-weapon.pt",
        "epochs":  50,
        "imgsz":   640,
    },
    "fire": {
        "name":    "Fire & Smoke Detection",
        "source":  "https://universe.roboflow.com/robot-vision/fire-and-smoke-detection",
        "classes": ["fire", "smoke"],
        "output":  "models/yolov8n-fire.pt",
        "epochs":  50,
        "imgsz":   640,
    },
    "robbery": {
        "name":    "Violence / Anomaly Detection",
        "source":  "https://universe.roboflow.com/violence-detection/violence-detection-dataset",
        "classes": ["fight", "robbery", "normal"],
        "output":  "models/yolov8n-robbery.pt",
        "epochs":  60,
        "imgsz":   640,
    },
}


def print_instructions(model_key: str):
    info = DATASETS[model_key]
    print(f"\n{'═'*55}")
    print(f"  Training: {info['name']}")
    print(f"{'═'*55}")
    print(f"\n  Step 1: Get Dataset")
    print(f"  ─────────────────────")
    print(f"  Go to: {info['source']}")
    print(f"  → Click 'Download Dataset'")
    print(f"  → Select format: YOLOv8")
    print(f"  → Download ZIP → extract to: datasets/{model_key}/")
    print(f"\n  Your folder should look like:")
    print(f"    datasets/{model_key}/")
    print(f"      train/images/  train/labels/")
    print(f"      valid/images/  valid/labels/")
    print(f"      data.yaml")
    print(f"\n  Step 2: Train")
    print(f"  ─────────────────────")
    print(f"  Run the training below (needs GPU, ~30 mins on Colab).")
    print(f"  Or use Google Colab — free GPU:")
    print(f"  https://colab.research.google.com/")
    print()


def train(model_key: str, data_yaml: str | None = None):
    info = DATASETS[model_key]
    yaml = data_yaml or f"datasets/{model_key}/data.yaml"

    if not Path(yaml).exists():
        print(f"\n  ✗ data.yaml not found at: {yaml}")
        print(f"  Please follow the dataset download instructions first.")
        print_instructions(model_key)
        return False

    print(f"\n  Starting training for: {info['name']}")
    print(f"  Epochs: {info['epochs']}  |  Image size: {info['imgsz']}")
    print(f"  Output: {info['output']}\n")

    cmd = [
        sys.executable, "-m", "ultralytics",
        "train",
        f"model=yolov8n.pt",
        f"data={yaml}",
        f"epochs={info['epochs']}",
        f"imgsz={info['imgsz']}",
        f"name={model_key}_train",
        "patience=15",
        "batch=16",
        "device=0",         # GPU 0; change to 'cpu' if no GPU
        "workers=4",
        "save=True",
        "plots=True",
    ]

    result = subprocess.run(cmd)
    if result.returncode == 0:
        # Best weights land in runs/detect/weapon_train/weights/best.pt
        best = Path(f"runs/detect/{model_key}_train/weights/best.pt")
        out  = Path(info["output"])
        out.parent.mkdir(exist_ok=True)
        if best.exists():
            import shutil
            shutil.copy(best, out)
            print(f"\n  ✓ Model saved to: {out}")
        return True
    return False


def main():
    parser = argparse.ArgumentParser(description="Train surveillance models")
    parser.add_argument("--model", choices=["weapon", "fire", "robbery", "all"],
                        default="all", help="Which model to train")
    parser.add_argument("--data",  type=str, default=None,
                        help="Path to data.yaml (optional override)")
    args = parser.parse_args()

    keys = list(DATASETS.keys()) if args.model == "all" else [args.model]

    for k in keys:
        print_instructions(k)
        ans = input(f"  Proceed with training {k}? [y/N] ").strip().lower()
        if ans == "y":
            train(k, args.data)
        else:
            print(f"  Skipped {k}.")

    print("\n  Done! Place .pt files in models/ folder on your Pi.")
    print("  Then run: python app.py\n")


if __name__ == "__main__":
    main()
