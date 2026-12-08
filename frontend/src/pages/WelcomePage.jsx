import { Link } from "react-router-dom";
import Arrow from "../components/Arrow.jsx";

const ICONS = {
  target: (
    <>
      <circle cx="12" cy="12" r="8" />
      <circle cx="12" cy="12" r="4" />
      <circle cx="12" cy="12" r="0.6" fill="currentColor" />
    </>
  ),
  pen: <path d="M4 20h4L19 9a2.1 2.1 0 0 0-3-3L5 17v3ZM14 8l3 3" />,
  clock: (
    <>
      <circle cx="12" cy="12" r="8" />
      <path d="M12 7.5V12l3 2" />
    </>
  ),
};

const FEATURES = [
  {
    icon: "target",
    title: "Job alignment",
    body: "Paste a job posting and get a 0-100 grade on how well your resume covers its keywords and backs them up with real experience.",
  },
  {
    icon: "pen",
    title: "Rewritten bullets",
    body: "See each bullet rewritten next to your original, with writing advice. Anything we can't trace to your resume is flagged.",
  },
  {
    icon: "clock",
    title: "Primary resume and history",
    body: "Save your main resume once and check it against new postings. Your last 30 evaluations are kept so you can compare drafts.",
  },
];

/**
 * A line drawing of a resume with annotation callouts, like an architect's
 * elevation: what the app looks at, labelled. Decorative only.
 */
function ResumeDrawing() {
  const label = { fontSize: 9, letterSpacing: 1.4, fontWeight: 600, fill: "currentColor" };
  const left = [
    [50, "Name + contact", 356],
    [146, "Action verb", 362],
    [186, "Measured result", 362],
    [312, "Education", 356],
  ];
  const right = [
    [126, "Role", "Align 74", 624],
    [166, "Rewrite", "Clarity 0.78", 604],
    [248, "Keyword match", "+12", 618],
    [290, "Fact check", "Pass", 624],
  ];
  return (
    <svg className="hero-drawing" viewBox="0 0 980 330" aria-hidden="true" focusable="false"
      fill="none" stroke="currentColor" strokeWidth="1" strokeLinecap="round">
      {/* The page, cropped at the bottom by the card */}
      <path d="M330 340V22a12 12 0 0 1 12-12h296a12 12 0 0 1 12 12v318" strokeOpacity="0.9" />
      <path d="M318 340V34" strokeOpacity="0.25" />
      <path d="M662 340V34" strokeOpacity="0.25" />
      <g strokeOpacity="0.8">
        <rect x="360" y="40" width="150" height="16" rx="3" />
        <path d="M360 70h200" strokeOpacity="0.45" />
        <path d="M360 98h70" strokeWidth="2.5" />
        <path d="M360 108h260" strokeOpacity="0.35" />
        <path d="M360 126h160M580 126h40" />
        {[146, 166, 186].map((y) => <circle key={y} cx="366" cy={y} r="2" fill="currentColor" />)}
        <path d="M376 146h224M376 186h184" strokeOpacity="0.6" />
        <path d="M360 216h52" strokeWidth="2.5" />
        <path d="M360 226h260" strokeOpacity="0.35" />
        {[[360, 60], [428, 74], [510, 50], [568, 48]].map(([x, w]) => (
          <rect key={x} x={x} y="240" width={w} height="16" rx="8" />
        ))}
        <path d="M360 282h80" strokeWidth="2.5" />
        <path d="M360 292h260" strokeOpacity="0.35" />
        <path d="M360 312h180M590 312h30" strokeOpacity="0.6" />
      </g>
      {/* The rewritten bullet, in the accent blue */}
      <path d="M376 166h220" stroke="#3d7bff" strokeWidth="2.5" />
      <circle cx="604" cy="166" r="3.5" fill="#3d7bff" stroke="none" />

      {left.map(([y, text, end]) => (
        <g key={text}>
          <path d={`M250 ${y}H${end}`} strokeOpacity="0.35" strokeDasharray="2 3" />
          <path d={`M${end} ${y - 4}v8`} strokeOpacity="0.6" />
          <text x="242" y={y + 3} textAnchor="end" stroke="none" style={label}>{text.toUpperCase()}</text>
        </g>
      ))}
      {right.map(([y, text, value, start]) => (
        <g key={text}>
          <path d={`M${start} ${y}H730`} strokeOpacity="0.35" strokeDasharray="2 3" />
          <path d={`M730 ${y}H940`} strokeOpacity="0.5" />
          <text x="738" y={y - 6} stroke="none" style={label}>{text.toUpperCase()}</text>
          <text x="940" y={y - 6} textAnchor="end" stroke="none" style={{ ...label, opacity: 0.6 }}>{value.toUpperCase()}</text>
        </g>
      ))}
    </svg>
  );
}

export default function WelcomePage() {
  return (
    <section className="welcome">
      <div className="hero">
        <h1>Turn your coursework and early experience into a resume that gets read.</h1>
        <p className="lede">
          Resume Maxxer reviews your resume for students and recent graduates. Upload a draft and
          get an alignment grade, a clarity score, and rewritten bullets that stay true to what you
          actually did.
        </p>
        <div className="actions">
          <Link to="/upload" className="button cta light">Get started <Arrow /></Link>
          <Link to="/create" className="button ghost-dark">Create a resume from scratch</Link>
        </div>
        <ResumeDrawing />
      </div>

      <div className="section-head">
        <h2>Everything your first resume needs</h2>
        <p className="lede">One draft in, a sharper resume out, checked against the job you want.</p>
      </div>
      <div className="feature-grid">
        {FEATURES.map((f) => (
          <div key={f.title} className="card">
            <span className="icon-dot" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                {ICONS[f.icon]}
              </svg>
            </span>
            <h3>{f.title}</h3>
            <p>{f.body}</p>
          </div>
        ))}
      </div>
      <div className="actions">
        <Link to="/upload" className="button cta primary">Upload a resume <Arrow /></Link>
        <Link to="/history" className="button">View past submissions</Link>
      </div>
    </section>
  );
}
