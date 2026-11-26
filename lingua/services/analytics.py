"""Analytics built only from rows in the database (no estimates)."""
from datetime import timedelta

from ..scheduling import MASTERED_LEVEL
from ..timeutil import day_bounds, iso_utc, local_date, sql_offset, utc_text
from .stats import answer_counts, due_counts, library_counts, ratio_pct


def daily_series(conn, now, offset, days):
    """Per local day for the last `days` days (oldest first)."""
    start, _ = day_bounds(now, offset, days_back=days - 1)
    rows = conn.execute(
        """SELECT date(created_at, :off) d,
                  COUNT(*) total,
                  COALESCE(SUM(result = 'correct'), 0) correct,
                  COALESCE(SUM(mastery_before < :m AND mastery_after >= :m), 0) mastered
           FROM attempts WHERE created_at >= :start
           GROUP BY d""",
        {"off": sql_offset(offset), "start": utc_text(start), "m": MASTERED_LEVEL},
    ).fetchall()
    by_day = {r["d"]: r for r in rows}
    today = local_date(now, offset)
    out = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        r = by_day.get(d)
        total = r["total"] if r else 0
        correct = r["correct"] if r else 0
        out.append({
            "date": d, "total": total, "correct": correct, "incorrect": total - correct,
            "accuracy": ratio_pct(correct, total), "newly_mastered": r["mastered"] if r else 0,
        })
    return out


def activity(conn, now, offset, days):
    series = daily_series(conn, now, offset, days)
    return [{"date": s["date"], "count": s["total"], "correct": s["correct"]} for s in series]


def mastery_distribution(conn):
    rows = conn.execute("SELECT mastery_level lvl, COUNT(*) c FROM words GROUP BY lvl").fetchall()
    counts = {r["lvl"]: r["c"] for r in rows}
    return [{"level": lvl, "count": counts.get(lvl, 0)} for lvl in range(0, 11)]


def difficult_words(conn, limit=8, start_text=None):
    where = "AND a.created_at >= :start" if start_text else ""
    rows = conn.execute(
        f"""SELECT w.id, w.english, w.chinese, w.mastery_level,
                   COUNT(*) attempts,
                   SUM(a.result != 'correct') incorrect,
                   SUM(a.result = 'correct') correct
            FROM attempts a JOIN words w ON w.id = a.word_id
            WHERE 1 = 1 {where}
            GROUP BY w.id HAVING incorrect > 0
            ORDER BY incorrect DESC, (CAST(correct AS REAL) / attempts) ASC, w.english
            LIMIT :limit""",
        {"start": start_text, "limit": limit},
    ).fetchall()
    return [dict(r, accuracy=ratio_pct(r["correct"], r["attempts"])) for r in rows]


def improved_words(conn, start_text, limit=8):
    rows = conn.execute(
        """SELECT w.id, w.english, w.chinese, w.mastery_level,
                  SUM(a.mastery_after - a.mastery_before) gain, COUNT(*) attempts
           FROM attempts a JOIN words w ON w.id = a.word_id
           WHERE a.created_at >= ? AND a.mastery_before IS NOT NULL AND a.mastery_after IS NOT NULL
           GROUP BY w.id HAVING gain > 0
           ORDER BY gain DESC, w.english LIMIT ?""",
        (start_text, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def analytics(conn, now, offset, rng):
    days = 7 if rng == "week" else 30
    start, _ = day_bounds(now, offset, days_back=days - 1)
    start_text = utc_text(start)
    lib = library_counts(conn)
    all_time = answer_counts(conn)
    in_range = answer_counts(conn, start)
    reviews = answer_counts(conn, start, kind="review")
    due = due_counts(conn, now, offset)
    completion_denominator = reviews["words"] + due["due_now"]
    return {
        "range": rng,
        "days": days,
        "library": lib,
        "mastery_pct": lib["progress"],
        "all_time": all_time,
        "in_range": in_range,
        "series": daily_series(conn, now, offset, days),
        "distribution": mastery_distribution(conn),
        "difficult_words": difficult_words(conn),
        "improved_words": improved_words(conn, start_text),
        "review_completion": {
            "reviewed_words": reviews["words"],
            "review_answers": reviews["total"],
            "review_accuracy": reviews["accuracy"],
            "due_now": due["due_now"],
            "pct": ratio_pct(reviews["words"], completion_denominator),
        },
        "enough_data": all_time["total"] > 0,
    }


# --------------------------------------------------------------------------- mistakes
def mistake_rows(conn, error_type=None, repeated=False, word_id=None, limit=None):
    where, params = ["1 = 1"], []
    if error_type:
        where.append("m.error_type = ?")
        params.append(error_type)
    if word_id is not None:
        where.append("m.word_id = ?")
        params.append(word_id)
    if repeated:
        where.append("m.word_id IN (SELECT word_id FROM mistakes GROUP BY word_id HAVING COUNT(*) >= 2)")
    sql = f"""SELECT m.*, w.chinese, w.english, w.definition,
                     (SELECT COUNT(*) FROM mistakes m2 WHERE m2.word_id = m.word_id) AS word_mistake_count
              FROM mistakes m JOIN words w ON m.word_id = w.id
              WHERE {' AND '.join(where)}
              ORDER BY m.created_at DESC, m.id DESC"""
    if limit:
        sql += " LIMIT ?"
        params.append(int(limit))
    out = []
    for r in conn.execute(sql, params):
        d = dict(r)
        d["created_at_iso"] = iso_utc(d["created_at"])
        d["similarity"] = round(d["similarity"], 3) if d["similarity"] is not None else None
        out.append(d)
    return out


TYPE_LABELS = {
    "spelling_error": "spelling",
    "similar_word_confusion": "confusion",
    "wrong_meaning": "wrong meaning",
}


def mistakes_summary(conn, now, offset):
    by_type = {t: 0 for t in TYPE_LABELS}
    for r in conn.execute("SELECT error_type, COUNT(*) c FROM mistakes GROUP BY error_type"):
        by_type[r["error_type"]] = r["c"]
    total = sum(by_type.values())

    most_missed = [dict(r) for r in conn.execute(
        """SELECT w.id, w.english, w.chinese, w.definition, w.mastery_level, COUNT(*) count,
                  MAX(m.created_at) last_at
           FROM mistakes m JOIN words w ON w.id = m.word_id
           GROUP BY w.id ORDER BY count DESC, last_at DESC LIMIT 10"""
    )]
    for r in most_missed:
        r["last_at_iso"] = iso_utc(r.pop("last_at"))

    repeated = [r for r in most_missed if r["count"] >= 2]
    repeated_word_count = conn.execute(
        "SELECT COUNT(*) FROM (SELECT word_id FROM mistakes GROUP BY word_id HAVING COUNT(*) >= 2)"
    ).fetchone()[0]

    # Trend: last 30 local days, per type.
    start, _ = day_bounds(now, offset, days_back=29)
    rows = conn.execute(
        """SELECT date(created_at, ?) d, error_type, COUNT(*) c FROM mistakes
           WHERE created_at >= ? GROUP BY d, error_type""",
        (sql_offset(offset), utc_text(start)),
    ).fetchall()
    trend_map = {}
    for r in rows:
        trend_map.setdefault(r["d"], {})[r["error_type"]] = r["c"]
    today = local_date(now, offset)
    trend = []
    for i in range(29, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        entry = {"date": d}
        for t in TYPE_LABELS:
            entry[t] = trend_map.get(d, {}).get(t, 0)
        trend.append(entry)

    return {
        "total": total,
        "by_type": by_type,
        "most_missed": most_missed,
        "repeated": repeated,
        "repeated_word_count": repeated_word_count,
        "trend": trend,
        "recommendations": recommendations(conn, by_type, total),
    }


def recommendations(conn, by_type, total):
    """Advice derived from repeated-error data only. Empty when there is no basis."""
    recs = []
    rows = conn.execute(
        """SELECT w.id, w.english, w.chinese, w.definition, m.error_type, COUNT(*) c,
                  GROUP_CONCAT(m.user_input, '|') inputs
           FROM mistakes m JOIN words w ON w.id = m.word_id
           WHERE m.word_id IN (SELECT word_id FROM mistakes GROUP BY word_id HAVING COUNT(*) >= 2)
           GROUP BY w.id, m.error_type ORDER BY c DESC, w.english LIMIT 6"""
    ).fetchall()
    for r in rows:
        inputs = []
        for x in (r["inputs"] or "").split("|"):
            if x and x not in inputs:
                inputs.append(x)
        sample = ", ".join(f"“{x}”" for x in inputs[:3])
        if r["error_type"] == "spelling_error":
            text = (f"You misspelled “{r['english']}” {r['c']} times ({sample}). "
                    f"Type it out slowly a few times, focusing on the letters you changed.")
        elif r["error_type"] == "similar_word_confusion":
            text = (f"You confused “{r['english']}” ({r['chinese']}) with similar words {r['c']} times ({sample}). "
                    f"Compare the words side by side and note what makes each one different.")
        else:
            text = (f"You gave the wrong meaning for “{r['english']}” {r['c']} times ({sample}). "
                    f"Re-read its definition — “{r['definition']}” — and use it in your own sentence.")
        recs.append({"word_id": r["id"], "english": r["english"], "error_type": r["error_type"],
                     "count": r["c"], "text": text})

    if total >= 5:
        top_type, top_count = max(by_type.items(), key=lambda kv: kv[1])
        share = round(top_count / total * 100)
        if share >= 50:
            advice = {
                "spelling_error": "Most of your mistakes are spelling slips — you know the words, so slow down and check each letter before submitting.",
                "similar_word_confusion": "Most of your mistakes are confusions between similar words — practise those pairs together in the Library.",
                "wrong_meaning": "Most of your mistakes are wrong meanings — spend time on definitions and example sentences before testing yourself.",
            }[top_type]
            recs.append({"word_id": None, "english": None, "error_type": top_type, "count": top_count,
                         "text": f"{share}% of your {total} mistakes are {TYPE_LABELS[top_type]} errors. {advice}"})
    return recs
