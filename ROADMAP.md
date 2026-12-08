# Roadmap

## Implemented in 0.6.0

- [x] Project-first model: remote-grouped checkouts, ideas, statuses, successors, notes, links.
- [x] Per-machine snapshots in a shared data folder; `delta sync` over a private Git remote.
- [x] T3 thread linking by path or T3 project; unlinked-thread view.
- [x] CLI, Textual TUI and a self-contained HTML dashboard.
- [x] Private flag (project or folder) kept out of shared snapshots and network actions.
- [x] Fetch and fast-forward-only pull.

## Next (needs the user's priorities from docs/values.md)

- [ ] Set up the shared data folder on Fjora, MacBook and Notebook14 (Git remote vs Syncthing vs Fleet).
- [ ] Import `~/project_ideas`, set statuses for current projects, claim the projects-manager threads for Delta.
- [ ] Source library: `delta add <url>` to clone upstream projects into a library folder.
- [ ] Optional Fleet adapter that runs `delta sync` on each machine.
- [ ] Multiple accounts: show which identity/SSH host a remote will push with.
