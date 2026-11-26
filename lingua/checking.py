"""Answer checking for both directions.

Categories (unchanged from v0): correct, spelling_error, similar_word_confusion,
wrong_meaning. The raw difflib SequenceMatcher ratio is always reported.
"""
import difflib
import json
import re
import string
import unicodedata

CORRECT = "correct"
SPELLING = "spelling_error"
CONFUSION = "similar_word_confusion"
WRONG = "wrong_meaning"
RESULTS = (CORRECT, SPELLING, CONFUSION, WRONG)
MODES = ("en_to_zh", "zh_to_en")

MESSAGES = {
    CORRECT: "Correct! Well done. (回答正确)",
    SPELLING: "Spelling Error (拼写失误) - the answer is very close but not written correctly.",
    CONFUSION: "Similar Word Confusion (形近词混淆) - you gave a different word that looks or means something similar.",
    WRONG: "Wrong Meaning Error (词义答错) - the answer is not related to the correct meaning.",
}

# Punctuation in ASCII, CJK and full-width forms.
_ZH_PUNCT = "，。、；：？！“”‘’（）《》〈〉【】『』「」…—–·～﹏￥"
_ALL_PUNCT = set(string.punctuation) | set(_ZH_PUNCT)
_ZH_SPLIT = re.compile(r"[；;，,、/]+")
_CJK = re.compile(r"[㐀-鿿豈-﫿]")


def parse_alternatives(raw):
    """alternatives column (JSON list text) -> list[str]. Tolerates bad data."""
    if not raw:
        return []
    if isinstance(raw, list):
        items = raw
    else:
        try:
            items = json.loads(raw)
        except (ValueError, TypeError):
            items = _ZH_SPLIT.split(str(raw))
        if not isinstance(items, list):
            items = [str(items)]
    return [str(x).strip() for x in items if str(x).strip()]


def levenshtein(a, b):
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def ratio(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


# --------------------------------------------------------------------------- EN
def normalize_en(text):
    s = unicodedata.normalize("NFKC", text or "").lower()
    s = s.replace("’", "'").replace("‘", "'")
    s = re.sub(r"[-‐‑–—_]+", " ", s)  # hyphen/space variants are equal
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip("".join(_ALL_PUNCT) + " ")
    return re.sub(r"\s+", " ", s)


# --------------------------------------------------------------------------- ZH
def normalize_zh(text):
    s = unicodedata.normalize("NFKC", text or "")
    return "".join(ch for ch in s if not ch.isspace() and ch not in _ALL_PUNCT)


def accepted_zh_forms(chinese, alternatives):
    """Ordered list of (normalized_form, display_form, is_primary)."""
    seen, out = set(), []
    primary_parts = [p for p in _ZH_SPLIT.split(chinese or "") if normalize_zh(p)]
    for idx, part in enumerate(primary_parts):
        n = normalize_zh(part)
        if n not in seen:
            seen.add(n)
            out.append((n, part.strip(), idx == 0))
    for alt in parse_alternatives(alternatives):
        for part in _ZH_SPLIT.split(alt):
            n = normalize_zh(part)
            if n and n not in seen:
                seen.add(n)
                out.append((n, part.strip(), False))
    return out


def _zh_variants(form):
    """Allow an optional trailing 的 on adjectives (著名 == 著名的)."""
    variants = {form}
    if form.endswith("的") and len(form) >= 3:
        variants.add(form[:-1])
    return variants


# --------------------------------------------------------------------------- API
def check_answer(word, user_input, mode, library=None):
    """Check user_input for `word` (a mapping with english/chinese/definition/alternatives).

    library: optional iterable of other words (mappings with id/english/chinese/definition)
    used to detect confusion with another word the learner is studying.
    Returns a dict with result, message, explanation, similarity, correct_word,
    accepted_answers, matched_alternative.
    """
    if mode not in MODES:
        raise ValueError(f"invalid mode: {mode!r}")
    word = dict(word)
    library = [dict(w) for w in (library or []) if w["id"] != word["id"]]
    if mode == "zh_to_en":
        return _check_en(word, user_input, library)
    return _check_zh(word, user_input, library)


def _result(result, explanation, similarity, correct_word, accepted, matched=None):
    return {
        "result": result,
        "message": MESSAGES[result],
        "explanation": explanation,
        "similarity": round(similarity, 3),
        "similarity_raw": similarity,
        "correct_word": correct_word,
        "accepted_answers": accepted,
        "matched_alternative": matched,
    }


def _check_en(word, user_input, library):
    correct_display = word["english"]
    correct = normalize_en(correct_display)
    given = normalize_en(user_input)
    sim = ratio(given, correct)
    accepted = [correct_display]

    if given == correct:
        return _result(CORRECT, f"“{correct_display}” is exactly right.", sim, correct_display, accepted)

    for other in library:
        if normalize_en(other["english"]) == given:
            return _result(
                CONFUSION,
                f"You typed “{other['english']}”, which is a different word in your library meaning "
                f"“{other['chinese']}” ({other['definition']}). The answer is “{correct_display}”.",
                sim, correct_display, accepted,
            )

    if _CJK.search(user_input or ""):
        return _result(WRONG, "This question expects an English word, but you typed Chinese.",
                       sim, correct_display, accepted)

    dist = levenshtein(given, correct)
    if sim > 0.8 and dist <= max(1, len(correct) // 4):
        letters = "letter" if dist == 1 else "letters"
        return _result(
            SPELLING,
            f"“{user_input.strip()}” is {dist} {letters} away from “{correct_display}” — check the spelling.",
            sim, correct_display, accepted,
        )
    if sim > 0.6:
        return _result(
            CONFUSION,
            f"“{user_input.strip()}” looks similar to “{correct_display}” but is a different word.",
            sim, correct_display, accepted,
        )
    return _result(
        WRONG,
        f"“{user_input.strip()}” does not match the meaning. “{correct_display}” means: {word['definition']}.",
        sim, correct_display, accepted,
    )


def _check_zh(word, user_input, library):
    forms = accepted_zh_forms(word["chinese"], word.get("alternatives"))
    primary_display = word["chinese"]
    accepted = [d for _, d, _ in forms]
    given = normalize_zh(user_input)
    sim = max((ratio(given, n) for n, _, _ in forms), default=0.0)

    for n, display, is_primary in forms:
        if given in _zh_variants(n):
            if is_primary:
                return _result(CORRECT, f"“{display}” is exactly right.", sim, primary_display, accepted)
            return _result(
                CORRECT,
                f"Accepted alternative translation: “{display}” (primary: “{primary_display}”).",
                sim, primary_display, accepted, matched=display,
            )

    for other in library:
        other_forms = {n for n, _, _ in accepted_zh_forms(other["chinese"], other.get("alternatives"))}
        if given and given in other_forms:
            return _result(
                CONFUSION,
                f"“{user_input.strip()}” is the meaning of “{other['english']}”, a different word in your library. "
                f"“{word['english']}” means “{primary_display}”.",
                sim, primary_display, accepted,
            )

    if given and not _CJK.search(given):
        return _result(WRONG, "This question expects a Chinese translation, but you typed English.",
                       sim, primary_display, accepted)

    # Spelling: same length (>= 2) as an accepted form, exactly one character different.
    for n, display, _ in forms:
        for v in _zh_variants(n):
            if len(given) == len(v) >= 2:
                diffs = [(a, b) for a, b in zip(given, v) if a != b]
                if len(diffs) == 1:
                    wrong_ch, right_ch = diffs[0]
                    return _result(
                        SPELLING,
                        f"One character is wrong: you wrote “{wrong_ch}” where “{right_ch}” belongs in “{v}”.",
                        sim, primary_display, accepted,
                    )

    # Confusion: shares a character, or contains / is contained by an accepted form.
    for n, display, _ in forms:
        if given and (given in n or n in given):
            return _result(
                CONFUSION,
                f"“{user_input.strip()}” overlaps with “{display}” but is not a complete or exact translation.",
                sim, primary_display, accepted,
            )
    for n, display, _ in forms:
        shared = sorted(set(given) & set(n), key=n.index)
        if shared:
            return _result(
                CONFUSION,
                f"“{user_input.strip()}” shares “{''.join(shared)}” with “{display}” but means something different.",
                sim, primary_display, accepted,
            )
    return _result(
        WRONG,
        f"“{user_input.strip()}” is not a translation of “{word['english']}” ({word['definition']}).",
        sim, primary_display, accepted,
    )
