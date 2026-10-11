# ADR 0004: Browser UI and a bounded operation service

Date: 2026-10-11. Status: accepted for localhost implementation.
Proposal: [0003](../proposals/0003-browser-dashboard.md).

## Context

Delta has a working Python catalogue/CLI/TUI. The user wants a React/Vite/shadcn UI, Git graphs,
resource controls, project documentation and agent skills. A separate implementation of Git rules
would drift from the sensitive/local/adopted policies.

## Decision

- Add device-local folder rules independent of Git status and project category. Keep non-git-code
  local and excluded from portable exports by default. Effective permission uses the most restrictive
  project, folder and shared-store policy; lowering a folder restriction requires explicit review.
- Keep the Python catalogue and Git operation modules as the source of behavior.
- Add an optional FastAPI/ASGI web dependency and a TypeScript React/Vite frontend in web/.
  The backend serves built assets; Bun manages and runs frontend development/build, not normal use.
  Python stays minor-pinned to 3.12 and uv manages environments/locked dependencies.
  CLI commands live in src/delta/cli/, API code in src/delta/web/, and frontend code in web/.
  Retain the CLI and TUI.
- Bind the first server to loopback only. Require local session/origin protections for state changes.
  Bundle assets; refuse arbitrary commands, unconstrained filesystem reads and implicit remote calls.
- Introduce a single bounded job service with a finite pending queue, fixed Git subprocess budget,
  per-host cooldown and per-common-Git-store locks. Reload policy at execution time.
  Browser actions submit typed project/checkout jobs, not shell strings.
- Share native subprocess admission and common-store mutation locks across code paths. The
  web queue owns host delay/one-worker admission; CLI/TUI processes retain independent budgets.
  Do not claim a system-wide scheduler. Catalogue write locks remain separate from Git-store locks.
- Retain YAML for catalogue metadata; use local SQLite for job state/history. Never replay a
  half-completed mutation automatically after restart.
- Use React Router for supported pages and project/tab URLs. Reuse generated shadcn components
  throughout forms, tables and panels; theme tokens are centralized. Use a full-width catalogue
  and tabbed right-side project drawer; appearance controls live in Settings.
  [ADR 0005](0005-device-and-branch-evidence.md) separates device, branch and remote evidence.
- Render real commit-parent edges in an SVG lane view. Mermaid is optional for documentation and
  validated simplified exports, rather than the sole representation of arbitrary Git history.
- Read documentation and skills through confined, size-limited project file access.
  Exclude credentials and .git internals; disable external Markdown resources and script execution.
  Skill browsing has no implicit execution or installation behavior.
- Keep provider transport generic native Git. Add small URL adapters for source/commit links,
  with explicit mappings for custom Forgejo domains and SSH aliases.
- Provide a setup prompt carrying the established conventions; preserve existing project content
  and preview any future scaffold writes. Hosted publishing and changes to real projects remain explicit.

## Consequences

The first release needs no Docker, Electron, Redis or hosted database.
The frontend adds a build toolchain and the optional API adds dependencies; both require pinned
lockfiles, packaging and separate verification.
Queue limits do not impose a hard OS CPU/RAM ceiling. Running-job interruption needs process handling
and state verification, beyond cancelling a Python Future.
The first local UI does not itself synchronize computers. Server access and remote-machine execution
need separate authentication and device constraints.
Mermaid branch diagrams remain useful, but live history correctness comes from Git's actual parent data.

## Verification before acceptance

Test policy changes while queued, duplicates, linked worktrees, cooldown/concurrency bounds,
queue exhaustion, restarts, timeouts and separate local/remote actions.
Test linear/merge/octopus/detached/shallow histories with boundary edges.
Check accessible keyboard focus, reduced motion, narrow layouts and large-catalogue responsiveness.
Test docs traversal/symlink escapes, external images, markup injection and skill-content isolation.
Measure load before claiming performance or increasing worker limits.

## First implementation outcome

Accepted scope is implemented in src/delta/cli/, core/, web/ and web/ frontend source. The optional
API serves bundled assets on loopback, with one worker/two Git processes/100 waiting jobs/200
finished outcomes. Output/timeouts, queue policy changes/restarts, CLI/TUI and actual graph parents
pass fixture verification. Browser controls/routes/focus/themes work in mobile/laptop checks.
See [the GUI guide](../gui/usage.md) for exact limits. Broader load and cross-platform testing,
authenticated server mode and project scaffold writes remain future work.
