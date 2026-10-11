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

