# AI-Based Surveillance System — Project Report

## Abstract

This project presents a real-time AI-powered surveillance system deployed on a Raspberry Pi 5 with a USB webcam. The system uses YOLOv8 object detection to identify three categories of threats — weapons, fire/smoke, and robbery/anomaly — and provides a live web dashboard with instant alerts, video recording, and SMS notifications.

---

## 1. Introduction

Traditional CCTV systems require human operators to monitor feeds 24/7. This project automates threat detection using deep learning, enabling real-time alerts with zero human intervention. The system is cost-effective (under ₹10,000), runs on edge hardware (Raspberry Pi 5), and is accessible from any device on the same network.

**Objectives:**
- Detect weapons (guns, knives) in real-time
- Detect fire and smoke using both YOLO and colour heuristics
- Detect robbery/anomaly behaviour using person tracking and motion analysis
- Provide a live web dashboard viewable from any browser
- Send SMS alerts on threat detection

---

## 2. System Architecture

```
USB Webcam
    │
    ▼
CameraStream (threaded, non-blocking)
    │
    ▼
DetectionEngine
    ├── WeaponDetector   (YOLOv8 + label filter)
    ├── FireDetector     (YOLOv8 + HSV heuristic fallback)
    └── RobberyDetector  (YOLOv8 + crowd/motion/loitering heuristics)
    │
    ├──► VideoRecorder   (60-frame pre-roll buffer → MP4)
    │
    ├──► AlertManager    (Twilio SMS + JPEG snapshot + JSON log)
    │
    └──► Flask + SocketIO
              │
              ├── /video_feed     (MJPEG stream, 25fps to browser)
              ├── /api/status     (JSON stats)
              ├── /api/alerts     (alert history)
              ├── /api/snapshot   (save frame)
              ├── /api/recording  (start/stop MP4)
              ├── /api/settings   (live threshold tuning)
              └── WebSocket       (real-time alert push)
```

---

## 3. Hardware

| Component | Specification |
|-----------|--------------|
| SBC | Raspberry Pi 5 (4GB RAM) |
| Camera | USB Webcam (720p, 30fps) |
| Storage | 32GB microSD (Class 10) |
| Power | 5V/5A USB-C |
| Connectivity | WiFi (802.11ac) or Ethernet |

---

## 4. Detection Modules

### 4.1 Weapon Detector
- **Model:** YOLOv8n (fine-tuned on weapon dataset, or base COCO with label filter)
- **Method:** Run inference, filter detections for labels matching: gun, pistol, rifle, knife, blade, weapon
- **Confidence threshold:** 0.50 (adjustable at runtime)
- **Colour code:** Red bounding box

### 4.2 Fire Detector
- **Model:** YOLOv8n-fire (fine-tuned on fire/smoke dataset)
- **Method 1 (primary):** YOLO labels: fire, flame, smoke, wildfire, burning
- **Method 2 (fallback):** HSV colour heuristic — if >4% of frame pixels are in orange-red hue range (H: 0–35, S>100, V>100), fire is assumed
- **Confidence threshold:** 0.45
- **Colour code:** Orange bounding box

### 4.3 Robbery / Anomaly Detector
- **Model:** YOLOv8n (COCO for person detection; fine-tuned violence model if available)
- **Heuristics (work with base COCO model):**
  - **Crowd:** ≥3 persons in frame → suspicious
  - **Motion:** Person bounding box centroid moves >80px between frames → struggle/fast movement
  - **Direct class:** Any detection labelled robbery/fight/violence/assault
- **Confidence threshold:** 0.50
- **Colour code:** Yellow bounding box

---

## 5. Alert System

| Trigger | Action |
|---------|--------|
| Any threat detected | WebSocket push to dashboard (instant) |
| Within cooldown period (default 30s) | Suppressed (no spam) |
| Outside cooldown | Twilio SMS sent + JPEG snapshot saved + JSON log entry |
| Auto-record enabled | MP4 clip saved with 60-frame pre-roll |

---

## 6. Web Dashboard

The dashboard is served by Flask on port 5000 and is accessible from any browser on the local network (`http://<pi-ip>:5000`).

**Tabs:**
1. **Detect** — Live MJPEG camera feed, detector status pills, recording controls, real-time alert ticker
2. **Alert Log** — Full history table with timestamp, type, details, and snapshot links
3. **Statistics** — FPS, total frames, alert counts, live Chart.js time-series graph
4. **Config** — Live sliders for confidence thresholds, enable/disable each detector, toggle SMS and auto-record

---

## 7. Performance (Raspberry Pi 5)

| Configuration | FPS | Latency |
|---------------|-----|---------|
| All 3 models (YOLOv8n, 640×480) | ~6–9 FPS | ~110–170ms |
| Fire only + colour heuristic     | ~18 FPS  | ~55ms |
| All models (320×240 input)       | ~12–15 FPS | ~65–85ms |

For surveillance, 5–10 FPS is sufficient. Threats persist for multiple seconds, so detection is reliable even at low frame rates.

---

## 8. Setup & Deployment

```bash
# 1. Clone / copy project to Pi
cd surveillance_system

# 2. Install dependencies
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 3. Download / place models
python setup_models.py

# 4. Configure
cp .env.example .env
nano .env   # Add Twilio keys, adjust thresholds

# 5. Test
python test_system.py

# 6. Benchmark (check FPS on your Pi)
python benchmark.py

# 7. Run
python app.py

# 8. Optional: Run as system service (auto-start on boot)
sudo cp scripts/surveillance.service /etc/systemd/system/
sudo systemctl enable surveillance
sudo systemctl start surveillance
```

---

## 9. Future Enhancements

- Multi-camera support (iterate over camera indices 0–N)
- Face recognition integration for known suspect database
- Cloud storage upload (AWS S3 / Google Drive) for alert clips
- Mobile push notifications (Firebase FCM)
- Night vision / IR camera support
- License plate detection for vehicle surveillance

---

## 10. References

1. Jocher, G. et al. (2023). YOLOv8 by Ultralytics. https://github.com/ultralytics/ultralytics
2. Redmon, J., & Farhadi, A. (2018). YOLOv3. arXiv:1804.02767
3. Flask Documentation. https://flask.palletsprojects.com
4. Flask-SocketIO. https://flask-socketio.readthedocs.io
5. Roboflow Universe — Public Datasets. https://universe.roboflow.com
6. OpenCV Documentation. https://docs.opencv.org
7. Raspberry Pi 5 Datasheet. https://www.raspberrypi.com/products/raspberry-pi-5/

---

*Submitted as part of the Surveillance Camera Anomaly Detection Project.*
