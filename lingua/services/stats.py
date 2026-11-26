"""Core counts shared by /api/stats, /api/dashboard and /api/review/due."""
from ..checking import parse_alternatives
from ..scheduling import MASTERED_LEVEL, word_status
from ..timeutil import day_bounds, iso_utc, utc_text


def serialize_word(row, now=None):
    w = dict(row)
    w["alternatives"] = parse_alternatives(w.get("alternatives"))
    w["is_starred"] = bool(w.get("is_starred"))
    w["created_at_iso"] = iso_utc(w.get("created_at"))
    w["updated_at_iso"] = iso_utc(w.get("updated_at"))
    if now is not None:
        w["status"] = word_status(row, now)
    w["mastered"] = (w.get("mastery_level") or 0) >= MASTERED_LEVEL
    return w


def scalar(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()[0]


def ratio_pct(part, whole):
    return round(part / whole * 100, 1) if whole else None


def library_counts(conn):
    total = scalar(conn, "SELECT COUNT(*) FROM words")
    mastered = scalar(conn, "SELECT COUNT(*) FROM words WHERE mastery_level >= ?", (MASTERED_LEVEL,))
    new = scalar(conn, "SELECT COUNT(*) FROM words WHERE review_count = 0")
    return {
        "total": total,
        "mastered": mastered,
        "remaining": total - mastered,
        "new": new,
        "learning": total - mastered - new if total - mastered - new > 0 else 0,
        "starred": scalar(conn, "SELECT COUNT(*) FROM words WHERE is_starred = 1"),
        "mistakes": scalar(conn, "SELECT COUNT(*) FROM mistakes"),
        "progress": ratio_pct(mastered, total) or 0,
    }


def answer_counts(conn, start_ts=None, end_ts=None, kind=None):
    where, params = ["1 = 1"], []
    if start_ts is not None:
        where.append("created_at >= ?")
        params.append(utc_text(start_ts))
    if end_ts is not None:
        where.append("created_at < ?")
        params.append(utc_text(end_ts))
    if kind:
        where.append("question_kind = ?")
        params.append(kind)
    row = conn.execute(
        f"""SELECT COUNT(*) total,
                   COALESCE(SUM(result = 'correct'), 0) correct,
                   COUNT(DISTINCT word_id) words
            FROM attempts WHERE {' AND '.join(where)}""",
        params,
    ).fetchone()
    total, correct = row["total"], row["correct"]
    return {
        "total": total,
        "correct": correct,
        "incorrect": total - correct,
        "words": row["words"],
        "accuracy": ratio_pct(correct, total),
    }


def due_counts(conn, now, offset_min):
    start, end = day_bounds(now, offset_min)
    row = conn.execute(
        """SELECT COALESCE(SUM(next_review <= :now), 0) due_now,
                  COALESCE(SUM(next_review < :start), 0) overdue,
                  COALESCE(SUM(next_review < :end), 0) due_today,
                  MIN(CASE WHEN next_review > :now THEN next_review END) next_due_at
           FROM words WHERE review_count > 0""",
        {"now": now, "start": start, "end": end},
    ).fetchone()
    today_reviews = answer_counts(conn, start, end, kind="review")
    all_reviews = answer_counts(conn, kind="review")
    return {
        "due_now": row["due_now"],
        "overdue": row["overdue"],
        "due_today": row["due_today"],
        "next_due_at": row["next_due_at"],
        "completed_today": today_reviews["words"],
        "review_answers_today": today_reviews["total"],
        "review_accuracy_today": today_reviews["accuracy"],
        "review_accuracy": all_reviews["accuracy"],
    }


def today_summary(conn, now, offset_min):
    start, end = day_bounds(now, offset_min)
    counts = answer_counts(conn, start, end)
    newly_mastered = scalar(
        conn,
        """SELECT COUNT(DISTINCT word_id) FROM attempts
           WHERE created_at >= ? AND created_at < ? AND mastery_before < ? AND mastery_after >= ?""",
        (utc_text(start), utc_text(end), MASTERED_LEVEL, MASTERED_LEVEL),
    )
    new_learned = scalar(
        conn,
        "SELECT COUNT(DISTINCT word_id) FROM attempts WHERE created_at >= ? AND created_at < ? AND question_kind = 'new'",
        (utc_text(start), utc_text(end)),
    )
    counts.update({"newly_mastered": newly_mastered, "new_words": new_learned})
    return counts
