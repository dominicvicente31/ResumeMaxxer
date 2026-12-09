"""Writing advice from an existing LLM (Claude, through the Anthropic SDK).

Ground rule from the proposal: the model drafts and revises bullets using
ONLY the facts the user supplied. Every prompt repeats that rule, and
factcheck.py double-checks the output.

`_complete` is the only function that talks to the provider. Without an API
key the public functions return their input unchanged, so the app, the tests
and the evaluation script all still run.

Providers (see `provider()`):
- "anthropic": ANTHROPIC_API_KEY is set; requests go to the Claude API.
- "standin": RESUME_MAXXER_LLM=standin; replies come from a file written
  ahead of time by a person or an assistant acting as the model
  (resume_maxxer/standin.py). Results made this way are not Claude API results
  and are labeled as stand-in everywhere they appear.
- "none": neither; LLM features fall back.
"""

from __future__ import annotations

import contextlib
import contextvars
import datetime
import json
import logging
import os
import threading
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from resume_maxxer.models import Entry

log = logging.getLogger(__name__)

load_dotenv()

DEFAULT_MODEL = "claude-opus-5-5"
# Models that can re-run a declined request on a fallback model server-side.
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-1"}

SYSTEM_PROMPT = (
    "You are a resume writing assistant for students and recent graduates. "
    "Recruiters and hiring managers will read what you write, so it must be "
    "truthful. Use only the facts you are given. Never invent employers, "
    "dates, numbers, tools, or results, and never upgrade a vague fact into "
    "a specific one."
)

BULLET_RULES = """\
Rules:
- Start each bullet with a strong past-tense action verb. No "I", "we" or "my".
- Keep each bullet under 30 words and to one accomplishment.
- Keep every number, tool, and name exactly as given. Do not add metrics,
  tools, or outcomes that are not in the input. If a fact is vague, keep the
  bullet modest instead of embellishing it.
- Say only what the input says. Do not add a purpose, reason, result,
  audience, or scope that the input does not state: no trailing clauses such
  as "to support ...", "to improve ...", "ensuring ...", "making sure ...",
  or "resulting in ...", and no extra detail about what was done "on" or
  "for" something. A stronger verb that means the same thing is fine; a verb
  that claims more is not ("asked" must not become "interviewed", "helped"
  must not become "led").
- A target job decides which bullets come first and which of the input's own
  words to prefer. It is never a source of facts: do not copy its
  responsibilities, goals, or phrases into a bullet unless the input already
  says the same thing.
- If a bullet cannot be made clearer without adding something the input does
  not say, keep it as close to the input as it is."""

_BULLETS_SCHEMA = {
    "type": "object",
    "properties": {"bullets": {"type": "array", "items": {"type": "string"}}},
    "required": ["bullets"],
    "additionalProperties": False,
}

_ENTRY_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "organization": {"type": "string"},
        "dates": {"type": "string"},
        "bullets": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "organization", "dates", "bullets"],
    "additionalProperties": False,
}

_RESUME_SCHEMA = {
    "type": "object",
    "properties": {
        "contact": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "email": {"type": "string"},
                "phone": {"type": "string"},
                "links": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["name", "email", "phone", "links"],
            "additionalProperties": False,
        },
        "education": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "school": {"type": "string"},
                    "degree": {"type": "string"},
                    "dates": {"type": "string"},
                    "details": {"type": "string"},
                },
                "required": ["school", "degree", "dates", "details"],
                "additionalProperties": False,
            },
        },
        "experience": {"type": "array", "items": _ENTRY_SCHEMA},
        "projects": {"type": "array", "items": _ENTRY_SCHEMA},
        "skills": {"type": "array", "items": {"type": "string"}},
        "other_sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "heading": {"type": "string"},
                    "lines": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["heading", "lines"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["contact", "education", "experience", "projects", "skills", "other_sections"],
    "additionalProperties": False,
}


class LLMError(Exception):
    """The LLM call failed. The message is safe to show to the user."""


PLACEHOLDER_KEY = "sk-ant-REPLACE_ME"  # the value shipped in .env.example


def _has_key() -> bool:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if key == PLACEHOLDER_KEY:
        key = ""
    return bool(key or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def provider() -> str:
    """Where LLM replies come from: "standin", "anthropic", or "none".

    RESUME_MAXXER_LLM=standin wins over a key, so a stand-in run is never
    mistaken for a real one.
    """
    if os.environ.get("RESUME_MAXXER_LLM", "").strip().lower() == "standin":
        return "standin"
    return "anthropic" if _has_key() else "none"


def is_configured() -> bool:
    """True when model calls go somewhere (the Claude API or the stand-in), not passed through."""
    return provider() != "none"


# --- token usage (L6) -----------------------------------------------------

_usage: contextvars.ContextVar[dict | None] = contextvars.ContextVar("llm_usage", default=None)


def _empty_usage() -> dict:
    return {"calls": 0, "inputTokens": 0, "outputTokens": 0}


@contextlib.contextmanager
def track_usage():
    """Count calls and tokens made inside the block:

        with llm.track_usage() as usage:
            ...
        usage["calls"], usage["inputTokens"], usage["outputTokens"]

    Stand-in replies count as calls with 0 tokens.
    """
    usage = _empty_usage()
    token = _usage.set(usage)
    try:
        yield usage
    finally:
        _usage.reset(token)


def _record_usage(input_tokens: int = 0, output_tokens: int = 0) -> None:
    if (usage := _usage.get()) is not None:
        usage["calls"] += 1
        usage["inputTokens"] += input_tokens
        usage["outputTokens"] += output_tokens


def estimate_cost(usage: dict) -> float | None:
    """US dollars for `usage`, from RESUME_MAXXER_PRICE_INPUT and
    RESUME_MAXXER_PRICE_OUTPUT (dollars per million tokens). None if unset;
    look the prices up for the model you use rather than trusting a default."""
    try:
        price_in = float(os.environ["RESUME_MAXXER_PRICE_INPUT"])
        price_out = float(os.environ["RESUME_MAXXER_PRICE_OUTPUT"])
    except (KeyError, ValueError):
        return None
    return (usage["inputTokens"] * price_in + usage["outputTokens"] * price_out) / 1_000_000


# --- daily cap on Claude API use ---------------------------------------------
# One counter per day, in a small file so the API server and the evaluation
# scripts share it. Stand-in replies don't count. 0 means no limit.

DEFAULT_MAX_CALLS_PER_DAY = 150  # about 30 evaluations, or two evaluation runs
DEFAULT_MAX_TOKENS_PER_DAY = 1_000_000  # input plus output
USAGE_DIR = Path(__file__).parent.parent / ".api_usage"
_usage_lock = threading.Lock()


def _limit(name: str, default: int) -> int:
    try:
        return max(0, int(os.environ.get(name, "").strip() or default))
    except ValueError:
        return default


def daily_limits() -> dict:
    return {"calls": _limit("RESUME_MAXXER_MAX_CALLS_PER_DAY", DEFAULT_MAX_CALLS_PER_DAY),
            "tokens": _limit("RESUME_MAXXER_MAX_TOKENS_PER_DAY", DEFAULT_MAX_TOKENS_PER_DAY)}


def _usage_file() -> Path:
    return USAGE_DIR / f"{datetime.date.today().isoformat()}.json"


def usage_today() -> dict:
    """Claude API calls and tokens used today (local date)."""
    try:
        return {"calls": 0, "tokens": 0, **json.loads(_usage_file().read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return {"calls": 0, "tokens": 0}


def _write_usage(usage: dict) -> None:
    USAGE_DIR.mkdir(exist_ok=True)
    _usage_file().write_text(json.dumps(usage), encoding="utf-8")


def _reserve_call() -> None:
    """Count one call against today's cap, or raise LLMError if the cap is reached."""
    with _usage_lock:
        used, limits = usage_today(), daily_limits()
        if (limits["calls"] and used["calls"] >= limits["calls"]) or (limits["tokens"] and used["tokens"] >= limits["tokens"]):
            log.warning("Daily Claude API cap reached: %s used, limits %s", used, limits)
            raise LLMError("The app has reached today's limit on AI use. Try again tomorrow, or ask whoever runs it to raise the limit.")
        used["calls"] += 1
        _write_usage(used)


def _add_tokens(tokens: int) -> None:
    with _usage_lock:
        used = usage_today()
        used["tokens"] += tokens
        _write_usage(used)


def _model() -> str:
    if provider() == "standin":
        return "stand-in (not the Claude API)"
    return os.environ.get("RESUME_MAXXER_MODEL") or DEFAULT_MODEL


def _complete(prompt: str, system: str = SYSTEM_PROMPT, schema: dict | None = None) -> str:
    """Send one prompt and return the reply text (JSON text when `schema` is given)."""
    if provider() == "standin":
        from resume_maxxer import standin

        reply = standin.complete(prompt, system, schema)
        _record_usage()
        return reply
    _reserve_call()
    model = _model()
    output_config: dict = {"effort": "medium"}
    if schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    request = dict(
        model=model,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        output_config=output_config,
    )
    client = anthropic.Anthropic()
    try:
        if model in _FALLBACK_MODELS:
            response = client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **request
            )
        else:
            response = client.messages.create(**request)
    except anthropic.AuthenticationError as error:
        raise LLMError("The server's Anthropic API key was rejected. Whoever runs the app should check ANTHROPIC_API_KEY in .env.") from error
    except anthropic.RateLimitError as error:
        raise LLMError("The AI model is busy right now. Wait a minute and try again.") from error
    except anthropic.APIStatusError as error:
        # The raw API message goes to the server log, not to the student (W5).
        log.warning("Claude API error %s: %s", error.status_code, error.message)
        raise LLMError(f"The AI model returned an error (code {error.status_code}). Try again in a minute.") from error
    except anthropic.APIConnectionError as error:
        raise LLMError("The server couldn't reach the AI model. Check the internet connection and try again.") from error

    if usage := getattr(response, "usage", None):
        input_tokens, output_tokens = getattr(usage, "input_tokens", 0) or 0, getattr(usage, "output_tokens", 0) or 0
        _record_usage(input_tokens, output_tokens)
        _add_tokens(input_tokens + output_tokens)
    if response.stop_reason == "refusal":
        raise LLMError("The AI model declined to answer this request.")
    if response.stop_reason == "max_tokens":
        raise LLMError("The AI model's reply was cut off. Try a shorter resume or job description.")
    return "".join(block.text for block in response.content if block.type == "text")


def _job_block(job_description: str) -> str:
    if not job_description.strip():
        return ""
    return f"\n<target_job>\n{job_description.strip()}\n</target_job>\n"


def _bullet_list(lines: list[str]) -> str:
    return "\n".join(f"- {line}" for line in lines)


def _ask_for_bullets(prompt: str) -> list[str]:
    reply = _complete(prompt, schema=_BULLETS_SCHEMA)
    try:
        bullets = json.loads(reply)["bullets"]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise LLMError("The AI model's reply couldn't be read. Try again.") from error
    return [bullet.strip() for bullet in bullets if bullet.strip()]


def draft_bullets(entry: Entry, job_description: str = "") -> list[str]:
    """Turn an entry's raw facts into polished resume bullets."""
    if not is_configured() or not entry.facts:
        return list(entry.facts)
    prompt = (
        "Write resume bullets for the entry below, based on the facts the "
        "student gave in their own words.\n\n"
        f"<title>{entry.title}</title>\n"
        f"<organization>{entry.organization}</organization>\n"
        f"<facts>\n{_bullet_list(entry.facts)}\n</facts>\n"
        f"{_job_block(job_description)}\n"
        "Write at most one bullet per fact; merge facts that describe the "
        "same accomplishment.\n"
        f"{BULLET_RULES}"
    )
    return _ask_for_bullets(prompt)


def revise_bullets(
    bullets: list[str], job_description: str = "", avoid: list[str] | None = None
) -> list[str]:
    """Rewrite existing bullets for clarity and relevance to the job.

    `avoid` lists earlier rewrites the student didn't want (Regenerate on the
    Results page); the model is asked for clearly different wording.
    """
    if not is_configured() or not bullets:
        return list(bullets)
    avoid_block = ""
    if avoid := [a.strip() for a in (avoid or []) if a.strip()]:
        avoid_block = (
            "\nThe student asked for a different version. Do not reuse the wording, "
            "opening verb, or sentence structure of these earlier rewrites:\n"
            f"<earlier_rewrites>\n{_bullet_list(avoid)}\n</earlier_rewrites>\n"
        )
    prompt = (
        "Rewrite the resume bullets below so they are clearer and stronger. "
        "The existing bullets are your only source of facts.\n\n"
        f"<bullets>\n{_bullet_list(bullets)}\n</bullets>\n"
        f"{_job_block(job_description)}{avoid_block}\n"
        "Return the same number of bullets in the same order, so each one "
        "can be compared with its original. Leave a bullet as it is if it "
        "is already good.\n"
        f"{BULLET_RULES}"
    )
    return _ask_for_bullets(prompt)


def advise(resume_text: str, job_description: str = "") -> str:
    """Free-form writing advice on a draft resume, returned as markdown."""
    if not is_configured():
        return "_Writing advice needs an Anthropic API key on the server, so none is available for this evaluation._"
    prompt = (
        "Review the draft resume below and give the student feedback they "
        "can act on.\n\n"
        f"<resume>\n{resume_text.strip()}\n</resume>\n"
        f"{_job_block(job_description)}\n"
        "Give the five to eight changes that would help most, most important "
        "first. For each one, quote the line it applies to and say what to "
        "change and why (weak verb, missing result, vague wording, ordering, "
        "relevance to the target job). Suggest asking for a number or detail "
        "where one is missing, rather than supplying it yourself. Do not "
        "rewrite the whole resume. Reply in markdown."
    )
    return _complete(prompt)


_JUDGE_SCHEMA = {
    "type": "object",
    "properties": {"unsupported_claims": {"type": "array", "items": {"type": "string"}}},
    "required": ["unsupported_claims"],
    "additionalProperties": False,
}

JUDGE_SYSTEM_PROMPT = (
    "You check resume bullets against the facts a student supplied. You are "
    "strict: a claim is supported only if the facts state it or it follows "
    "directly from them. Rewording is fine; new outcomes, scope, numbers, tools, "
    "or responsibilities are not."
)


def judge_claims(bullet: str, facts: list[str], context: str = "") -> list[str]:
    """Phrases in `bullet` that `facts` do not support, as judged by the model.

    Catches what factcheck's rules cannot see: invented claims made of ordinary
    words ("improved team efficiency"). Returns [] without an API key.
    Raises LLMError if the call fails.
    """
    if not is_configured() or not bullet.strip():
        return []
    prompt = (
        "Does the resume bullet below claim anything the student's facts do not support?\n\n"
        f"<facts>\n{_bullet_list(facts)}\n</facts>\n"
        f"<context>{context.strip()}</context>\n"
        f"<bullet>{bullet.strip()}</bullet>\n\n"
        "List each unsupported claim as a short phrase copied from the bullet. "
        "Count as unsupported: results, impact, or scale that the facts do not "
        "state (for example 'improving efficiency', 'for 200 users'), tools or "
        "skills not in the facts, and responsibilities upgraded beyond the facts "
        "(for example 'led' when the facts say 'helped'). Do not count stronger "
        "verbs that mean the same thing or reordered wording. Return an empty "
        "list if everything is supported."
    )
    reply = _complete(prompt, system=JUDGE_SYSTEM_PROMPT, schema=_JUDGE_SCHEMA)
    try:
        claims = json.loads(reply)["unsupported_claims"]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise LLMError("The AI model's reply couldn't be read. Try again.") from error
    return [claim.strip() for claim in claims if isinstance(claim, str) and claim.strip()]


def structure_resume(resume_text: str) -> dict:
    """Split draft resume text into a dict shaped like Resume.to_dict(),
    except entries carry their original `bullets`. Requires an API key."""
    prompt = (
        "Split the resume text below into structured fields.\n\n"
        f"<resume>\n{resume_text.strip()}\n</resume>\n\n"
        "Copy the text exactly as written; do not correct, reword, or add "
        "anything. Use an empty string or empty list for anything the resume "
        "does not contain. Put work, internships, and volunteering under "
        "experience, and class or personal projects under projects. Put every "
        "other section (awards, certifications, activities, summary...) in "
        "other_sections with its heading and its lines as written, without "
        "bullet markers."
    )
    reply = _complete(prompt, schema=_RESUME_SCHEMA)
    try:
        return json.loads(reply)
    except json.JSONDecodeError as error:
        raise LLMError("The AI model's reply couldn't be read. Try again.") from error


# --- alignment grading ---------------------------------------------------

# 100, not 50: with real-model cuts of 10 jobs, 7 of 10 could not be graded at 50 characters
# and all 10 could at 100 (docs/WORK_PLAN.md, M7). Re-check on real postings after M1.
MIN_JOB_DESCRIPTION_CHARS = 100
UNSCORABLE = -1
# (upper bound, label) on the 0-100 alignment score; at or above the last bound is TOP.
ALIGNMENT_BANDS = [(40, "Weak"), (70, "Fair")]
ALIGNMENT_TOP_BAND = "Strong"

ALIGNMENT_SYSTEM_PROMPT = (
    "You grade how well a student's resume aligns with a specific job posting. "
    "You are strict, consistent, and grade only on what the resume actually says. "
    "Never assume skills or experience the resume does not state."
)

_ALIGNMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "scorable": {"type": "boolean"},
        "score": {"type": "integer"},
        "matched_keywords": {"type": "array", "items": {"type": "string"}},
        "missing_keywords": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["scorable", "score", "matched_keywords", "missing_keywords", "summary"],
    "additionalProperties": False,
}


def job_description_problem(job_description: str) -> str | None:
    """Why a job description is too thin to grade against, or None if it is usable."""
    if len(job_description.strip()) < MIN_JOB_DESCRIPTION_CHARS:
        return (
            f"The job description must be at least {MIN_JOB_DESCRIPTION_CHARS} characters "
            "so the resume can be graded against real requirements."
        )
    return None


def alignment_band(score: int) -> str | None:
    """Weak / Fair / Strong label for a 0-100 alignment grade, or None when it couldn't be graded."""
    if score == UNSCORABLE:
        return None
    for upper_bound, label in ALIGNMENT_BANDS:
        if score < upper_bound:
            return label
    return ALIGNMENT_TOP_BAND


def _unscorable(reason: str) -> dict:
    return {
        "score": UNSCORABLE,
        "band": None,
        "matchedKeywords": [],
        "missingKeywords": [],
        "summary": reason,
    }


def score_alignment(resume_text: str, job_description: str) -> dict:
    """Grade resume-to-job alignment with the model, 0 to 100.

    Scores on the posting's keywords (skills, tools, qualifications) and on how
    well the resume ties those keywords to real experience that meets the
    posting's expectations. Returns score -1 (UNSCORABLE) with a reason in
    `summary` whenever it cannot grade: no API key, job description under
    MIN_JOB_DESCRIPTION_CHARS, empty resume, the model judging the input
    ungradable, or an LLM failure. Never raises LLMError.

    Returns {"score", "band", "matchedKeywords", "missingKeywords", "summary"}.
    """
    if problem := job_description_problem(job_description):
        return _unscorable(problem)
    if not resume_text.strip():
        return _unscorable("The resume has no text to grade.")
    if not is_configured():
        return _unscorable("No Anthropic API key is set, so alignment could not be graded.")

    prompt = (
        "Grade how well the resume below aligns with the job posting.\n\n"
        f"<resume>\n{resume_text.strip()}\n</resume>\n"
        f"<job_posting>\n{job_description.strip()}\n</job_posting>\n\n"
        "Steps:\n"
        "1. List the posting's key requirements as short keywords: hard skills, "
        "tools, technologies, qualifications, and core responsibilities. Skip "
        "generic traits like 'team player' or 'hard working'.\n"
        "2. For each keyword, decide whether the resume shows it. Count synonyms "
        "and clear equivalents (for example 'PostgreSQL' for 'SQL'). Put each in "
        "matched_keywords or missing_keywords, using the posting's wording.\n"
        "3. Score 0 to 100 with this rubric:\n"
        "   - Keyword coverage (40 points): share of key requirements the resume shows.\n"
        "   - Evidence (40 points): matched keywords are tied to concrete experience, "
        "projects, or coursework with outcomes, not just listed under Skills.\n"
        "   - Fit to expectations (20 points): the experience level, responsibilities, "
        "and domain match what the posting expects.\n"
        "4. summary: two or three sentences on the biggest strengths and gaps, "
        "addressed to the student.\n\n"
        "Set scorable to false, score to -1, and explain why in summary if the "
        "resume is not a resume, the posting is not a job posting, or either is "
        "too vague or garbled to grade fairly."
    )
    try:
        data = json.loads(_complete(prompt, system=ALIGNMENT_SYSTEM_PROMPT, schema=_ALIGNMENT_SCHEMA))
        scorable, score = bool(data["scorable"]), int(data["score"])
        matched, missing = list(data["matched_keywords"]), list(data["missing_keywords"])
        summary = str(data["summary"]).strip()
    except LLMError as error:
        return _unscorable(f"Alignment could not be graded: {error}")
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        return _unscorable("Alignment could not be graded: the reply was not in the expected format.")

    if not scorable or score < 0:
        return _unscorable(summary or "The model could not grade this resume against the posting.")
    score = min(score, 100)
    return {
        "score": score,
        "band": alignment_band(score),
        "matchedKeywords": matched,
        "missingKeywords": missing,
        "summary": summary,
    }
