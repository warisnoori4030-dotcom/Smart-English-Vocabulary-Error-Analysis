"""Error notebook."""
from flask import Blueprint, jsonify, request

from ..db import get_db
from ..services.analytics import TYPE_LABELS, mistake_rows, mistakes_summary
from ..timeutil import client_offset_minutes, now_ts
from .common import ApiError, arg_bool, arg_int, ok

bp = Blueprint("mistakes", __name__)


@bp.get("/api/mistakes")
def list_mistakes():
    """Kept as a bare JSON array (original contract); new fields are additive."""
    error_type = request.args.get("type") or None
    if error_type and error_type not in TYPE_LABELS:
        raise ApiError(400, "invalid_field",
                       "type must be spelling_error, similar_word_confusion or wrong_meaning.")
    rows = mistake_rows(
        get_db(),
        error_type=error_type,
        repeated=arg_bool("repeated"),
        word_id=arg_int("word_id", minimum=1),
        limit=arg_int("limit", minimum=1, maximum=1000),
    )
    return jsonify(rows)


@bp.get("/api/mistakes/summary")
def summary():
    return ok(mistakes_summary(get_db(), now_ts(), client_offset_minutes()))
