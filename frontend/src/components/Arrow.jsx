/** The round arrow badge on call-to-action buttons (`.button.cta`). Decorative. */
export default function Arrow() {
  return (
    <span className="arrow-dot" aria-hidden="true">
      <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M3 8h10M8.5 3.5 13 8l-4.5 4.5" />
      </svg>
    </span>
  );
}
