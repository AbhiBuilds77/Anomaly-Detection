# 🔐 SecureSight AI — Surveillance Anomaly Detection System

> **Raspberry Pi 5 + USB Webcam + YOLOv8**  
> Real-time detection of Weapons · Fire · Robbery/Anomalies  
> Live Web Dashboard · SMS Alerts · Alert Logging

---

## 📋 Table of Contents
1. [Project Overview](#overview)
2. [System Architecture](#architecture)
3. [File Structure](#structure)
4. [Hardware Setup](#hardware)
5. [Software Installation](#installation)
6. [Model Details](#models)
7. [Running the System](#running)
8. [Dashboard Guide](#dashboard)
9. [Alert System](#alerts)
10. [Customization](#customization)
11. [Troubleshooting](#troubleshooting)

---

## 📌 Overview <a name="overview"></a>

SecureSight AI is a real-time intelligent surveillance system built on a **Raspberry Pi 5** that uses **YOLOv8** deep learning models to detect three categories of threats:

| Module | What it detects | Model |
|--------|----------------|-------|
| 🔫 Weapon Detection | Guns, knives, blades | YOLOv8n fine-tuned |
| 🔥 Fire Detection | Fire, smoke, flames | YOLOv8n + HSV heuristic |
| 🚨 Anomaly/Robbery | Suspicious activity, crowding, violence | YOLOv8n + behaviour heuristics |

When a threat is detected the system:
- Draws bounding boxes on the live feed
- Flashes the web dashboard with a red alert
- Saves a snapshot image of the alert frame
- Sends an SMS via Twilio
- Logs all alerts with timestamps to a JSON file

---

## 🏗️ System Architecture <a name="architecture"></a>

```
┌─────────────────────────────────────────────────────────┐
│                    Raspberry Pi 5                        │
│                                                          │
│  ┌──────────┐    ┌──────────────┐    ┌───────────────┐  │
│  │  USB     │───▶│  CameraStream│───▶│  Detection    │  │
│  │  Webcam  │    │  (Thread)    │    │  Engine       │  │
│  └──────────┘    └──────────────┘    │               │  │
│                                      │  ┌──────────┐ │  │
│                                      │  │ Weapon   │ │  │
│                                      │  │ Detector │ │  │
│                                      │  ├──────────┤ │  │
│                                      │  │  Fire    │ │  │
│                                      │  │ Detector │ │  │
│                                      │  ├──────────┤ │  │
│                                      │  │ Robbery  │ │  │
│                                      │  │ Detector │ │  │
│                                      │  └──────────┘ │  │
│                                      └───────┬───────┘  │
│                                              │           │
│  ┌──────────────────────────────────────┐    │           │
│  │         Flask + SocketIO              │◀───┘           │
│  │  /          → Dashboard HTML         │               │
│  │  /video_feed → MJPEG stream          │               │
│  │  /api/status → JSON stats            │               │
│  │  ws: alert   → real-time push        │               │
│  └──────────────┬────────────────────── ┘               │
│                 │                                        │
└─────────────────┼────────────────────────────────────────┘
                  │ Network
        ┌─────────┴──────────┐
        │   Any Browser on   │
        │   Same WiFi/LAN    │
        │  http://pi-ip:5000 │
        └────────────────────┘
                  │
        ┌─────────┴──────────┐
        │   Twilio SMS Alert │
        │   → Your Phone     │
        └────────────────────┘
```

---

## 📁 File Structure <a name="structure"></a>

```
surveillance_system/
│
├── app.py                   ← Main Flask server + SocketIO
├── config.py                ← All settings (loads from .env)
├── requirements.txt         ← Python dependencies
├── setup_models.py          ← Downloads YOLO model weights
├── test_system.py           ← Pre-flight system test
├── .env.example             ← Environment variable template
│
├── models/
│   ├── detector.py          ← WeaponDetector, FireDetector, RobberyDetector
│   ├── yolov8n.pt           ← Base YOLO model (downloaded by setup)
│   ├── yolov8n-weapon.pt    ← Weapon model (replace with fine-tuned)
│   ├── yolov8n-fire.pt      ← Fire model   (replace with fine-tuned)
│   └── yolov8n-robbery.pt   ← Robbery model (replace with fine-tuned)
│
├── utils/
│   └── camera.py            ← Thread-safe camera capture
│
├── alerts/
│   └── alert_manager.py     ← SMS, logging, snapshot saving
│
├── templates/
│   └── dashboard.html       ← Live web dashboard
│
├── alert_clips/             ← Saved alert snapshots + log.json (auto-created)
│
└── scripts/
    ├── install.sh           ← One-shot installer for Raspberry Pi
    └── surveillance.service ← systemd auto-start service
```

---

## 🖥️ Hardware Setup <a name="hardware"></a>

**Required:**
- Raspberry Pi 5 (4GB or 8GB RAM recommended)
- MicroSD card (32GB+, Class 10)
- USB Webcam (any UVC-compatible camera — e.g., Logitech C270, C920)
- Power supply (27W USB-C for Pi 5)

**Connection:**
1. Flash Raspberry Pi OS (64-bit, Bookworm) to microSD
2. Plug USB webcam into any USB port on the Pi
3. Connect Pi to your network via Ethernet or WiFi
4. Enable SSH: create empty file `ssh` on the boot partition

**Verify camera detected:**
```bash
ls /dev/video*      # Should show /dev/video0
v4l2-ctl --list-devices
```

---

## ⚙️ Software Installation <a name="installation"></a>

### Method A — Auto installer (recommended)
```bash
# On Raspberry Pi terminal or via SSH:
git clone <your-repo-url> surveillance_system
cd surveillance_system
chmod +x scripts/install.sh
./scripts/install.sh
```

### Method B — Manual steps
```bash
# 1. System packages
sudo apt-get update
sudo apt-get install -y python3-pip python3-venv python3-opencv libatlas-base-dev

# 2. Python virtual environment
python3 -m venv venv
source venv/bin/activate

# 3. Python dependencies
pip install -r requirements.txt

# 4. Copy and edit .env
cp .env.example .env
nano .env       # Fill in Twilio credentials etc.

# 5. Download model weights
python setup_models.py

# 6. Test everything works
python test_system.py
```

---

## 🧠 Model Details <a name="models"></a>

### Base vs Fine-tuned Models

The system ships with **placeholder models** (YOLOv8n trained on COCO) that work out of the box using label-matching and heuristics. For production/demo accuracy, replace with fine-tuned models:

| Model file | Download from | Dataset |
|-----------|--------------|---------|
| `yolov8n-weapon.pt` | [Roboflow Universe](https://universe.roboflow.com/search?q=weapon+detection) → export YOLOv8 | Gun/Knife Detection |
| `yolov8n-fire.pt` | [Roboflow Universe](https://universe.roboflow.com/search?q=fire+detection) → export YOLOv8 | Fire & Smoke |
| `yolov8n-robbery.pt` | [Roboflow Universe](https://universe.roboflow.com/search?q=violence+detection) → export YOLOv8 | Violence/Robbery |

**How to fine-tune your own model (optional):**
```python
from ultralytics import YOLO
model = YOLO("yolov8n.pt")
model.train(data="your_dataset.yaml", epochs=50, imgsz=640)
# Trained weights saved to runs/detect/train/weights/best.pt
# Copy that to models/yolov8n-weapon.pt
```

### Robbery Detection Heuristics (works without fine-tuned model)
Even with the base COCO model, the system detects anomalies using:
- **Crowding**: ≥3 persons in frame simultaneously
- **Fast motion**: Person bounding box moves >80px between frames
- These fire alerts which get logged and SMS'd just like model detections

---

## 🚀 Running the System <a name="running"></a>

```bash
source venv/bin/activate
python app.py
```

You'll see:
```
Starting Surveillance System …
Camera opened: index=0 640x480 @ 20fps
Loading Weapon model …  ✓
Loading Fire model …    ✓
Loading Robbery model … ✓
Processing loop started.
Dashboard: http://0.0.0.0:5000
```

**Open dashboard:** On any device on the same network:
```
http://<raspberry-pi-ip>:5000
```
Find your Pi's IP: `hostname -I`

**Auto-start on boot:**
```bash
sudo systemctl start surveillance
sudo systemctl status surveillance
sudo journalctl -u surveillance -f    # View live logs
```

---

## 📊 Dashboard Guide <a name="dashboard"></a>

| Panel | Description |
|-------|-------------|
| **Live Feed** | Real-time annotated camera stream with bounding boxes |
| **Threat Banner** | Red overlay on any detection |
| **Detection Cards** | Shows CLEAR or DETECTED for each module |
| **System Stats** | FPS, total alerts per category, uptime |
| **Alert Log** | Scrollable real-time log of all events |

---

## 📱 Alert System <a name="alerts"></a>

### SMS (Twilio)
1. Create a free Twilio account at twilio.com
2. Get your Account SID, Auth Token, and a free phone number
3. Add them to `.env`

### Alert files
Saved to `./alert_clips/`:
- `weapon_20250420_143022.jpg` — snapshot at moment of detection
- `alert_log.json` — complete alert history

### Cooldown
Alerts are rate-limited (default 30s per type) to avoid SMS spam. Change `ALERT_COOLDOWN` in `.env`.

---

## 🔧 Customization <a name="customization"></a>

**Change camera resolution:**
```
FRAME_WIDTH=1280
FRAME_HEIGHT=720
```

**Tune detection sensitivity:**
```
WEAPON_CONFIDENCE=0.6    # Higher = fewer false positives
FIRE_CONFIDENCE=0.4      # Lower = more sensitive
ROBBERY_CONFIDENCE=0.5
```

**Add more cameras:** Duplicate the camera/processing flow in `app.py` with `CAMERA_INDEX=1`, etc.

---

## 🛠️ Troubleshooting <a name="troubleshooting"></a>

| Issue | Fix |
|-------|-----|
| `Cannot open camera at index 0` | Try index 1. Run `ls /dev/video*` to list cameras |
| `ModuleNotFoundError` | Run `source venv/bin/activate` first |
| Slow FPS on Pi | Use `yolov8n` (nano) not larger models. Lower resolution in `.env` |
| No SMS received | Check Twilio credentials in `.env`. Check Twilio console for errors |
| Dashboard not loading | Check firewall: `sudo ufw allow 5000` |
| Model file not found | Run `python setup_models.py` again |

---

## 📈 Performance on Raspberry Pi 5

| Model | Approx FPS (640x480) |
|-------|--------------------|
| YOLOv8n (nano) | 8–15 FPS |
| YOLOv8s (small) | 4–8 FPS |
| YOLOv8m (medium) | 2–4 FPS |

> **Recommendation:** Stick to YOLOv8n for real-time performance on Pi 5.

---

*Built with YOLOv8 (Ultralytics) · Flask · OpenCV · SocketIO*
