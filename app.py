"""Lingua Pro entry point.

    python app.py            # works from any working directory
    flask --app app run      # also works; the DB is initialised in create_app()

Environment: LINGUA_DEBUG=1 (debug mode), LINGUA_DB (database path, relative
paths resolve against this folder), LINGUA_HOST / LINGUA_PORT.
"""
import os

from lingua import create_app

app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.environ.get("LINGUA_HOST", "127.0.0.1"),
        port=int(os.environ.get("LINGUA_PORT", "5000")),
        debug=app.config["DEBUG"],
    )
