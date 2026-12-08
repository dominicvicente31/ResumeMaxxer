import { useEffect, useRef, useState } from "react";
import { EXPORT_FORMATS, EXPORT_TEMPLATES, downloadResume, exportResume } from "../api/client.js";

// The chosen look is remembered on this device; "Clear all my data" removes it with the other resume-maxxer.* keys.
const TEMPLATE_KEY = "resume-maxxer.template";

function savedTemplate() {
  try {
    const saved = localStorage.getItem(TEMPLATE_KEY);
    return saved in EXPORT_TEMPLATES ? saved : "classic";
  } catch {
    return "classic";
  }
}

/**
 * "Download PDF" as the main action, with an arrow that opens the other formats
 * and the choice of look (classic or modern) for the PDF and Word files (T7).
 * Pass `submission` (an evaluation from history) or `resume` (a resume built on the Create page).
 * @param {{ submission?: object, resume?: object, onError: (message: string) => void }} props
 */
export default function DownloadMenu({ submission, resume, onError }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState("");
  const [template, setTemplate] = useState(savedTemplate);
  const wrapRef = useRef(null);
  const toggleRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    const onClick = (e) => !wrapRef.current?.contains(e.target) && setOpen(false);
    const onKey = (e) => {
      if (e.key === "Escape") {
        setOpen(false);
        toggleRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    wrapRef.current?.querySelector('[role^="menuitem"]')?.focus();
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const download = async (format) => {
    setOpen(false);
    setBusy(format);
    onError("");
    try {
      await (resume ? exportResume(resume, format, template) : downloadResume(submission, format, template));
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy("");
    }
  };

  const others = Object.entries(EXPORT_FORMATS).filter(([format]) => format !== "pdf");

  const choose = (name) => {
    setTemplate(name);
    try {
      localStorage.setItem(TEMPLATE_KEY, name);
    } catch {
      // storage full or blocked: the choice still applies until the page is closed
    }
  };

  const onMenuKey = (e) => {
    const items = [...wrapRef.current.querySelectorAll('[role^="menuitem"]')];
    const index = items.indexOf(document.activeElement);
    if (e.key === "ArrowDown") { e.preventDefault(); items[(index + 1) % items.length]?.focus(); }
    if (e.key === "ArrowUp") { e.preventDefault(); items[(index - 1 + items.length) % items.length]?.focus(); }
    // Tab leaves the menu from any item (arrows move inside it), so it closes (W7).
    if (e.key === "Tab") setOpen(false);
  };

  // Tabbing out of the menu closes it, like clicking elsewhere (W7).
  const onBlur = (e) => {
    if (open && !wrapRef.current?.contains(e.relatedTarget)) setOpen(false);
  };

  return (
    <div className="split-button" ref={wrapRef} onBlur={onBlur}>
      <button type="button" className="button primary split-main" onClick={() => download("pdf")} disabled={Boolean(busy)}>
        {busy === "pdf" ? "Preparing…" : "Download PDF"}
        {template !== "classic" && !busy && <span className="split-note"> ({EXPORT_TEMPLATES[template].label})</span>}
      </button>
      <button
        type="button"
        ref={toggleRef}
        className="button primary split-toggle"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="More download formats and looks"
        onClick={() => setOpen((o) => !o)}
        disabled={Boolean(busy)}
      >
        <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
      </button>
      {open && (
        <div className="split-menu" role="menu" aria-label="Download formats and looks" onKeyDown={onMenuKey}>
          {others.map(([format, { label }]) => (
            <button key={format} type="button" role="menuitem" className="split-item" onClick={() => download(format)}>
              {label}
            </button>
          ))}
          <div className="split-group" role="group" aria-labelledby="look-label">
            <span id="look-label" className="split-label">Look (PDF and Word)</span>
            {Object.entries(EXPORT_TEMPLATES).map(([name, { label, hint }]) => (
              <button
                key={name}
                type="button"
                role="menuitemradio"
                aria-checked={template === name}
                className="split-item split-radio"
                onClick={() => choose(name)}
              >
                <span aria-hidden="true" className="split-check">{template === name ? "●" : "○"}</span>
                <span>
                  {label}
                  <span className="split-hint">{hint}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
      {busy && busy !== "pdf" && <span className="field-help">Preparing {EXPORT_FORMATS[busy].label}…</span>}
    </div>
  );
}
