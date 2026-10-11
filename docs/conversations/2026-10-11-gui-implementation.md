# GUI implementation approval

The user approved building the browser application in Delta with React, Vite and Bun.
Python uses uv and the existing minor-version 3.12 pin. Keep the CLI/TUI in the same repository,
separated from GUI code. Earlier browser feedback moves all themes into Settings, adds explicit
device/branch evidence and opens project details in a tabbed drawer from the right.

Implementation: in progress. Verification and commit outcomes are added after checks.
No real project migration, remote operation, publication or homelab deployment is part of testing.

First implementation batch: separated CLI commands, retained compatibility imports and added
shared subprocess admission/output bounds and cross-process common-store mutation locks.
Added folder restrictions, localhost session/host/origin guards, typed API requests, SQLite job
history, bounded/coalesced queued work, manual cooldown/pause/cancel and restart interruption.
Local readers expose non-Git documents, actual commit parents and distinct branch evidence.

Verification: the existing 52 native tests pass. Eight additional API/queue tests pass against
isolated local remotes, including policy changes while paused, filtered clones, linked worktree
locks, advertised missing tips, fetch versus fast-forward, confined docs and retained branch notes.
The optional web stack uses uv; frontend implementation follows in a separate batch.


The user additionally requested React Router and reusable shadcn components throughout the app.
The official shadcn CLI generated the checked-in TypeScript primitives; Delta compositions reuse
Button, Input, NativeSelect, Textarea, Label, Checkbox, Card, Badge, Alert, Table, Tabs and Sheet.
React Router handles all eight sidebar routes and project/tab URL parameters, including reload
and back navigation. Appearance controls remain in Settings only.

Browser verification used an explicitly labelled temporary test catalogue and local fixture Git
remotes. Verified search/filter controls, nested branch labels, focus restoration, skills as literal
text, non-git-code defaults, protected actions, theme persistence, direct URLs and mobile/laptop
layouts. A requested branch listing distinguished an advertised missing tip; fetching made the
object/ref available without creating a local branch. Resource bounds use one job worker, two
Git processes per application process, a manual host delay and finite output/timeouts.

The full Python suite ran 66 tests: 65 passed, one symlink escape test skipped because Windows
symlink privileges are unavailable. Four Bun graph tests passed; typecheck, production build,
Prettier and focused Ruff checks passed. Process timeout/output limits were exercised with actual
children/Git output. Issues DELTA-010 (fast terminal job refresh) and DELTA-011 (displaced graph
edges) were observed, fixed and recorded separately from planned features.

No user's project was moved, indexed for these tests, fetched, pulled or published. The existing
saved stash remains intact. The CLI/TUI keep their commands and now also recognize GUI folder rules.

Release outcome: Delta 0.5.0, with GUI and retained native interfaces in this repository.
Final Python suite: 68 tests, 67 passed and one symlink-privilege skip. Four Bun graph tests pass;
frozen installs/lock check, formatting, typecheck/build and focused Ruff checks pass. An isolated
native-only environment passes baseline/queue checks and CLI version without optional web imports.
The wheel includes CLI/API/setup prompt and built JS/CSS assets. Actual fixture browser checks
show no console errors, working project/tab URLs, protected actions and 390px drawer/body width.
See [saved screenshots](../gui/screenshots/README.md).

DELTA-012 was reproduced as a failing privacy regression, corrected, and verified alongside valid
metadata saves. Release versions agree across VERSION.txt, Python package/CLI/TUI, uv.lock and
web/package.json. Research/proposal/ADRs, Changelog.txt and ROADMAP.md describe implemented scope
and remaining server/sync/history/scheduling work. No changes were pushed.
