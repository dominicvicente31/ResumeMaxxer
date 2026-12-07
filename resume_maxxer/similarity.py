"""Compare resume wording with a target job using TF-IDF + cosine similarity.

Two modes:
- Trained: if models/tfidf.joblib exists (see train.py), its vocabulary and
  IDF weights come from a corpus of real job postings, so common posting
  boilerplate counts for little.
- Untrained: IDF is fit on just the resume and the job description. Works
  with no data, but the weights are crude.

Skill names the default tokenizer would break ("C++", "C#", ".NET",
"Node.js") are rewritten to single tokens first (SPECIAL_TOKENS), and shown
with their usual spelling again in missing_keywords.

BANDS were set by evaluation/calibrate_bands.py on the synthetic cases
(each resume with its own job vs. with the other cases' jobs), untrained.
Re-run it after training on real postings; see its docstring.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

MODEL_PATH = Path(__file__).parent.parent / "models" / "tfidf.joblib"

# Abbreviations and variants mapped to one spelling before vectorizing.
SYNONYMS = {
    "js": "javascript",
    "ts": "typescript",
    "ml": "machine learning",
    "ai": "artificial intelligence",
    "nlp": "natural language processing",
    "oop": "object oriented programming",
    "k8s": "kubernetes",
    "postgres": "postgresql",
    "db": "database",
    "apis": "api",
    "reactjs": "react",
    "gcp": "google cloud",
    "ux": "user experience",
    "ui": "user interface",
    "qa": "quality assurance",
    "ehr": "electronic health records",
    "crm": "customer relationship management",
}
_SYNONYM_RE = re.compile(r"\b(" + "|".join(SYNONYMS) + r")\b")

# Written form (lowercase) -> single token the tokenizer keeps. Longest first
# in the regex, so "asp.net" is not read as "asp" + ".net".
SPECIAL_TOKENS = {
    "asp.net": "aspdotnet",
    "node.js": "nodejs",
    "react.js": "react",
    "vue.js": "vuejs",
    "next.js": "nextjs",
    "c++": "cplusplus",
    "c#": "csharp",
    "f#": "fsharp",
    ".net": "dotnet",
}
DISPLAY_NAMES = {
    "aspdotnet": "ASP.NET", "nodejs": "Node.js", "vuejs": "Vue.js", "nextjs": "Next.js",
    "cplusplus": "C++", "csharp": "C#", "fsharp": "F#", "dotnet": ".NET",
}  # fmt: skip
_SPECIAL_RE = re.compile(
    r"(?<![\w.+#])("
    + "|".join(re.escape(form) for form in sorted(SPECIAL_TOKENS, key=len, reverse=True))
    + r")(?![\w+#])"
)

# Upper bounds for the labels shown next to the score. From
# evaluation/calibrate_bands.py on Nov 28 (synthetic cases, untrained): Weak/Fair
# best separates matched from mismatched pairs (Youden J 0.82), Fair/Strong is
# the median matched pair. The old placeholders (0.15, 0.30) put every
# synthetic resume in Weak. Re-run after training on real postings.
BANDS = [(0.021, "Weak"), (0.07, "Fair")]
TOP_BAND = "Strong"


def normalize(text: str) -> str:
    """Lowercase, keep tech names like C++ as single tokens, and map synonyms to one spelling."""
    text = _SPECIAL_RE.sub(lambda match: f" {SPECIAL_TOKENS[match.group()]} ", text.lower())
    return _SYNONYM_RE.sub(lambda match: SYNONYMS[match.group()], text)


def build_vectorizer(**overrides) -> TfidfVectorizer:
    """The one vectorizer configuration, shared with train.py."""
    settings = dict(preprocessor=normalize, stop_words="english", ngram_range=(1, 2))
    settings.update(overrides)
    return TfidfVectorizer(**settings)


@lru_cache(maxsize=1)
def _trained_vectorizer() -> TfidfVectorizer | None:
    return joblib.load(MODEL_PATH) if MODEL_PATH.exists() else None


def is_trained() -> bool:
    """True when a vectorizer trained on job postings is saved in models/."""
    return _trained_vectorizer() is not None


def match_score(resume_text: str, job_text: str) -> float:
    """Cosine similarity between resume and job description, 0.0 to 1.0."""
    if not resume_text.strip() or not job_text.strip():
        return 0.0
    vectorizer = _trained_vectorizer()
    try:
        if vectorizer is not None:
            matrix = vectorizer.transform([resume_text, job_text])
        else:
            matrix = build_vectorizer().fit_transform([resume_text, job_text])
    except ValueError:  # nothing left after removing stop words
        return 0.0
    return float(cosine_similarity(matrix[0], matrix[1])[0, 0])


def score_band(score: float) -> str:
    """Weak / Fair / Strong label for a wording-overlap score, using the calibrated BANDS."""
    for upper_bound, label in BANDS:
        if score < upper_bound:
            return label
    return TOP_BAND


# Words every posting uses that are never a skill to add. Without a trained
# vectorizer nothing else pushes them down the missing-keywords list.
POSTING_BOILERPLATE = {
    "intern", "internship", "entry", "level", "role", "position", "candidate", "candidates",
    "team", "teams", "work", "working", "build", "help", "support", "use", "using", "learn",
    "experience", "ability", "able", "strong", "plus", "preferred", "required", "requirements",
    "responsibilities", "skills", "including", "new", "small", "clear", "clearly", "managers",
    "present", "partners", "business", "write", "ask", "questions", "results", "improvements",
}  # fmt: skip


def missing_keywords(resume_text: str, job_text: str, top_n: int = 10) -> list[str]:
    """Highest-weighted job description words that never appear in the resume.

    With a trained vectorizer the words are ranked by its IDF weights, so
    posting boilerplate ("team", "work") ranks low; otherwise by weights fit
    on just these two texts.
    """
    if not job_text.strip():
        return []
    vectorizer = _trained_vectorizer()
    try:
        if vectorizer is not None:
            matrix = vectorizer.transform([resume_text, job_text])
        else:
            vectorizer = build_vectorizer(ngram_range=(1, 1))
            matrix = vectorizer.fit_transform([resume_text, job_text])
    except ValueError:
        return []
    terms = vectorizer.get_feature_names_out()
    resume_weights = matrix[0].toarray()[0]
    job_weights = matrix[1].toarray()[0]
    resume_words = set(normalize(resume_text).split())
    missing = [
        (job_weights[i], terms[i])
        for i in range(len(terms))
        if job_weights[i] > 0 and resume_weights[i] == 0 and " " not in terms[i]
        and terms[i] not in resume_words and terms[i] not in POSTING_BOILERPLATE
    ]
    missing.sort(key=lambda pair: (-pair[0], pair[1]))
    return [DISPLAY_NAMES.get(term, term) for _, term in missing[:top_n]]
