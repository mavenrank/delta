# ADR 0010: Accounts and remote checks

- Status: accepted
- Date: 2026-12-23

## Context

The user manages several Git accounts:
- `mavenrank` on GitHub and Codeberg;
- `purpledogg-89`, reached only through SSH deploy-key aliases such as `github-fleet`;
- `sankar-v`, signed in with `gh` on the MacBook Pro;
- others they collaborate on.

They could not tell:
- which projects are on GitHub at all, and under which account;
- whether a repo is public or private;
- whether a remote still exists;
- which machines have a copy, and whether each copy is pushed.

Inspection must stay local and read-only (ADR 0007). Knowing a repo's visibility needs the network.

## Decision

- **Accounts are local facts.**
  - Each scan records the accounts the `gh` CLI is signed in to, read from its `hosts.yml` without any network call.
  - The `accounts` config list adds accounts that have no `gh` sign-in.
  - Accounts travel in the machine snapshot, so every machine knows all of them.
- **Ownership.** A remote is "yours" when its `host/owner` is one of those accounts, or when the forge reports that a signed-in account can push to it (organisations and collaborations).
- **Checking is explicit.** It runs on `delta remotes --check`, on the app's Check button, or once a day while the app is open; never during a scan.
  - It asks the GitHub, Codeberg or GitLab API, using each local `gh` account's token for GitHub. Tokens are read with `gh auth token`, kept in memory and never written.
  - When the API can't see a repo, `git ls-remote` (non-interactive, through the user's SSH keys and aliases) tells "private" (reachable) from "unreachable" (deleted, renamed or no access). This is how deploy-key repos are confirmed.
  - Results live in the machine snapshot as `remote_info`. A rescan carries them forward. Merging prefers a definite answer (public or private) over a newer "can't see it", so the MBP's `sankar-v` check wins over Fjora's "no access".
  - Results for remotes that only private checkouts use stay in the local cache.
- **Per copy, per remote:**
  - commits to push or pull on the branches that track the remote;
  - same-name branches that exist on the remote but aren't tracked;
  - branches that exist on no remote.
- **"no remote" is a quiet flag.** It is shown and filterable, but does not count as needing attention: a local-only repo is a fact about the project, not a problem with it.

## Consequences

- The app gains a Remote column, an Accounts section (your accounts, others' repos, no remote, private, public, remote missing) and a Remotes tab per project.
- The network is used only for the check, and it costs about one HTTP request per unique remote (112 remotes take about 11 s from Fjora).
- Visibility is only as fresh as the last check. The app shows when that was.
