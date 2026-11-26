"""Lingua Pro — Flask application factory."""
import logging
import os

from flask import Flask, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

from .api.common import ApiError
from .db import close_db
from .migrations import init_db

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("lingua")


def _env_flag(name, default=False):
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _configure_logging(debug):
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(
            level=logging.DEBUG if debug else logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    logging.getLogger("lingua").setLevel(logging.DEBUG if debug else logging.INFO)


def create_app(config=None):
    app = Flask(
        __name__,
        static_folder=os.path.join(PROJECT_DIR, "static"),
        static_url_path="/static",
    )
    app.config.update(
        DB_PATH=os.environ.get("LINGUA_DB", "vocab.db"),
        DEBUG=_env_flag("LINGUA_DEBUG"),
        CLOCK=None,
        INDEX_PATH=os.path.join(PROJECT_DIR, "index.html"),
    )
    if config:
        app.config.update(config)
    # Relative DB paths are resolved against the project directory, never the CWD.
    if not os.path.isabs(app.config["DB_PATH"]):
        app.config["DB_PATH"] = os.path.join(PROJECT_DIR, app.config["DB_PATH"])
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    _configure_logging(app.config["DEBUG"])
    clock = app.config.get("CLOCK")
    info = init_db(app.config["DB_PATH"], now=clock() if clock else None)
    app.config["MIGRATION_INFO"] = info
    log.info("Database: %s (schema v%s)", app.config["DB_PATH"], info["to_version"])
    if info["backup"]:
        log.info("Migrated from v%s; backup at %s", info["from_version"], info["backup"])

    app.teardown_appcontext(close_db)

    from .api import analytics, learn, mistakes, review, settings, words

    for bp in (words.bp, learn.bp, review.bp, mistakes.bp, analytics.bp, settings.bp):
        app.register_blueprint(bp)

    @app.get("/")
    def index():
        resp = send_file(app.config["INDEX_PATH"])
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    _register_error_handlers(app)
    return app


def _register_error_handlers(app):
    @app.errorhandler(ApiError)
    def handle_api_error(err):
        return jsonify({"error": {"code": err.code, "message": err.message}}), err.status

    @app.errorhandler(HTTPException)
    def handle_http(err):
        if not request.path.startswith("/api/"):
            return err
        code = (err.name or "error").lower().replace(" ", "_").replace("'", "")
        return jsonify({"error": {"code": code, "message": err.description or err.name}}), err.code

    @app.errorhandler(Exception)
    def handle_unexpected(err):
        log.exception("Unhandled error on %s %s", request.method, request.path)
        return jsonify({"error": {"code": "internal_error",
                                  "message": "An unexpected error occurred. Please try again."}}), 500
