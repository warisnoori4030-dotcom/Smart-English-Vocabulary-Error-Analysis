"""Migration v0 -> v1 on a copy of the real database.

Source: the project's vocab.db if it is still v0; otherwise the oldest
vocab.backup-*.db that is v0 (the pre-migration backup the app made). If none
exists, a synthetic v0 database is built so the test still runs.
"""
import glob
import os
import shutil
import sqlite3
import tempfile
import unittest

from helpers import PROJECT_DIR, FakeClock
from lingua import create_app
from lingua.migrations import V0_SCHEMA
from lingua.seed import SEED_WORDS

ORIGINAL_WORD_COLS = ("id", "english", "chinese", "definition", "mastery_level",
                      "review_count", "next_review", "last_reviewed")
ORIGINAL_MISTAKE_COLS = ("id", "word_id", "user_input", "correct_word", "error_type", "similarity", "created_at")


def user_version(path):
    c = sqlite3.connect(path)
    try:
        return c.execute("PRAGMA user_version").fetchone()[0]
    finally:
        c.close()


def find_v0_source():
    real = os.path.join(PROJECT_DIR, "vocab.db")
    if os.path.exists(real) and user_version(real) == 0:
        return real, True
    for b in sorted(glob.glob(os.path.join(PROJECT_DIR, "vocab.backup-*.db"))):
        if user_version(b) == 0:
            return b, True
    return None, False


def build_synthetic_v0(path):
    c = sqlite3.connect(path)
    for s in V0_SCHEMA:
        c.execute(s)
    c.executemany("INSERT INTO words (english, chinese, definition) VALUES (?,?,?)", SEED_WORDS)
    c.execute("UPDATE words SET mastery_level=8, review_count=8, next_review=1803306125 WHERE english='benefit'")
    c.execute("UPDATE words SET mastery_level=12 WHERE english='famous'")  # out of range on purpose
    c.execute("INSERT INTO mistakes (word_id,user_input,correct_word,error_type,similarity,created_at) "
              "VALUES (1,'git up','abandon','wrong_meaning',0.0,'2026-11-01 09:41:21')")
    c.execute("INSERT INTO mistakes (word_id,user_input,correct_word,error_type,similarity,created_at) "
              "VALUES (4,'打败了','击败','similar_word_confusion',0.4,'2026-11-24 14:22:54')")
    c.commit()
    c.close()


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lingua-mig-")
        self.db = os.path.join(self.tmp, "vocab.db")
        src, self.is_real = find_v0_source()
        if src:
            shutil.copyfile(src, self.db)
        else:
            build_synthetic_v0(self.db)
        c = sqlite3.connect(self.db)
        c.row_factory = sqlite3.Row
        self.words_before = [dict(r) for r in c.execute(f"SELECT {','.join(ORIGINAL_WORD_COLS)} FROM words ORDER BY id")]
        self.mistakes_before = [dict(r) for r in c.execute(f"SELECT {','.join(ORIGINAL_MISTAKE_COLS)} FROM mistakes ORDER BY id")]
        c.close()
        self.assertEqual(user_version(self.db), 0)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_migration(self):
        app = create_app({"DB_PATH": self.db, "CLOCK": FakeClock()})
        info = app.config["MIGRATION_INFO"]
        self.assertEqual(info["from_version"], 0)
        self.assertTrue(info["backup"] and os.path.exists(info["backup"]))
        self.assertEqual(user_version(info["backup"]), 0)
        self.assertEqual(user_version(self.db), 1)

        c = sqlite3.connect(self.db)
        c.row_factory = sqlite3.Row
        self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])

        words_after = [dict(r) for r in c.execute(f"SELECT {','.join(ORIGINAL_WORD_COLS)} FROM words ORDER BY id")]
        self.assertEqual(len(words_after), len(self.words_before))
        for before, after in zip(self.words_before, words_after):
            expected = dict(before, mastery_level=max(0, min(10, before["mastery_level"])))
            self.assertEqual(expected, after)
        if self.is_real:
            self.assertEqual(len(words_after), 40)
            self.assertEqual(len(self.mistakes_before), 5)
        benefit = c.execute("SELECT mastery_level FROM words WHERE english='benefit'").fetchone()[0]
        self.assertEqual(benefit, 8)

        mistakes_after = [dict(r) for r in c.execute(f"SELECT {','.join(ORIGINAL_MISTAKE_COLS)} FROM mistakes ORDER BY id")]
        self.assertEqual(mistakes_after, self.mistakes_before)

        # Each mistake backfilled as an incorrect attempt at its original timestamp.
        rows = c.execute("""SELECT m.created_at mc, a.created_at ac, a.result, m.error_type, m.mode, a.mode amode
                            FROM mistakes m JOIN attempts a ON a.id = m.attempt_id""").fetchall()
        self.assertEqual(len(rows), len(self.mistakes_before))
        for r in rows:
            self.assertEqual(r["mc"], r["ac"])
            self.assertEqual(r["result"], r["error_type"])
            self.assertEqual(r["mode"], r["amode"])
        self.assertEqual(c.execute("SELECT COUNT(*) FROM attempts WHERE result='correct'").fetchone()[0], 0)
        # Mode backfill rule
        for r in c.execute("SELECT m.mode, m.correct_word, w.english FROM mistakes m JOIN words w ON w.id=m.word_id"):
            self.assertEqual(r["mode"], "zh_to_en" if r["correct_word"].lower() == r["english"].lower() else "en_to_zh")

        # Seed extras filled
        alts = c.execute("SELECT alternatives, example_sentence FROM words WHERE english='abandon'").fetchone()
        self.assertIn("抛弃", alts["alternatives"])
        self.assertTrue(alts["example_sentence"])
        idx = {r["name"] for r in c.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        for name in ("idx_words_english", "idx_words_next_review", "idx_words_mastery",
                     "idx_mistakes_word_created", "idx_attempts_created", "idx_attempts_word"):
            self.assertIn(name, idx)
        snapshot = c.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
        c.close()

        # Re-running is a no-op: no new backup, nothing duplicated.
        backups = set(glob.glob(os.path.join(self.tmp, "vocab.backup-*.db")))
        app2 = create_app({"DB_PATH": self.db, "CLOCK": FakeClock()})
        self.assertIsNone(app2.config["MIGRATION_INFO"]["backup"])
        self.assertEqual(set(glob.glob(os.path.join(self.tmp, "vocab.backup-*.db"))), backups)
        c = sqlite3.connect(self.db)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM attempts").fetchone()[0], snapshot)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM words").fetchone()[0], len(self.words_before))
        c.close()

    def test_fresh_database_is_seeded(self):
        fresh = os.path.join(self.tmp, "fresh.db")
        app = create_app({"DB_PATH": fresh})
        self.assertIsNone(app.config["MIGRATION_INFO"]["backup"])
        self.assertEqual(app.config["MIGRATION_INFO"]["seeded"], 40)
        self.assertEqual(user_version(fresh), 1)

    def test_relative_db_path_resolves_to_project(self):
        cwd = os.getcwd()
        os.chdir(self.tmp)
        try:
            name = "lingua-test-relative.db"
            app = create_app({"DB_PATH": name})
            self.assertEqual(app.config["DB_PATH"], os.path.join(PROJECT_DIR, name))
            self.assertFalse(os.path.exists(os.path.join(self.tmp, name)))
        finally:
            os.chdir(cwd)
            p = os.path.join(PROJECT_DIR, "lingua-test-relative.db")
            if os.path.exists(p):
                os.remove(p)


if __name__ == "__main__":
    unittest.main()
