"""Vocabulary: next question, library listing and CRUD."""
import json
import logging
import re
import secrets
import sqlite3

from flask import Blueprint, jsonify, request

from ..checking import parse_alternatives
from ..db import get_db, transaction
from ..scheduling import LEARN_SQL, MASTERED_LEVEL, PRACTICE_SQL, REVIEW_SQL, word_status
from ..services.settings import get_settings
from ..services.stats import due_counts, serialize_word
from ..timeutil import client_offset_minutes, iso_utc, now_ts, utc_text
from .common import ApiError, arg_bool, arg_int, arg_int_list, json_body, ok, validate_mode

bp = Blueprint("words", __name__)
log = logging.getLogger("lingua.words")

QUESTION_TTL = 7 * 86400


# --------------------------------------------------------------------------- next
@bp.get("/api/words/next")
def next_word():
    conn = get_db()
    now = now_ts()
    mode = request.args.get("mode") or get_settings(conn)["default_mode"]
    validate_mode(mode)
    kind = request.args.get("kind", "learn")
    if arg_bool("practice"):
        kind = "practice"
    if kind not in ("learn", "review", "practice"):
        raise ApiError(400, "invalid_kind", "kind must be learn, review or practice.")
    exclude = arg_int("exclude", minimum=1)
    word_ids = arg_int_list("word_ids")
    session_id = arg_int("session_id", minimum=1)
    if session_id is not None:
        sess = conn.execute("SELECT id, ended_at FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if sess is None:
            raise ApiError(404, "session_not_found", "Session not found.")
        if sess["ended_at"]:
            raise ApiError(409, "session_finished", "This session has already finished.")

    if word_ids:
        sql = PRACTICE_SQL  # explicit list (mistakes / starred): any of these words
    else:
        sql = {"learn": LEARN_SQL, "review": REVIEW_SQL, "practice": PRACTICE_SQL}[kind]

    def pick(excluding):
        extra, params = "", {"now": now}
        if word_ids:
            marks = ",".join(f":w{i}" for i in range(len(word_ids)))
            extra += f" AND id IN ({marks})"
            params.update({f"w{i}": wid for i, wid in enumerate(word_ids)})
        if excluding is not None:
            extra += " AND id != :exclude"
            params["exclude"] = excluding
        return conn.execute(sql.format(extra=extra), params).fetchone()

    row = pick(exclude)
    # Practice can repeat the word just answered if it is the only candidate.
    if row is None and exclude is not None and (kind == "practice" or word_ids):
        row = pick(None)

    offset = client_offset_minutes()
    due = due_counts(conn, now, offset)
    if row is None:
        if conn.execute("SELECT COUNT(*) FROM words").fetchone()[0] == 0:
            raise ApiError(404, "no_words", "Your library is empty. Add words in the Library first.")
        if word_ids:
            raise ApiError(404, "word_not_found", "None of the requested words exist.")
        return jsonify({
            "nothing_due": True,
            "kind": kind,
            "mode": mode,
            "next_due_at": due["next_due_at"],
            "due": due,
        })

    status = word_status(row, now)
    q_kind = {"new": "new", "due": "review", "scheduled": "practice"}[status]
    token = secrets.token_urlsafe(18)
    with transaction(conn):
        conn.execute(
            "DELETE FROM questions WHERE answered_at IS NULL AND issued_at < ?", (now - QUESTION_TTL,)
        )
        conn.execute(
            "INSERT INTO questions (token, word_id, mode, kind, session_id, issued_at) VALUES (?, ?, ?, ?, ?, ?)",
            (token, row["id"], mode, q_kind, session_id, now),
        )
    data = serialize_word(row, now)
    data.update({
        "nothing_due": False,
        "question_token": token,
        "mode": mode,
        "kind": q_kind,
        "practice": q_kind == "practice",
        "due": due,
    })
    return jsonify(data)


# --------------------------------------------------------------------------- validation
EN_RE = re.compile(r"^[A-Za-z]+(?:[ '\-][A-Za-z]+)*$")
_ALT_SPLIT = re.compile(r"[,，;；、/\n]+")
FIELDS = ("english", "chinese", "alternatives", "definition", "example_sentence",
          "category", "difficulty", "notes", "is_starred")


def _text(payload, key, max_len, required=False, label=None):
    label = label or key
    val = payload.get(key, "")
    if val is None:
        val = ""
    if not isinstance(val, str):
        raise ApiError(400, "validation_error", f"{label} must be text.")
    val = " ".join(val.split()) if key != "notes" else val.strip()
    if required and not val:
        raise ApiError(400, "validation_error", f"{label} is required.")
    if len(val) > max_len:
        raise ApiError(400, "validation_error", f"{label} must be at most {max_len} characters.")
    return val


def validate_word(payload):
    english = _text(payload, "english", 64, required=True, label="English word")
    if not EN_RE.match(english):
        raise ApiError(400, "validation_error",
                       "English word may only contain letters, spaces, hyphens and apostrophes.")
    chinese = _text(payload, "chinese", 50, required=True, label="Chinese meaning")
    definition = _text(payload, "definition", 300, required=True, label="Definition")
    example = _text(payload, "example_sentence", 300, label="Example sentence")
    category = _text(payload, "category", 40, label="Category")
    notes = _text(payload, "notes", 1000, label="Notes")

    raw_alts = payload.get("alternatives", [])
    if raw_alts is None:
        raw_alts = []
    if isinstance(raw_alts, str):
        raw_alts = _ALT_SPLIT.split(raw_alts)
    if not isinstance(raw_alts, list) or not all(isinstance(a, str) for a in raw_alts):
        raise ApiError(400, "validation_error", "Alternatives must be a list of text values.")
    alts = []
    for a in raw_alts:
        a = " ".join(a.split())
        if not a:
            continue
        if len(a) > 50:
            raise ApiError(400, "validation_error", "Each alternative must be at most 50 characters.")
        if a not in alts and a != chinese:
            alts.append(a)
    if len(alts) > 20:
        raise ApiError(400, "validation_error", "At most 20 alternatives are allowed.")

    difficulty = payload.get("difficulty", 2)
    if isinstance(difficulty, bool) or not isinstance(difficulty, int) or difficulty not in (1, 2, 3):
        raise ApiError(400, "validation_error", "Difficulty must be 1, 2 or 3.")
    starred = payload.get("is_starred", False)
    if not isinstance(starred, bool):
        raise ApiError(400, "validation_error", "is_starred must be true or false.")
    return {
        "english": english, "chinese": chinese, "definition": definition,
        "alternatives": json.dumps(alts, ensure_ascii=False), "example_sentence": example,
        "category": category, "difficulty": difficulty, "notes": notes, "is_starred": int(starred),
    }


def _ensure_unique(conn, english, exclude_id=None):
    row = conn.execute(
        "SELECT id FROM words WHERE lower(english) = lower(?) AND id != ?", (english, exclude_id or 0)
    ).fetchone()
    if row:
        raise ApiError(409, "duplicate_word", f"“{english}” is already in your library.")


def _get_word(conn, word_id):
    row = conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
    if row is None:
        raise ApiError(404, "word_not_found", "Word not found.")
    return row


# --------------------------------------------------------------------------- list
SORTS = {"english": "lower(english)", "mastery": "mastery_level", "next_review": "next_review",
         "created": "created_at", "reviews": "review_count", "difficulty": "difficulty",
         "id": "id", "last_reviewed": "last_reviewed"}


@bp.get("/api/words")
def list_words():
    conn = get_db()
    now = now_ts()
    where, params = ["1 = 1"], []
    search = (request.args.get("search") or "").strip()
    if search:
        if len(search) > 100:
            raise ApiError(400, "invalid_field", "search is too long.")
        like = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append("(english LIKE ? ESCAPE '\\' OR chinese LIKE ? ESCAPE '\\' "
                     "OR definition LIKE ? ESCAPE '\\' OR alternatives LIKE ? ESCAPE '\\')")
        params += [like] * 4
    category = request.args.get("category")
    if category:
        where.append("category = ?")
        params.append(category)
    difficulty = arg_int("difficulty", minimum=1, maximum=3)
    if difficulty is not None:
        where.append("difficulty = ?")
        params.append(difficulty)
    mastery = request.args.get("mastery")
    if mastery:
        m = re.fullmatch(r"(\d{1,2})(?:-(\d{1,2}))?", mastery)
        if not m:
            raise ApiError(400, "invalid_field", "mastery must be a level (0-10) or a range like 0-4.")
        lo = int(m.group(1))
        hi = int(m.group(2)) if m.group(2) else lo
        if not (0 <= lo <= hi <= 10):
            raise ApiError(400, "invalid_field", "mastery must be between 0 and 10.")
        where.append("mastery_level BETWEEN ? AND ?")
        params += [lo, hi]
    status = request.args.get("status")
    if status:
        clause = {
            "new": "review_count = 0",
            "learning": f"review_count > 0 AND mastery_level < {MASTERED_LEVEL}",
            "mastered": f"mastery_level >= {MASTERED_LEVEL}",
            "due": "review_count > 0 AND next_review <= ?",
        }.get(status)
        if clause is None:
            raise ApiError(400, "invalid_field", "status must be new, learning, mastered or due.")
        where.append(clause)
        if status == "due":
            params.append(now)
    if arg_bool("starred"):
        where.append("is_starred = 1")

    sort = request.args.get("sort", "english")
    if sort not in SORTS:
        raise ApiError(400, "invalid_field", f"sort must be one of: {', '.join(SORTS)}.")
    order = request.args.get("order", "asc").lower()
    if order not in ("asc", "desc"):
        raise ApiError(400, "invalid_field", "order must be asc or desc.")
    page = arg_int("page", 1, minimum=1)
    page_size = arg_int("page_size", 20, minimum=1, maximum=100)

    where_sql = " AND ".join(where)
    total = conn.execute(f"SELECT COUNT(*) FROM words WHERE {where_sql}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT * FROM words WHERE {where_sql} ORDER BY {SORTS[sort]} {order}, id {order} LIMIT ? OFFSET ?",
        params + [page_size, (page - 1) * page_size],
    ).fetchall()
    categories = [r[0] for r in conn.execute(
        "SELECT DISTINCT category FROM words WHERE category != '' ORDER BY category")]
    return ok({
        "items": [serialize_word(r, now) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, -(-total // page_size)),
        "categories": categories,
    })


# --------------------------------------------------------------------------- CRUD
@bp.post("/api/words")
def create_word():
    data = validate_word(json_body())
    conn = get_db()
    now_text = utc_text(now_ts())
    try:
        with transaction(conn):
            _ensure_unique(conn, data["english"])
            cur = conn.execute(
                """INSERT INTO words (english, chinese, definition, alternatives, example_sentence, category,
                                      difficulty, notes, is_starred, created_at, updated_at)
                   VALUES (:english, :chinese, :definition, :alternatives, :example_sentence, :category,
                           :difficulty, :notes, :is_starred, :now, :now)""",
                dict(data, now=now_text),
            )
    except sqlite3.IntegrityError:
        raise ApiError(409, "duplicate_word", f"“{data['english']}” is already in your library.")
    log.info("Added word %s (id %s)", data["english"], cur.lastrowid)
    return ok(serialize_word(_get_word(conn, cur.lastrowid), now_ts()), 201)


@bp.get("/api/words/<int:word_id>")
def get_word(word_id):
    conn = get_db()
    now = now_ts()
    word = serialize_word(_get_word(conn, word_id), now)
    attempts = []
    for r in conn.execute(
        "SELECT * FROM attempts WHERE word_id = ? ORDER BY created_at DESC, id DESC LIMIT 100", (word_id,)
    ):
        a = dict(r)
        a["created_at_iso"] = iso_utc(a["created_at"])
        a["similarity"] = round(a["similarity"], 3)
        attempts.append(a)
    stats = conn.execute(
        "SELECT COUNT(*) total, COALESCE(SUM(result = 'correct'), 0) correct FROM attempts WHERE word_id = ?",
        (word_id,),
    ).fetchone()
    word["history"] = attempts
    word["attempt_stats"] = {
        "total": stats["total"], "correct": stats["correct"], "incorrect": stats["total"] - stats["correct"],
        "mistakes": conn.execute("SELECT COUNT(*) FROM mistakes WHERE word_id = ?", (word_id,)).fetchone()[0],
    }
    return ok(word)


@bp.put("/api/words/<int:word_id>")
def update_word(word_id):
    body = json_body()
    conn = get_db()
    existing = _get_word(conn, word_id)
    merged = {k: existing[k] for k in FIELDS}
    merged["alternatives"] = parse_alternatives(existing["alternatives"])
    merged["is_starred"] = bool(existing["is_starred"])
    unknown = set(body) - set(FIELDS)
    if unknown:
        raise ApiError(400, "validation_error", f"Unknown field(s): {', '.join(sorted(unknown))}.")
    merged.update(body)
    data = validate_word(merged)
    try:
        with transaction(conn):
            _ensure_unique(conn, data["english"], exclude_id=word_id)
            conn.execute(
                """UPDATE words SET english = :english, chinese = :chinese, definition = :definition,
                       alternatives = :alternatives, example_sentence = :example_sentence, category = :category,
                       difficulty = :difficulty, notes = :notes, is_starred = :is_starred, updated_at = :now
                   WHERE id = :id""",
                dict(data, now=utc_text(now_ts()), id=word_id),
            )
    except sqlite3.IntegrityError:
        raise ApiError(409, "duplicate_word", f"“{data['english']}” is already in your library.")
    return ok(serialize_word(_get_word(conn, word_id), now_ts()))


@bp.delete("/api/words/<int:word_id>")
def delete_word(word_id):
    conn = get_db()
    with transaction(conn):
        word = _get_word(conn, word_id)
        attempts = conn.execute("SELECT COUNT(*) FROM attempts WHERE word_id = ?", (word_id,)).fetchone()[0]
        # mistakes.word_id predates ON DELETE CASCADE, so remove its rows explicitly;
        # attempts and questions cascade.
        removed = conn.execute("DELETE FROM mistakes WHERE word_id = ?", (word_id,)).rowcount
        conn.execute("DELETE FROM words WHERE id = ?", (word_id,))
    log.info("Deleted word %s (id %s)", word["english"], word_id)
    return ok({"deleted": word_id, "english": word["english"], "removed_mistakes": removed,
               "removed_attempts": attempts})


@bp.post("/api/words/<int:word_id>/star")
def star_word(word_id):
    conn = get_db()
    body = request.get_json(silent=True) if request.is_json else None
    with transaction(conn):
        word = _get_word(conn, word_id)
        if isinstance(body, dict) and "starred" in body:
            if not isinstance(body["starred"], bool):
                raise ApiError(400, "validation_error", "starred must be true or false.")
            starred = body["starred"]
        else:
            starred = not word["is_starred"]
        conn.execute("UPDATE words SET is_starred = ? WHERE id = ?", (int(starred), word_id))
    return ok({"id": word_id, "is_starred": starred})
