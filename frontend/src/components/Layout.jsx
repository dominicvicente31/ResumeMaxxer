import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { USING_MOCK, getStatus } from "../api/client.js";
import DemoBanner from "./DemoBanner.jsx";
import ErrorBoundary from "./ErrorBoundary.jsx";

/**
 * After a page change, move keyboard focus to the new page's heading (W7), so
 * Tab continues from the top of the new page instead of a link that's gone and
 * screen readers announce where you are. Pages that load data show their
 * heading a moment later, so wait briefly for it. The first load is left alone.
 */
function useFocusOnRouteChange(mainRef) {
  const { pathname } = useLocation();
  // Compare with the last path rather than a "first run" flag: React StrictMode
  // runs effects twice in development, which would defeat a flag.
  const last = useRef(pathname);
  useEffect(() => {
    if (last.current === pathname) return;
    last.current = pathname;
    const main = mainRef.current;
    if (!main) return;
    const focusHeading = () => {
      const heading = main.querySelector("h1");
      if (!heading) return false;
      heading.setAttribute("tabindex", "-1");
      heading.focus({ preventScroll: true });
      window.scrollTo(0, 0);
      return true;
    };
    if (focusHeading()) return;
    const observer = new MutationObserver(() => focusHeading() && observer.disconnect());
    observer.observe(main, { childList: true, subtree: true });
    const timer = setTimeout(() => observer.disconnect(), 2000);
    return () => { observer.disconnect(); clearTimeout(timer); };
  }, [pathname, mainRef]);
}

/** True while the page is scrolled to (near) the top. */
function useAtTop() {
  const [atTop, setAtTop] = useState(() => window.scrollY < 24);
  useEffect(() => {
    const onScroll = () => setAtTop(window.scrollY < 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  return atTop;
}

export default function Layout() {
  const [status, setStatus] = useState(null);
  const [offline, setOffline] = useState(false);
  const mainRef = useRef(null);
  const { pathname } = useLocation();
  const atTop = useAtTop();
  useFocusOnRouteChange(mainRef);
  const home = pathname === "/";

  useEffect(() => {
    if (USING_MOCK) return;
    getStatus().then(setStatus).catch(() => setOffline(true));
  }, []);

  let banner = null;
  if (USING_MOCK) banner = "Demo mode: results are sample data until the backend is connected.";
  else if (offline) banner = "Can't reach the backend. Start it with: uvicorn resume_maxxer.api:app --port 8000";
  else if (status?.llmProvider === "standin")
    banner = "Stand-in mode: model replies were written ahead of time, not by the Claude API. Results test the app, not the model.";
  else if (status && !status.llmConfigured)
    banner = "No Anthropic API key is set on the server. Add ANTHROPIC_API_KEY to .env to enable grading and rewrites.";

  return (
    <div className="app">
      <a href="#main" className="skip-link">Skip to content</a>
      <DemoBanner />
      {/* On the home page, at the top, the header joins the hero into one dark card. */}
      <header className={`topbar${home && atTop && !banner ? " joined" : ""}`}>
        <NavLink to="/" className="brand"><strong>Resume</strong> Maxxer</NavLink>
        <nav aria-label="Main">
          <NavLink to="/" end>Home</NavLink>
          <NavLink to="/upload">Upload</NavLink>
          <NavLink to="/create">Create</NavLink>
          <NavLink to="/prompts">Saved jobs</NavLink>
          <NavLink to="/history">History</NavLink>
        </nav>
      </header>
      {banner && <div className="mock-banner" role="status">{banner}</div>}
      <main className={`content${home ? " home" : ""}${home && banner ? " with-banner" : ""}`} id="main" ref={mainRef} tabIndex={-1}>
        <ErrorBoundary key={pathname}>
          <Outlet />
        </ErrorBoundary>
      </main>
    </div>
  );
}
