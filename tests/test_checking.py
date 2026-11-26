import unittest

from helpers import PROJECT_DIR  # noqa: F401  (sets sys.path)
from lingua.checking import (CONFUSION, CORRECT, SPELLING, WRONG, check_answer, levenshtein,
                             normalize_en, normalize_zh)
from lingua.seed import SEED_EXTRAS, SEED_WORDS
import json


def make_library():
    lib = []
    for i, (en, zh, d) in enumerate(SEED_WORDS, 1):
        alts = SEED_EXTRAS.get(en, ("", [], ""))[1]
        lib.append({"id": i, "english": en, "chinese": zh, "definition": d,
                    "alternatives": json.dumps(alts, ensure_ascii=False)})
    lib.append({"id": 100, "english": "cat", "chinese": "猫", "definition": "a small animal", "alternatives": "[]"})
    return lib


LIB = make_library()
W = {w["english"]: w for w in LIB}


def check(english, text, mode):
    return check_answer(W[english], text, mode, LIB)


class EnglishCheckingTests(unittest.TestCase):
    def test_spelling_error(self):
        r = check("abandon", "abandn", "zh_to_en")
        self.assertEqual(r["result"], SPELLING)
        self.assertGreater(r["similarity"], 0.8)

    def test_case_and_whitespace_is_correct(self):
        self.assertEqual(check("abandon", "  Abandon ", "zh_to_en")["result"], CORRECT)
        self.assertEqual(check("abandon", "abandon.", "zh_to_en")["result"], CORRECT)

    def test_hyphen_space_equivalent(self):
        self.assertEqual(normalize_en("well-known"), normalize_en("well   known"))

    def test_bat_vs_cat_is_confusion(self):
        r = check("cat", "bat", "zh_to_en")
        self.assertEqual(r["result"], CONFUSION)
        self.assertAlmostEqual(r["similarity"], 0.667, places=3)

    def test_other_library_word_is_confusion(self):
        r = check("accept", "achieve", "zh_to_en")
        self.assertEqual(r["result"], CONFUSION)
        self.assertIn("different word in your library", r["explanation"])

    def test_wrong_meaning(self):
        r = check("defeat", "win", "zh_to_en")
        self.assertEqual(r["result"], WRONG)

    def test_distance_rule(self):
        # High ratio but too many edits for a short word -> not a spelling error.
        self.assertEqual(levenshtein("abandon", "abandn"), 1)
        r = check("handle", "handel", "zh_to_en")  # transposition = 2 edits, len 6 -> max 1
        self.assertNotEqual(r["result"], SPELLING)

    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            check_answer(W["abandon"], "x", "fr_to_en")


class ChineseCheckingTests(unittest.TestCase):
    def test_alternative_is_correct(self):
        r = check("abandon", "抛弃", "en_to_zh")
        self.assertEqual(r["result"], CORRECT)
        self.assertEqual(r["matched_alternative"], "抛弃")
        self.assertIn("Accepted alternative", r["explanation"])

    def test_primary_is_correct(self):
        r = check("abandon", " 放弃。", "en_to_zh")
        self.assertEqual(r["result"], CORRECT)
        self.assertIsNone(r["matched_alternative"])

    def test_benefit_haochu(self):
        self.assertEqual(check("benefit", "好处", "en_to_zh")["result"], CORRECT)

    def test_one_wrong_character_is_spelling(self):
        r = check("defeat", "机败", "en_to_zh")
        self.assertEqual(r["result"], SPELLING)
        self.assertIn("击", r["explanation"])

    def test_partial_is_confusion(self):
        self.assertEqual(check("abandon", "放", "en_to_zh")["result"], CONFUSION)

    def test_unrelated_is_wrong(self):
        self.assertEqual(check("abandon", "苹果", "en_to_zh")["result"], WRONG)

    def test_other_library_meaning_is_confusion(self):
        r = check("believe", "接受", "en_to_zh")
        self.assertEqual(r["result"], CONFUSION)
        self.assertIn("accept", r["explanation"])

    def test_optional_de_suffix(self):
        self.assertEqual(check("famous", "著名", "en_to_zh")["result"], CORRECT)

    def test_split_stored_translation(self):
        w = {"id": 999, "english": "x", "chinese": "甲；乙、丙", "definition": "d", "alternatives": ""}
        self.assertEqual(check_answer(w, "丙", "en_to_zh")["result"], CORRECT)

    def test_normalize_zh(self):
        self.assertEqual(normalize_zh(" 放 弃！ "), "放弃")


if __name__ == "__main__":
    unittest.main()
