# 2026-10-11: Local project catalogue

## Context carried from the conversation

Projects are spread across GitHub, Codeberg, Repos and non-git-code folders.
The user wants native Windows operation, a lightweight manager, multiple remotes/accounts/computers,
and eventual homelab hosting. Docker and Forgejo installation are deferred.

The user described five cases:
1. Owned repositories intended for public release.
2. Other people's repositories retained as a source library.
3. Owned repositories currently tracked only in local Git.
4. Adopted projects requiring careful review before publishing to the user's account.
5. Highly sensitive repositories whose tracking must stay local.

A local dashboard with search, status, remotes and duplicate candidates was selected.
Delta is the existing Python/Textual/Typer scanner, so its implementation is reused.

## Authorization and development requirements

Earlier work was read-only. On this date the user annotated the catalogue recommendation with
"lets do it" and requested implementation with the following development workflow:
- First inspect Delta for uncommitted work.
- Keep research, proposals and ADRs, and record development conversations.
- Use short conventional commits and coherent batches.
- Follow SemVer with Changelog.txt and VERSION.txt.
- Keep an issue-only tracker and separate checkbox remediation history.
- Mark only the remediation items actually fixed; leave unfinished items visible.

This authorizes development and local commits in Delta. It does not authorize publishing repositories,
moving the existing project folders, applying saved stashes or classifying private projects by guesswork.

## Initial inspection

- Branch: main. HEAD: 37e9425, "feat: add repository details and faster scanning".
- No staged, unstaged or untracked changes.
- One saved stash: "WIP: TUI detail panel + sorting (stashed before CLI rewrite)".
  It changes app.py, footer.py, input_handler.py, renderer.py and repo_list.py.
  It was inspected for overlap and will remain untouched.
- main has no configured tracking branch; this inspection does not establish remote freshness.
- VERSION.txt and historical changelog say 0.3.0; package, CLI and header say 0.2.0.
- No existing docs directory or AGENTS.md was found.
- Existing tools: Python 3.12, Textual, Typer, Pydantic, PyYAML and native Git.

## Decisions

See [proposal 0001](../proposals/0001-project-catalogue.md) and
[ADR 0001](../adr/0001-local-project-catalogue.md).
Use explicit classifications and policies, stable project IDs and device-specific checkout locations.
Keep real inventories and sensitive metadata outside the application's Git repository.
Fetch and checkout updates are separate. Publishing remains an explicit, reviewed operation.

## Implementation and verification

The native catalogue scope is implemented as local version 0.4.0. Browser follow-up work is proposed separately.

### Baseline batch

Created the requested development records and local branch feat/project-catalogue.
Released local baseline fixes as 0.3.1. Eight real fixture/config/version regression tests pass.
DELTA-001, DELTA-002 and DELTA-003 are resolved; DELTA-004 is partially resolved.
The user additionally authorized finishing the useful split detail-panel and sorting work from the
saved stash after catalogue commits; integration will be verified against the new interface.
The original stash remains preserved.

### Catalogue core batch

Implemented stable project IDs, independent kind/publication/sensitivity, per-device checkouts,
atomic catalogue writes with stale-writer detection, explicit classification and portable export/import.
Implemented source clone/fetch/clean fast-forward update previews with explicit --apply, opt-in batch
updates and adopted-project review plus a manual publication plan. No actual projects were indexed,
cloned, updated, moved or published. Tests use temporary local Git repositories.
The first 27 catalogue/operation/CLI checks passed; additional malformed-YAML handling is checked
before this batch is committed. Browser UI, scheduling and hosting remain deferred.

### Interactive catalogue and saved stash

Inspected both additional stash files (detail_panel.py and sorting.py). Integrated their useful
split-pane and sort behavior with the catalogue, preserving current repository details and health.
Detail activity now loads in a bounded background worker; list selection survives sorting.
Added settings/review/destinations, catalogue search/category and duplicate views, folder indexing,
source-operation previews and explicit execution using freshly loaded policies.
Narrow terminals retain full details through Enter. User text is rendered without markup interpretation.
Nine Textual integration tests pass, including repeated refresh, search during streaming, editing,
protected-state changes before execution, malformed metadata and narrow layouts. Eleven actual local
Git operation tests also pass after clone destination handling was tightened.
The original stash is retained as a backup; it was not applied or dropped.

### Final verification and scope

All 52 regression checks pass on Windows using temporary local fixtures. This includes shared sensitive
Git stores, nested protection, foreign-device paths, Unicode/pipe commit subjects and keyboard/mouse TUI
flows. DELTA-001 through DELTA-008 are resolved; corresponding remediation steps are checked.
Version sources are aligned to 0.4.0. The saved stash remains a backup; its useful work was completed
in the current interface without applying or dropping it. No real catalogue was indexed or remote
operation performed during development. Local feature commits remain on feat/project-catalogue.

The user then requested browser design research and mockups, recorded in the separate browser
conversation. Inherited folder-wide rules and queued resource controls are proposed, rather than
claimed as part of the implemented native release.
