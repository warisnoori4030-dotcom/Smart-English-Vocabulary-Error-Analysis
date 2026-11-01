import sqlite3
import difflib
import time
from flask import Flask, request, jsonify, send_file

app = Flask(__name__)
DB_PATH = "vocab.db"

SEED_WORDS = [
    ("abandon", "放弃", "to leave completely; to desert"),
    ("benefit", "利益", "an advantage or profit gained from something"),
    ("capable", "有能力的", "having the ability or skill to do something"),
    ("defeat", "击败", "to win a victory over someone"),
    ("eager", "渴望的", "wanting to do something very much"),
    ("famous", "著名的", "known about by many people"),
    ("gather", "聚集", "to come together or bring things together"),
    ("handle", "处理", "to deal with or manage a situation"),
    ("ignore", "忽视", "to refuse to pay attention to"),
    ("judge", "判断", "to form an opinion about something"),
    ("knowledge", "知识", "information and understanding gained through learning"),
    ("launch", "发射", "to send something into the sky or space"),
    ("maintain", "维持", "to keep something in good condition"),
    ("necessary", "必要的", "needed or required"),
    ("obtain", "获得", "to get or acquire something"),
    ("perform", "执行", "to carry out or do an action"),
    ("quality", "质量", "how good or bad something is"),
    ("recognize", "认出", "to identify someone or something from before"),
    ("satisfy", "满足", "to give someone what they want or need"),
    ("travel", "旅行", "to go from one place to another"),
    ("accept", "接受", "to agree to take something offered"),
    ("believe", "相信", "to think that something is true"),
    ("create", "创造", "to make something new"),
    ("discover", "发现", "to find something for the first time"),
    ("explain", "解释", "to make something clear or easy to understand"),
    ("follow", "跟随", "to go or come after someone or something"),
    ("happen", "发生", "to take place or occur"),
    ("imagine", "想象", "to form a picture or idea in your mind"),
    ("listen", "听", "to pay attention to sounds"),
    ("mention", "提及", "to speak or write about something briefly"),
    ("notice", "注意到", "to become aware of something"),
    ("produce", "生产", "to make or grow something"),
    ("remember", "记得", "to keep information in your memory"),
    ("suggest", "建议", "to put forward an idea or plan"),
    ("understand", "理解", "to know the meaning of something"),
    ("visit", "参观", "to go to see a person or place"),
    ("wonder", "想知道", "to think about or ask yourself something"),
    ("achieve", "实现", "to successfully complete or reach a goal"),
    ("borrow", "借", "to take and use something that belongs to someone else"),
    ("compare", "比较", "to examine how things are similar or different"),
]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS words (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            english TEXT NOT NULL,
            chinese TEXT NOT NULL,
            definition TEXT NOT NULL,
            mastery_level INTEGER DEFAULT 0,
            review_count INTEGER DEFAULT 0,
            next_review INTEGER DEFAULT 0,
            last_reviewed INTEGER DEFAULT 0
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mistakes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            word_id INTEGER NOT NULL,
            user_input TEXT NOT NULL,
            correct_word TEXT NOT NULL,
            error_type TEXT NOT NULL,
            similarity REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (word_id) REFERENCES words(id)
        )
    """)
    cur.execute("SELECT COUNT(*) FROM words")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO words (english, chinese, definition) VALUES (?, ?, ?)",
            SEED_WORDS,
        )
    conn.commit()
    conn.close()


def classify_error(user_input, correct, similarity):
    if user_input == correct:
        return "correct", "Correct! Well done. (回答正确)"
    if similarity > 0.8:
        return "spelling_error", "Spelling Error (拼写失误) - high similarity, the word is very close but not spelled correctly."
    if similarity > 0.6:
        return "similar_word_confusion", "Similar Word Confusion (形近词混淆) - you typed a different word that looks similar."
    return "wrong_meaning", "Wrong Meaning Error (词义答错) - a completely unrelated word."


def schedule_review(mastery_level, review_count):
    intervals = [0, 1, 3, 7, 14, 30, 60, 90]
    idx = min(mastery_level, len(intervals) - 1)
    return int(time.time()) + intervals[idx] * 86400


@app.route("/")
def index():
    return send_file("index.html")


@app.route("/api/words/next", methods=["GET"])
def next_word():
    conn = get_db()
    word = conn.execute(
        """SELECT * FROM words
           ORDER BY mastery_level ASC, review_count ASC, id ASC LIMIT 1"""
    ).fetchone()
    conn.close()
    if word is None:
        return jsonify({"error": "no words"}), 404
    return jsonify(dict(word))


@app.route("/api/check", methods=["POST"])
def check():
    data = request.get_json()
    word_id = data.get("word_id")
    user_input = (data.get("user_input") or "").strip()
    mode = data.get("mode", "en_to_zh")

    conn = get_db()
    word = conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
    if word is None:
        conn.close()
        return jsonify({"error": "word not found"}), 404

    if mode == "en_to_zh":
        correct = word["chinese"]
    else:
        correct = word["english"].lower()
        user_input = user_input.lower()
    similarity = difflib.SequenceMatcher(None, user_input, correct).ratio()
    result, message = classify_error(user_input, correct, similarity)

    now = int(time.time())
    new_review_count = word["review_count"] + 1

    if result == "correct":
        new_level = word["mastery_level"] + 1
        next_review = schedule_review(new_level, new_review_count)
        conn.execute(
            """UPDATE words SET mastery_level = ?, review_count = ?,
               next_review = ?, last_reviewed = ? WHERE id = ?""",
            (new_level, new_review_count, next_review, now, word_id),
        )
    elif result == "spelling_error":
        new_level = word["mastery_level"]
        next_review = now + 3600
        conn.execute(
            """UPDATE words SET review_count = ?, next_review = ?, last_reviewed = ? WHERE id = ?""",
            (new_review_count, next_review, now, word_id),
        )
    else:
        new_level = max(0, word["mastery_level"] - 1)
        next_review = now + 600
        conn.execute(
            """UPDATE words SET mastery_level = ?, review_count = ?,
               next_review = ?, last_reviewed = ? WHERE id = ?""",
            (new_level, new_review_count, next_review, now, word_id),
        )

    if result != "correct":
        conn.execute(
            """INSERT INTO mistakes
               (word_id, user_input, correct_word, error_type, similarity)
               VALUES (?, ?, ?, ?, ?)""",
            (word_id, user_input, correct, result, similarity),
        )

    conn.commit()
    conn.close()
    return jsonify({
        "result": result,
        "message": message,
        "similarity": round(similarity, 3),
        "correct_word": correct if result != "correct" else None,
    })


@app.route("/api/mistakes", methods=["GET"])
def mistakes():
    conn = get_db()
    rows = conn.execute(
        """SELECT m.*, w.chinese, w.english, w.definition FROM mistakes m
           JOIN words w ON m.word_id = w.id
           ORDER BY m.created_at DESC"""
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/stats", methods=["GET"])
def stats():
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM words").fetchone()[0]
    mastered = conn.execute("SELECT COUNT(*) FROM words WHERE mastery_level >= 5").fetchone()[0]
    mistake_count = conn.execute("SELECT COUNT(*) FROM mistakes").fetchone()[0]
    conn.close()
    return jsonify({
        "total": total,
        "mastered": mastered,
        "mistakes": mistake_count,
        "progress": round(mastered / total * 100, 1) if total else 0,
    })


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
