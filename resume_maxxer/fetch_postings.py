"""M1: build the job-posting corpus from USAJOBS or The Muse.

Two sources, picked with --source (default usajobs):

- usajobs: US federal announcements for students and recent graduates.
- muse: private-sector "Entry Level" and "Internship" jobs from The Muse
  public API (https://www.themuse.com/developers/api/v2). Works without a
  key at a low rate limit; set MUSE_API_KEY to raise it. Closer to the
  internships students apply for than federal postings.

    python -m resume_maxxer.fetch_postings --source muse [--target 100]

USAJOBS, with a free API key (https://developer.usajobs.gov/apirequest/):

    set USAJOBS_API_KEY=<your key>          (macOS/Linux: export USAJOBS_API_KEY=...)
    set USAJOBS_EMAIL=<the email you registered with>
    python -m resume_maxxer.fetch_postings [--target 100]

Asks the USAJOBS Search API for announcements open to students and recent
graduates (HiringPath "student" and "graduates"), turns each into plain text
(title, agency, summary, duties, qualifications, education), skips duplicates
and very short ones, and writes one .txt per posting to data/job_postings/,
which `python -m resume_maxxer.train` reads. It also writes
data/job_postings/_manifest.json with the date, queries and counts, so the
report can cite the source.

Terms: the data is OPM "Public Data", which its terms of service allow to be
copied, stored, analyzed and redistributed (https://developer.usajobs.gov/guides/terms-of-service).
Attribution is encouraged: name USAJOBS as the source. Do not present the text
as official government information. data/job_postings/ is git-ignored; share the
folder through the team drive.

Federal postings are not the same as private-sector internship postings (more
formal, longer, heavy on eligibility rules). Say so in the report.

The Muse: read its API terms before the first run and record them in
data/README.md. The site refused automated reads when this was written
(Dec 2026), so the response shape used here (`results[]` with `id`, `name`,
`contents` as HTML, `company.name`, `levels`, `categories`, `locations`,
`refs.landing_page`) comes from the documented v2 format and has not been
checked against a live reply. Each posting keeps its landing-page link in
the manifest so the source can be cited.

`posting_text`, `muse_posting_text` and `collect`/`collect_muse` take
already-fetched JSON, so they are tested without a network. The live
requests (`fetch_page`, `fetch_muse_page`) have not been run in the test
suite.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

POSTINGS_DIR = Path(__file__).parent.parent / "data" / "job_postings"
API_URL = "https://data.usajobs.gov/api/search"
HIRING_PATHS = ("student", "graduates")
MIN_CHARS = 300  # shorter than this is a stub, not a posting worth training on
RESULTS_PER_PAGE = 100
MAX_PAGES = 10  # per hiring path, so a mistake can never loop forever

_TAG_RE = re.compile(r"<[^>]+>")
_BLOCK_RE = re.compile(r"</?(p|div|br|li|ul|ol|h[1-6])[^>]*>", re.IGNORECASE)


def clean(value) -> str:
    """Plain text from a field that may be a string, a list of strings, or HTML."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "\n".join(part for part in (clean(v) for v in value) if part)
    text = _BLOCK_RE.sub("\n", str(value))
    text = html.unescape(_TAG_RE.sub("", text))
    lines = (re.sub(r"[ \t ]+", " ", line).strip() for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def posting_text(descriptor: dict) -> str:
    """One posting as plain text, from a MatchedObjectDescriptor."""
    details = (descriptor.get("UserArea") or {}).get("Details") or {}
    sections = [
        clean(descriptor.get("PositionTitle")),
        clean(descriptor.get("OrganizationName")),
        clean(details.get("JobSummary")),
        clean(details.get("MajorDuties")),
        clean(descriptor.get("QualificationSummary")),
        clean(details.get("Requirements")),
        clean(details.get("KeyRequirements")),
        clean(details.get("Education")),
    ]
    return "\n\n".join(section for section in sections if section)


def _posting_id(descriptor: dict, text: str) -> str:
    raw = clean(descriptor.get("PositionID")) or hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
    return re.sub(r"[^A-Za-z0-9_-]", "_", raw)


def _fingerprint(text: str) -> str:
    """Same body posted under several locations or dates counts once."""
    return hashlib.sha1(re.sub(r"\W+", " ", text.lower()).strip().encode("utf-8")).hexdigest()


def collect(pages: list[dict], target: int, seen: set[str] | None = None) -> tuple[dict[str, str], dict]:
    """Postings from already-fetched API responses: ({file stem: text}, counts)."""
    seen = set() if seen is None else seen
    postings: dict[str, str] = {}
    counts = {"results": 0, "too_short": 0, "duplicate": 0, "kept": 0}
    for page in pages:
        items = ((page.get("SearchResult") or {}).get("SearchResultItems")) or []
        for item in items:
            counts["results"] += 1
            descriptor = item.get("MatchedObjectDescriptor") or {}
            text = posting_text(descriptor)
            if len(text) < MIN_CHARS:
                counts["too_short"] += 1
                continue
            fingerprint = _fingerprint(text)
            if fingerprint in seen:
                counts["duplicate"] += 1
                continue
            seen.add(fingerprint)
            postings[f"usajobs_{_posting_id(descriptor, text)}"] = text
            counts["kept"] += 1
            if len(postings) >= target:
                return postings, counts
    return postings, counts


def fetch_page(hiring_path: str, page: int, key: str, email: str) -> dict:
    """One page of USAJOBS search results (needs a network and a key)."""
    query = urllib.parse.urlencode({
        "HiringPath": hiring_path,
        "ResultsPerPage": RESULTS_PER_PAGE,
        "Page": page,
        "Fields": "Full",
    })
    request = urllib.request.Request(
        f"{API_URL}?{query}",
        headers={"Host": "data.usajobs.gov", "User-Agent": email, "Authorization-Key": key},
    )
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 (fixed https URL)
        return json.loads(response.read().decode("utf-8"))


# --- The Muse -------------------------------------------------------------

MUSE_URL = "https://www.themuse.com/api/public/jobs"
MUSE_LEVELS = ("Entry Level", "Internship")
MUSE_MAX_PAGES = 20  # 20 results a page; caps a mistake at 400 results


def muse_posting_text(job: dict) -> str:
    """One Muse job as plain text: title, company, level and category, then the body."""
    names = lambda key: ", ".join(clean(x.get("name")) for x in job.get(key) or [] if isinstance(x, dict))
    header = [clean(job.get("name")), clean((job.get("company") or {}).get("name")), names("levels"), names("categories")]
    sections = [part for part in header if part] + [clean(job.get("contents"))]
    return "\n\n".join(section for section in sections if section)


def collect_muse(pages: list[dict], target: int, seen: set[str] | None = None) -> tuple[dict[str, str], dict, dict[str, str]]:
    """Postings from already-fetched Muse responses: ({stem: text}, counts, {stem: landing page})."""
    seen = set() if seen is None else seen
    postings: dict[str, str] = {}
    links: dict[str, str] = {}
    counts = {"results": 0, "too_short": 0, "duplicate": 0, "kept": 0}
    for page in pages:
        for job in page.get("results") or []:
            counts["results"] += 1
            text = muse_posting_text(job)
            if len(text) < MIN_CHARS:
                counts["too_short"] += 1
                continue
            fingerprint = _fingerprint(text)
            if fingerprint in seen:
                counts["duplicate"] += 1
                continue
            seen.add(fingerprint)
            raw_id = str(job.get("id") or hashlib.sha1(text.encode("utf-8")).hexdigest()[:12])
            stem = "muse_" + re.sub(r"[^A-Za-z0-9_-]", "_", raw_id)
            postings[stem] = text
            links[stem] = str((job.get("refs") or {}).get("landing_page") or "")
            counts["kept"] += 1
            if len(postings) >= target:
                return postings, counts, links
    return postings, counts, links


def fetch_muse_page(page: int, key: str = "") -> dict:
    """One page of Muse results for entry-level and internship jobs (needs a network)."""
    params = [("page", page), *[("level", level) for level in MUSE_LEVELS]]
    if key:
        params.append(("api_key", key))
    request = urllib.request.Request(
        f"{MUSE_URL}?{urllib.parse.urlencode(params)}", headers={"User-Agent": "resume-maxxer-fetch/1.0"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 (fixed https URL)
        return json.loads(response.read().decode("utf-8"))


SOURCES = {
    "usajobs": {
        "source": "USAJOBS Search API (https://data.usajobs.gov/api/search), OPM Public Data",
        "terms": "https://developer.usajobs.gov/guides/terms-of-service",
        "query": {"hiring_paths": list(HIRING_PATHS)},
    },
    "muse": {
        "source": "The Muse public jobs API (https://www.themuse.com/api/public/jobs)",
        "terms": "https://www.themuse.com/developers/api/v2 (record the terms in data/README.md)",
        "query": {"levels": list(MUSE_LEVELS)},
    },
}


def write(
    postings: dict[str, str],
    counts: dict,
    directory: Path = POSTINGS_DIR,
    source: str = "usajobs",
    links: dict[str, str] | None = None,
) -> Path:
    """Save each posting as a .txt file plus a manifest recording the source, terms and counts."""
    directory.mkdir(parents=True, exist_ok=True)
    for stem, text in postings.items():
        (directory / f"{stem}.txt").write_text(text + "\n", encoding="utf-8")
    info = SOURCES[source]
    manifest = {
        "source": info["source"],
        "terms": info["terms"],
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **info["query"],
        "counts": counts,
        "files": sorted(postings),
    }
    if links:
        manifest["links"] = {stem: links[stem] for stem in sorted(links)}
    # One manifest per source, so fetching from both keeps both records.
    path = directory / ("_manifest.json" if source == "usajobs" else f"_manifest_{source}.json")
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def _main_muse(target: int, out: Path) -> None:
    key = os.environ.get("MUSE_API_KEY", "").strip()
    seen = {_fingerprint(p.read_text(encoding="utf-8")) for p in out.glob("*.txt")} if out.exists() else set()
    postings: dict[str, str] = {}
    links: dict[str, str] = {}
    totals = {"results": 0, "too_short": 0, "duplicate": 0, "kept": 0}
    for page_number in range(MUSE_MAX_PAGES):  # The Muse counts pages from 0
        if len(postings) >= target:
            break
        try:
            page = fetch_muse_page(page_number, key)
        except Exception as error:  # network, HTTP or a bot-check page that isn't JSON
            print(f"Request failed for The Muse page {page_number}: {error}", file=sys.stderr)
            if page_number == 0 and not key:
                print("Without MUSE_API_KEY the site may refuse the request; register for a key and set it.", file=sys.stderr)
            break
        found, counts, found_links = collect_muse([page], target - len(postings), seen)
        postings.update(found)
        links.update(found_links)
        for name, value in counts.items():
            totals[name] += value
        if not page.get("results") or page_number + 1 >= int(page.get("page_count") or 0):
            break
    if not postings:
        sys.exit("No postings saved from The Muse. Check MUSE_API_KEY and the internet connection.")
    path = write(postings, totals, out, source="muse", links=links)
    print(f"Saved {len(postings)} posting(s) to {out} ({totals}). Manifest: {path}")
    if len(postings) < target:
        print(f"Fewer than the {target} wanted: The Muse returned no more entry-level or internship jobs.")


def main(argv: list[str] | None = None) -> None:
    from dotenv import load_dotenv

    load_dotenv()  # keys live in .env, as for the rest of the app
    args = argparse.ArgumentParser(description="Fetch entry-level postings from USAJOBS or The Muse (M1).")
    args.add_argument("--source", choices=sorted(SOURCES), default="usajobs")
    args.add_argument("--target", type=int, default=100, help="how many postings to keep")
    args.add_argument("--out", type=Path, default=POSTINGS_DIR)
    options = args.parse_args(argv)
    if options.source == "muse":
        _main_muse(options.target, options.out)
        return
    key, email = os.environ.get("USAJOBS_API_KEY", "").strip(), os.environ.get("USAJOBS_EMAIL", "").strip()
    if not key or not email:
        sys.exit("Set USAJOBS_API_KEY and USAJOBS_EMAIL first (free key: https://developer.usajobs.gov/apirequest/).")

    seen: set[str] = set()
    postings: dict[str, str] = {}
    totals = {"results": 0, "too_short": 0, "duplicate": 0, "kept": 0}
    for hiring_path in HIRING_PATHS:
        for page_number in range(1, MAX_PAGES + 1):
            if len(postings) >= options.target:
                break
            try:
                page = fetch_page(hiring_path, page_number, key, email)
            except Exception as error:  # network or HTTP error: say what and stop cleanly
                print(f"Request failed for {hiring_path} page {page_number}: {error}", file=sys.stderr)
                break
            found, counts = collect([page], options.target - len(postings), seen)
            postings.update(found)
            for name, value in counts.items():
                totals[name] += value
            if not ((page.get("SearchResult") or {}).get("SearchResultItems")):
                break
    if not postings:
        sys.exit("No postings saved. Check the key, the email, and the internet connection.")
    path = write(postings, totals, options.out)
    print(f"Saved {len(postings)} posting(s) to {options.out} ({totals}). Manifest: {path}")
    if len(postings) < options.target:
        print(f"Fewer than the {options.target} wanted: USAJOBS returned no more for these hiring paths.")


if __name__ == "__main__":
    main()
