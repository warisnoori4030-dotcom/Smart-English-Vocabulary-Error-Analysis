"""Seed vocabulary (the original 40 words) plus example sentences, common
alternative Chinese translations and a part-of-speech category.

Extras are only written into rows whose new fields are still empty, so user
edits are never overwritten.
"""
import json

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

# english -> (example sentence, alternative translations, category)
SEED_EXTRAS = {
    "abandon": ("They had to abandon the car and walk the rest of the way.", ["抛弃", "舍弃", "遗弃"], "verb"),
    "benefit": ("One benefit of living in the city is the public transport.", ["好处", "益处"], "noun"),
    "capable": ("She is capable of solving the problem on her own.", ["能干的", "有才能的"], "adjective"),
    "defeat": ("Our team hopes to defeat the champions this weekend.", ["打败", "战胜", "挫败"], "verb"),
    "eager": ("The students were eager to start the experiment.", ["热切的", "急切的", "渴求的"], "adjective"),
    "famous": ("Paris is famous for its museums and cafés.", ["有名的", "出名的", "闻名的"], "adjective"),
    "gather": ("Let's gather everyone in the hall before the meeting.", ["收集", "集合", "召集"], "verb"),
    "handle": ("He knows how to handle difficult customers calmly.", ["应付", "对付", "处置"], "verb"),
    "ignore": ("Please don't ignore the warning signs on the road.", ["忽略", "无视", "不理会"], "verb"),
    "judge": ("It is hard to judge a person by their first impression.", ["评判", "断定", "判定"], "verb"),
    "knowledge": ("Reading widely is a good way to expand your knowledge.", ["学识", "学问"], "noun"),
    "launch": ("The agency plans to launch a new satellite next year.", ["发起", "推出", "启动"], "verb"),
    "maintain": ("It is important to maintain your bike so it runs well.", ["保持", "维护", "保养"], "verb"),
    "necessary": ("Is it necessary to bring a passport for this trip?", ["必需的", "必须的"], "adjective"),
    "obtain": ("You need to obtain a visa before you go abroad.", ["得到", "取得", "获取"], "verb"),
    "perform": ("The surgeon will perform the operation tomorrow morning.", ["履行", "完成", "进行"], "verb"),
    "quality": ("This shop sells clothes of very high quality.", ["品质", "素质"], "noun"),
    "recognize": ("I didn't recognize her at first with her new haircut.", ["认识", "识别", "辨认"], "verb"),
    "satisfy": ("Nothing seems to satisfy him; he always wants more.", ["使满意", "使满足"], "verb"),
    "travel": ("I would love to travel around the world one day.", ["旅游", "出行", "游历"], "verb"),
    "accept": ("Please accept this small gift as a thank-you.", ["接纳", "收下"], "verb"),
    "believe": ("I believe that hard work always pays off.", ["认为", "信任"], "verb"),
    "create": ("The artist wants to create something completely new.", ["创建", "创作"], "verb"),
    "discover": ("Scientists hope to discover a cure for the disease.", ["发觉", "发掘", "找到"], "verb"),
    "explain": ("Can you explain this grammar rule to me again?", ["说明", "阐明", "讲解"], "verb"),
    "follow": ("Follow me and I will show you the way.", ["跟着", "追随", "遵循"], "verb"),
    "happen": ("Accidents can happen when people drive too fast.", ["出现"], "verb"),
    "imagine": ("Imagine a world without electricity.", ["设想", "想像", "料想"], "verb"),
    "listen": ("Listen carefully to the teacher's instructions.", ["倾听", "聆听", "听取"], "verb"),
    "mention": ("Did she mention when she would arrive?", ["提到", "提起", "说起"], "verb"),
    "notice": ("Did you notice the new painting in the hallway?", ["注意", "察觉", "留意"], "verb"),
    "produce": ("This factory can produce a thousand cars a month.", ["制造", "产生", "出产"], "verb"),
    "remember": ("I can't remember where I put my keys.", ["记住", "记起", "想起"], "verb"),
    "suggest": ("I suggest we leave early to avoid the traffic.", ["提议", "提出"], "verb"),
    "understand": ("I don't understand why the bus is late again.", ["明白", "懂得", "了解"], "verb"),
    "visit": ("We plan to visit our grandparents next weekend.", ["拜访", "访问", "探望"], "verb"),
    "wonder": ("I wonder what the weather will be like tomorrow.", ["纳闷", "好奇", "疑惑"], "verb"),
    "achieve": ("With practice, you can achieve your goals.", ["达到", "完成", "取得"], "verb"),
    "borrow": ("May I borrow your pen for a moment?", ["借用", "借入"], "verb"),
    "compare": ("It's useful to compare prices before you buy.", ["对比", "相比"], "verb"),
}


def seed_words_if_empty(conn, now_text):
    if conn.execute("SELECT COUNT(*) FROM words").fetchone()[0]:
        return 0
    conn.executemany(
        "INSERT INTO words (english, chinese, definition, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        [(e, c, d, now_text, now_text) for e, c, d in SEED_WORDS],
    )
    return len(SEED_WORDS)


def fill_seed_extras(conn):
    """Fill example/alternatives/category for seed words only where empty."""
    changed = 0
    for english, (example, alts, category) in SEED_EXTRAS.items():
        row = conn.execute(
            "SELECT id, example_sentence, alternatives, category FROM words WHERE lower(english) = ?",
            (english,),
        ).fetchone()
        if row is None:
            continue
        updates, params = [], []
        if not (row["example_sentence"] or "").strip():
            updates.append("example_sentence = ?")
            params.append(example)
        if not (row["alternatives"] or "").strip() or row["alternatives"].strip() == "[]":
            updates.append("alternatives = ?")
            params.append(json.dumps(alts, ensure_ascii=False))
        if not (row["category"] or "").strip():
            updates.append("category = ?")
            params.append(category)
        if updates:
            params.append(row["id"])
            conn.execute(f"UPDATE words SET {', '.join(updates)} WHERE id = ?", params)
            changed += 1
    return changed
