# Deploying Kithwell

## Local (full app, with API + SQLite)

Requires Python 3.11+ only, no external dependencies:

```bash
python3 run.py
```

Open http://127.0.0.1:8765

Data is stored in `data/kithwell.db` (SQLite WAL, local only).
Set `PORT` to change the port, e.g. `PORT=8080 python3 run.py`.

Run the audit and tests:

```bash
python3 scripts/security_audit.py
```

## Vercel (public demo, static frontend only)

The Vercel deployment serves `web/` as a static site. The Python API
does not run on Vercel, so the frontend works standalone: when any
`/api` fetch fails, all data (medications, dose log, visits, handoffs,
FSA entries) falls back to browser `localStorage`.

Deploy from the repo root:

```bash
vercel --prod
```

`vercel.json` at the repo root serves the static site from `web/`
(rewrites fall back to `web/index.html`), enables clean URLs, sends
`no-cache` for `sw.js`, and falls back unknown routes to `index.html`
(SPA fallback). No build step is needed; framework preset "Other".

Note: the static demo stores data only in the visitor's own browser.
For the full local-first app with the SQLite API, run `python3 run.py`.
