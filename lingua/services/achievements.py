"""Achievements, evaluated from real data after each answer / session."""
from ..scheduling import MASTERED_LEVEL
from ..timeutil import iso_utc, utc_text
from .streaks import compute_streak


def _mastered(conn, **_):
    return conn.execute("SELECT COUNT(*) FROM words WHERE mastery_level >= ?", (MASTERED_LEVEL,)).fetchone()[0]


def _learned(conn, **_):
    return conn.execute("SELECT COUNT(*) FROM words WHERE mastery_level >= 1").fetchone()[0]


def _perfect_sessions(conn, **_):
    return conn.execute(
        "SELECT COUNT(*) FROM sessions WHERE ended_at IS NOT NULL AND total >= 5 AND correct = total"
    ).fetchone()[0]


def _longest_streak(conn, now, offset, **_):
    s = compute_streak(conn, now, offset)
    return max(s["longest"], s["current"])


def _recovered(conn, **_):
    """Distinct words answered correctly after an earlier incorrect answer."""
    return conn.execute(
        """SELECT COUNT(DISTINCT c.word_id) FROM attempts c
           WHERE c.result = 'correct' AND EXISTS (
               SELECT 1 FROM attempts i
               WHERE i.word_id = c.word_id AND i.result != 'correct'
                 AND (i.created_at < c.created_at OR (i.created_at = c.created_at AND i.id < c.id)))"""
    ).fetchone()[0]


ACHIEVEMENTS = [
    {"code": "first_word", "title": "First Word Learned", "icon": "bi-flag",
     "description": "Raise any word to mastery level 1.", "target": 1, "metric": _learned},
    {"code": "mastered_10", "title": "10 Words Mastered", "icon": "bi-award",
     "description": "Reach mastery level 5 on 10 words.", "target": 10, "metric": _mastered},
    {"code": "mastered_50", "title": "50 Words Mastered", "icon": "bi-trophy",
     "description": "Reach mastery level 5 on 50 words.", "target": 50, "metric": _mastered},
    {"code": "mastered_100", "title": "100 Words Mastered", "icon": "bi-gem",
     "description": "Reach mastery level 5 on 100 words.", "target": 100, "metric": _mastered},
    {"code": "perfect_session", "title": "First Perfect Session", "icon": "bi-stars",
     "description": "Finish a session of at least 5 questions with 100% accuracy.", "target": 1,
     "metric": _perfect_sessions},
    {"code": "streak_7", "title": "7-Day Streak", "icon": "bi-fire",
     "description": "Practise on 7 consecutive days.", "target": 7, "metric": _longest_streak},
    {"code": "streak_30", "title": "30-Day Streak", "icon": "bi-calendar2-check",
     "description": "Practise on 30 consecutive days.", "target": 30, "metric": _longest_streak},
    {"code": "error_recovery", "title": "Error Recovery Champion", "icon": "bi-arrow-repeat",
     "description": "Answer 10 previously-missed words correctly later.", "target": 10, "metric": _recovered},
]
BY_CODE = {a["code"]: a for a in ACHIEVEMENTS}


def evaluate(conn, now, offset):
    """Unlock anything newly earned. Returns list of newly unlocked achievement dicts.

    Must be called inside a write transaction (or autocommit)."""
    unlocked = {r["code"] for r in conn.execute("SELECT code FROM achievements")}
    cache, newly = {}, []
    for a in ACHIEVEMENTS:
        if a["code"] in unlocked:
            continue
        fn = a["metric"]
        if fn not in cache:
            cache[fn] = fn(conn, now=now, offset=offset)
        if cache[fn] >= a["target"]:
            conn.execute(
                "INSERT OR IGNORE INTO achievements (code, unlocked_at) VALUES (?, ?)",
                (a["code"], utc_text(now)),
            )
            newly.append({"code": a["code"], "title": a["title"], "icon": a["icon"],
                          "description": a["description"]})
    return newly


def list_achievements(conn, now, offset):
    unlocked = {r["code"]: r["unlocked_at"] for r in conn.execute("SELECT * FROM achievements")}
    cache, out = {}, []
    for a in ACHIEVEMENTS:
        fn = a["metric"]
        if fn not in cache:
            cache[fn] = fn(conn, now=now, offset=offset)
        value = cache[fn]
        out.append({
            "code": a["code"], "title": a["title"], "icon": a["icon"], "description": a["description"],
            "target": a["target"], "progress": min(value, a["target"]), "value": value,
            "unlocked": a["code"] in unlocked,
            "unlocked_at": iso_utc(unlocked.get(a["code"])),
        })
    return out
