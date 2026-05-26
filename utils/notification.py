"""
utils/notification.py — Email alert via Gmail SMTP.
Use this as a free alternative/backup to Twilio SMS.

Setup:
  1. Enable 2FA on your Gmail account
  2. Create an App Password: Google Account → Security → App Passwords
  3. Add to .env:
       GMAIL_USER=yourname@gmail.com
       GMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx
       ALERT_EMAIL_TO=recipient@example.com
"""

import smtplib
import logging
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

GMAIL_USER     = os.getenv("GMAIL_USER", "")
GMAIL_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
EMAIL_TO       = os.getenv("ALERT_EMAIL_TO", "")


def send_email_alert(alert_type: str, message: str,
                     image_path: str | None = None) -> bool:
    """
    Send an email alert with optional snapshot attachment.
    Returns True on success.
    """
    if not all([GMAIL_USER, GMAIL_PASSWORD, EMAIL_TO]):
        logger.info("Email not configured — skipping")
        return False

    icons = {"weapon": "🔫", "fire": "🔥", "robbery": "🚨"}
    icon  = icons.get(alert_type, "⚠")

    try:
        msg = MIMEMultipart()
        msg["From"]    = GMAIL_USER
        msg["To"]      = EMAIL_TO
        msg["Subject"] = f"{icon} SURVEILLANCE ALERT: {alert_type.upper()} DETECTED"

        html_body = f"""
        <html><body style="font-family:Arial,sans-serif;background:#0a0a0a;color:#e0e0e0;padding:20px">
          <div style="max-width:500px;margin:0 auto;background:#1a1a2e;border:2px solid #ff2244;border-radius:8px;padding:20px">
            <h2 style="color:#ff2244">{icon} {alert_type.upper()} DETECTED</h2>
            <p style="color:#c0c0c0;font-size:14px">{message}</p>
            {"<p><strong>📸 Snapshot attached</strong></p>" if image_path else ""}
            <hr style="border-color:#333">
            <p style="font-size:11px;color:#666">SecureSight AI Surveillance System</p>
          </div>
        </body></html>
        """
        msg.attach(MIMEText(html_body, "html"))

        # Attach snapshot if available
        if image_path and Path(image_path).exists():
            with open(image_path, "rb") as f:
                img = MIMEImage(f.read(), name=Path(image_path).name)
                msg.attach(img)

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_USER, GMAIL_PASSWORD)
            server.sendmail(GMAIL_USER, EMAIL_TO, msg.as_string())

        logger.info(f"Email alert sent to {EMAIL_TO}")
        return True

    except Exception as e:
        logger.error(f"Email failed: {e}")
        return False
