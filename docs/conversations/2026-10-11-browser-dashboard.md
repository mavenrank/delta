# 2026-10-11: Browser dashboard and resource controls

## User steering

After the native catalogue/TUI work, the user asked how Delta could gain a minimal
React/Vite/shadcn interface with subtle animations, Git commit graphs, pull/refresh buttons,
a queue and manual rate limits. They also requested change/source links, GitHub/Codeberg and future
local Forgejo support, documentation and agent skill browsing, setup prompts and their conventions.

This extends the catalogue direction. It does not authorize moving original projects, contacting
real remotes, publishing projects or installing Forgejo/Docker.

## Current implementation at this point

The catalogue and restored TUI feature commits exist on feat/project-catalogue.
Final privacy, foreign-path and Git-text checks were in progress when the request arrived.
No browser server, React package or common job queue exists yet.

## Proposed direction

Use a browser frontend over the existing Python core and a bounded local job service.
Keep local refresh distinct from remote fetch and clean fast-forward advancement.
Use actual commit-parent data for history; consider Mermaid for documentation/simplified diagrams.
Expose documentation and skills as data, with no implicit execution.
Carry conventions in a reusable setup prompt.

See [research 0002](../research/0002-browser-ui-and-job-queue.md),
[proposal 0003](../proposals/0003-browser-dashboard.md),
[ADR 0004](../adr/0004-browser-ui-and-bounded-jobs.md) and
[setup prompt](../templates/project-setup-prompt.md).

## Outcome

The design and prompt are documented for review. The browser architecture remains proposed,
and its queue/resource settings are unmeasured defaults, not performance guarantees.
The original 0.4.0 native catalogue work is finalized separately.

## Mockup clarification and delivery

The user chose research and mockups before production implementation. They requested dark/light
modes, GitHub-like themes, navigation, custom scan folders, coverage of all existing roots and
explicit protection of non-git-code and sensitive repositories.

Created a self-contained interactive prototype in docs/mockups/catalogue/ with sample data only:
GitHub-inspired/Delta slate light/dark/system palettes; project/source/review/local-only navigation;
folder rules and custom folder preview; history/changes/remotes/docs/skills tabs; setup prompt;
and simulated queued jobs with pause, waiting-job cancellation and manual rate controls.

Browser verification covers theme switching, custom-folder insertion, sensitive disabled actions,
explicit declassification, queue pause/cancel, skill browsing and a 390px layout with no document
horizontal overflow. Screenshots are stored beside the mockup. JavaScript syntax checks pass and
no browser console errors were observed after the final reload.

The prototype is plain HTML/CSS/JavaScript to review the design without installing a new toolchain.
The proposed production implementation remains React/Vite/shadcn over an optional Python API.
It does not yet provide real queued Git actions, inherited folder enforcement, live commit graphs
or real documentation/skill discovery. Real project files, catalogue inventory and remotes remain untouched.
