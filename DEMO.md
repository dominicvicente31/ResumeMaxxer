# Public demo

Resume Maxxer runs as a public demo on Render: the FastAPI backend in Docker
(`Dockerfile`) and the React frontend as a static site, both from `render.yaml`.
Built from the Live Demo Kit.

- Frontend: https://resume-maxxer-web.onrender.com
- API: https://resume-maxxer-api.onrender.com (`/health` for a quick check)

## How the demo protects the API key

`resume_maxxer/demo_guard.py` is off unless `DEMO_MODE` is set, so local
development is unchanged.

| `DEMO_MODE` | What happens | Cost |
| --- | --- | --- |
| `replay` | Only the examples work (saved replies in `demo_fixtures/`); anything else gets "pick an example". Regenerate and Create are off. | $0, no key needed |
| `hybrid` (set in render.yaml) | Examples come from the saved replies; a visitor's own resume calls Claude. | Limited, see below |
| `live` | Everything calls Claude. | Limited, see below |

Limits on requests that call Claude (evaluate, regenerate a bullet, create):
5 per visitor per hour (`DEMO_RATE_LIMIT`, `DEMO_RATE_WINDOW`) and 40 a day for
everyone (`DEMO_DAILY_CAP`). Underneath, llm.py stops after 100 API calls a day
(`RESUME_MAXXER_MAX_CALLS_PER_DAY`). Requests over 2 MB are refused. One
evaluation is 4 to 6 calls to claude-opus-5-5, about $0.04, so a busy day costs
at most about $2. The server stores nothing and logs no request bodies.

## Recording the examples

The Upload page's "Try an example" buttons (`frontend/src/demo/samples.js`,
fictional students only) are instant once their replies are saved. Record them
once, locally, with a real key (about $0.15 for all three):

1. Start the API with `DEMO_RECORD=1 uvicorn resume_maxxer.api:app --port 8000`
   (PowerShell: `$env:DEMO_RECORD="1"` first).
2. Start the frontend with `VITE_DEMO=1` and `VITE_API_BASE_URL=http://localhost:8000`, then `npm run dev`.
3. Click each example and evaluate it.
4. Read the new files in `demo_fixtures/`, then commit them.

Re-record after changing a prompt or an example, since the saved replies are
keyed to the exact resume text and job description.

## Deploying

1. Push the branch, then in Render choose **New → Blueprint** and pick this repo and branch.
2. Paste `ANTHROPIC_API_KEY` when Render asks (it is never stored in git).
3. If Render names a service differently, update `RESUME_MAXXER_CORS` and
   `VITE_API_BASE_URL` in `render.yaml` to the real URLs.
4. In the Anthropic Console, set a monthly spend limit on that key.
5. Link the frontend URL from the portfolio. Embedding in an iframe is allowed
   only from dominic-vicente.com (`frame-ancestors`).

Render's free tier sleeps when idle, so the first request after a while takes
30 to 60 seconds.
