"""Stats, dashboard, analytics, activity heatmap and achievements."""
from flask import Blueprint, jsonify, request

from ..db import get_db, transaction
from ..services import analytics as an
from ..services.achievements import evaluate, list_achievements
from ..services.settings import get_settings
from ..services.stats import answer_counts, due_counts, library_counts, today_summary
from ..services.streaks import compute_streak
from ..timeutil import client_offset_minutes, iso_utc, now_ts
from .common import ApiError, arg_int, ok

bp = Blueprint("analytics", __name__)


@bp.get("/api/stats")
def stats():
    """Original flat response (total, mastered, mistakes, progress) plus extra fields."""
    conn = get_db()
    now = now_ts()
    lib = library_counts(conn)
    due = due_counts(conn, now, client_offset_minutes())
    answers = answer_counts(conn)
    return jsonify({
        "total": lib["total"],
        "mastered": lib["mastered"],
        "mistakes": lib["mistakes"],
        "progress": lib["progress"],
        "remaining": lib["remaining"],
        "new": lib["new"],
        "due_now": due["due_now"],
        "answers": answers["total"],
        "accuracy": answers["accuracy"],
    })


def recommendation(lib, due, today, goal, repeated_words):
    if lib["total"] == 0:
        return {"action": "library", "text": "Your library is empty — add your first words."}
    if due["overdue"]:
        n = due["overdue"]
        return {"action": "review", "text": f"{n} word{'s' if n != 1 else ''} overdue — start review."}
    if due["due_now"]:
        n = due["due_now"]
        return {"action": "review", "text": f"{n} word{'s' if n != 1 else ''} due for review now."}
    left = goal - today["total"]
    if left > 0 and lib["new"]:
        return {"action": "learn",
                "text": f"Learn new words — {left} more answer{'s' if left != 1 else ''} to reach today's goal."}
    if repeated_words:
        return {"action": "mistakes",
                "text": f"Practise your {repeated_words} repeatedly-missed word{'s' if repeated_words != 1 else ''}."}
    if left > 0:
        return {"action": "practice",
                "text": f"Nothing is due. Practise anyway — {left} answers to reach today's goal."}
    return {"action": "none", "text": "Daily goal reached — great work. Come back for your next review."}


@bp.get("/api/dashboard")
def dashboard():
    conn = get_db()
    now = now_ts()
    offset = client_offset_minutes()
    settings = get_settings(conn)
    lib = library_counts(conn)
    due = due_counts(conn, now, offset)
    today = today_summary(conn, now, offset)
    repeated = conn.execute(
        "SELECT COUNT(*) FROM (SELECT word_id FROM mistakes GROUP BY word_id HAVING COUNT(*) >= 2)"
    ).fetchone()[0]
    recent = []
    for r in conn.execute(
        """SELECT a.id, a.word_id, a.mode, a.user_input, a.result, a.created_at, a.mastery_before,
                  a.mastery_after, w.english, w.chinese
           FROM attempts a JOIN words w ON w.id = a.word_id
           ORDER BY a.created_at DESC, a.id DESC LIMIT 8"""
    ):
        d = dict(r)
        d["created_at_iso"] = iso_utc(d.pop("created_at"))
        recent.append(d)
    goal = settings["daily_goal"]
    return ok({
        "user_name": settings["user_name"],
        "daily_goal": goal,
        "goal_progress": min(today["total"], goal),
        "today": today,
        "library": lib,
        "accuracy": answer_counts(conn)["accuracy"],
        "answers": answer_counts(conn)["total"],
        "streak": compute_streak(conn, now, offset),
        "due": due,
        "recent": recent,
        "weekly": an.daily_series(conn, now, offset, 7),
        "repeated_mistake_words": repeated,
        "recommendation": recommendation(lib, due, today, goal, repeated),
    })


@bp.get("/api/analytics")
def analytics():
    rng = request.args.get("range", "week")
    if rng not in ("week", "month"):
        raise ApiError(400, "invalid_field", "range must be week or month.")
    return ok(an.analytics(get_db(), now_ts(), client_offset_minutes(), rng))


@bp.get("/api/activity")
def activity():
    days = arg_int("days", 91, minimum=1, maximum=366)
    return ok(an.activity(get_db(), now_ts(), client_offset_minutes(), days))


@bp.get("/api/achievements")
def achievements():
    conn = get_db()
    now = now_ts()
    offset = client_offset_minutes()
    with transaction(conn):
        newly = evaluate(conn, now, offset)
    return ok({"items": list_achievements(conn, now, offset), "newly_unlocked": newly})
