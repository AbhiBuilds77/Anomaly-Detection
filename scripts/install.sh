#!/bin/bash
# install.sh — Run this once on Raspberry Pi 5 to set up everything.
# Usage: chmod +x install.sh && ./install.sh

set -e

echo "════════════════════════════════════════════════"
echo "  Surveillance AI System — Pi 5 Installer"
echo "════════════════════════════════════════════════"

# 1. System dependencies
echo "[1/6] Installing system packages …"
sudo apt-get update -qq
sudo apt-get install -y -qq \
  python3-pip python3-venv python3-opencv \
  libatlas-base-dev libhdf5-dev libhdf5-serial-dev \
  libcap-dev ffmpeg v4l-utils git

# 2. Create virtualenv
echo "[2/6] Creating virtual environment …"
python3 -m venv venv
source venv/bin/activate

# 3. Install Python packages
echo "[3/6] Installing Python packages …"
pip install --upgrade pip -q
pip install -r requirements.txt -q

# 4. Copy .env
if [ ! -f .env ]; then
  cp .env.example .env
  echo "  → .env created. Edit it with your Twilio keys and settings."
fi

# 5. Download models
echo "[5/6] Downloading YOLO models …"
python setup_models.py

# 6. (Optional) install systemd service
echo "[6/6] Installing systemd service (optional) …"
read -r -p "  Install as system service (auto-start on boot)? [y/N]: " response
if [[ "$response" =~ ^[Yy]$ ]]; then
  sudo cp scripts/surveillance.service /etc/systemd/system/
  sudo systemctl daemon-reload
  sudo systemctl enable surveillance
  echo "  ✓ Service installed. Start with: sudo systemctl start surveillance"
fi

echo ""
echo "════════════════════════════════════════════════"
echo "  ✅ Installation complete!"
echo ""
echo "  To start the system:"
echo "    source venv/bin/activate"
echo "    python app.py"
echo ""
echo "  Then open on any device on same network:"
echo "    http://$(hostname -I | awk '{print $1}'):5000"
echo "════════════════════════════════════════════════"
