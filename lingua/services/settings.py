"""User settings stored as key/value rows with typed defaults and validation."""
import json

from ..checking import MODES

DEFAULTS = {
    "user_name": "",
    "daily_goal": 20,
    "default_mode": "en_to_zh",
    "theme": "system",
    "notifications": True,          # in-app reminder toasts
    "browser_notifications": False,  # only used if the browser granted permission
    "show_similarity": True,
    "auto_pronounce": False,
}

DAILY_GOALS = (10, 20, 30, 50)
THEMES = ("light", "dark", "system")


class SettingsError(ValueError):
    pass


def _validate(key, value):
    if key not in DEFAULTS:
        raise SettingsError(f"Unknown setting: {key}")
    if key == "user_name":
        if not isinstance(value, str):
            raise SettingsError("user_name must be a string")
        value = " ".join(value.split())
        if len(value) > 40:
            raise SettingsError("user_name must be at most 40 characters")
        return value
    if key == "daily_goal":
        if isinstance(value, bool) or not isinstance(value, int) or value not in DAILY_GOALS:
            raise SettingsError("daily_goal must be one of 10, 20, 30, 50")
        return value
    if key == "default_mode":
        if value not in MODES:
            raise SettingsError("default_mode must be en_to_zh or zh_to_en")
        return value
    if key == "theme":
        if value not in THEMES:
            raise SettingsError("theme must be light, dark or system")
        return value
    if not isinstance(value, bool):
        raise SettingsError(f"{key} must be true or false")
    return value


def get_settings(conn):
    out = dict(DEFAULTS)
    for row in conn.execute("SELECT key, value FROM settings"):
        if row["key"] in DEFAULTS:
            try:
                out[row["key"]] = json.loads(row["value"])
            except ValueError:
                pass
    return out


def update_settings(conn, changes):
    if not isinstance(changes, dict) or not changes:
        raise SettingsError("Body must be a non-empty object of settings")
    clean = {k: _validate(k, v) for k, v in changes.items()}
    for k, v in clean.items():
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (k, json.dumps(v, ensure_ascii=False)),
        )
    return get_settings(conn)
