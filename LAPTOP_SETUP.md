# 💻 Laptop Setup Guide

Run the full surveillance system on your laptop before deploying to Raspberry Pi.

---

## ⚡ Quick Start (3 commands)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Download models
python setup_models.py

# 3. Run! (auto-detects webcam + opens browser)
python run_laptop.py
```

That's it. Your browser opens automatically at `http://127.0.0.1:5000`.

---

## 📋 Full Setup by OS

### 🪟 Windows

```cmd
:: Open Command Prompt or PowerShell in the project folder

:: 1. Create virtual environment (recommended)
python -m venv venv
venv\Scripts\activate

:: 2. Install packages
pip install -r requirements.txt

:: 3. Download YOLO models
python setup_models.py

:: 4. Launch
python run_laptop.py
```

> **If `python` is not found:** Install Python 3.10+ from https://python.org  
> Make sure "Add to PATH" is checked during install.

---

### 🍎 macOS

```bash
# Open Terminal in the project folder

# 1. Create virtual environment
python3 -m venv venv
source venv/bin/activate

# 2. Install packages
pip install -r requirements.txt

# 3. Download YOLO models
python setup_models.py

# 4. Launch
python run_laptop.py
```

> **If camera permission is denied:** System Preferences → Security & Privacy → Camera → allow Terminal

---

### 🐧 Linux (Ubuntu/Debian)

```bash
# 1. Install system dependencies
sudo apt-get install python3-venv python3-pip -y

# 2. Create virtual environment
python3 -m venv venv
source venv/bin/activate

# 3. Install packages
pip install -r requirements.txt

# 4. Download YOLO models
python setup_models.py

# 5. If camera needs permission
sudo usermod -a -G video $USER
# Log out and back in after this

# 6. Launch
python run_laptop.py
```

---

## 🎯 Command Options

```bash
# Auto-detect webcam and open browser (default)
python run_laptop.py

# Use external USB webcam (index 1)
python run_laptop.py --camera 1

# Just test everything, don't start server
python run_laptop.py --check-only

# Start server but don't auto-open browser
python run_laptop.py --no-browser
```

---

## 🔍 Checking Your Camera Index

Not sure which camera index to use?

```python
# Run this quick check:
import cv2
for i in range(5):
    cap = cv2.VideoCapture(i)
    if cap.isOpened():
        print(f"Camera {i} — available")
        cap.release()
```

Or just run `python run_laptop.py` — it auto-detects and tells you.

---

## 🧪 How to Test Each Detector

Once the dashboard is open at `http://127.0.0.1:5000`:

| Detector | How to test |
|----------|------------|
| 🔥 **Fire** | Hold a lighter or show a fire image/video on another screen |
| 🔫 **Weapon** | Show a toy gun, or display an image of a pistol/knife on your phone |
| 🚨 **Anomaly** | Have 3+ people enter the camera frame, or move very fast |

All detections show:
- Red alert banner on the dashboard
- Bounding boxes on the live feed
- Entry in the Alert Log tab
- Snapshot saved to `./alert_clips/`

---

## ⚙️ Configuration

Edit `.env` to tune the system (created automatically on first run):

```env
CAMERA_INDEX=0          # 0=built-in, 1=external USB webcam
FRAME_WIDTH=640
FRAME_HEIGHT=480
FPS=30

# Lower value = more sensitive (catches more, more false positives)
# Higher value = less sensitive (fewer false positives)
WEAPON_CONFIDENCE=0.45
FIRE_CONFIDENCE=0.40
ROBBERY_CONFIDENCE=0.45

ALERT_COOLDOWN=10       # Seconds between repeat alerts (10s for testing)
```

You can also change thresholds **live** from the dashboard → Config tab.

---

## 🛠️ Troubleshooting

| Problem | Fix |
|---------|-----|
| `ModuleNotFoundError: cv2` | `pip install opencv-python` |
| `ModuleNotFoundError: ultralytics` | `pip install ultralytics` |
| Camera not found (index 0) | Try `--camera 1` or check if another app is using the webcam |
| Very slow FPS on laptop | Normal if no GPU — YOLOv8n runs at ~15-30 FPS on CPU |
| Dashboard shows black screen | Camera may be in use by another app (Zoom, Teams, etc.) |
| `Address already in use` | Another process on port 5000. Kill it or change `FLASK_PORT=5001` in `.env` |
| Models not found | Run `python setup_models.py` |
| `pip` installs fail on Windows | Run Command Prompt as Administrator |

---

## 📁 What Gets Created

After running, you'll see:
```
surveillance_system/
├── .env                  ← Your config (auto-created)
├── alert_clips/          ← Saved snapshots + alert_log.json
│   ├── fire_20250420_143022.jpg
│   ├── weapon_20250420_143055.jpg
│   └── alert_log.json
└── models/
    ├── yolov8n.pt        ← Downloaded base model
    ├── yolov8n-weapon.pt
    ├── yolov8n-fire.pt
    └── yolov8n-robbery.pt
```

---

## 🚀 Moving to Raspberry Pi Later

Once you're happy with laptop testing:

1. Copy the whole `surveillance_system/` folder to your Pi (USB drive or `scp`)
2. Change `opencv-python` → `opencv-python-headless` in requirements.txt (already handled)
3. Run `./scripts/install.sh` on the Pi
4. Change `.env`: set `FLASK_HOST=0.0.0.0` so other devices can connect

---

*For project report and architecture details, see `docs/PROJECT_REPORT.md`*
