"""L2, E3, T4: one local page for the human reviews, and the step that records them.

Run from the repo root:
  python -m evaluation.review_page make      # writes evaluation/ratings/review.html; open it in a browser
  python -m evaluation.review_page import <review_results.json>

The page has three parts, each pre-filled with Claude Code's own verdicts
(evaluation/reviews/claude_prefill.json), clearly marked as such:
- L2: every E2b rewrite with its facts; ok, borderline or invented.
- E3: the 40 clarity items from `rating_sheets make` (half originals, half
  rewrites, shuffled; which is which is not shown); 1 to 5 with the rubric.
- T4: the exports as rendered by our PDF, Word, Google Docs and LibreOffice;
  sign off or list what to fix.
Every answer starts as Claude's; the reviewer accepts or changes each one, and
the page keeps a count of how many were changed. Progress is kept in the
browser; "Download results" saves review_results.json.

`import` writes the reviewer's answers into the sheets the existing scripts
read (claims_sheet.csv, clarity_rater_a.csv), copies them and Claude's to
evaluation/reviews/ (committed), and prints the L2 and E3 reports:
- L2: claim_review.check (invented rate; what each automatic check caught).
- E3: Spearman between the reviewer and metrics.bullet_clarity, between the
  reviewer and Claude (a model rater, not a second person), and mean scores
  for originals and rewrites.
"""

from __future__ import annotations

import argparse
import base64
import csv
import html
import json
import shutil
import sys
from pathlib import Path
from statistics import mean

from evaluation import claim_review
from evaluation.rating_sheets import RATINGS_DIR, spearman

REVIEWS = Path(__file__).parent / "reviews"
PREFILL = REVIEWS / "claude_prefill.json"
RENDERS = REVIEWS / "t4_renders"
PAGE = RATINGS_DIR / "review.html"
CLARITY_SHEET = RATINGS_DIR / "clarity_rater_a.csv"
CLARITY_KEY = RATINGS_DIR / "key_clarity.csv"
RUBRIC = Path(__file__).parent.parent / "docs" / "RATING_RUBRICS.md"


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def _rubric(heading: str) -> str:
    """The rubric section under `heading` in RATING_RUBRICS.md, as plain text."""
    text = RUBRIC.read_text(encoding="utf-8")
    start = text.index(heading)
    end = text.find("\n## ", start + 1)
    return text[start:end if end > 0 else None].split("\n", 1)[1].strip()


def make() -> Path:
    for needed, how in ((claim_review.CLAIMS_DIR / claim_review.SHEET, "python -m evaluation.claim_review make"),
                        (CLARITY_SHEET, "python -m evaluation.rating_sheets make --results evaluation/e2b/results_e2b.csv")):
        if not needed.exists():
            sys.exit(f"Missing {needed}. Run: {how}")
    prefill = json.loads(PREFILL.read_text(encoding="utf-8"))
    claims = _rows(claim_review.CLAIMS_DIR / claim_review.SHEET)
    clarity = _rows(CLARITY_SHEET)
    renders = [{"name": p.stem.replace("_", " "), "src": "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()}
               for p in sorted(RENDERS.glob("*.png"))]
    data = {
        "l2": [{"id": r["item"], "entry": r["entry"], "facts": r["facts"].split(" | "), "bullet": r["bullet"], **prefill["l2"][r["item"]]} for r in claims],
        "e3": [{"id": r["item"], "bullet": r["bullet"], **prefill["e3"][r["item"]]} for r in clarity],
        "renders": renders,
        "rubrics": {"l2": _rubric("## Factual accuracy (E4)"), "e3": _rubric("## Clarity (E3)")},
    }
    PAGE.write_text(TEMPLATE.replace("__DATA__", json.dumps(data).replace("</", "<\\/")), encoding="utf-8")
    return PAGE


def _write(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def import_results(results_path: Path) -> dict:
    results = json.loads(results_path.read_text(encoding="utf-8"))
    prefill = json.loads(PREFILL.read_text(encoding="utf-8"))
    REVIEWS.mkdir(exist_ok=True)
    report: dict = {"reviewer": results.get("reviewer", ""), "date": results.get("date", ""),
                    "cards_answered": results.get("answered", {})}  # the rest kept Claude's pre-fill unread

    # L2
    sheet_path = claim_review.CLAIMS_DIR / claim_review.SHEET
    claims = _rows(sheet_path)
    for row in claims:
        answer = results["l2"][row["item"]]
        row["verdict"], row["note"] = answer["verdict"], answer.get("note", "")
    _write(sheet_path, claims, list(claims[0]))
    shutil.copy(sheet_path, REVIEWS / "l2_claims_reviewed.csv")
    shutil.copy(claim_review.CLAIMS_DIR / claim_review.KEY, REVIEWS / "l2_claims_key.csv")
    report["l2"] = claim_review.check(claim_review.CLAIMS_DIR)
    report["l2"]["changed_from_claude"] = sum(results["l2"][i]["verdict"] != prefill["l2"][i]["verdict"] for i in results["l2"])

    # E3
    clarity = _rows(CLARITY_SHEET)
    for row in clarity:
        row["clarity_1_to_5"] = str(results["e3"][row["item"]]["score"])
    _write(CLARITY_SHEET, clarity, list(clarity[0]))
    key = _rows(CLARITY_KEY)
    human = [float(r["clarity_1_to_5"]) for r in clarity]
    model = [float(prefill["e3"][r["item"]]["score"]) for r in clarity]
    metric = [float(r["metric"]) for r in key]
    kinds = [r["kind"] for r in key]
    _write(REVIEWS / "e3_clarity_reviewed.csv",
           [{"item": r["item"], "kind": k["kind"], "bullet": r["bullet"], "human": r["clarity_1_to_5"],
             "claude": prefill["e3"][r["item"]]["score"], "metric": k["metric"]} for r, k in zip(clarity, key)],
           ["item", "kind", "bullet", "human", "claude", "metric"])
    report["e3"] = {
        "items": len(human),
        "human_vs_metric_spearman": round(spearman(human, metric), 3),
        "claude_vs_metric_spearman": round(spearman(model, metric), 3),
        "human_vs_claude_spearman": round(spearman(human, model), 3),
        "human_mean_original": round(mean(h for h, k in zip(human, kinds) if k == "original"), 2),
        "human_mean_rewritten": round(mean(h for h, k in zip(human, kinds) if k == "rewritten"), 2),
        "changed_from_claude": sum(h != m for h, m in zip(human, model)),
    }

    # T4
    report["t4"] = results.get("t4", {})
    (REVIEWS / "review_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    shutil.copy(results_path, REVIEWS / "review_results.json")
    return report


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description="Human review page for L2, E3 and T4.")
    args.add_argument("action", choices=["make", "import"])
    args.add_argument("results", nargs="?", type=Path)
    options = args.parse_args(argv)
    if options.action == "make":
        print(f"Open {make().resolve().as_uri()}")
    else:
        if not options.results:
            sys.exit("Give the review_results.json the page downloaded.")
        print(json.dumps(import_results(options.results), indent=2))


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Resume Maxxer review: L2, E3, T4</title>
<style>
:root{color-scheme:light dark;--bg:light-dark(#fafaf9,#161616);--panel:light-dark(#fff,#202020);--ink:light-dark(#151515,#eee);--mute:light-dark(#666,#aaa);--line:light-dark(#ddd,#3a3a3a);--accent:#1f4fd1;--claude:light-dark(#fff4d6,#3a3115);--changed:light-dark(#e3f5e8,#173322)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
header{position:sticky;top:0;background:var(--panel);border-bottom:1px solid var(--line);padding:10px 20px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;z-index:2}
header h1{font-size:17px;margin:0 12px 0 0}nav button,.btn{font:inherit;padding:6px 12px;border:1px solid var(--line);background:var(--panel);color:var(--ink);border-radius:6px;cursor:pointer;min-height:36px}
nav button[aria-current=true]{background:var(--ink);color:var(--bg)}.btn.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
.progress{color:var(--mute);font-size:14px}main{max-width:980px;margin:0 auto;padding:20px}
.intro{background:var(--claude);border-radius:8px;padding:12px 16px;margin-bottom:16px}
details.rubric{margin-bottom:16px}details.rubric pre{white-space:pre-wrap;font:13px/1.5 ui-monospace,monospace;background:var(--panel);padding:12px;border:1px solid var(--line);border-radius:6px}
.item{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px 16px;margin-bottom:10px}
.item.done{border-left:4px solid var(--accent)}.item.changed{background:var(--changed)}
.item .n{font:12px ui-monospace,monospace;color:var(--mute)}.facts{color:var(--mute);font-size:14px;margin:4px 0}
.bullet{font-size:16px;font-weight:500;margin:6px 0 10px}
.choices{display:flex;flex-wrap:wrap;gap:6px}.choices button{font:inherit;min-width:44px;min-height:36px;padding:4px 12px;border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:6px;cursor:pointer}
.choices button[aria-pressed=true]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.claude{font-size:13px;color:var(--mute);margin-top:8px}.claude b{color:var(--ink)}
input.note,textarea{width:100%;font:inherit;padding:6px 8px;margin-top:8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink)}
.bulk{margin:0 0 14px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.renders{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}.renders figure{margin:0;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:8px}
.renders img{width:100%;border:1px solid var(--line)}.renders figcaption{font-size:14px;margin-top:6px}
button:focus-visible,input:focus-visible,textarea:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
</style></head><body>
<header><h1>Review: L2, E3, T4</h1><nav aria-label="Sections"><button data-tab="l2">L2 claims</button> <button data-tab="e3">E3 clarity</button> <button data-tab="t4">T4 look</button></nav>
<span class="progress" id="progress" aria-live="polite"></span><span style="flex:1"></span>
<label>Your name <input id="reviewer" style="width:12em"></label><button class="btn primary" id="download">Download results</button></header>
<main id="main"></main>
<script>
const D=__DATA__;const KEY="resume-maxxer-review-v2";
const S=JSON.parse(localStorage.getItem(KEY)||"null")||{l2:{},e3:{},t4:{signoff:"",fixes:""},confirmed:{l2:{},e3:{}},reviewer:""};
let tab="l2";const save=()=>{localStorage.setItem(KEY,JSON.stringify(S));progress()};
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const val=(part,it)=>S[part][it.id]??(part==="l2"?{verdict:it.verdict,note:it.note}:{score:it.score});
function progress(){const c=p=>Object.keys(S.confirmed[p]).length;document.getElementById("progress").textContent=`L2 ${c("l2")}/${D.l2.length} · E3 ${c("e3")}/${D.e3.length} · T4 ${S.t4.signoff?"answered":"open"}`}
function render(){document.querySelectorAll("nav button").forEach(b=>b.setAttribute("aria-current",b.dataset.tab===tab));const m=document.getElementById("main");
if(tab==="l2"){m.innerHTML=`<div class="intro"><b>L2: does each rewrite say only what the student said?</b> Each answer starts as <b>Claude Code's verdict</b> (yellow note). Read the bullet against its facts and keep or change it; a card is counted once you've clicked an answer. Rows you change turn green.</div>
<details class="rubric"><summary>Rubric</summary><pre>${esc(D.rubrics.l2)}\n\nHere: ok = everything is in the facts or the entry title; borderline = a small addition you'd probably accept; invented = adds something the student didn't say.</pre></details>
<div class="bulk"><button class="btn" id="confirm-rest">Mark every remaining card as read, keeping Claude's verdict</button><span class="progress">Only use this after reading them.</span></div>`+
D.l2.map(it=>{const v=val("l2",it);const ch=v.verdict!==it.verdict;return `<div class="item ${S.confirmed.l2[it.id]?"done":""} ${ch?"changed":""}" data-id="${it.id}"><div class="n">#${it.id} · ${esc(it.entry)}</div>
<div class="facts">Facts: ${it.facts.map(esc).join(" · ")}</div><div class="bullet">${esc(it.bullet)}</div>
<div class="choices" role="group" aria-label="Verdict for item ${it.id}">${["ok","borderline","invented"].map(x=>`<button data-l2="${x}" aria-pressed="${v.verdict===x}">${x}</button>`).join("")}</div>
<input class="note" data-note placeholder="Note (what was added, if anything)" value="${esc(v.note||"")}" aria-label="Note for item ${it.id}">
<div class="claude">Claude Code said <b>${it.verdict}</b>${it.note?": "+esc(it.note):""}</div></div>`}).join("")}
else if(tab==="e3"){m.innerHTML=`<div class="intro"><b>E3: how clear is each bullet, 1 to 5?</b> Half are students' notes and half are rewrites, shuffled; rate each on its own. Each starts at <b>Claude Code's score</b>.</div>
<details class="rubric" open><summary>Rubric</summary><pre>${esc(D.rubrics.e3)}</pre></details>`+
D.e3.map(it=>{const v=val("e3",it);const ch=v.score!==it.score;return `<div class="item ${S.confirmed.e3[it.id]?"done":""} ${ch?"changed":""}" data-id="${it.id}"><div class="n">#${it.id}</div><div class="bullet">${esc(it.bullet)}</div>
<div class="choices" role="group" aria-label="Clarity for item ${it.id}">${[1,2,3,4,5].map(x=>`<button data-e3="${x}" aria-pressed="${v.score===x}">${x}</button>`).join("")}</div>
<div class="claude">Claude Code said <b>${it.score}</b>: ${esc(it.note)}</div></div>`}).join("")}
else{m.innerHTML=`<div class="intro"><b>T4: does the exported resume look finished?</b> These are the same resumes as rendered by our PDF export, Microsoft Word, Google Docs and LibreOffice. Claude Code's view: all four render cleanly, with the same page breaks, aligned dates and no stranded headings; Google Docs and LibreOffice substitute a similar font for Calibri.</div>
<div class="item"><div class="choices" role="group" aria-label="Sign-off">${[["yes","Signed off: it looks finished"],["fixes","Not yet: fixes below"]].map(([k,l])=>`<button data-t4="${k}" aria-pressed="${S.t4.signoff===k}">${l}</button>`).join("")}</div>
<textarea id="fixes" rows="3" placeholder="What should change (spacing, fonts, alignment), if anything">${esc(S.t4.fixes)}</textarea></div>
<div class="renders">${D.renders.map(r=>`<figure><a href="${r.src}" target="_blank"><img src="${r.src}" alt="${esc(r.name)}"></a><figcaption>${esc(r.name)}</figcaption></figure>`).join("")}</div>`}}
document.querySelector("nav").addEventListener("click",e=>{const b=e.target.closest("button");if(b){tab=b.dataset.tab;render();scrollTo(0,0)}});
document.getElementById("main").addEventListener("click",e=>{const b=e.target.closest("button");if(!b)return;
if(b.id==="confirm-rest"){D.l2.forEach(it=>{S.confirmed.l2[it.id]=true;S.l2[it.id]=val("l2",it)});save();render();return}
const card=b.closest(".item");const id=card?.dataset.id;
if(b.dataset.l2){const it=D.l2.find(x=>x.id===id);S.l2[id]={...val("l2",it),verdict:b.dataset.l2};S.confirmed.l2[id]=true}
else if(b.dataset.e3){S.e3[id]={score:+b.dataset.e3};S.confirmed.e3[id]=true}
else if(b.dataset.t4){S.t4.signoff=b.dataset.t4}else return;save();const y=scrollY;render();scrollTo(0,y)});
document.getElementById("main").addEventListener("input",e=>{if(e.target.dataset.note!==undefined){const id=e.target.closest(".item").dataset.id;const it=D.l2.find(x=>x.id===id);S.l2[id]={...val("l2",it),note:e.target.value};save()}
if(e.target.id==="fixes"){S.t4.fixes=e.target.value;save()}});
const rv=document.getElementById("reviewer");rv.value=S.reviewer;rv.addEventListener("input",()=>{S.reviewer=rv.value;save()});
document.getElementById("download").addEventListener("click",()=>{const miss=[["L2",D.l2.length-Object.keys(S.confirmed.l2).length],["E3",D.e3.length-Object.keys(S.confirmed.e3).length]].filter(x=>x[1]>0);
if(miss.length&&!confirm(`Not every card is answered (${miss.map(x=>x[0]+": "+x[1]+" left").join(", ")}). Unanswered ones keep Claude's verdict. Download anyway?`))return;
if(!S.reviewer.trim()){alert("Add your name first.");return}
const out={reviewer:S.reviewer.trim(),date:new Date().toISOString().slice(0,10),l2:Object.fromEntries(D.l2.map(it=>[it.id,val("l2",it)])),e3:Object.fromEntries(D.e3.map(it=>[it.id,val("e3",it)])),
answered:{l2:Object.keys(S.confirmed.l2).length,e3:Object.keys(S.confirmed.e3).length},t4:S.t4};
const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(out,null,1)],{type:"application/json"}));a.download="review_results.json";a.click()});
progress();render();
</script></body></html>"""

if __name__ == "__main__":
    main()
