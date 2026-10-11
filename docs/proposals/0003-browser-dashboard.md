# Proposal 0003: Minimal browser dashboard and bounded jobs

Status: proposed, 2026-10-11. Interactive mockup created; production web features are not implemented.
Mockup: [open the design](../mockups/catalogue/index.html).
Research: [0002](../research/0002-browser-ui-and-job-queue.md).
Architecture: [ADR 0004](../adr/0004-browser-ui-and-bounded-jobs.md).

## User request

Add a minimal React/Vite/shadcn interface, subtle animations, visible commit branching, buttons
for pull/refresh, a queue and manual rate controls. Show changes and source links, support GitHub,
Codeberg and future local Forgejo, expose project documentation/agent skills, and provide setup
prompts carrying the user's development conventions. Preserve all five project policies.

## First interface

The sidebar contains Projects, Source library, Publication review, Local-only, Jobs, Folders & rules,
Docs & skills, with Settings at the bottom. Provider names belong in filters and remote details;
they are not separate ownership categories. A searchable table shows
category, branch, dirty/ahead/behind state, selected upstream and last local/remote refresh.
The catalogue stays full-width. Selecting a project opens a right-side drawer with Overview, Branches,
History, Changes, Remotes, Docs and Skills tabs. A This device column shows local checkout versus
not-downloaded source and registration on another machine. Remote knowledge has its own freshness.

```text
Delta        Search projects                         Device: laptop
Projects     Name          Category    Branch   State   Last checked
Sources      atlas         public      main     clean   2 min ago
Queue  3     private-lab   sensitive   main     dirty   2 min ago
Settings
             Full-width catalogue → click project → right-side drawer
             Overview | Branches | History | Changes | Remotes | Docs | Skills
             Operation policy
             Commit lanes / details / linked development records

Queue strip: 1 running · 2 waiting · 5s host delay       Pause queue
```

Keep information in rows, not a collection of dashboard metric cards.
The signature element is a thin commit lane aligned with the history rows and a persistent
plain-language operation policy. Protected projects show the reason actions are unavailable.

Appearance supports GitHub-inspired and Delta slate palettes, each with light, dark and system modes.
All theme/mode selectors live in Settings; the header stays focused on search and setup.
Theme preference persists locally. Colours change together without flashing mismatched text/backgrounds.

Delta slate visual tokens: ink #142430, slate #223643, paper #e9eef0, focus #8bb7d2,
attention #d7b56d, restriction #d4868d. System sans for UI labels, monospace for hashes/paths,
restrained medium-weight headings. Use shadcn Button, Table, Tabs, Sheet, Dialog, Tooltip,
Input, Select and Switch only as needed. Avoid downloaded fonts.
Animate selection/detail transitions at 120–180ms; honor prefers-reduced-motion.
No animated commit graph layout or full-list movement during background updates.

## Actions and history

- Refresh: local status only; never silently fetch.
- Fetch: queue the selected upstream and show downloaded history separately from checkout changes.
- Pull: explicitly offer a clean fast-forward advancement, initially for reference copies as in
  the existing policy. Extending it to owned/adopted projects requires separately reviewed scope.
- Download: select a source-library destination and preview policy/path before cloning.
- Publication: retain the current review-and-manual-plan workflow.
- History: use actual commit IDs and parent edges, bounded to 100 commits initially. Indicate
  missing parents at the loaded boundary, branch/ref labels, detached HEAD and shallow history.
  Select a node to see subject, author, time, parent IDs and changes. Never infer branch names
  for historical commits from today's branch labels.
- Use a small SVG lane renderer for the actual Git graph. Mermaid remains useful for docs and
  explicitly labeled simplified exports; test any conversion against actual parent edges.
- Changes: show before/after IDs for each operation, fetched commits versus applied commits,
  file statistics and an on-demand bounded diff. Link to the chosen source host where possible.
- Remotes: show separate fetch/push URLs, selected upstream and reviewed destination/account labels.
  Git authentication remains in Git/SSH. Provider API tokens are not required for the first version.

## Queue and manual controls

Proposed conservative defaults, pending measurement:

| Control | Initial setting |
| --- | --- |
| Running remote jobs | 1 |
| Total active Git subprocesses | 2, including remote jobs |
| Minimum delay between remote starts for the same host | 5 seconds |
| Pending jobs | Maximum 100; reject excess with a useful message |
| History batch | 100 commits, explicit load more |
| Retained output | Finite per job; show truncation |
| Background folder refresh | Off; explicit refresh only |

One queue service owns admission, execution and job history. Per common Git-store locks serialize
operations on linked worktrees. Coalesce repeated refresh/fetch clicks; an update subsumes a pending
fetch where safe. Display queued/running/succeeded/blocked/failed/cancelled states with timestamps.

Controls: pause admission/execution, resume, adjust concurrency/delay within tested bounds,
cancel waiting jobs and retry a failed job explicitly. Pausing lets running jobs finish.
Running mutations are not labelled cancelled merely because a Future was cancelled.
Use bounded subprocess deadlines and treat interrupted operations as requiring a fresh status check.
Reload current policy and remote destination before starting every queued job.

Resource controls bound competing work, not absolute RAM/CPU consumption. Keep UI requests outside
Git work, cap retained responses and avoid loading all projects' histories at once.
Store job records in local SQLite using Python's standard library. Persist interrupted jobs without
replaying mutations after restart. A server does not need Redis for this first scope.

## Documentation, skills and setup

Browse README, AGENTS.md, VERSION.txt, Changelog.txt and docs/research, proposals, ADRs,
conversations, ISSUES.md and REMEDIATION.md for the selected project.
Preserve links between a request, research, proposal, ADR, issue/remediation and commits.
Existing projects with other layouts remain browsable; do not silently enforce Delta's template.

Discover SKILL.md only beneath explicitly approved project/global skill roots. Show scope, path,
description and content. Treat repo documents and skills as readable data; listing one does not
install, execute or grant it authority. Do not scan every user's home directory for skills.

First-run setup: choose scan folders, stable machine label, source-library root and queue defaults;
show a preview, save explicit settings, then index without guessing classifications.
A project setup view exports an editable prompt based on [the convention template](../templates/project-setup-prompt.md).
Applying scaffold files is a separate explicit action with a file-by-file preview, preserving existing files.
The first iteration may provide prompt export only.

## Provider and device behavior

GitHub and Codeberg use ordinary Git operations; a configurable Forgejo base URL supplies browsing
links later. SSH host aliases and unusual URL formats must allow manual browser-URL mapping.
Do not confuse the upstream project's account with the user's publication destination.
Do not contact a remote simply to render a local table.

Run the web UI on localhost on Windows. Bundle assets so viewing sensitive projects does not load
CDNs, hosted fonts, remote Markdown images or telemetry. Protect the local API with session/origin
checks and validate project IDs/checkout membership; do not expose arbitrary shell/path endpoints.
Serving to other machines requires a separate authenticated server mode.
A server sees its own filesystem; sensitive laptop entries stay on the laptop.
Portable metadata is not automatic bidirectional checkout synchronization.

## Implementation slices and acceptance

1. Optional localhost API + React shell: list/search/classify and project overview; same catalogue.
2. Queue + source actions: worker/cooldown/locking, history, pause/cancel-waiting, policy recheck tests.
3. Real commit DAG + changes + provider link mapping: merge/detached/truncation tests and lazy loading.
4. Docs/skills + setup prompt: confined file reads, literal rendering and no implicit execution.
5. Server mode after local validation: authentication, device-local checkouts and packaging.

Each slice gets appropriate tests, documentation, coherent conventional commits and a SemVer release.
A compatible browser interface would normally be a minor release after 0.4.0; do not bump the version
for this proposal alone. Do not represent an unbuilt slice as a resolved issue.

## Folder rules from the user's mockup request

The user explicitly asked for non-git-code to stay local and for highly sensitive projects to remain
unpublished everywhere. Treat these as independent of Git markers or current remote URLs.

- Existing GitHub/Codeberg/Repos roots are indexed in place, initially unclassified. Their names do
  not grant ownership, publication or network permission.
- Add SourceLibrary for explicitly classified reference copies; download only after a preview.
- non-git-code receives an inherited keep-local rule: no managed clone/fetch/pull/publish and no
  portable metadata export by default, including any nested Git repositories.
- Any individual project or custom folder may be marked sensitive. Sensitivity survives list/folder
  moves; known shared Git stores remain protected. Apply the most restrictive project/folder/store rule.
- Add custom folders through label, absolute local path, recursive-scan preference and privacy rule.
  Preview what discovery will do. Avoid following directory links outside the approved scope.
- Removing inherited protection requires a preview of affected entries and an explicit change.
  A project classification edit alone cannot remove a stricter folder rule.
- Keep folder rules device-local. Portable sharing is an independent reviewed action, not implied by
  having Git history or a remote. Sensitive inventory is not sent to a homelab UI.

These inherited rules are proposed model/API work; Delta 0.4.0 has per-entry and shared-store policies
but does not yet implement folder-wide keep-local configuration. Do not add guessed future fields
to its real config during the mockup stage.

## Branch and device review

See [research 0003](../research/0003-branch-availability.md) and
[ADR 0005](../adr/0005-device-and-branch-evidence.md). Branches has local, cached-without-local,
advertised-on-selected-remote and explicitly-deprecated views. Selecting a branch shows upstream,
ahead/behind based on cached commits, checkout/worktree location, tip availability and retention.
Check remote is a requested listing job; opening a project performs no implicit network check.
Expose stale/unknown results and listing timestamps. An absent advertised name is not proof of deletion.
Retain old local branches; labels do not trigger pruning/deletion. Lifecycle metadata and real
device/branch readers remain future model/API work. The mockup only edits temporary example labels.
