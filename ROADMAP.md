# Roadmap

## Implemented in 0.4.0

- Explicit catalogue classifications, stable IDs and per-device checkout paths.
- Local indexing/search/tags/notes and duplicate URL candidates.
- Native CLI/TUI, split details, sorting and narrow-terminal behavior.
- Selected-upstream clone/fetch/clean fast-forward updates with opt-in batch updates.
- Sensitive/shared-Git-store protection and portable metadata export/import.
- Adopted-project review, destinations/account labels and manual publication plans.
- Development records, SemVer release files and issue/remediation history.
- Interactive browser design mockup with example data; the web service is not implemented.

## Implemented in 0.5.0

- [x] Optional localhost API and React/Vite/Bun/shadcn interface with React Router.
- [x] Folder-level inherited privacy/export rules, including non-git-code staying local.
- [x] Bounded job service, manual host delay/pause/cancel and shared Git-store mutation locks.
- [x] Real commit-parent graph, bounded diffs and before/after job records.
- [x] Device/branch evidence, explicit remote listings and retained lifecycle labels.
- [x] Local object readers with implicit lazy fetching suppressed.
- [x] Provider/browser links for GitHub, Codeberg and custom Forgejo/SSH aliases.
- [x] Confined local docs/skills and copyable setup prompts.
- [x] Retained CLI/TUI with shared folder roots and compatibility imports.

Exact scope and limitations: [proposal 0003](docs/proposals/0003-browser-dashboard.md),
[ADR 0004](docs/adr/0004-browser-ui-and-bounded-jobs.md), [GUI guide](docs/gui/usage.md).

## Next proposed work

- [ ] Authenticated server mode and device agents after broader local validation.
- [ ] History paging, per-commit changes and branch-label rename/reconciliation.
- [ ] Larger catalogue/load measurement and optional scheduled jobs.
- [ ] Project/global skill roots and previewed scaffolding.

## Later considerations

- [ ] Measured load tests, broader Windows/Linux/macOS checks and packaging.
- [ ] Explicit large-clone/LFS/submodule/release/dependency policies.
- [ ] Backup strategy separate from source updates.
- [ ] Hosted issue/PR integrations and optional scheduled updates.
- [ ] Explicit local Git initialization or project scaffolding with file previews.

Future features are not observed defects. Track confirmed issues in ISSUES.md and REMEDIATION.md.
