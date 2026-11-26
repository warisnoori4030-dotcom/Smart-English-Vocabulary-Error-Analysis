"""PRAGMA user_version based schema migrations.

v0: original schema (words, mistakes) created by the first version of app.py.
v1: Lingua Pro schema (extra word fields, attempts, sessions, achievements,
    settings, questions) + backfill of attempts from existing mistakes.

Rules: an existing database is backed up before any migration runs; every
migration runs in one transaction; existing rows are never deleted.
"""
import logging
import os
import time

from .db import backup_database, connect
from .seed import fill_seed_extras, seed_words_if_empty
from .timeutil import utc_text

log = logging.getLogger("lingua.migrations")

SCHEMA_VERSION = 1

V0_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS words (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        english TEXT NOT NULL,
        chinese TEXT NOT NULL,
        definition TEXT NOT NULL,
        mastery_level INTEGER DEFAULT 0,
        review_count INTEGER DEFAULT 0,
        next_review INTEGER DEFAULT 0,
        last_reviewed INTEGER DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS mistakes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        word_id INTEGER NOT NULL,
        user_input TEXT NOT NULL,
        correct_word TEXT NOT NULL,
        error_type TEXT NOT NULL,
        similarity REAL NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (word_id) REFERENCES words(id)
    )""",
]


def _columns(conn, table):
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def _add_column(conn, table, name, decl):
    if name not in _columns(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")


def migrate_v1(conn, now):
    now_text = utc_text(now)

    # --- words: new columns -------------------------------------------------
    _add_column(conn, "words", "alternatives", "TEXT DEFAULT ''")
    _add_column(conn, "words", "example_sentence", "TEXT DEFAULT ''")
    _add_column(conn, "words", "category", "TEXT DEFAULT ''")
    _add_column(conn, "words", "difficulty", "INTEGER DEFAULT 2")
    _add_column(conn, "words", "notes", "TEXT DEFAULT ''")
    _add_column(conn, "words", "is_starred", "INTEGER DEFAULT 0")
    # Creation time of pre-existing words is unknown -> left NULL (not invented).
    _add_column(conn, "words", "created_at", "TEXT")
    _add_column(conn, "words", "updated_at", "TEXT")

    # Mastery is now bounded to 0..10 (the only rewrite of existing values).
    conn.execute(
        "UPDATE words SET mastery_level = MAX(0, MIN(10, COALESCE(mastery_level, 0))) "
        "WHERE mastery_level IS NULL OR mastery_level < 0 OR mastery_level > 10"
    )

    # --- mistakes: new columns ---------------------------------------------
    _add_column(conn, "mistakes", "mode", "TEXT")
    _add_column(conn, "mistakes", "attempt_id", "INTEGER")
    conn.execute(
        """UPDATE mistakes SET mode = CASE
               WHEN lower(correct_word) = (SELECT lower(w.english) FROM words w WHERE w.id = mistakes.word_id)
               THEN 'zh_to_en' ELSE 'en_to_zh' END
           WHERE mode IS NULL"""
    )

    # --- new tables ---------------------------------------------------------
    conn.execute(
        """CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL CHECK (kind IN ('learn','review','practice','mistakes')),
            mode TEXT NOT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            total INTEGER NOT NULL DEFAULT 0,
            correct INTEGER NOT NULL DEFAULT 0
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            word_id INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
            session_id INTEGER REFERENCES sessions(id) ON DELETE SET NULL,
            mode TEXT NOT NULL,
            user_input TEXT NOT NULL,
            correct_answer TEXT NOT NULL,
            result TEXT NOT NULL,
            similarity REAL NOT NULL DEFAULT 0,
            mastery_before INTEGER,
            mastery_after INTEGER,
            question_kind TEXT,
            created_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS achievements (
            code TEXT PRIMARY KEY,
            unlocked_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )"""
    )
    # One row per question shown; answering it is single-use (anti-resubmit).
    conn.execute(
        """CREATE TABLE IF NOT EXISTS questions (
            token TEXT PRIMARY KEY,
            word_id INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
            mode TEXT NOT NULL,
            kind TEXT NOT NULL,
            session_id INTEGER REFERENCES sessions(id) ON DELETE SET NULL,
            issued_at INTEGER NOT NULL,
            answered_at INTEGER,
            attempt_id INTEGER
        )"""
    )

    # --- backfill: each existing mistake becomes an incorrect attempt -------
    rows = conn.execute(
        "SELECT id, word_id, mode, user_input, correct_word, error_type, similarity, created_at "
        "FROM mistakes WHERE attempt_id IS NULL ORDER BY id"
    ).fetchall()
    for m in rows:
        cur = conn.execute(
            """INSERT INTO attempts (word_id, session_id, mode, user_input, correct_answer, result,
                                     similarity, mastery_before, mastery_after, question_kind, created_at)
               VALUES (?, NULL, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?)""",
            (m["word_id"], m["mode"], m["user_input"], m["correct_word"], m["error_type"],
             m["similarity"], m["created_at"] or now_text),
        )
        conn.execute("UPDATE mistakes SET attempt_id = ? WHERE id = ?", (cur.lastrowid, m["id"]))

    # --- indexes ------------------------------------------------------------
    dupes = conn.execute(
        "SELECT lower(english) e, COUNT(*) c FROM words GROUP BY lower(english) HAVING c > 1"
    ).fetchall()
    if dupes:
        raise RuntimeError(
            "Cannot create unique index on words.english; duplicates: "
            + ", ".join(d["e"] for d in dupes)
        )
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_words_english ON words(lower(english))")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_words_next_review ON words(next_review)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_words_mastery ON words(mastery_level)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mistakes_word_created ON mistakes(word_id, created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_attempts_created ON attempts(created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_attempts_word ON attempts(word_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_attempts_session ON attempts(session_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_questions_issued ON questions(issued_at)")

    # --- seed extras (only into empty fields) -------------------------------
    fill_seed_extras(conn)


MIGRATIONS = {1: migrate_v1}


def init_db(db_path, now=None):
    """Create / migrate / seed the database. Returns a dict describing what happened."""
    now = int(now if now is not None else time.time())
    existed = os.path.exists(db_path) and os.path.getsize(db_path) > 0
    info = {"backup": None, "from_version": None, "to_version": SCHEMA_VERSION, "seeded": 0}

    conn = connect(db_path)
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        info["from_version"] = version
        has_tables = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='words'"
        ).fetchone()[0]

        if version < SCHEMA_VERSION:
            if existed and has_tables:
                conn.close()
                stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
                info["backup"] = backup_database(db_path, stamp)
                log.info("Backed up database to %s before migration", info["backup"])
                conn = connect(db_path)

            conn.execute("BEGIN IMMEDIATE")
            try:
                for stmt in V0_SCHEMA:
                    conn.execute(stmt)
                for target in range(version + 1, SCHEMA_VERSION + 1):
                    log.info("Migrating database to v%d", target)
                    MIGRATIONS[target](conn, now)
                info["seeded"] = seed_words_if_empty(conn, utc_text(now))
                if info["seeded"]:
                    fill_seed_extras(conn)
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        elif version > SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema v{version} is newer than this app supports (v{SCHEMA_VERSION})."
            )
        return info
    finally:
        conn.close()
