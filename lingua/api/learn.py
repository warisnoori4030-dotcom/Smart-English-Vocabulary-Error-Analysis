"""Answer checking (single-use question tokens) and learning sessions."""
import logging

from flask import Blueprint, jsonify

from ..checking import CORRECT, check_answer
from ..db import get_db, transaction
from ..scheduling import MASTERED_LEVEL, schedule
from ..services.achievements import evaluate
from ..timeutil import client_offset_minutes, iso_utc, now_ts, parse_utc_text, utc_text
from .common import ApiError, json_body, ok, require_int, validate_mode

bp = Blueprint("learn", __name__)
log = logging.getLogger("lingua.learn")

SESSION_KINDS = ("learn", "review", "practice", "mistakes")


@bp.post("/api/check")
def check():
    body = json_body()
    if body.get("word_id") is None:
        raise ApiError(400, "missing_field", "word_id is required.")
    word_id = require_int(body["word_id"], "word_id", minimum=1)
    user_input = body.get("user_input")
    if not isinstance(user_input, str) or not user_input.strip():
        raise ApiError(400, "missing_field", "user_input is required.")
    user_input = user_input.strip()
    if len(user_input) > 100:
        raise ApiError(400, "invalid_field", "user_input must be at most 100 characters.")
    mode = validate_mode(body.get("mode", "en_to_zh"))
    token = body.get("question_token")
    if not isinstance(token, str) or not token:
        raise ApiError(400, "missing_field",
                       "question_token is required (get one from GET /api/words/next).")

    conn = get_db()
    now = now_ts()
    now_text = utc_text(now)
    offset = client_offset_minutes()
    with transaction(conn):
        q = conn.execute("SELECT * FROM questions WHERE token = ?", (token,)).fetchone()
        if q is None:
            raise ApiError(400, "invalid_question_token", "Unknown or expired question. Load a new word.")
        if q["word_id"] != word_id or q["mode"] != mode:
            raise ApiError(400, "question_mismatch", "This answer does not match the question that was asked.")
        if q["answered_at"] is not None:
            raise ApiError(409, "already_answered", "This question was already answered. Load the next word.")
        word = conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
        if word is None:
            raise ApiError(404, "word_not_found", "Word not found.")
        library = conn.execute("SELECT id, english, chinese, definition, alternatives FROM words").fetchall()
        res = check_answer(word, user_input, mode, library)

        practice = q["kind"] == "practice"
        before = word["mastery_level"]
        after, next_review = schedule(res["result"], before, now, word["next_review"], practice)
        conn.execute(
            "UPDATE words SET mastery_level = ?, review_count = review_count + 1, next_review = ?, "
            "last_reviewed = ? WHERE id = ?",
            (after, next_review, now, word_id),
        )

        session_id = q["session_id"]
        if session_id is None and body.get("session_id") is not None:
            session_id = require_int(body["session_id"], "session_id", minimum=1)
        if session_id is not None:
            sess = conn.execute("SELECT ended_at FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if sess is None or sess["ended_at"]:
                session_id = None

        correct_answer = word["english"] if mode == "zh_to_en" else word["chinese"]
        cur = conn.execute(
            """INSERT INTO attempts (word_id, session_id, mode, user_input, correct_answer, result, similarity,
                                     mastery_before, mastery_after, question_kind, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (word_id, session_id, mode, user_input, correct_answer, res["result"], res["similarity_raw"],
             before, after, q["kind"], now_text),
        )
        attempt_id = cur.lastrowid
        if res["result"] != CORRECT:
            conn.execute(
                """INSERT INTO mistakes (word_id, user_input, correct_word, error_type, similarity, created_at,
                                         mode, attempt_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (word_id, user_input, correct_answer, res["result"], res["similarity_raw"], now_text, mode,
                 attempt_id),
            )
        conn.execute("UPDATE questions SET answered_at = ?, attempt_id = ? WHERE token = ?",
                     (now, attempt_id, token))
        if session_id is not None:
            conn.execute(
                "UPDATE sessions SET total = total + 1, correct = correct + ? WHERE id = ?",
                (1 if res["result"] == CORRECT else 0, session_id),
            )
        unlocked = evaluate(conn, now, offset)

    res.pop("similarity_raw")
    res.update({
        "word_id": word_id,
        "mode": mode,
        "attempt_id": attempt_id,
        "session_id": session_id,
        "practice": practice,
        "mastery_before": before,
        "mastery_after": after,
        "newly_mastered": before < MASTERED_LEVEL <= after,
        "next_review": next_review,
        "achievements_unlocked": unlocked,
    })
    return jsonify(res)


# --------------------------------------------------------------------------- sessions
def _session_or_404(conn, session_id):
    row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        raise ApiError(404, "session_not_found", "Session not found.")
    return row


def session_summary(conn, row):
    sid = row["id"]
    improved = conn.execute(
        """SELECT COUNT(*) FROM (SELECT word_id FROM attempts WHERE session_id = ?
                                 GROUP BY word_id HAVING SUM(mastery_after - mastery_before) > 0)""",
        (sid,),
    ).fetchone()[0]
    mastered = [dict(r) for r in conn.execute(
        """SELECT DISTINCT w.id, w.english, w.chinese FROM attempts a JOIN words w ON w.id = a.word_id
           WHERE a.session_id = ? AND a.mastery_before < ? AND a.mastery_after >= ?""",
        (sid, MASTERED_LEVEL, MASTERED_LEVEL),
    )]
    end = row["ended_at"]
    spent = (parse_utc_text(end) - parse_utc_text(row["started_at"])) if end else None
    total, correct = row["total"], row["correct"]
    return {
        "id": sid, "kind": row["kind"], "mode": row["mode"],
        "started_at": iso_utc(row["started_at"]), "ended_at": iso_utc(end),
        "answered": total, "correct": correct, "incorrect": total - correct,
        "accuracy": round(correct / total * 100, 1) if total else None,
        "words_improved": improved, "newly_mastered": mastered,
        "time_spent_seconds": spent,
    }


@bp.post("/api/sessions")
def start_session():
    body = json_body()
    kind = body.get("kind", "learn")
    if kind not in SESSION_KINDS:
        raise ApiError(400, "invalid_kind", "kind must be learn, review, practice or mistakes.")
    mode = validate_mode(body.get("mode", "en_to_zh"))
    conn = get_db()
    with transaction(conn):
        cur = conn.execute("INSERT INTO sessions (kind, mode, started_at) VALUES (?, ?, ?)",
                           (kind, mode, utc_text(now_ts())))
    return ok(session_summary(conn, _session_or_404(conn, cur.lastrowid)), 201)


@bp.post("/api/sessions/<int:session_id>/finish")
def finish_session(session_id):
    conn = get_db()
    now = now_ts()
    with transaction(conn):
        row = _session_or_404(conn, session_id)
        if row["ended_at"] is None:
            conn.execute("UPDATE sessions SET ended_at = ? WHERE id = ?", (utc_text(now), session_id))
        unlocked = evaluate(conn, now, client_offset_minutes())
        summary = session_summary(conn, _session_or_404(conn, session_id))
    summary["achievements_unlocked"] = unlocked
    return ok(summary)
