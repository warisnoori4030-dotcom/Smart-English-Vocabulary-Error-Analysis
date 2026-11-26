"""Settings, export and progress reset."""
import csv
import io
import json
import logging
import os
import time

from flask import Blueprint, Response, current_app, request

from ..db import backup_database, get_db, transaction
from ..migrations import SCHEMA_VERSION
from ..services.settings import SettingsError, get_settings, update_settings
from ..timeutil import now_ts, utc_text
from .common import ApiError, json_body, ok

bp = Blueprint("settings", __name__)
log = logging.getLogger("lingua.settings")

EXPORT_TABLES = ("words", "mistakes", "attempts", "sessions", "achievements", "settings")


@bp.get("/api/settings")
def read_settings():
    return ok(get_settings(get_db()))


@bp.put("/api/settings")
def write_settings():
    body = json_body()
    conn = get_db()
    try:
        with transaction(conn):
            data = update_settings(conn, body)
    except SettingsError as e:
        raise ApiError(400, "validation_error", str(e))
    return ok(data)


def _rows(conn, table):
    return [dict(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY rowid")]


@bp.get("/api/export")
def export():
    fmt = request.args.get("format", "json")
    conn = get_db()
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now_ts()))
    if fmt == "json":
        payload = {"app": "lingua-pro", "schema_version": SCHEMA_VERSION,
                   "exported_at": utc_text(now_ts()) + "Z"}
        for t in EXPORT_TABLES:
            payload[t] = _rows(conn, t)
        body = json.dumps(payload, ensure_ascii=False, indent=2)
        return Response(body, mimetype="application/json", headers={
            "Content-Disposition": f'attachment; filename="lingua-export-{stamp}.json"'})
    if fmt == "csv":
        table = request.args.get("table", "words")
        if table not in ("words", "mistakes", "attempts"):
            raise ApiError(400, "invalid_field", "table must be words, mistakes or attempts.")
        cur = conn.execute(f"SELECT * FROM {table} ORDER BY rowid")
        out = io.StringIO()
        out.write("﻿")  # BOM so Excel opens Chinese text correctly
        writer = csv.writer(out)
        writer.writerow([d[0] for d in cur.description])
        writer.writerows(cur.fetchall())
        return Response(out.getvalue(), mimetype="text/csv", headers={
            "Content-Disposition": f'attachment; filename="lingua-{table}-{stamp}.csv"'})
    raise ApiError(400, "invalid_field", "format must be json or csv.")


@bp.post("/api/reset")
def reset():
    body = json_body()
    if body.get("confirm") != "RESET":
        raise ApiError(400, "confirmation_required", 'Send {"confirm": "RESET"} to reset progress.')
    conn = get_db()
    db_path = current_app.config["DB_PATH"]
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now_ts()))
    backup = backup_database(db_path, stamp)
    with transaction(conn):
        conn.execute("UPDATE words SET mastery_level = 0, review_count = 0, next_review = 0, last_reviewed = 0")
        for table in ("questions", "mistakes", "attempts", "sessions", "achievements"):
            conn.execute(f"DELETE FROM {table}")
    words = conn.execute("SELECT COUNT(*) FROM words").fetchone()[0]
    log.warning("Progress reset; backup at %s", backup)
    return ok({"backup": os.path.basename(backup), "words_kept": words})
