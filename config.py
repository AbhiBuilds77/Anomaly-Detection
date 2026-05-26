"""
config.py — Central configuration loaded from .env
"""

import os
from dotenv import load_dotenv
from pathlib import Path

load_dotenv()

# ── Camera ────────────────────────────────────────────────
CAMERA_INDEX   = int(os.getenv("CAMERA_INDEX", 0))
FRAME_WIDTH    = int(os.getenv("FRAME_WIDTH",  640))
FRAME_HEIGHT   = int(os.getenv("FRAME_HEIGHT", 480))
FPS            = int(os.getenv("FPS", 20))

# ── Model paths ───────────────────────────────────────────
BASE_DIR       = Path(__file__).parent
MODELS_DIR     = BASE_DIR / "models"

WEAPON_MODEL_PATH  = str(MODELS_DIR / "gun_model.pt")
FIRE_MODEL_PATH    = str(MODELS_DIR / "fire_best.pt")
ROBBERY_MODEL_PATH = str(MODELS_DIR / "yolov8n.pt")

# ── Confidence thresholds ─────────────────────────────────
WEAPON_CONF  = float(os.getenv("WEAPON_CONFIDENCE",  0.50))
FIRE_CONF    = float(os.getenv("FIRE_CONFIDENCE",    0.40))
ROBBERY_CONF = float(os.getenv("ROBBERY_CONFIDENCE", 0.50))
MASK_CONF    = float(os.getenv("MASK_CONFIDENCE",    0.45))

# ── Alerts ────────────────────────────────────────────────
TWILIO_SID     = os.getenv("TWILIO_ACCOUNT_SID",  "")
TWILIO_TOKEN   = os.getenv("TWILIO_AUTH_TOKEN",   "")
TWILIO_FROM    = os.getenv("TWILIO_FROM_NUMBER",  "")
ALERT_TO       = os.getenv("ALERT_TO_NUMBER",     "")
ALERT_COOLDOWN = int(os.getenv("ALERT_COOLDOWN", 60))

# ── Recording ─────────────────────────────────────────────
SAVE_ALERTS      = os.getenv("SAVE_ALERTS", "true").lower() == "true"
ALERT_CLIPS_DIR  = Path(os.getenv("ALERT_CLIPS_DIR", "./alert_clips"))
ALERT_CLIPS_DIR.mkdir(exist_ok=True)

# ── Flask ─────────────────────────────────────────────────
FLASK_HOST  = os.getenv("FLASK_HOST", "0.0.0.0")
FLASK_PORT  = int(os.getenv("FLASK_PORT", 5000))
SECRET_KEY  = os.getenv("SECRET_KEY",  "surveillance-secret-key")

# ── COCO classes ──────────────────────────────────────────
PERSON_CLASS_ID         = 0
ROBBERY_TRIGGER_CLASSES = {0: "person"}

# ── Telegram Bot ──────────────────────────────────────────
TELEGRAM_TOKEN   = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID",   "")
