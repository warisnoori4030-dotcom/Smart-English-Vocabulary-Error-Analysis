# Lingua Pro — Smart English Vocabulary & Error Analysis

A local vocabulary trainer for Chinese-speaking learners of English. It checks answers in both directions (EN → 中文 and 中文 → EN), classifies every mistake, schedules reviews with spaced repetition, and shows your progress with real data only.

**Stack:** Flask 3 + SQLite on the backend, and Vue 3 + Bootstrap 5.3 + Chart.js loaded from pinned CDN versions on the frontend. There is no build step, and Flask is the only Python dependency.

---

## Running the app

```bash
pip install -r requirements.txt      # flask==3.0.3
python app.py                        # → http://127.0.0.1:5000
```

- You can start it from **any working directory**, e.g. `python "D:/…/Experiment 5/app.py"`. The database path resolves against the project folder, so it always uses the project's `vocab.db`.
- `flask --app app run` also works, because the database is initialised inside `create_app()`.
- The browser needs internet access to load Vue, Bootstrap, Bootstrap Icons and Chart.js from jsDelivr.

| Environment variable | Default | Meaning |
|---|---|---|
| `LINGUA_DEBUG` | off | `1` enables Flask debug mode and debug logging |
| `LINGUA_DB` | `vocab.db` | Database path (relative paths resolve against the project folder) |
| `LINGUA_HOST` / `LINGUA_PORT` | `127.0.0.1` / `5000` | Bind address |

### Run the tests

```bash
python -m unittest discover -s tests
```

The tests use the standard library only. Each test works on a temporary database with a fake clock. The migration test runs against a copy of the real pre-migration database: `vocab.db` while it is still v0, otherwise the `vocab.backup-*.db` the migration created. If neither exists, it builds a synthetic v0 database instead.

---

## Upgrading an existing database

On the first start, a v0 database (the original `words` + `mistakes` schema) is migrated to **schema v1** automatically:

1. The database is copied to `vocab.backup-YYYYMMDD-HHMMSS.db` (SQLite online-backup API).
2. The whole migration runs in **one transaction**, so it either finishes completely or changes nothing.
3. Only `ALTER TABLE … ADD COLUMN` and new tables are used. No rows are deleted. The only rewrite of existing values is clamping `mastery_level` to 0–10.
4. Each existing mistake becomes an *incorrect* row in `attempts`, keeping its original timestamp. Past correct answers were never recorded, so they are **not** invented.
5. Seed words get example sentences, common alternative translations and a part-of-speech category, but only in fields that are still empty.
6. `PRAGMA user_version` is set to `1`. Restarting is a no-op: no new backup and no duplicate rows.

**Reset progress** (Settings, or `POST /api/reset`) also writes a backup first. It clears mastery, schedule, answers, mistakes, sessions and achievements, and keeps your words and settings.

---

## Features

| Page | What it does |
|---|---|
| **Dashboard** | Greeting with your name; totals for words, mastered, remaining and mistakes; accuracy; daily-goal ring (10/20/30/50, changeable in place); streak; review queue; recent activity; this week's chart; a recommended next step (e.g. “6 words overdue — start review”). |
| **Learn** | Direction toggle (switching loads a new word); flashcard with definition and example sentence. The example is hidden in EN→中文 if it contains the answer, and the target word is blanked in 中文→EN. Pronunciation uses the Web Speech API, and the button is hidden if the browser doesn't support it. The input locks after you submit, and Enter then moves to the next word. Feedback shows the result, explanation, correct answer, accepted alternatives, similarity, mastery before → after and next review. Ending a session shows a summary: answered, correct, incorrect, accuracy, words improved, time spent, newly mastered. |
| **Smart Review** | Due now / overdue / reviewed today / review accuracy, the due list (most overdue first), and a session progress bar. When nothing is due, it shows the next due time and a **Practice anyway** button. |
| **Error Analysis** | Totals per category, a 30-day trend chart, most-missed words, recommendations built from repeated mistakes, and a filterable log (all / spelling / confusion / wrong meaning / repeated). Each entry shows your answer, the correct answer, similarity and local date/time. **Practise these words** starts a session with them. |
| **Library** | Search, filters (status, category, difficulty, starred), sorting and pagination. Desktop shows a table and mobile shows cards. Add/edit uses a validated form, delete asks for confirmation, and the detail view shows mastery, schedule and full attempt history. Starred words can be practised separately. |
| **Analytics** | Mastery %, accuracy, weekly/monthly answers and accuracy charts, a 26-week activity heatmap, mastery distribution (0–10), most difficult and most improved words, and review completion. Empty states appear wherever there isn't enough data. Every chart can switch to a table view. |
| **Achievements** | First Word Learned · 10 / 50 / 100 Words Mastered · First Perfect Session (≥ 5 questions, 100 %) · 7- and 30-Day Streak · Error Recovery Champion (10 previously-missed words later answered correctly). These are evaluated after every answer and session, a toast appears on unlock, and locked ones show progress. |
| **Settings** | Name, daily goal, default direction, show similarity, auto-pronounce, theme (light / dark / system), in-app reminders, and browser notifications (only once permission is granted). Export as JSON or CSV, and reset progress (requires typing `RESET`). |

The light and dark themes use their own CSS variables. Chart colours were checked for colour-blind separation in both themes, so correct/incorrect are indigo/orange rather than green/red. The UI is keyboard accessible: visible focus, ARIA labels, Esc closes dialogs, and focus stays inside an open dialog. Times are stored in UTC and displayed in your local time zone.

---

## How answers are checked

The four categories are `correct`, `spelling_error`, `similar_word_confusion` and `wrong_meaning`. Every answer stores the raw `difflib.SequenceMatcher` ratio.

**中文 → EN (English answer).** The input is lowercased and trimmed, whitespace is collapsed, surrounding punctuation is stripped, and hyphen and space are treated as equal.
- *Correct* — exact match after normalisation (`Abandon ` → correct).
- *Spelling error* — ratio > 0.8 **and** edit distance ≤ max(1, len // 4) (`abandn` → spelling).
- *Similar word confusion* — ratio > 0.6 (`bat` for `cat`), or the input is **another word in your library** (the explanation names that word and its meaning).
- *Wrong meaning* — anything else (`win` for `defeat`).

**EN → 中文 (Chinese answer).** All whitespace and ASCII/full-width punctuation are stripped. The stored translation is split on `；;，,、/` and merged with the word's alternatives to form the accepted set. A trailing `的` is optional (`著名` = `著名的`).
- *Correct* — matches any accepted form. A non-primary match says “Accepted alternative translation” (`抛弃` for abandon, `好处` for benefit).
- *Spelling error* — same length (≥ 2) as an accepted form with exactly one different character (`机败` vs `击败`).
- *Similar word confusion* — shares a character with an accepted form, contains it or is contained in it (`放` vs `放弃`), or is the meaning of another library word.
- *Wrong meaning* — anything else.

## Spaced repetition

| Result | Mastery | Next review |
|---|---|---|
| Correct | +1 (max 10) | by new level: 1 → 1 d, 2 → 3 d, 3 → 7 d, 4 → 14 d, 5 → 30 d, 6 → 60 d, 7+ → 90 d |
| Spelling error | unchanged | in 1 hour |
| Confusion / wrong meaning | −1 (min 0) | in 10 minutes |

A word is **mastered** at level 5.

**Next word priority:** overdue reviews (most overdue first) → new words → starred → lowest mastery. Review mode only returns due words, and the word you just answered is excluded. When nothing is due, the API returns `{"nothing_due": true, "next_due_at": …}`. Practice (`?practice=1`) can serve any word; those answers are logged, but they never move `next_review` *earlier* than it already was.

**Resubmit protection:** every question carries a single-use `question_token`. The UI locks the input after submitting, and the server answers a second submission for the same token with **409 `already_answered`**, so mastery can't be farmed.

**Daily goal** counts answers logged today. **Streaks** count consecutive local days with at least one answer.

---

## Database schema (v1)

`words` (original columns kept)

| Column | Type | Notes |
|---|---|---|
| id, english, chinese, definition | | original |
| mastery_level | INTEGER | 0–10 |
| review_count | INTEGER | answers scored for this word |
| next_review, last_reviewed | INTEGER | Unix seconds (UTC) |
| alternatives | TEXT | JSON list of accepted translations |
| example_sentence, category, notes | TEXT | |
| difficulty | INTEGER | 1–3, default 2 |
| is_starred | INTEGER | 0/1 |
| created_at, updated_at | TEXT | UTC; NULL for words that existed before v1 (real date unknown) |

`mistakes`: the original columns (`created_at` is UTC text), plus `mode` (backfilled: `zh_to_en` if the correct word is the English word, otherwise `en_to_zh`) and `attempt_id` (→ `attempts.id`).

New tables:

| Table | Columns |
|---|---|
| `attempts` | id, word_id (FK, ON DELETE CASCADE), session_id (FK), mode, user_input, correct_answer, result, similarity, mastery_before, mastery_after, question_kind (`new`/`review`/`practice`; NULL for backfilled rows), created_at |
| `sessions` | id, kind (`learn`/`review`/`practice`/`mistakes`), mode, started_at, ended_at, total, correct |
| `achievements` | code PK, unlocked_at |
| `settings` | key PK, value (JSON) |
| `questions` | token PK, word_id, mode, kind, session_id, issued_at, answered_at, attempt_id (single-use question tokens) |

Indexes: `words(next_review)`, `words(mastery_level)`, UNIQUE `words(lower(english))`, `mistakes(word_id, created_at)`, `attempts(created_at)`, `attempts(word_id)`, `attempts(session_id)`, `questions(issued_at)`. Foreign keys are enforced (`PRAGMA foreign_keys = ON`) on every connection.

---

## API

The original endpoints keep their response shape; new fields were only added. New endpoints return `{"data": …}`. Every error is JSON: `{"error": {"code": "…", "message": "…"}}` with status 400 / 404 / 405 / 409 / 415 / 500, and stack traces are never sent to the client. Send `X-TZ-Offset: <minutes east of UTC>` (the frontend does this) so that “today”, streaks and charts use your local day.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | App shell |
| GET | `/api/words/next` | Next question (flat word object + `question_token`, `kind`, `practice`, `due`). Params: `mode`, `kind=learn\|review\|practice`, `practice=1`, `exclude`, `word_ids=1,2`, `session_id` |
| POST | `/api/check` | `{word_id, user_input, mode, question_token}` → result, message, explanation, similarity, correct_word, accepted_answers, matched_alternative, mastery_before, mastery_after, next_review, attempt_id, achievements_unlocked |
| GET | `/api/stats` | `total, mastered, mistakes, progress` + remaining, new, due_now, answers, accuracy |
| GET | `/api/mistakes` | Bare array (original contract). Params: `type`, `repeated=1`, `word_id`, `limit` |
| GET | `/api/mistakes/summary` | Per-type totals, most missed, repeated, 30-day trend, recommendations |
| GET | `/api/words` | Params: `search, category, difficulty, mastery (3 or 0-4), status (new\|learning\|mastered\|due), starred, sort (english\|mastery\|next_review\|created\|reviews\|difficulty\|last_reviewed\|id), order, page, page_size` |
| POST | `/api/words` | Create (english 1–64 letters/space/hyphen/apostrophe, chinese 1–50, definition ≤ 300; duplicate → 409) |
| GET / PUT / DELETE | `/api/words/<id>` | Detail with attempt history / partial update / delete (also removes its attempts and mistakes) |
| POST | `/api/words/<id>/star` | Toggle, or `{"starred": true}` |
| GET | `/api/review/due` | Due words (most overdue first) + counts: due_now, overdue, due_today, completed_today, review accuracy, next_due_at |
| POST | `/api/sessions` | `{kind, mode}` → new session |
| POST | `/api/sessions/<id>/finish` | Ends the session and returns its summary |
| GET | `/api/dashboard` | Everything the dashboard shows |
| GET | `/api/analytics?range=week\|month` | Series, distribution, difficult/improved words, review completion |
| GET | `/api/activity?days=N` | Answers per local day (1–366) |
| GET | `/api/achievements` | All achievements with progress (evaluates first) |
| GET / PUT | `/api/settings` | daily_goal ∈ {10,20,30,50}, default_mode, theme, user_name ≤ 40, notifications, browser_notifications, show_similarity, auto_pronounce |
| GET | `/api/export?format=json` | Full JSON download; `format=csv&table=words\|mistakes\|attempts` for CSV |
| POST | `/api/reset` | `{"confirm": "RESET"}` → backs up, then resets progress |

---

## Project layout

```
app.py                     entry point (create_app + run)
lingua/
  __init__.py              app factory, config, logging, JSON error handlers
  db.py                    per-request connection, PRAGMAs, transactions, backups
  migrations.py            user_version migrations (v0 → v1)
  seed.py                  40 seed words + examples / alternatives / categories
  checking.py              answer checking (EN + ZH)
  scheduling.py            spaced-repetition rules + next-word queries
  timeutil.py              UTC storage, client-timezone day boundaries, test clock
  services/                stats, analytics, achievements, streaks, settings
  api/                     blueprints: words, learn, review, mistakes, analytics, settings
static/css/app.css         design tokens + components (light/dark)
static/js/                 app.js, api.js, util.js, components/*.js
index.html                 app shell
tests/                     unittest suite
```

## Known limitations

- Single user, no login. Meant to run locally (Flask's development server).
- Needs internet for the CDN assets (no offline bundle).
- Pronunciation depends on the browser's speech voices. Browser notifications only fire while the app is open; there is no background push.
- Answer history before v1 contains only the 5 recorded mistakes. Earlier correct answers (e.g. the 8 reviews on “benefit”) were never logged, so accuracy and streak statistics start from what was recorded.
- Chinese checking is rule-based: synonyms that aren't in a word's alternatives are marked wrong. Add them in the Library.
