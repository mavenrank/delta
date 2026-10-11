# Development workflow

Follow the user's current instructions first. Keep Delta lightweight, native and local-first.

- Before changes, inspect Git status and existing stashes. Preserve work you did not create.
- Record each development conversation in docs/conversations/: requirements, decisions, open questions, implementation and verification. Do not invent transcripts. Exclude credentials and private repository inventories.
- Record externally researched behavior and sources in docs/research/.
- Narrow application scope in docs/proposals/. Record accepted architecture and tradeoffs in docs/adr/.
- ISSUES.md contains observed issues and their history, not implementation checklists. Use stable DELTA-NNN IDs.
- REMEDIATION.md contains corresponding checkboxes. Check only work implemented and verified; leave remaining work unchecked. Preserve resolved issue history.
- Use short Conventional Commit messages (feat:, fix:, docs:, chore:, test:, refactor:) and commit coherent batches of explicit files. Do not push without authorization.
- Follow SemVer. VERSION.txt contains only x.y.z. Keep package, CLI, header and lockfile versions aligned. Changelog.txt is the canonical detailed release history; retain historical entries.
- Use native Git rather than reimplementing it. Discovery and status inspection must not perform network operations or initialize Git repositories.
- Classify ownership, publication and sensitivity explicitly. Folder and remote host names do not establish them.
- Block Delta network operations for sensitive and local-only projects. Omit sensitive entries from portable exports. These rules do not control other applications.
- Test catalogue validation/persistence, policy enforcement, safe Git operations using temporary local repositories, CLI behavior and Textual flows. Do not test against the user's working projects or remotes.
