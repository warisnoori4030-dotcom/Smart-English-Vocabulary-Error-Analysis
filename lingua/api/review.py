"""Smart review: due words and counters."""
from flask import Blueprint

from ..db import get_db
from ..services.stats import due_counts, serialize_word
from ..timeutil import client_offset_minutes, now_ts
from .common import arg_int, ok

bp = Blueprint("review", __name__)


@bp.get("/api/review/due")
def review_due():
    conn = get_db()
    now = now_ts()
    limit = arg_int("limit", 100, minimum=1, maximum=500)
    rows = conn.execute(
        "SELECT * FROM words WHERE review_count > 0 AND next_review <= ? "
        "ORDER BY next_review ASC, mastery_level ASC, id ASC LIMIT ?",
        (now, limit),
    ).fetchall()
    items = []
    for r in rows:
        w = serialize_word(r, now)
        w["overdue_seconds"] = now - r["next_review"]
        items.append(w)
    return ok({"items": items, "counts": due_counts(conn, now, client_offset_minutes())})
