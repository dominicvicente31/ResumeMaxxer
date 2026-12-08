import { useEffect, useRef, useState } from "react";
import { checkBullet, regenerateBullet } from "../api/client.js";
import { ISSUE_HELP, addedWords, describeAdded, describeFlags, effectiveBullet } from "../review/bulletReview.js";

const CHOICE_LABEL = { revised: "Using the rewrite", original: "Using your original", edited: "Using your edit" };

/**
 * One original/rewrite pair on the Results page (work plan W2 and W3).
 *
 * @param {{ bullet: object, entry: object, jobDescription: string, canRegenerate: boolean,
 *           onChange: (next: object) => Promise<void> }} props
 *   onChange receives the bullet with the student's choice applied; the page saves it.
 */
export default function BulletRow({ bullet: b, entry, jobDescription, canRegenerate, onChange }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const editButton = useRef(null);
  const returnFocus = useRef(false);
  const current = effectiveBullet(b);

  // After Save or Cancel, put keyboard focus back on this bullet's Edit button (W7).
  useEffect(() => {
    if (!editing && returnFocus.current) {
      returnFocus.current = false;
      editButton.current?.focus();
    }
  }, [editing]);
  const stopEditing = () => {
    returnFocus.current = true;
    setEditing(false);
  };
  const unchanged = b.revised && b.revised === b.original;
  // Phrases the rewrite adds beyond the student's own words (L2): the purpose and
  // outcome clauses E2 found, which the fact guard's rules can't see.
  const addedNote =
    current.choice === "revised" && !unchanged && b.revised
      ? describeAdded(addedWords(b.revised, [b.original, ...(entry.facts ?? []), entry.context ?? ""]).phrases)
      : "";

  const act = async (label, work) => {
    setBusy(label);
    setError("");
    try {
      await work();
    } catch (err) {
      setError(err.message || "That didn't work. Try again.");
    } finally {
      setBusy("");
    }
  };

  const choose = (choice) => act(choice, () => onChange({ ...b, choice }));

  const startEdit = () => {
    setDraft(current.text || b.original);
    setEditing(true);
    setError("");
  };

  const saveEdit = () =>
    act("save", async () => {
      const text = draft.trim();
      if (!text) throw new Error("A bullet can't be empty. Use your original instead if you want to drop the rewrite.");
      const checks = await checkBullet(text, entry);
      await onChange({ ...b, choice: "edited", edited: text, editedFlags: checks.flags, editedIssues: checks.issues });
      stopEditing();
    });

  const regenerate = () =>
    act("regenerate", async () => {
      // Ask for wording unlike the rewrites already shown for this bullet.
      const avoid = [...new Set([...(b.earlierRewrites ?? []), b.revised].filter(Boolean))];
      const fresh = await regenerateBullet(b.original, entry, jobDescription, avoid);
      await onChange({ ...b, revised: fresh.revised, flags: fresh.flags, issues: fresh.issues, choice: "revised", earlierRewrites: avoid });
    });

  return (
    <div className={`bullet-row choice-${current.choice}`}>
      <div>
        <span className="tag">Original</span>
        {b.original || <span className="muted">(none)</span>}
      </div>

      <div className="bullet-review">
        {editing ? (
          <div className="bullet-edit">
            <label className="tag" htmlFor={`edit-${entry.title}-${b.original}`}>Your wording</label>
            <textarea
              id={`edit-${entry.title}-${b.original}`}
              rows={3}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Escape" && !busy) { e.preventDefault(); stopEditing(); }
              }}
              aria-describedby={`edit-help-${entry.title}-${b.original}`}
              autoFocus
            />
            <span id={`edit-help-${entry.title}-${b.original}`} className="field-help">Esc cancels.</span>
            <div className="bullet-actions">
              <button type="button" className="button small primary" onClick={saveEdit} disabled={Boolean(busy)}>
                {busy === "save" ? "Checking…" : "Save"}
              </button>
              <button type="button" className="button small" onClick={stopEditing} disabled={Boolean(busy)}>Cancel</button>
            </div>
          </div>
        ) : (
          <>
            <span className={`tag ${current.choice === "revised" && !unchanged ? "new" : ""}`}>
              {CHOICE_LABEL[current.choice]}
            </span>
            {current.choice === "revised" && unchanged ? (
              <span className="muted">Unchanged</span>
            ) : (
              current.text || <span className="muted">(removed)</span>
            )}

            {addedNote && <div className="flag">{addedNote}</div>}
            {current.flags.length > 0 && <div className="flag">{describeFlags(current.flags)}</div>}

            {current.issues?.length > 0 && (
              <details className="issues">
                <summary>
                  Passes {5 - current.issues.length} of 5 clarity checks
                </summary>
                <ul>
                  {current.issues.map((name) => <li key={name}>{ISSUE_HELP[name] ?? name}</li>)}
                </ul>
              </details>
            )}
            {current.issues?.length === 0 && current.text && <div className="passes">Passes all 5 clarity checks</div>}

            <div className="bullet-actions" role="group" aria-label="Choose wording">
              {current.choice !== "revised" && b.revised && (
                <button type="button" className="button small" onClick={() => choose("revised")} disabled={Boolean(busy)}>
                  Use rewrite
                </button>
              )}
              {current.choice !== "original" && b.original && !(unchanged && current.choice === "revised") && (
                <button type="button" className="button small" onClick={() => choose("original")} disabled={Boolean(busy)}>
                  Use original
                </button>
              )}
              <button type="button" ref={editButton} className="button small" onClick={startEdit} disabled={Boolean(busy)}>Edit</button>
              {b.original && (
                <button
                  type="button"
                  className="button small"
                  onClick={regenerate}
                  disabled={!canRegenerate || Boolean(busy)}
                  title={canRegenerate ? "Ask for a different rewrite" : "Needs an Anthropic API key on the server"}
                >
                  {busy === "regenerate" ? "Rewriting…" : "Regenerate"}
                </button>
              )}
            </div>
          </>
        )}
        {error && <p className="field-help error">{error}</p>}
      </div>
    </div>
  );
}
