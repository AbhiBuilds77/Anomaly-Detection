"""
alerts/alert_manager.py — Handles all alert actions.
Channels: SMS (Twilio) + Email (Gmail) + Telegram Bot
"""

import cv2
import time
import logging
import json
from pathlib import Path
from datetime import datetime

import config

logger = logging.getLogger(__name__)

_last_alert_time: dict[str, float] = {}

def _cooldown_ok(alert_type: str) -> bool:
    return (time.time() - _last_alert_time.get(alert_type, 0)) >= config.ALERT_COOLDOWN

def _mark_alerted(alert_type: str):
    _last_alert_time[alert_type] = time.time()

def send_sms(message: str) -> bool:
    if not all([config.TWILIO_SID, config.TWILIO_TOKEN, config.TWILIO_FROM, config.ALERT_TO]):
        logger.info("Twilio not configured — skipping SMS")
        return False
    try:
        from twilio.rest import Client
        msg = Client(config.TWILIO_SID, config.TWILIO_TOKEN).messages.create(
            body=message, from_=config.TWILIO_FROM, to=config.ALERT_TO)
        logger.info(f"SMS sent: {msg.sid}")
        return True
    except Exception as e:
        logger.error(f"SMS failed: {e}")
        return False

def save_alert_frame(frame, alert_type: str):
    if not config.SAVE_ALERTS:
        return None
    ts    = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = config.ALERT_CLIPS_DIR / f"{alert_type}_{ts}.jpg"
    cv2.imwrite(str(fname), frame)
    logger.info(f"Alert frame saved: {fname}")
    return str(fname)

def log_alert(alert_type: str, details: dict, image_path=None):
    log_file = config.ALERT_CLIPS_DIR / "alert_log.json"
    entry = {"timestamp": datetime.now().isoformat(),
             "type": alert_type, "details": details, "image": image_path}
    existing = []
    if log_file.exists():
        try:
            existing = json.loads(log_file.read_text())
        except Exception:
            existing = []
    existing.append(entry)
    log_file.write_text(json.dumps(existing, indent=2))

def handle_alert(frame, alert_type: str, results: dict) -> bool:
    if not _cooldown_ok(alert_type):
        return False
    _mark_alerted(alert_type)

    ts      = datetime.now().strftime("%d-%b-%Y %H:%M:%S")
    loc_msg = f"[Camera 1] {ts}"

    messages = {
        "weapon":  f"🔫 WEAPON DETECTED!\n{loc_msg}\nImmediate attention required.",
        "fire":    f"🔥 FIRE/SMOKE DETECTED!\n{loc_msg}\nCheck area immediately.",
        "robbery": f"🚨 SUSPICIOUS ACTIVITY!\n{loc_msg}\nPossible robbery/anomaly detected.",
        "mask":    f"😷 MASK WORN ALERT!\n{loc_msg}\nSuspicious person wearing face mask detected.",
    }
    alert_text = messages.get(alert_type, f"⚠️ ALERT: {alert_type}\n{loc_msg}")

    # Save snapshot first (shared by all channels)
    image_path = save_alert_frame(frame, alert_type)

    # ── Channel 1: Telegram (primary, free) ──────────────────────────────────
    try:
        from utils.telegram import send_alert as telegram_alert
        telegram_alert(alert_type, alert_text, image_path)
    except Exception as e:
        logger.error(f"Telegram alert failed: {e}")

    # ── Channel 2: SMS via Twilio (optional) ──────────────────────────────────
    send_sms(alert_text)

    # ── Channel 3: Email via Gmail (optional) ─────────────────────────────────
    try:
        from utils.notification import send_email_alert
        send_email_alert(alert_type, alert_text, image_path)
    except Exception:
        pass

    log_alert(alert_type, results, image_path)
    logger.warning(f"ALERT TRIGGERED: {alert_type.upper()} @ {ts}")
    return True

def get_alert_history(limit: int = 50) -> list:
    log_file = config.ALERT_CLIPS_DIR / "alert_log.json"
    if not log_file.exists():
        return []
    try:
        data = json.loads(log_file.read_text())
        return data[-limit:][::-1]
    except Exception:
        return []
