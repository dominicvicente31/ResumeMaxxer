"""HTTP API for the React frontend (frontend/).

Run locally with:  uvicorn resume_maxxer.api:app --reload --port 8000

Stateless: the server stores nothing. Submission history, the primary resume,
and saved job descriptions live in each user's browser (frontend/src/history/
and frontend/src/prompts/), so no database is needed and one user's history
is never visible to another.

The Anthropic API key is read on the server from .env (ANTHROPIC_API_KEY);
it is never sent to or stored in the browser.
"""

from __future__ import annotations

import json
import os
import queue
import threading
from collections.abc import Iterator

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from resume_maxxer import demo_fixtures, demo_guard, docx_export, llm, parser, pdf_export
from resume_maxxer.evaluate import check_bullet, evaluate
from resume_maxxer.models import Resume

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
# 5 GB. Accepted files are parsed in memory, so the server needs RAM to match.
MAX_UPLOAD_BYTES = 5 * 1024 * 1024 * 1024

app = FastAPI(title="Resume Maxxer API")
# Public-demo limits (off unless DEMO_MODE is set). Added before CORS so CORS
# wraps it and the browser can read its 413 and 429 replies.
demo_guard.install_demo_guard(app)
app.add_middleware(
    CORSMiddleware,
    # `or`, not a default argument: .env.example ships RESUME_MAXXER_CORS= (empty),
    # which must still mean "use the default", not "allow nothing".
    allow_origins=[o.strip() for o in (os.environ.get("RESUME_MAXXER_CORS") or "http://localhost:5173").split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/status")
def status() -> dict:
    """Lets the frontend show whether the LLM is set up (never the key itself)."""
    return {
        "llmConfigured": llm.is_configured(),
        "llmProvider": llm.provider(),
        "model": llm._model(),
        "minJobDescriptionChars": llm.MIN_JOB_DESCRIPTION_CHARS,
        "maxUploadBytes": MAX_UPLOAD_BYTES,
        "dailyLimit": llm.daily_limits(),  # 0 = no limit; counts, never the key
        "usedToday": llm.usage_today(),
    }


def _read_upload(file: UploadFile) -> tuple[str, str]:
    """Return (file name, extracted text) or raise 422 with a user-facing reason."""
    name = file.filename or "resume"
    extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if extension not in parser.SUPPORTED_EXTENSIONS:
        raise HTTPException(422, f'".{extension}" files are not supported.')
    # Starlette spools large uploads to a temp file, so measure before reading
    # anything into memory.
    file.file.seek(0, os.SEEK_END)
    size = file.file.tell()
    file.file.seek(0)
    if size > MAX_UPLOAD_BYTES:
        raise HTTPException(422, "That file is larger than 5 GB.")
    try:
        # The file object, not its bytes: the parser stops early on huge files (T8).
        text = parser.extract_text(name, file.file)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except Exception as error:  # corrupt or mislabeled file
        raise HTTPException(422, "Could not read that file. Try saving it again.") from error
    if not text.strip():
        raise HTTPException(422, "No text found in this file.")
    return name, text


DEMO_ONLY_EXAMPLES = "This demo runs on the example resumes. Pick one of the examples on the Upload page to see it work."


@app.post("/api/evaluate")
def evaluate_resume(
    http: Request,
    job_description: str = Form(""),
    file: UploadFile | None = File(None),
    resume_text: str = Form(""),
    file_name: str = Form(""),
    stream: bool = Form(False),
):
    """Evaluate an uploaded file, or already-extracted `resume_text` (the browser
    sends this when re-checking the primary resume it saved).

    Returns {fileName, resumeText, evaluation, revisedResume}; the browser saves
    it to its own history. Nothing is kept on the server.

    With stream=true the response is newline-delimited JSON instead, one event
    per line, so the Loading page can show real progress:
      {"type": "progress", "done": 2, "total": 6, "label": "Writing advice"}
      {"type": "result", ...the same body as above...}
      {"type": "error", "status": 422, "detail": "..."}
    Problems found before work starts (bad file, short job description) are
    still plain HTTP errors.

    Status codes: 400 job description too short, 422 the resume can't be used
    (the frontend shows its Incompatible page). In the public demo
    (demo_guard): 503 for input that isn't an example in replay mode, 429 past
    the demo limits; the examples come from demo_fixtures without a model call.
    """
    if problem := llm.job_description_problem(job_description):
        raise HTTPException(400, problem)
    if file is not None:
        name, text = _read_upload(file)
    elif resume_text.strip():
        name, text = file_name or "resume.txt", resume_text
    else:
        raise HTTPException(422, "No file was uploaded.")

    example = {"resume_text": text, "job_description": job_description.strip()}
    if demo_guard.mode() in {"replay", "hybrid"}:
        saved = demo_fixtures.lookup("/api/evaluate", example)
        if saved is not None:
            body = {"fileName": name, **saved}
            if stream:
                return StreamingResponse(iter([json.dumps({"type": "result", **body}) + "\n"]), media_type="application/x-ndjson")
            return body
        if demo_guard.mode() == "replay":
            raise HTTPException(503, DEMO_ONLY_EXAMPLES)
    if llm.is_configured():
        demo_guard.charge(http)

    def result(evaluation: dict, revised: Resume) -> dict:
        body = {
            "fileName": name,
            "resumeText": text,
            "evaluation": evaluation,
            "revisedResume": revised.to_dict(),
        }
        demo_fixtures.record("/api/evaluate", example, {k: v for k, v in body.items() if k != "fileName"})
        return body

    if stream:
        return StreamingResponse(
            _stream_evaluation(text, job_description, result), media_type="application/x-ndjson"
        )
    try:
        return result(*evaluate(text, job_description))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


def _stream_evaluation(text: str, job_description: str, result) -> Iterator[str]:
    """Run evaluate() in a worker thread and yield its progress as NDJSON lines."""
    events: queue.Queue = queue.Queue()

    def work() -> None:
        try:
            evaluation, revised = evaluate(
                text,
                job_description,
                on_progress=lambda done, total, label: events.put(
                    {"type": "progress", "done": done, "total": total, "label": label}
                ),
            )
            events.put({"type": "result", **result(evaluation, revised)})
        except ValueError as error:
            events.put({"type": "error", "status": 422, "detail": str(error)})
        except Exception:  # never leave the browser waiting on a dead stream
            events.put({"type": "error", "status": 500, "detail": "Something went wrong on the server."})

    threading.Thread(target=work, daemon=True).start()
    while True:
        event = events.get()
        yield json.dumps(event) + "\n"
        if event["type"] != "progress":
            return


class ExportRequest(BaseModel):
    resume: dict
    template: str = pdf_export.DEFAULT_TEMPLATE  # "classic" or "modern" (T7); plain text ignores it


EXPORTS = {
    # format: (builder(resume, template), media type, file name)
    "pdf": (pdf_export.build_pdf, "application/pdf", "resume.pdf"),
    "docx": (docx_export.build_docx, DOCX_MIME, "resume.docx"),
    "txt": (lambda r, _template: pdf_export.build_text(r).encode("utf-8"), "text/plain; charset=utf-8", "resume.txt"),
}


@app.post("/api/export/{fmt}")
def export_resume(fmt: str, request: ExportRequest) -> Response:
    """Turn a resume (revisedResume with the student's choices, built in the
    browser) into a .pdf, .docx, or .txt download, in the chosen template."""
    if fmt not in EXPORTS:
        raise HTTPException(404, f"Unknown format: {fmt}. Use pdf, docx, or txt.")
    try:
        resume = Resume.from_dict(request.resume)
    except (TypeError, AttributeError) as error:
        raise HTTPException(400, "That resume data is not in the expected format.") from error
    try:
        template = pdf_export.check_template(request.template)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    build, media_type, filename = EXPORTS[fmt]
    return Response(
        build(resume, template),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/docx")
def build_docx(request: ExportRequest) -> Response:
    """Older name for /api/export/docx, kept so existing callers keep working."""
    return export_resume("docx", request)


# --- one bullet at a time (Results page: edit, regenerate) ---------------


class BulletRequest(BaseModel):
    bullet: str
    facts: list[str] = []
    context: str = ""


@app.post("/api/check-bullet")
def check_one_bullet(request: BulletRequest) -> dict:
    """Re-run the fact guard and clarity checks on a bullet the student edited."""
    return check_bullet(request.bullet, request.facts, request.context)


class RegenerateRequest(BaseModel):
    original: str
    facts: list[str] = []
    context: str = ""
    job_description: str = ""
    avoid: list[str] = []  # the current rewrite(s), so the new one reads differently


@app.post("/api/regenerate-bullet")
def regenerate_bullet(request: RegenerateRequest, http: Request) -> dict:
    """Ask the model for a new rewrite of one original bullet.

    503 without an API key (the frontend disables the button), 502 if the
    model call fails.
    """
    if not request.original.strip():
        raise HTTPException(400, "There is no original bullet to rewrite.")
    if not llm.is_configured():
        raise HTTPException(503, "Regenerating needs an Anthropic API key on the server.")
    if demo_guard.mode() == "replay":
        raise HTTPException(503, "Regenerating is turned off in this demo.")
    demo_guard.charge(http)
    try:
        rewritten = llm.revise_bullets([request.original], request.job_description, avoid=request.avoid)
    except llm.LLMError as error:
        raise HTTPException(502, str(error)) from error
    revised = rewritten[0] if rewritten else request.original
    return {"revised": revised, **check_bullet(revised, request.facts, request.context)}


# --- create a resume from scratch (W8) ------------------------------------

MAX_CREATE_ENTRIES = 6  # experiences or projects, each one model call


class DraftRequest(BaseModel):
    resume: dict  # a Resume whose entries have `facts` and no `bullets` yet
    job_description: str = ""  # optional: bullets lean toward this posting


def _draft_problems(resume: Resume) -> list[str]:
    problems = []
    if not resume.contact.name.strip():
        problems.append("Enter your full name.")
    entries = resume.experience + resume.projects
    if not any(entry.facts for entry in entries):
        problems.append("Describe at least one experience or project.")
    if any(entry.facts and not entry.title.strip() for entry in entries):
        problems.append("Give every experience and project you describe a role or name.")
    if len(resume.experience) > MAX_CREATE_ENTRIES or len(resume.projects) > MAX_CREATE_ENTRIES:
        problems.append(f"Add at most {MAX_CREATE_ENTRIES} experiences and {MAX_CREATE_ENTRIES} projects.")
    return problems


@app.post("/api/draft")
def draft_resume(request: DraftRequest, http: Request) -> dict:
    """Build a new resume from questionnaire answers.

    Each experience and project's facts (the student's own words) become
    polished bullets through llm.draft_bullets, one model call per entry, and
    each bullet gets the same fact-guard and clarity checks as the Results page.
    Without a key, or if a call fails, the bullets are the facts as written.
    """
    try:
        resume = Resume.from_dict(request.resume)
    except (TypeError, AttributeError) as error:
        raise HTTPException(400, "Those answers are not in the expected format.") from error
    problems = _draft_problems(resume)
    if problems:
        raise HTTPException(400, " ".join(problems))
    if demo_guard.mode() == "replay":
        raise HTTPException(503, "Creating a resume is turned off in this demo. " + DEMO_ONLY_EXAMPLES)
    if llm.is_configured():
        demo_guard.charge(http)

    warnings: list[str] = []
    if not llm.is_configured():
        warnings.append(
            "No Anthropic API key is set, so your bullets are your facts as you wrote them. "
            "You can still edit them and download the resume."
        )
    entries = []
    for section, items in (("Experience", resume.experience), ("Projects", resume.projects)):
        for entry in items:
            entry.facts = [fact.strip() for fact in entry.facts if fact.strip()]
            try:
                entry.bullets = llm.draft_bullets(entry, request.job_description) or list(entry.facts)
            except llm.LLMError as error:
                entry.bullets = list(entry.facts)
                if str(error) not in warnings:
                    warnings.append(f"{error} Your facts were kept as written for that entry.")
            context = f"{entry.title} {entry.organization}"
            entries.append(
                {
                    "section": section,
                    "title": entry.title,
                    "bullets": [{"text": bullet, **check_bullet(bullet, entry.facts, context)} for bullet in entry.bullets],
                }
            )
    return {"resume": resume.to_dict(), "entries": entries, "warnings": warnings}
