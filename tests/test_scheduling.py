import unittest

from helpers import AppTestCase, BASE_TS
from lingua.checking import CONFUSION, CORRECT, SPELLING, WRONG
from lingua.scheduling import DAY, schedule


class ScheduleRuleTests(unittest.TestCase):
    def test_correct_intervals(self):
        expected = {0: 1, 1: 3, 2: 7, 3: 14, 4: 30, 5: 60, 6: 90, 7: 90, 9: 90, 10: 90}
        for level, days in expected.items():
            new, nxt = schedule(CORRECT, level, BASE_TS)
            self.assertEqual(new, min(level + 1, 10))
            self.assertEqual(nxt, BASE_TS + days * DAY, level)

    def test_mastery_clamped(self):
        self.assertEqual(schedule(CORRECT, 10, BASE_TS)[0], 10)
        self.assertEqual(schedule(CORRECT, 25, BASE_TS)[0], 10)
        self.assertEqual(schedule(WRONG, 0, BASE_TS)[0], 0)

    def test_spelling_one_hour(self):
        self.assertEqual(schedule(SPELLING, 4, BASE_TS), (4, BASE_TS + 3600))

    def test_wrong_ten_minutes(self):
        self.assertEqual(schedule(WRONG, 4, BASE_TS), (3, BASE_TS + 600))
        self.assertEqual(schedule(CONFUSION, 4, BASE_TS), (3, BASE_TS + 600))

    def test_practice_never_pulls_review_earlier(self):
        far = BASE_TS + 50 * DAY
        self.assertEqual(schedule(WRONG, 6, BASE_TS, far, practice=True), (5, far))
        self.assertEqual(schedule(CORRECT, 1, BASE_TS, far, practice=True)[1], far)


class SchedulingFlowTests(AppTestCase):
    def test_review_word_not_returned_until_due(self):
        q = self.ask_for("abandon")
        self.assertEqual(q["kind"], "new")
        res = self.answer(q, "放弃")
        self.assertEqual(res["next_review"], BASE_TS + DAY)
        wid = q["id"]
        r = self.client.get("/api/words/next?kind=review").get_json()
        self.assertTrue(r["nothing_due"])
        self.assertEqual(r["next_due_at"], BASE_TS + DAY)
        self.clock.advance(DAY)
        r = self.client.get("/api/words/next?kind=review").get_json()
        self.assertEqual(r["id"], wid)
        self.assertEqual(r["kind"], "review")

    def test_due_ordering_most_overdue_first(self):
        # word A due in 1 day, word B wrong -> due in 10 min; after 2 days both due, A is more overdue? no:
        a, b = self.ask_for("abandon"), None
        self.answer(a, "放弃")                    # due BASE+1d
        self.clock.advance(3600)
        b = self.ask_for("benefit")
        self.answer(b, "苹果")                    # wrong -> due BASE+1h+10min
        self.clock.advance(2 * DAY)
        due = self.client.get("/api/review/due").get_json()["data"]["items"]
        self.assertEqual([w["english"] for w in due], ["benefit", "abandon"])
        self.assertGreater(due[0]["overdue_seconds"], due[1]["overdue_seconds"])
        q = self.ask(kind="learn")
        self.assertEqual(q["english"], "benefit")  # overdue reviews come before new words

    def test_learn_priority_new_then_starred(self):
        cid = self.word_id("compare")
        self.client.post(f"/api/words/{cid}/star")
        q = self.ask(kind="learn")
        self.assertEqual(q["english"], "compare")   # starred new word first among new words

    def test_exclude_just_answered(self):
        q = self.ask(kind="learn")
        self.answer(q, "x")
        self.clock.advance(601)                      # now due again
        q2 = self.ask(kind="learn", exclude=q["id"])
        self.assertNotEqual(q2["id"], q["id"])

    def test_practice_answers_logged_but_not_rescheduled_earlier(self):
        q = self.ask_for("abandon")
        self.answer(q, "放弃")
        before = self.scalar("SELECT next_review FROM words WHERE english='abandon'")
        p = self.ask(practice=1, word_ids=str(q["id"]))
        self.assertTrue(p["practice"])
        res = self.answer(p, "苹果")
        self.assertEqual(res["next_review"], before)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM attempts WHERE question_kind='practice'"), 1)


if __name__ == "__main__":
    unittest.main()
