import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import FilePreview from "../components/FilePreview.jsx";
import {
  MIN_JOB_DESCRIPTION_CHARS,
  evaluateResume,
  getStatus,
  SUPPORTED_EXTENSIONS,
  jobDescriptionProblem,
  validateFile,
} from "../api/client.js";
import { getPrimary } from "../history/historyStore.js";
import { useUpload } from "../context/UploadContext.jsx";
import { acknowledgePrivacy, hasAcknowledgedPrivacy } from "../privacy.js";
import Arrow from "../components/Arrow.jsx";
import { IS_DEMO } from "../components/DemoBanner.jsx";
import { DEMO_SAMPLES } from "../demo/samples.js";

export default function UploadPage() {
  const navigate = useNavigate();
  const {
    file, setFile, previousFileName, jobDescription, setJobDescription,
    usePrimary, setUsePrimary, makePrimary, setMakePrimary,
    setPending, setProgress, setRejection,
  } = useUpload();
  const [primary, setPrimaryState] = useState(null);
  const [llmConfigured, setLlmConfigured] = useState(null); // null until the server says
  const [dragging, setDragging] = useState(false);
  const [jobTouched, setJobTouched] = useState(false);
  const [privacyOk, setPrivacyOk] = useState(hasAcknowledgedPrivacy);
  const inputRef = useRef(null);

  useEffect(() => {
    getPrimary()
      .then((found) => {
        setPrimaryState(found);
        if (!found) setUsePrimary(false); // a remembered choice can outlive a deleted primary
      })
      .catch(() => setPrimaryState(null));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    getStatus().then((s) => setLlmConfigured(Boolean(s.llmConfigured))).catch(() => setLlmConfigured(true));
  }, []);

  const jobProblem = jobDescriptionProblem(jobDescription);
  const jobLength = jobDescription.trim().length;
  const ready = privacyOk && !jobProblem && (usePrimary ? Boolean(primary) : Boolean(file));

  // Say why Evaluate is disabled instead of leaving a grey button (W1).
  const missing = [];
  if (!usePrimary && !file) missing.push(previousFileName ? `choose ${previousFileName} again` : "add your resume");
  if (jobProblem) {
    const short = MIN_JOB_DESCRIPTION_CHARS - jobLength;
    missing.push(jobLength === 0 ? "paste the job description" : `add ${short} more character${short === 1 ? "" : "s"} to the job description`);
  }
  if (!privacyOk) missing.push("read the note about where your resume goes");

  const pick = (picked) => {
    if (!picked) return;
    setFile(picked);
    setUsePrimary(false);
  };

  // Demo: fill the form with a fictional resume and its job; the server has saved replies for these.
  const useSample = (sample) => {
    pick(new File([sample.resume], sample.fileName, { type: "text/plain" }));
    setMakePrimary(false);
    setJobDescription(sample.jobDescription);
  };

  const submit = (event) => {
    event.preventDefault();
    setJobTouched(true);
    if (!ready) return;
    if (!usePrimary) {
      const check = validateFile(file);
      if (!check.ok) {
        setRejection(check.reason);
        navigate("/incompatible");
        return;
      }
    }
    const controller = new AbortController();
    setProgress(null);
    const promise = evaluateResume({ file, usePrimary, makePrimary, jobDescription }, controller.signal, setProgress);
    promise.catch(() => {}); // handled on the Loading page; this avoids an unhandled-rejection warning
    setPending({ promise, controller });
    navigate("/loading");
  };

  return (
    <section className="narrow">
      <h1>Upload your resume</h1>
      <p className="muted">Accepted formats: {SUPPORTED_EXTENSIONS.map((e) => "." + e).join(", ")}</p>

      {IS_DEMO && (
        <div className="demo-samples" role="group" aria-labelledby="demo-samples-title">
          <p id="demo-samples-title"><strong>Try an example</strong> <span className="muted">· fictional students, instant results</span></p>
          <div className="demo-sample-buttons">
            {DEMO_SAMPLES.map((sample) => (
              <button key={sample.fileName} type="button" className="button" onClick={() => useSample(sample)}>
                {sample.label}
              </button>
            ))}
          </div>
        </div>
      )}

      <form onSubmit={submit} noValidate>
        {primary && (
          <div className="source-toggle" role="radiogroup" aria-label="Resume to evaluate">
            <label className={`source-option ${!usePrimary ? "selected" : ""}`}>
              <input type="radio" name="resume-source" checked={!usePrimary} onChange={() => setUsePrimary(false)} />
              Upload a file
            </label>
            <label className={`source-option ${usePrimary ? "selected" : ""}`}>
              <input type="radio" name="resume-source" checked={usePrimary} onChange={() => setUsePrimary(true)} />
              Use my primary resume <span className="muted">({primary.fileName})</span>
            </label>
          </div>
        )}

        {!usePrimary && (
          <>
            <div
              className={`dropzone ${dragging ? "dragging" : ""}`}
              onClick={() => inputRef.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => { e.preventDefault(); setDragging(false); pick(e.dataTransfer.files[0]); }}
              role="button"
              tabIndex={0}
              aria-label={file ? `Resume file: ${file.name}. Press Enter to choose a different file.` : "Choose your resume file"}
              onKeyDown={(e) => {
                if (e.key !== "Enter" && e.key !== " ") return;
                e.preventDefault(); // Space would otherwise scroll the page
                inputRef.current?.click();
              }}
            >
              {file ? (
                <>
                  <strong>{file.name}</strong>
                  <span className="muted">{(file.size / 1024).toFixed(1)} KB · click to change</span>
                </>
              ) : previousFileName ? (
                <>
                  <strong>Choose {previousFileName} again</strong>
                  <span className="muted">Your browser can't keep a picked file after the page reloads. Drop it here or click to browse.</span>
                </>
              ) : (
                <>
                  <strong>Drop a file here</strong>
                  <span className="muted">or click to browse</span>
                </>
              )}
              {/* No `accept` filter on purpose: wrong file types go to the Incompatible page. */}
              <input ref={inputRef} type="file" hidden onChange={(e) => pick(e.target.files[0])} />
            </div>

            {file && <FilePreview file={file} />}

            {file && (
              <label className="checkbox">
                <input type="checkbox" checked={makePrimary} onChange={(e) => setMakePrimary(e.target.checked)} />
                Save this as my primary resume
                <span className="muted"> · reuse it for other job postings without uploading again</span>
              </label>
            )}
          </>
        )}

        <label className="field">
          <span className="field-label-row">
            <span>Target job description <span className="required">(required)</span></span>
            <Link to="/prompts" className="small">Choose a saved job description</Link>
          </span>
          <textarea
            rows={7}
            value={jobDescription}
            onChange={(e) => setJobDescription(e.target.value)}
            onBlur={() => setJobTouched(true)}
            aria-invalid={jobTouched && Boolean(jobProblem)}
            aria-describedby="job-help"
            placeholder="Paste the full job posting: responsibilities, required skills, and qualifications."
          />
          <span id="job-help" className={`field-help ${jobTouched && jobProblem ? "error" : ""}`}>
            {jobLength} / {MIN_JOB_DESCRIPTION_CHARS} characters minimum
            {jobTouched && jobProblem ? ` · ${jobProblem}` : ""}
          </span>
        </label>

        {!privacyOk && (
          <div className="notice privacy-notice" role="note" aria-labelledby="privacy-title">
            <p><strong id="privacy-title">Where your resume goes</strong></p>
            <p>
              When you evaluate, the text of your resume and the job description are sent to our server and,
              from there, to Anthropic's Claude API to grade and rewrite it. The server keeps nothing.
            </p>
            <p>
              Your results, saved job descriptions, and primary resume stay in this browser on this device.
              You can remove all of it any time from the History page ("Clear all my data").
            </p>
            <button
              type="button"
              className="button"
              onClick={() => { acknowledgePrivacy(); setPrivacyOk(true); }}
            >
              Got it
            </button>
          </div>
        )}

        <div className="actions">
          <button type="submit" className="button primary cta" disabled={!ready} aria-describedby="evaluate-help">Evaluate resume <Arrow /></button>
          {!ready && missing.length > 0 ? (
            <span id="evaluate-help" className="field-help">
              To continue, {missing.length > 2 ? `${missing.slice(0, -1).join(", ")}, and ${missing.at(-1)}` : missing.join(" and ")}.
            </span>
          ) : (
            <span id="evaluate-help" className="field-help">
              {llmConfigured === null ? "" : llmConfigured ? "Takes about 30 to 60 seconds." : "Takes a few seconds."}
            </span>
          )}
        </div>
      </form>
    </section>
  );
}
