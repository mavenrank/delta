# Interactive catalogue mockup

Open index.html or serve this directory with a local static server.
No framework dependency, Git operation or filesystem API is used.

This clickable design prototype is for a future React/Vite/shadcn implementation, not the production
web application. Projects, skills, histories and job results are examples. Only appearance settings
persist in the browser; folder/source edits are temporary.

Try the GitHub-inspired and Delta slate palettes in Settings, with light/dark/system modes; project categories and
folder filters; the right-side drawer with overview, branches, history, changes, remotes, docs and skills; adding a custom scan folder; inherited
local restrictions; a sensitive project; simulated queued jobs, pause/cancel and manual rate controls;
and the copyable development setup prompt.

The graph is illustrative. Production must use actual commit-parent edges.
No live provider APIs, real skill discovery, working Git pull or enforceable resource limits are claimed.
All fonts, icons and assets are local; no CDN is required.

## Review revision

The full-width catalogue shows whether a project is on this laptop, not downloaded or registered
only on another example device. Click a row to open the right-side drawer; Escape or its close button
returns focus to that row. Arrow keys move between detail tabs.

In atlas → Branches, inspect local branches, a cached release without a local branch, a deprecated
internal branch, and a stale cached upstream. Check remote queues a simulated listing and reveals
an advertised branch whose tip has not been fetched. Switch origin/backup to see that listings are
scoped separately. Edit a local owned branch's lifecycle and retention note; no branch is deleted.
Only the theme preference persists. All branch/remote/lifecycle data is illustrative.

## Current screens

![Full-width catalogue](screenshots/review-catalogue.jpg)

![Branch drawer](screenshots/review-branches.jpg)

[Appearance in Settings](screenshots/review-settings.jpg) ·
[Branch inspection](screenshots/review-branch-details.jpg) ·
[Mobile drawer](screenshots/review-mobile.jpg)

## Initial prototype screens

These preserve the first design pass, before themes moved to Settings and details became a drawer.

![GitHub-inspired dark catalogue](screenshots/dark.jpg)

![GitHub-inspired light catalogue](screenshots/light.jpg)

![Folder privacy rules](screenshots/folders.jpg)

[Custom folder](screenshots/add-folder.jpg) · [Sensitive project](screenshots/sensitive.jpg) · [Queue and rate controls](screenshots/jobs.jpg) · [Docs and skills](screenshots/docs-skills.jpg) · [Narrow layout](screenshots/mobile.jpg)
