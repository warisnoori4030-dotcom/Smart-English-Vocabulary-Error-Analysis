"""Spaced repetition rules and next-word selection."""
from .checking import CORRECT, SPELLING

MAX_MASTERY = 10
MASTERED_LEVEL = 5
DAY = 86400
# New mastery level after a correct answer -> days until next review.
INTERVAL_DAYS = {1: 1, 2: 3, 3: 7, 4: 14, 5: 30, 6: 60}
LONG_INTERVAL_DAYS = 90  # level 7+
SPELLING_DELAY = 3600     # 1 hour
WRONG_DELAY = 600         # 10 minutes


def clamp(level):
    return max(0, min(MAX_MASTERY, int(level or 0)))


def interval_days(level):
    if level <= 0:
        return 0
    return INTERVAL_DAYS.get(level, LONG_INTERVAL_DAYS)


def schedule(result, mastery, now, old_next_review=0, practice=False):
    """Return (new_mastery, next_review_ts) for an answer.

    practice=True (word was not due): mastery still moves, but next_review is
    never pulled earlier than it already was.
    """
    mastery = clamp(mastery)
    if result == CORRECT:
        new_level = clamp(mastery + 1)
        next_review = now + interval_days(new_level) * DAY
    elif result == SPELLING:
        new_level = mastery
        next_review = now + SPELLING_DELAY
    else:
        new_level = clamp(mastery - 1)
        next_review = now + WRONG_DELAY
    if practice and old_next_review:
        next_review = max(int(old_next_review), next_review)
    return new_level, next_review


def word_status(row, now):
    """'new' | 'due' | 'scheduled' for a words row."""
    if not row["review_count"]:
        return "new"
    return "due" if row["next_review"] <= now else "scheduled"


# Candidate ordering used by /api/words/next ---------------------------------
# priority: overdue reviews (most overdue first) -> new words -> starred -> lowest mastery
LEARN_SQL = """
SELECT * FROM words
WHERE ((review_count > 0 AND next_review <= :now) OR review_count = 0)
  {extra}
ORDER BY CASE WHEN review_count > 0 THEN 0 ELSE 1 END,
         CASE WHEN review_count > 0 THEN next_review END ASC,
         is_starred DESC, mastery_level ASC, id ASC
LIMIT 1
"""

REVIEW_SQL = """
SELECT * FROM words
WHERE review_count > 0 AND next_review <= :now
  {extra}
ORDER BY next_review ASC, mastery_level ASC, id ASC
LIMIT 1
"""

# Practice: any word; due/new first, then starred, lowest mastery, longest since reviewed.
PRACTICE_SQL = """
SELECT * FROM words
WHERE 1 = 1 {extra}
ORDER BY CASE WHEN (review_count > 0 AND next_review <= :now) THEN 0
              WHEN review_count = 0 THEN 1 ELSE 2 END,
         is_starred DESC, mastery_level ASC, last_reviewed ASC, id ASC
LIMIT 1
"""
