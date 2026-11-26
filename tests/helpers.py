import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from lingua import create_app  # noqa: E402

# 2026-11-26 12:00:00 UTC
BASE_TS = 1795694400


class FakeClock:
    def __init__(self, t=BASE_TS):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


class AppTestCase(unittest.TestCase):
    """Fresh, seeded database in a temp folder with a controllable clock."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lingua-test-")
        self.db_path = os.path.join(self.tmp, "vocab.db")
        self.clock = FakeClock()
        self.app = create_app({"DB_PATH": self.db_path, "CLOCK": self.clock, "TESTING": True})
        self.client = self.app.test_client()
        self.client.environ_base["HTTP_X_TZ_OFFSET"] = "0"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def sql(self, query, params=()):
        conn = sqlite3.connect(self.db_path)
        try:
            return conn.execute(query, params).fetchall()
        finally:
            conn.close()

    def scalar(self, query, params=()):
        return self.sql(query, params)[0][0]

    def word_id(self, english):
        return self.scalar("SELECT id FROM words WHERE english = ?", (english,))

    def ask(self, **params):
        r = self.client.get("/api/words/next", query_string=params)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()

    def answer(self, question, text, mode=None, expect=200):
        r = self.client.post("/api/check", json={
            "word_id": question["id"], "user_input": text,
            "mode": mode or question["mode"], "question_token": question["question_token"],
        })
        self.assertEqual(r.status_code, expect, r.get_json())
        return r.get_json()

    def ask_for(self, english, mode="en_to_zh"):
        """Question for a specific word (via word_ids)."""
        return self.ask(mode=mode, word_ids=str(self.word_id(english)))
