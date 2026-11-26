import glob
import json
import os
import unittest

from helpers import AppTestCase, BASE_TS

NEW_WORD = {"english": "resilient", "chinese": "有韧性的", "definition": "able to recover quickly",
            "alternatives": ["适应力强的"], "example_sentence": "Children are often resilient.",
            "category": "adjective", "difficulty": 3, "notes": "B2"}


class AnswerFlowTests(AppTestCase):
    def test_resubmit_is_blocked(self):
        q = self.ask_for("abandon")
        first = self.answer(q, "放弃")
        self.assertEqual(first["mastery_after"], 1)
        again = self.answer(q, "放弃", expect=409)
        self.assertEqual(again["error"]["code"], "already_answered")
        self.assertEqual(self.scalar("SELECT mastery_level FROM words WHERE english='abandon'"), 1)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM attempts"), 1)

    def test_check_response_fields(self):
        q = self.ask_for("abandon")
        r = self.answer(q, "抛弃")
        for key in ("result", "message", "explanation", "similarity", "correct_word", "accepted_answers",
                    "matched_alternative", "mastery_before", "mastery_after", "next_review"):
            self.assertIn(key, r)
        self.assertEqual(r["result"], "correct")
        self.assertEqual(r["matched_alternative"], "抛弃")

    def test_mistake_logged_with_mode_and_attempt(self):
        q = self.ask_for("abandon", mode="zh_to_en")
        r = self.answer(q, "abandn")
        self.assertEqual(r["result"], "spelling_error")
        m = self.client.get("/api/mistakes").get_json()
        self.assertEqual(len(m), 1)
        self.assertEqual(m[0]["mode"], "zh_to_en")
        self.assertEqual(m[0]["created_at_iso"], "2026-11-26T12:00:00Z")
        self.assertIsNotNone(m[0]["attempt_id"])

    def test_check_invalid_input(self):
        q = self.ask_for("abandon")
        c = self.client
        self.assertEqual(c.post("/api/check", data="hello", content_type="text/plain").status_code, 415)
        r = c.post("/api/check", data="{bad", content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.get_json()["error"]["code"], "invalid_json")
        self.assertEqual(c.post("/api/check", json=[1]).status_code, 400)
        self.assertEqual(c.post("/api/check", json={"user_input": "x"}).get_json()["error"]["code"], "missing_field")
        base = {"word_id": q["id"], "user_input": "放弃", "mode": "en_to_zh", "question_token": q["question_token"]}
        self.assertEqual(c.post("/api/check", json=dict(base, mode="fr")).get_json()["error"]["code"], "invalid_mode")
        self.assertEqual(c.post("/api/check", json=dict(base, word_id="abc")).status_code, 400)
        self.assertEqual(c.post("/api/check", json=dict(base, user_input="  ")).status_code, 400)
        self.assertEqual(c.post("/api/check", json=dict(base, question_token=None)).status_code, 400)
        self.assertEqual(c.post("/api/check", json=dict(base, question_token="nope")).get_json()["error"]["code"],
                         "invalid_question_token")
        self.assertEqual(c.post("/api/check", json=dict(base, mode="zh_to_en")).get_json()["error"]["code"],
                         "question_mismatch")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM attempts"), 0)

    def test_next_invalid_params(self):
        c = self.client
        self.assertEqual(c.get("/api/words/next?mode=xx").status_code, 400)
        self.assertEqual(c.get("/api/words/next?kind=xx").status_code, 400)
        self.assertEqual(c.get("/api/words/next?word_ids=a,b").status_code, 400)
        self.assertEqual(c.get("/api/words/next?word_ids=99999").status_code, 404)
        self.assertEqual(c.get("/api/words/next?session_id=999").status_code, 404)

    def test_unknown_api_route_is_json(self):
        r = self.client.get("/api/nope")
        self.assertEqual(r.status_code, 404)
        self.assertIn("error", r.get_json())
        r = self.client.delete("/api/stats")
        self.assertEqual(r.status_code, 405)
        self.assertIn("error", r.get_json())


class SessionTests(AppTestCase):
    def test_session_summary_and_perfect_achievement(self):
        s = self.client.post("/api/sessions", json={"kind": "learn", "mode": "en_to_zh"}).get_json()["data"]
        unlocked = []
        for _ in range(5):
            q = self.ask(kind="learn", session_id=s["id"])
            r = self.answer(q, q["chinese"])
            unlocked += [a["code"] for a in r["achievements_unlocked"]]
        self.assertIn("first_word", unlocked)
        self.clock.advance(120)
        fin = self.client.post(f"/api/sessions/{s['id']}/finish").get_json()["data"]
        self.assertEqual((fin["answered"], fin["correct"], fin["incorrect"]), (5, 5, 0))
        self.assertEqual(fin["accuracy"], 100.0)
        self.assertEqual(fin["words_improved"], 5)
        self.assertEqual(fin["time_spent_seconds"], 120)
        self.assertIn("perfect_session", [a["code"] for a in fin["achievements_unlocked"]])
        self.assertEqual(self.client.get(f"/api/words/next?session_id={s['id']}").status_code, 409)

    def test_session_validation(self):
        self.assertEqual(self.client.post("/api/sessions", json={"kind": "x"}).status_code, 400)
        self.assertEqual(self.client.post("/api/sessions/999/finish").status_code, 404)


class WordsCrudTests(AppTestCase):
    def test_create_list_update_delete(self):
        c = self.client
        r = c.post("/api/words", json=NEW_WORD)
        self.assertEqual(r.status_code, 201, r.get_json())
        w = r.get_json()["data"]
        self.assertEqual(w["alternatives"], ["适应力强的"])
        self.assertEqual(c.post("/api/words", json=dict(NEW_WORD, english="Resilient")).status_code, 409)

        found = c.get("/api/words?search=resil").get_json()["data"]
        self.assertEqual(found["total"], 1)
        self.assertEqual(c.get("/api/words?category=adjective&difficulty=3").get_json()["data"]["total"], 1)

        r = c.put(f"/api/words/{w['id']}", json={"chinese": "能复原的", "is_starred": True})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["data"]["chinese"], "能复原的")
        self.assertEqual(c.put(f"/api/words/{w['id']}", json={"english": "abandon"}).status_code, 409)
        self.assertEqual(c.put(f"/api/words/{w['id']}", json={"bogus": 1}).status_code, 400)
        self.assertEqual(c.get("/api/words?starred=1").get_json()["data"]["total"], 1)

        # cascade: attempts + mistakes go with the word
        q = self.ask(word_ids=str(w["id"]))
        self.answer(q, "苹果")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM attempts WHERE word_id=?", (w["id"],)), 1)
        detail = c.get(f"/api/words/{w['id']}").get_json()["data"]
        self.assertEqual(len(detail["history"]), 1)
        r = c.delete(f"/api/words/{w['id']}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["data"]["removed_mistakes"], 1)
        for t in ("attempts", "mistakes", "questions"):
            self.assertEqual(self.scalar(f"SELECT COUNT(*) FROM {t} WHERE word_id=?", (w["id"],)), 0)
        self.assertEqual(c.delete(f"/api/words/{w['id']}").status_code, 404)
        self.assertEqual(c.get(f"/api/words/{w['id']}").status_code, 404)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM words"), 40)

    def test_validation(self):
        c = self.client
        bad = [
            {},
            dict(NEW_WORD, english=""),
            dict(NEW_WORD, english="abc123"),
            dict(NEW_WORD, english="a" * 65),
            dict(NEW_WORD, chinese=""),
            dict(NEW_WORD, chinese="字" * 51),
            dict(NEW_WORD, definition=""),
            dict(NEW_WORD, definition="d" * 301),
            dict(NEW_WORD, difficulty=5),
            dict(NEW_WORD, alternatives=[1, 2]),
        ]
        for b in bad:
            r = c.post("/api/words", json=b)
            self.assertEqual(r.status_code, 400, b)
            self.assertEqual(r.get_json()["error"]["code"], "validation_error")
        self.assertEqual(c.post("/api/words", data="x", content_type="text/plain").status_code, 415)
        ok = c.post("/api/words", json=dict(NEW_WORD, english="o'clock", alternatives="点钟, 钟点"))
        self.assertEqual(ok.status_code, 201)
        self.assertEqual(ok.get_json()["data"]["alternatives"], ["点钟", "钟点"])

    def test_list_params(self):
        c = self.client
        d = c.get("/api/words?page=2&page_size=15&sort=english&order=desc").get_json()["data"]
        self.assertEqual((d["total"], d["pages"], len(d["items"])), (40, 3, 15))
        for q in ("sort=evil", "order=up", "page=0", "mastery=11", "status=zzz", "page_size=1000"):
            self.assertEqual(c.get(f"/api/words?{q}").status_code, 400, q)
        self.assertEqual(c.get("/api/words?status=new").get_json()["data"]["total"], 40)
        self.assertEqual(c.get("/api/words?search=%25").get_json()["data"]["total"], 0)

    def test_star_toggle(self):
        wid = self.word_id("abandon")
        self.assertTrue(self.client.post(f"/api/words/{wid}/star").get_json()["data"]["is_starred"])
        self.assertFalse(self.client.post(f"/api/words/{wid}/star").get_json()["data"]["is_starred"])
        r = self.client.post(f"/api/words/{wid}/star", json={"starred": True})
        self.assertTrue(r.get_json()["data"]["is_starred"])
        self.assertEqual(self.client.post("/api/words/9999/star").status_code, 404)


class StatsTests(AppTestCase):
    def _play(self):
        for text in ("放弃", "苹果", "利益"):
            q = self.ask(kind="learn")
            self.answer(q, text)
        q = self.ask_for("defeat", mode="zh_to_en")
        self.answer(q, "win")

    def test_stats_match_sql(self):
        self._play()
        s = self.client.get("/api/stats").get_json()
        self.assertEqual(s["total"], self.scalar("SELECT COUNT(*) FROM words"))
        self.assertEqual(s["mastered"], self.scalar("SELECT COUNT(*) FROM words WHERE mastery_level >= 5"))
        self.assertEqual(s["mistakes"], self.scalar("SELECT COUNT(*) FROM mistakes"))
        self.assertEqual(s["answers"], self.scalar("SELECT COUNT(*) FROM attempts"))
        for key in ("total", "mastered", "mistakes", "progress"):
            self.assertIn(key, s)

        d = self.client.get("/api/dashboard").get_json()["data"]
        correct = self.scalar("SELECT COUNT(*) FROM attempts WHERE result='correct'")
        total = self.scalar("SELECT COUNT(*) FROM attempts")
        self.assertEqual(d["today"]["total"], total)
        self.assertEqual(d["today"]["correct"], correct)
        self.assertEqual(d["accuracy"], round(correct / total * 100, 1))
        self.assertEqual(d["streak"]["current"], 1)
        self.assertEqual(sum(x["total"] for x in d["weekly"]), total)
        self.assertEqual(d["library"]["mistakes"], self.scalar("SELECT COUNT(*) FROM mistakes"))

        a = self.client.get("/api/analytics?range=month").get_json()["data"]
        self.assertEqual(a["all_time"]["incorrect"], total - correct)
        self.assertEqual(sum(x["count"] for x in a["distribution"]), 40)
        self.assertEqual(len(a["series"]), 30)
        self.assertEqual(self.client.get("/api/analytics?range=year").status_code, 400)

        m = self.client.get("/api/mistakes/summary").get_json()["data"]
        self.assertEqual(m["total"], self.scalar("SELECT COUNT(*) FROM mistakes"))
        self.assertEqual(self.client.get("/api/mistakes?type=bad").status_code, 400)
        self.assertEqual(len(self.client.get("/api/mistakes?type=wrong_meaning").get_json()),
                         self.scalar("SELECT COUNT(*) FROM mistakes WHERE error_type='wrong_meaning'"))

        act = self.client.get("/api/activity?days=7").get_json()["data"]
        self.assertEqual(act[-1]["count"], total)
        self.assertEqual(self.client.get("/api/activity?days=0").status_code, 400)

        due = self.client.get("/api/review/due").get_json()["data"]["counts"]
        self.assertEqual(due["due_now"], self.scalar(
            "SELECT COUNT(*) FROM words WHERE review_count>0 AND next_review<=?", (BASE_TS,)))

    def test_repeated_mistakes_and_recommendations(self):
        for _ in range(2):
            q = self.ask_for("defeat", mode="zh_to_en")
            self.answer(q, "win")
            self.clock.advance(700)
        rep = self.client.get("/api/mistakes?repeated=1").get_json()
        self.assertEqual(len(rep), 2)
        summ = self.client.get("/api/mistakes/summary").get_json()["data"]
        self.assertEqual(summ["repeated_word_count"], 1)
        self.assertTrue(any(r["english"] == "defeat" for r in summ["recommendations"]))

    def test_timezone_offset_changes_day_grouping(self):
        self.clock.t = BASE_TS - 12 * 3600 + 60  # 2026-11-26 00:01 UTC = 2026-11-25 local at UTC-5
        q = self.ask(kind="learn")
        self.answer(q, "x")
        utc = self.client.get("/api/activity?days=2").get_json()["data"]
        ny = self.client.get("/api/activity?days=2", headers={"X-TZ-Offset": "-300"}).get_json()["data"]
        self.assertEqual(utc[-1], {"date": "2026-11-26", "count": 1, "correct": 0})
        self.assertEqual(ny[-1]["date"], "2026-11-25")
        self.assertEqual(ny[-1]["count"], 1)


class SettingsExportResetTests(AppTestCase):
    def test_settings(self):
        c = self.client
        s = c.get("/api/settings").get_json()["data"]
        self.assertEqual(s["daily_goal"], 20)
        r = c.put("/api/settings", json={"daily_goal": 30, "theme": "dark", "user_name": "  Ada  "})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["data"]["user_name"], "Ada")
        self.assertEqual(c.get("/api/settings").get_json()["data"]["daily_goal"], 30)
        for bad in ({"daily_goal": 15}, {"theme": "pink"}, {"default_mode": "x"}, {"unknown": 1},
                    {"show_similarity": "yes"}, {}, {"user_name": "x" * 41}):
            self.assertEqual(c.put("/api/settings", json=bad).status_code, 400, bad)
        q = self.client.put("/api/settings", json={"default_mode": "zh_to_en"})
        self.assertEqual(self.ask()["mode"], "zh_to_en")

    def test_export(self):
        q = self.ask_for("abandon")
        self.answer(q, "苹果")
        r = self.client.get("/api/export?format=json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r.headers["Content-Disposition"])
        data = json.loads(r.data)
        self.assertEqual(len(data["words"]), 40)
        self.assertEqual(len(data["mistakes"]), 1)
        r = self.client.get("/api/export?format=csv")
        text = r.data.decode("utf-8-sig")
        self.assertTrue(text.startswith("id,english,chinese"))
        self.assertEqual(len(text.strip().splitlines()), 41)
        self.assertEqual(self.client.get("/api/export?format=csv&table=attempts").status_code, 200)
        self.assertEqual(self.client.get("/api/export?format=xml").status_code, 400)

    def test_reset(self):
        q = self.ask_for("abandon")
        self.answer(q, "放弃")
        self.client.get("/api/achievements")
        self.assertEqual(self.client.post("/api/reset", json={}).status_code, 400)
        self.assertEqual(self.client.post("/api/reset", json={"confirm": "reset"}).status_code, 400)
        r = self.client.post("/api/reset", json={"confirm": "RESET"})
        self.assertEqual(r.status_code, 200)
        backup = os.path.join(self.tmp, r.get_json()["data"]["backup"])
        self.assertTrue(os.path.exists(backup))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM words"), 40)
        self.assertEqual(self.scalar("SELECT MAX(mastery_level) FROM words"), 0)
        for t in ("attempts", "mistakes", "sessions", "achievements"):
            self.assertEqual(self.scalar(f"SELECT COUNT(*) FROM {t}"), 0)
        import sqlite3
        b = sqlite3.connect(backup)
        self.assertEqual(b.execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 1)
        b.close()


class AchievementTests(AppTestCase):
    def test_list_has_progress(self):
        items = self.client.get("/api/achievements").get_json()["data"]["items"]
        self.assertEqual(len(items), 8)
        m10 = next(i for i in items if i["code"] == "mastered_10")
        self.assertEqual((m10["progress"], m10["target"], m10["unlocked"]), (0, 10, False))

    def test_error_recovery_progress(self):
        q = self.ask_for("abandon")
        self.answer(q, "苹果")
        self.clock.advance(700)
        q = self.ask_for("abandon")
        self.answer(q, "放弃")
        items = self.client.get("/api/achievements").get_json()["data"]["items"]
        rec = next(i for i in items if i["code"] == "error_recovery")
        self.assertEqual(rec["progress"], 1)

    def test_streak_7(self):
        for day in range(7):
            q = self.ask(practice=1)
            self.answer(q, "x")
            self.clock.advance(86400)
        self.clock.advance(-86400)
        codes = [i["code"] for i in self.client.get("/api/achievements").get_json()["data"]["items"] if i["unlocked"]]
        self.assertIn("streak_7", codes)


class IndexTests(AppTestCase):
    def test_index_and_static(self):
        for url in ("/", "/static/js/app.js", "/static/css/app.css", "/static/js/components/quiz.js"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            r.close()


if __name__ == "__main__":
    unittest.main()
