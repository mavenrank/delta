# ADR 0009: A live local app

- Status: accepted
- Date: 2026-12-22

## Context

The user wants a proper GUI that is asynchronous and pulls from every device. The 0.4–0.5 browser
UI was disliked for several reasons:

- It needed React, Vite, Bun, shadcn and FastAPI for a personal tool.
- A 70-entry refresh took about 21 s.
- It was built around a policy and jobs layer rather than the user's own view of their projects.

The 0.6 HTML report was well received but static.

## Decision

- `delta app` runs a stdlib `ThreadingHTTPServer` on 127.0.0.1:8765 and serves one static file,
  `app.html`, written in vanilla JS with no build step. It opens in a chromeless Edge/Chrome
  `--app` window, or the default browser as a fallback.
- **Reads are cheap.** `/api/state` rebuilds the project list from snapshot files (milliseconds).
  Nothing calls Git to render the page. Only History runs Git, for one checkout, when asked.
- **Work is asynchronous.** Scan, sync, fetch and pull go through one background queue: one job
  at a time, with duplicates merged. The window never waits on Git or SSH.
- **Live.** A watcher compares file modification times every 2 s and pushes a version number over
  Server-Sent Events. The window then refetches. This covers changes from the app, the CLI and the
  scheduled sync alike.
- **Pulling from other devices.** "Sync all machines" makes each SSH peer rescan (`delta scan` over
  SSH) before exchanging, so the hub's data is current. Laptops that accept no inbound SSH still
  report every 30 minutes through their own scheduled sync.
- **Lifecycle.** The server runs detached and exits about 2 minutes after the last window closes.
- **Safety.**
  - Every request needs a Host header of 127.0.0.1 or localhost (stops DNS rebinding).
  - Writes need a per-run token, which appears only in the served page.
  - Paths are accepted only when this machine's snapshot reported them.

## Consequences

- No new dependencies: about 330 lines of Python and one HTML file.
- Other machines' data is only as fresh as their last scan. The UI shows each machine's age
  instead of pretending otherwise.
- A phone or another laptop can't open the app yet. Serving on the Tailscale address would need
  the token flow reworked, so it is left as a follow-up.
