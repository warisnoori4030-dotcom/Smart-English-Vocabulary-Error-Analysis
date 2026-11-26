"""Learning streaks: consecutive local days with at least one logged answer."""
from datetime import date, timedelta

from ..timeutil import local_date, sql_offset


def active_dates(conn, offset_min):
    rows = conn.execute(
        "SELECT DISTINCT date(created_at, ?) AS d FROM attempts ORDER BY d",
        (sql_offset(offset_min),),
    ).fetchall()
    return [date.fromisoformat(r["d"]) for r in rows if r["d"]]


def compute_streak(conn, now, offset_min):
    days = active_dates(conn, offset_min)
    day_set = set(days)
    today = local_date(now, offset_min)

    # Current streak: counts back from today, or from yesterday if nothing yet today.
    cursor = today if today in day_set else today - timedelta(days=1)
    current = 0
    while cursor in day_set:
        current += 1
        cursor -= timedelta(days=1)

    longest = run = 0
    prev = None
    for d in days:
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        longest = max(longest, run)
        prev = d

    return {
        "current": current,
        "longest": longest,
        "active_today": today in day_set,
        "active_days": len(days),
    }
