"""
utils/settings_manager.py — Thread-safe runtime settings.
"""

import threading
import logging
import config

logger = logging.getLogger(__name__)

_lock = threading.Lock()

_settings: dict = {
    "weapon_conf":    config.WEAPON_CONF,
    "fire_conf":      config.FIRE_CONF,
    "robbery_conf":   config.ROBBERY_CONF,
    "mask_conf":      config.MASK_CONF,

    "weapon_enabled":  True,
    "fire_enabled":    True,
    "anomaly_enabled": True,
    "mask_enabled":    True,

    # "all" | "weapon" | "fire" | "anomaly" | "mask"
    "detection_mode": "all",

    "alert_cooldown": config.ALERT_COOLDOWN,  # 60 seconds default
    "auto_record":    True,
    "sms_enabled":    True,
}


def get(key: str, default=None):
    with _lock:
        return _settings.get(key, default)


def set(key: str, value) -> bool:
    with _lock:
        old = _settings.get(key, "<new>")
        _settings[key] = value
        logger.info(f"Setting: {key} = {value}  (was {old})")
        return True


def get_all() -> dict:
    with _lock:
        return dict(_settings)


def update_many(updates: dict) -> dict:
    return {k: set(k, v) for k, v in updates.items()}
