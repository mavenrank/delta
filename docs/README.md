# Development records

[Usage guide](usage.md) · [CLI option map](cli/option-map.md) · [GUI guide](gui/usage.md) · [Browser mockup](mockups/catalogue/index.html) ·
[Project setup prompt](templates/project-setup-prompt.md)

## Conversations

- [Local catalogue and saved TUI work](conversations/2026-10-11-project-catalogue.md)
- [Browser dashboard, themes, folders and resource controls](conversations/2026-10-11-browser-dashboard.md)
- [Browser review: settings, device availability and project drawer](conversations/2026-10-11-browser-review.md)
- [GUI implementation, React Router and shadcn](conversations/2026-10-11-gui-implementation.md)

- [CLI application-layer refactor](conversations/2026-10-11-cli-refactor.md)

## Research

- [Native Git and a local catalogue](research/0001-native-git-catalogue.md)
- [Browser UI, Git graphs and bounded jobs](research/0002-browser-ui-and-job-queue.md)
- [Branch availability and remote evidence](research/0003-branch-availability.md)
- [Bun and the local API](research/0004-bun-and-local-api.md)

- [CLI application boundaries](research/0005-cli-application-boundaries.md)

## Proposals

- [One catalogue across existing folders](proposals/0001-project-catalogue.md)
- [Interactive catalogue and saved TUI integration](proposals/0002-interactive-catalogue.md)
- [Minimal browser dashboard and bounded jobs](proposals/0003-browser-dashboard.md)

- [Shared application services](proposals/0004-shared-application-services.md)

## Architecture decisions

- [ADR 0001: Catalogue and policies](adr/0001-local-project-catalogue.md)
- [ADR 0002: TUI workers and stash integration](adr/0002-tui-workers-and-stash.md)
- [ADR 0003: Sensitive Git stores and device paths](adr/0003-sensitive-git-stores-and-device-paths.md)
- [ADR 0004: Browser UI and bounded jobs](adr/0004-browser-ui-and-bounded-jobs.md)
- [ADR 0005: Device and branch evidence](adr/0005-device-and-branch-evidence.md)

- [ADR 0006: Shared application workflows](adr/0006-shared-application-workflows.md)

[ISSUES.md](../ISSUES.md) records observed defects and history.
[REMEDIATION.md](../REMEDIATION.md) checks only implemented, verified fixes.
[Changelog.txt](../Changelog.txt) and [VERSION.txt](../VERSION.txt) record releases.
[ROADMAP.md](../ROADMAP.md) contains future scope, not confirmed defects.

Record requirements and verified outcomes for every development conversation. Link researched behavior
to proposals and accepted ADRs. Exclude credentials and private project inventories.
The browser mockup contains example data; its controls are not a production Git interface.
