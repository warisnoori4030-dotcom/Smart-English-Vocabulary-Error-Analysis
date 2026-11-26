"""SQLite connection handling: one connection per request, closed on teardown."""
import sqlite3
from contextlib import contextmanager

from flask import current_app, g


def connect(path):
    # isolation_level=None -> autocommit; we open transactions explicitly.
    conn = sqlite3.connect(path, isolation_level=None, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DB_PATH"])
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@contextmanager
def transaction(conn, immediate=True):
    """BEGIN [IMMEDIATE] ... COMMIT, rolling back on any exception."""
    conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def backup_database(db_path, now_text):
    """Copy the DB with SQLite's online backup API -> vocab.backup-YYYYMMDD-HHMMSS.db.

    now_text is the local timestamp string 'YYYYMMDD-HHMMSS'. Returns the path.
    """
    import os

    folder = os.path.dirname(os.path.abspath(db_path))
    base = os.path.splitext(os.path.basename(db_path))[0]
    target = os.path.join(folder, f"{base}.backup-{now_text}.db")
    n = 1
    while os.path.exists(target):
        target = os.path.join(folder, f"{base}.backup-{now_text}-{n}.db")
        n += 1
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target
