# Development records

[Values](values.md) · [Project setup prompt](templates/project-setup-prompt.md)

## Conversations

- [Local catalogue and saved TUI work](conversations/2026-10-11-project-catalogue.md)
- [Browser dashboard, themes, folders and resource controls](conversations/2026-10-11-browser-dashboard.md)
- [Browser review: settings, device availability and project drawer](conversations/2026-10-11-browser-review.md)
- [GUI implementation, React Router and shadcn](conversations/2026-10-11-gui-implementation.md)
- [CLI application-layer refactor](conversations/2026-10-11-cli-refactor.md)
- [Lean rework](conversations/2026-12-08-lean-rework.md) (current)

## Research

- [Native Git and a local catalogue](research/0001-native-git-catalogue.md)
- [Browser UI, Git graphs and bounded jobs](research/0002-browser-ui-and-job-queue.md)
- [Branch availability and remote evidence](research/0003-branch-availability.md)
- [Bun and the local API](research/0004-bun-and-local-api.md)
- [CLI application boundaries](research/0005-cli-application-boundaries.md)
- [Reading T3 Code thread state](research/0006-t3-thread-state.md)

## Proposals

- [0001 One catalogue across existing folders](proposals/0001-project-catalogue.md) (superseded)
- [0002 Interactive catalogue](proposals/0002-interactive-catalogue.md) (superseded)
- [0003 Browser dashboard and bounded jobs](proposals/0003-browser-dashboard.md) (superseded)
- [0004 Shared application services](proposals/0004-shared-application-services.md) (superseded)
- [0005 Lean, project-first Delta](proposals/0005-lean-project-first-rework.md) (current)

## Architecture decisions

ADRs 0001–0006 describe 0.3–0.5.1 and are superseded by
[ADR 0007: Lean, project-first core](adr/0007-lean-project-first-core.md) wherever they conflict.
[ADR 0008: Peer sync over SSH](adr/0008-peer-sync-over-ssh.md) replaces 0007's Git-based sync.
[ADR 0009: A live local app](adr/0009-live-local-app.md) adds the GUI.
[ADR 0010: Accounts and remote checks](adr/0010-accounts-and-remote-checks.md) adds ownership, visibility and per-remote push state.
[ADR 0011: Linking with CCS](adr/0011-ccs-link.md) connects projects to the chat archive.
[ADR 0012: Sync on activity](adr/0012-sync-on-activity.md) replaces the fixed 30-minute sync.
[ADR 0013: Restricted sync endpoint](adr/0013-restricted-endpoint.md) replaces sftp for Delta keys and adds backups.
[ADR 0014: Changes-only sync, out of the way](adr/0014-changes-only-sync.md) makes syncs incremental and keeps them away from games.

[ISSUES.md](../ISSUES.md) records observed defects. [REMEDIATION.md](../REMEDIATION.md) checks only
implemented, verified fixes. [Changelog.txt](../Changelog.txt) and [VERSION.txt](../VERSION.txt) record releases.
[ROADMAP.md](../ROADMAP.md) holds future scope. Usage is in the [README](../README.md).
