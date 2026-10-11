# Proposal 0003: Minimal browser dashboard and bounded jobs

Status: accepted for the first localhost release, 2026-10-11.
Research: [browser UI](../research/0002-browser-ui-and-job-queue.md),
[branch evidence](../research/0003-branch-availability.md),
[Bun/API implementation](../research/0004-bun-and-local-api.md).
Architecture: [ADR 0004](../adr/0004-browser-ui-and-bounded-jobs.md),
[ADR 0005](../adr/0005-device-and-branch-evidence.md).
The original [example mockup](../mockups/catalogue/index.html) remains a design record.
The real interface is in web/; [run guide](../gui/usage.md).

## Need and accepted scope

One catalogue covers the user's five cases: owned public, reference source, owned unpublished,
adopted work needing publication review and sensitive local-only work. Existing GitHub, Codeberg,
Repos and non-git-code folders stay in place. Add custom roots and an optional SourceLibrary.
Folder names and hosts do not classify ownership. Keep non-git-code local/excluded by default;
explicit folder/project/shared-store restrictions override looser classifications.

Use React/Vite/Bun and checked-in shadcn source components, with the existing Python logic exposed
by an optional uv-managed localhost API. Python stays minor-pinned to 3.12. Keep CLI/TUI in the
same repository. Use React Router for eight real routes and project/tab links.

The catalogue is a full-width searchable table, with category/folder/duplicate filters, sorting
and batches of 100 visible rows. A right-side Sheet opens Overview, Branches, History, Changes,
Remotes, Docs and Skills. Settings holds every theme selector: GitHub/Delta slate, light/dark/system,
browser-local preference persistence and reduced-motion support. No hosted fonts or CDN resources.

## Delivered first slice

- [x] Optional localhost API, typed requests/session guards and native catalogue integration.
- [x] Reusable shadcn controls, React Router pages and linked project tabs.
- [x] Register/edit/classify projects, copies, review checkpoints and intended account targets.
- [x] Add roots in place, inherited privacy/export rules and explicit indexing.
- [x] Distinguish local/missing/other-device/not-downloaded locations without probing other machines.
- [x] Explicit remote listing, cached refs/refspecs, advertised tips and retained local branch labels.
- [x] Bounded real-parent SVG history, literal staged/unstaged diffs and source link mappings.
- [x] Previewed source download/fetch/clean fast-forward pull, finite queue, host delay and job outcomes.
- [x] Confined docs/skill previews and a copyable setup prompt carrying development conventions.

Refresh is local only. Fetch downloads history; pull advances clean reference copies only.
Public/adopted entries support fetch/listing; publication remains a reviewed manual CLI plan.
Local/sensitive/unclassified entries block remote actions. No branch delete/prune/switch/push.
Queued work rechecks current policy and rejects a changed endpoint before execution.

## Limits and verification

One queue worker, two Git processes per application process, 100 waiting jobs, 200 finished
outcomes and a default five-second host start delay adjustable from 0–300 seconds. Common-store
locks coordinate mutations across CLI/API processes. The first UI does not expose concurrency
increases or active-job cancellation. Pausing lets active work finish. Interrupted jobs never replay.
Output is bounded to 2 MiB per stream; process deadlines terminate children. These are admission
controls, not OS CPU/RAM quotas or a global scheduler across multiple server instances.

History is at most 100 commits per inspection, without an incremental history loader. Diffs show
at most 400 lines each. Commit sources link out where native URL parsing/mapping allows it.
The first version has no per-commit file browser, Mermaid export or rich Markdown execution.

Verified using isolated local Git fixtures, API/queue tests, native CLI/Textual regressions,
graph tests and browser keyboard/theme/route/mobile checks. The Windows symlink-escape test is
skipped when the session lacks symlink privileges; path confinement and link exclusion stay enforced.
Broad load/performance and cross-platform claims require later measurements.

## Later scope

- Authenticated homelab/server access and device agents; no automatic multi-computer sync yet.
- History paging, per-commit changes, and larger catalogue/load measurement.
- Portable reconciliation of renamed/device/shared-store branch labels.
- Scheduling, hosted issue/PR integrations and source/app release policies.
- Project/global skill-root configuration and previewed project scaffolding.
- LFS/submodule/dependency/build/install handling, backup policies and provider-specific APIs.

These are planned features, not confirmed defects. Issues/remediation retain only observed problems.
