# Branch availability, remote evidence and lifecycle

Researched: 2026-10-11. This is design research; no real repository or remote was queried.

## Primary sources

- [Git for-each-ref](https://git-scm.com/docs/git-for-each-ref) exposes local refs, upstream
  tracking comparisons, current HEAD and checkout locations in linked worktrees. Local branches
  under refs/heads and cached refs under refs/remotes are different facts.
- [Git ls-remote](https://git-scm.com/docs/git-ls-remote) lists advertised remote refs and commit IDs.
  It contacts the selected remote, but does not fetch the associated objects. The current manual
  calls branch filtering --branches; older --heads is an alias. Check supported Git capabilities.
- [Git fetch](https://git-scm.com/docs/git-fetch), particularly configured remote-tracking branches
  and pruning, describes how refspecs control cached refs. A cached remote ref can remain after a
  remote branch disappears. Pruning is a mutation whose effects depend on refspecs; viewing branches
  must not silently prune refs or delete local branches/tags.
- [Git clone](https://git-scm.com/docs/git-clone) distinguishes remote-tracking refs and the initial
  local checkout. Single-branch, shallow, sparse and filtered copies can have incomplete refs,
  history or files. An available commit tip does not establish complete offline source availability.
- [Git no-lazy-fetch](https://git-scm.com/docs/git) documents --no-lazy-fetch and GIT_NO_LAZY_FETCH.
  Object probes must suppress demand fetching from promisor remotes. Check support on installed Git;
  if a guaranteed local-only probe is unavailable, report unknown instead of risking network access.

## Conclusions for Delta

Present independent evidence: registered checkout on this device, local branch ref, cached remote ref,
tip/object availability, checkout/worktree location, and last successful advertised remote listing.
Remote evidence is per remote URL/account context and has a timestamp. Never label the current remote
state as confirmed from a cached branch name, an upstream gone flag or an old local commit date.
Even a successful listing describes refs visible to that connection at that time, not every private
or hidden branch. Failure, partial results or restrictive filtering cannot prove absence.

Ahead/behind and merge status need actual available commits and a named comparison ref/hash.
Checking names alone cannot establish them. Missing/shallow ancestry should display unknown rather
than falsely implying equality or a fully merged branch. Object reads remain bounded and local-only.

Deprecated is a user-set lifecycle label with a retention note. Old activity can be shown separately;
it is not proof that a branch is unused. Keep unmerged work visible. No age-based automatic deletion.
Labels belong to an explicit project/ref identity; branch names are not globally unique and branch
renames require reviewed label migration. Linked worktrees should not disagree about a shared branch.

Existing repositories may lack a trustworthy per-remote last-fetch timestamp. Show unknown unless
Delta has recorded a fetch/listing event; do not derive freshness from general repository activity.
Sensitive and inherited keep-local rules block remote listings as well as fetch/pull/publish.

See [ADR 0005](../adr/0005-device-and-branch-evidence.md) and
[the browser review](../conversations/2026-10-11-browser-review.md).
