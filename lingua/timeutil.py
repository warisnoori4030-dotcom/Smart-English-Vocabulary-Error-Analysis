"""Time helpers.

All timestamps are stored in UTC:
  * words.next_review / last_reviewed  -> Unix seconds (INTEGER)
  * created_at / started_at / ...       -> 'YYYY-MM-DD HH:MM:SS' UTC text

The clock can be replaced in tests via app.config["CLOCK"] (a zero-arg callable
returning Unix seconds). Day boundaries ("today", streaks, charts) use the
client's UTC offset, sent by the frontend in the X-TZ-Offset header (minutes
east of UTC).
"""
import time
from datetime import datetime, timezone, timedelta

from flask import current_app, has_app_context, has_request_context, request

UTC_FMT = "%Y-%m-%d %H:%M:%S"


def now_ts():
    if has_app_context():
        clock = current_app.config.get("CLOCK")
        if clock is not None:
            return int(clock())
    return int(time.time())


def utc_text(ts):
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime(UTC_FMT)


def parse_utc_text(text):
    return int(datetime.strptime(text, UTC_FMT).replace(tzinfo=timezone.utc).timestamp())


def iso_utc(text):
    """'2026-11-24 14:22:29' -> '2026-11-24T14:22:29Z' (None-safe)."""
    if not text:
        return None
    return text.replace(" ", "T") + "Z"


def server_offset_minutes():
    return int(time.localtime().tm_gmtoff // 60)


def client_offset_minutes():
    """UTC offset (minutes east) of the client, validated; falls back to server."""
    if has_request_context():
        raw = request.headers.get("X-TZ-Offset", request.args.get("tz"))
        if raw is not None:
            try:
                val = int(raw)
                if -840 <= val <= 840:
                    return val
            except (TypeError, ValueError):
                pass
    return server_offset_minutes()


def local_date(ts, offset_min):
    return (datetime.fromtimestamp(int(ts), tz=timezone.utc) + timedelta(minutes=offset_min)).date()


def day_bounds(ts, offset_min, days_back=0):
    """(start_ts, end_ts) of the client's local day containing ts, minus days_back days."""
    d = local_date(ts, offset_min) - timedelta(days=days_back)
    start_local = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
    start = int(start_local.timestamp()) - offset_min * 60
    return start, start + 86400


def sql_offset(offset_min):
    """SQLite date() modifier, e.g. '+480 minutes'."""
    return f"{offset_min:+d} minutes"
