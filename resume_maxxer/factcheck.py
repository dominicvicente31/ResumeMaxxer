"""Check that a bullet only says what the user's facts support.

This is a rule-based guard for the proposal's "only supplied facts" promise:
it flags numbers and named things (tools, companies, acronyms) that appear in
a bullet but not in the source facts.

The rules cannot see invented claims made of ordinary words ("improving
team efficiency"). `added_claims` catches the multi-word ones for free by
listing runs of words the student didn't write (L2). `unsupported_claims(..., judge=True)` adds the model's
judgment (llm.judge_claims) for those. It is off in the app unless
RESUME_MAXXER_JUDGE=1, since it is one extra call per bullet; measure it
first with `python -m evaluation.measure_factcheck --judge`.
"""

from __future__ import annotations

import os
import re

from resume_maxxer import llm

_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
_TERM_RE = re.compile(r"[A-Za-z][\w+#.\-/]*")
_NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "fifteen": "15", "twenty": "20",
    "thirty": "30", "forty": "40", "fifty": "50", "hundred": "100",
    "thousand": "1000",
}  # fmt: skip


def _numbers(text: str) -> set[str]:
    found = {match.replace(",", "").rstrip(".") for match in _NUMBER_RE.findall(text)}
    words = set(re.findall(r"[a-z]+", text.lower()))
    found |= {digits for word, digits in _NUMBER_WORDS.items() if word in words}
    return found


def _looks_named(term: str, is_first_word: bool) -> bool:
    """Proper nouns, acronyms, and tool names like C++ or Node.js."""
    if any(char.isdigit() or char in "+#" for char in term):
        return True
    if is_first_word:  # sentence-case capital, not a name
        return any(char.isupper() for char in term[1:])
    return any(char.isupper() for char in term)


def judge_enabled() -> bool:
    """True when RESUME_MAXXER_JUDGE=1 turns on the model-based claim check (L4)."""
    return os.environ.get("RESUME_MAXXER_JUDGE", "").strip() == "1"


def unsupported_claims(bullet: str, facts: list[str], context: str = "", judge: bool = False) -> list[str]:
    """Numbers and named terms in `bullet` that are not in `facts`.

    `context` is extra text that counts as supplied (title, organization).
    With `judge`, the model's unsupported claims are added (a failed call
    adds nothing, so the rule-based flags always come back).
    """
    flagged = _rule_flags(bullet, facts, context)
    if judge:
        try:
            flagged += llm.judge_claims(bullet, facts, context)
        except llm.LLMError:
            pass
    return list(dict.fromkeys(flagged))


def _rule_flags(bullet: str, facts: list[str], context: str) -> list[str]:
    source = " ".join(facts) + " " + context
    source_lower = source.lower()
    source_numbers = _numbers(source)

    flagged: list[str] = []
    for number in _NUMBER_RE.findall(bullet):
        if number.replace(",", "").rstrip(".") not in source_numbers:
            flagged.append(number.rstrip("."))

    for index, match in enumerate(_TERM_RE.finditer(bullet)):
        term = match.group().rstrip(".,-/")
        if _looks_named(term, is_first_word=index == 0) and term.lower() not in source_lower:
            flagged.append(term)

    return list(dict.fromkeys(flagged))


# --- added words (free, no model call) -------------------------------------
# A port of addedWords() in frontend/src/review/bulletReview.js, so the
# evaluation scripts see what the Create page highlights. Plain-word
# additions ("to support reporting needs") are what E2 found and the rules
# above can't see; this catches the multi-word ones without a model call.

_STOP_WORDS = set(
    "a an the and or of to for in on at by with from as into onto per each about over it its their them that this which while".split()
)


def _stem(word: str) -> str:
    """Lowercase, strip punctuation, drop common endings ("organized" -> "organiz")."""
    w = re.sub(r"[^a-z0-9+#%]", "", word.lower())
    if re.fullmatch(r"[a-z]+", w) and len(w) > 4:
        w = re.sub(r"(ing|ed|es|s|ly)$", "", w)
        w = re.sub(r"e$", "", w)
        w = re.sub(r"([b-df-hj-np-tv-z])$", r"", w)
    return w


def added_phrases(bullet: str, sources: list[str]) -> list[str]:
    """Runs of words in `bullet` that are not in `sources` (the student's words).

    The first word is skipped (an action verb by design). A small word joins a
    run when it leads into an added word and the student didn't write it, or
    it follows another added word. Same rules as the frontend's addedWords().
    """
    known = {_stem(w) for w in " ".join(sources).split()} - {""}
    words = bullet.split()
    stop = [(_stem(w) in _STOP_WORDS) or not _stem(w) for w in words]
    added = [n > 0 and not stop[n] and _stem(w) not in known for n, w in enumerate(words)]
    changed = True
    while changed:
        changed = False
        for n in range(1, len(words) - 1):
            if stop[n] and added[n + 1] and (_stem(words[n]) not in known or added[n - 1]) and not added[n]:
                added[n] = changed = True
    phrases, run = [], []
    for word, is_added in zip(words, added):
        if is_added:
            run.append(word)
        elif run:
            phrases.append(" ".join(run))
            run = []
    if run:
        phrases.append(" ".join(run))
    return [phrase.rstrip(".,;:") for phrase in phrases]


def added_claims(bullet: str, facts: list[str], context: str = "", min_words: int = 2) -> list[str]:
    """Added phrases with at least `min_words` content words: likely new claims
    (a purpose, outcome, audience or scope), worth a person's look. Free."""
    def content_words(phrase: str) -> int:
        return sum(1 for w in phrase.split() if _stem(w) and _stem(w) not in _STOP_WORDS)
    return [p for p in added_phrases(bullet, [*facts, context]) if content_words(p) >= min_words]


def supported_share(bullets: list[str], facts: list[str], context: str = "") -> float:
    """Share of bullets with nothing flagged, 0.0 to 1.0."""
    if not bullets:
        return 1.0
    clean = sum(1 for bullet in bullets if not unsupported_claims(bullet, facts, context))
    return clean / len(bullets)
