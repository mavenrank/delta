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

## Next proposed work

See [proposal 0003](docs/proposals/0003-browser-dashboard.md), [research 0002](docs/research/0002-browser-ui-and-job-queue.md)
and [ADR 0004](docs/adr/0004-browser-ui-and-bounded-jobs.md).

- [ ] Optional localhost API and React/Vite/shadcn interface.
- [ ] Folder-level inherited privacy/export rules, including non-git-code staying local.
- [ ] Shared bounded job service, cooldown/resource controls and per-Git-store serialization.
- [ ] Real commit-parent graph, bounded diffs and before/after job records.
- [ ] Device/branch evidence, explicit remote listings, unknown freshness and retained lifecycle labels.
- [ ] Guaranteed local-only object readers with lazy fetching suppressed and partial-clone checks.
- [ ] Provider/browser link mappings for GitHub, Codeberg and custom Forgejo hosts.
- [ ] Confined local documentation/skill browsing and setup-prompt export.
- [ ] Server mode with authentication and device-local checkout handling after local validation.

## Later considerations

- [ ] Measured load tests, broader Windows/Linux/macOS checks and packaging.
- [ ] Explicit large-clone/LFS/submodule/release/dependency policies.
- [ ] Backup strategy separate from source updates.
- [ ] Hosted issue/PR integrations and optional scheduled updates.
- [ ] Explicit local Git initialization or project scaffolding with file previews.

Future features are not observed defects. Track confirmed issues in ISSUES.md and REMEDIATION.md.
