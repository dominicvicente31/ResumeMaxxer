/** True in the public demo build (VITE_DEMO=1, set in render.yaml). */
export const IS_DEMO = import.meta.env.VITE_DEMO === "1";

const PORTFOLIO_URL = import.meta.env.VITE_PORTFOLIO_URL || "https://dominic-vicente.com";

/** "Live demo" strip above the header (from the Live Demo Kit). */
export default function DemoBanner() {
  if (!IS_DEMO) return null;
  return (
    <div className="demo-banner" role="note">
      <span>
        <strong>Live demo.</strong> Try one of the examples on the Upload page. Your own resume works too, a few times an
        hour; nothing you enter is stored on the server.
      </span>
      <a href={PORTFOLIO_URL}>Back to Dominic's portfolio</a>
    </div>
  );
}
