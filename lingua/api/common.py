"""Helpers shared by the API blueprints."""
from flask import jsonify, request

from ..checking import MODES


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def ok(data, status=200):
    return jsonify({"data": data}), status


def json_body():
    """Return the JSON object body or raise a JSON 415/400 error."""
    if not request.is_json:
        raise ApiError(415, "unsupported_media_type", "Content-Type must be application/json.")
    data = request.get_json(silent=True)
    if data is None:
        raise ApiError(400, "invalid_json", "Request body must be valid JSON.")
    if not isinstance(data, dict):
        raise ApiError(400, "invalid_json", "Request body must be a JSON object.")
    return data


def require_int(value, name, minimum=None, maximum=None):
    if isinstance(value, bool):
        raise ApiError(400, "invalid_field", f"{name} must be an integer.")
    try:
        ivalue = int(value)
        if isinstance(value, float) and value != ivalue:
            raise ValueError
        if isinstance(value, str) and not value.strip().lstrip("-").isdigit():
            raise ValueError
    except (TypeError, ValueError):
        raise ApiError(400, "invalid_field", f"{name} must be an integer.")
    if minimum is not None and ivalue < minimum:
        raise ApiError(400, "invalid_field", f"{name} must be at least {minimum}.")
    if maximum is not None and ivalue > maximum:
        raise ApiError(400, "invalid_field", f"{name} must be at most {maximum}.")
    return ivalue


def arg_int(name, default=None, minimum=None, maximum=None):
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    return require_int(raw, name, minimum, maximum)


def arg_bool(name):
    return (request.args.get(name) or "").lower() in ("1", "true", "yes")


def arg_int_list(name, max_items=500):
    raw = request.args.get(name)
    if not raw:
        return None
    parts = [p for p in raw.split(",") if p.strip()]
    if len(parts) > max_items:
        raise ApiError(400, "invalid_field", f"{name} accepts at most {max_items} ids.")
    return [require_int(p.strip(), name, minimum=1) for p in parts]


def validate_mode(mode):
    if mode not in MODES:
        raise ApiError(400, "invalid_mode", "mode must be 'en_to_zh' or 'zh_to_en'.")
    return mode
