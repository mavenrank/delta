# Development workflow

Follow the user's current instructions first. Keep Delta small, native and local-first
(see docs/values.md and ADR 0007). Prefer deleting code to adding layers.

- Before changes, inspect Git status and existing stashes. Preserve work you did not create.
- Record each development conversation in docs/conversations/: requirements, decisions, open questions,
  implementation and verification. Do not invent transcripts. Exclude credentials and private inventories.
- Record researched behavior and sources in docs/research/. Narrow scope in docs/proposals/.
  Record accepted architecture and tradeoffs in docs/adr/.
- ISSUES.md: observed issues and their history only, with stable DELTA-NNN IDs.
  REMEDIATION.md: matching checkboxes; check only what is implemented and verified.
- Short Conventional Commits (feat:, fix:, docs:, chore:, test:, refactor:) in coherent batches of
  explicit files. Do not push without authorization.
- SemVer. VERSION.txt holds only x.y.z; keep pyproject, __init__ and uv.lock aligned. Changelog.txt is canonical.
- Use native Git. Inspection (scan, ls, show, report, TUI) must never contact remotes or write to repositories.
  Only fetch, pull (Git remotes) and sync (SSH peers) touch the network. Private checkouts never leave the machine.
- Tests use temporary repositories and data folders only (tests/helpers.TempHome), never the user's projects.
