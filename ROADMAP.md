# Roadmap

## Implemented in 0.6.0

- [x] Project-first model: remote-grouped checkouts, ideas, statuses, successors, notes, links.
- [x] Per-machine snapshots; `delta sync` gossips them between peers over SSH/Tailscale (0.7.0).
- [x] T3 thread linking by path or T3 project; unlinked-thread view.
- [x] CLI, Textual TUI and a self-contained HTML dashboard.
- [x] Private flag (project or folder) kept out of shared snapshots and network actions.
- [x] Fetch and fast-forward-only pull.

## Next (needs the user's priorities from docs/values.md)

- [x] Sync running on Fjora, MacBook (hub) and Notebook14, every 30 minutes.
- [ ] Import `~/project_ideas`, set statuses for current projects, claim the projects-manager threads for Delta.
- [ ] Source library: `delta add <url>` to clone upstream projects into a library folder.
- [ ] Multiple accounts: show which identity/SSH host a remote will push with.
