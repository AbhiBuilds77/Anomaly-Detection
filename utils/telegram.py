"""
utils/telegram.py — Telegram Bot Alert Sender
──────────────────────────────────────────────
Sends text + snapshot photo to a Telegram chat using the Bot API.

Setup (one-time, 2 minutes):
  1. Open Telegram → search @BotFather → /newbot → follow prompts
     → BotFather gives you a BOT_TOKEN like: 7123456789:AAFxxxxxxx
  2. Start a chat with your new bot (send it any message)
  3. Open in browser:
       https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates
     Find "chat":{"id": XXXXXXXXX} — that is your CHAT_ID
  4. Add to .env:
       TELEGRAM_BOT_TOKEN=7123456789:AAFxxxxxxx
       TELEGRAM_CHAT_ID=123456789

Docs: https://core.telegram.org/bots/api
"""

import os
import logging
import urllib.request
import urllib.parse
import json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

TELEGRAM_TOKEN   = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID",   "")

BASE_URL = "https://api.telegram.org/bot"


def _is_configured() -> bool:
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        logger.info("Telegram not configured — skipping")
        return False
    return True


def send_telegram_message(text: str) -> bool:
    """Send a plain text message to the configured chat."""
    if not _is_configured():
        return False
    try:
        url    = f"{BASE_URL}{TELEGRAM_TOKEN}/sendMessage"
        data   = urllib.parse.urlencode({
            "chat_id":    TELEGRAM_CHAT_ID,
            "text":       text,
            "parse_mode": "HTML",
        }).encode("utf-8")
        req    = urllib.request.Request(url, data=data, method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read())
            if result.get("ok"):
                logger.info("Telegram message sent")
                return True
            logger.error(f"Telegram API error: {result}")
            return False
    except Exception as e:
        logger.error(f"Telegram message failed: {e}")
        return False


def send_telegram_photo(image_path: str, caption: str = "") -> bool:
    """Send a photo with caption to the configured chat."""
    if not _is_configured():
        return False
    path = Path(image_path)
    if not path.exists():
        logger.warning(f"Telegram photo: file not found: {image_path}")
        return send_telegram_message(caption)   # fall back to text-only

    try:
        import urllib.request
        # Build multipart/form-data manually (no requests lib needed)
        boundary = "----SurveillanceBoundary"
        body     = b""

        # chat_id field
        body += f"--{boundary}\r\n".encode()
        body += b'Content-Disposition: form-data; name="chat_id"\r\n\r\n'
        body += f"{TELEGRAM_CHAT_ID}\r\n".encode()

        # caption field
        if caption:
            body += f"--{boundary}\r\n".encode()
            body += b'Content-Disposition: form-data; name="caption"\r\n'
            body += b'Content-Type: text/plain; charset=utf-8\r\n\r\n'
            body += caption.encode("utf-8") + b"\r\n"

            body += f"--{boundary}\r\n".encode()
            body += b'Content-Disposition: form-data; name="parse_mode"\r\n\r\n'
            body += b"HTML\r\n"

        # photo file field
        body += f"--{boundary}\r\n".encode()
        body += f'Content-Disposition: form-data; name="photo"; filename="{path.name}"\r\n'.encode()
        body += b"Content-Type: image/jpeg\r\n\r\n"
        body += path.read_bytes() + b"\r\n"
        body += f"--{boundary}--\r\n".encode()

        url = f"{BASE_URL}{TELEGRAM_TOKEN}/sendPhoto"
        req = urllib.request.Request(
            url, data=body, method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read())
            if result.get("ok"):
                logger.info("Telegram photo sent")
                return True
            logger.error(f"Telegram photo API error: {result}")
            return False
    except Exception as e:
        logger.error(f"Telegram photo failed: {e}")
        # Fallback: send text only
        return send_telegram_message(caption)


def send_alert(alert_type: str, message: str, image_path: str | None = None) -> bool:
    """
    Main entry point called by alert_manager.
    Sends photo + caption if snapshot exists, else plain text.
    """
    icons = {
        "weapon":  "🔫",
        "fire":    "🔥",
        "robbery": "🚨",
        "mask":    "😷",
    }
    icon    = icons.get(alert_type, "⚠️")
    caption = f"{icon} <b>SURVEILLANCE ALERT</b>\n{message}"

    if image_path and Path(image_path).exists():
        return send_telegram_photo(image_path, caption)
    else:
        return send_telegram_message(caption)
