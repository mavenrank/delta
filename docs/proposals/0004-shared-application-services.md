# Proposal 0004: Share application workflows across interfaces

Date: 2026-10-11. Status: accepted for implementation.
Research: [0005](../research/0005-cli-application-boundaries.md).

## Problem and outcome

The package move in 0.5.0 preserved commands, but context and orchestration remain coupled
to terminal or browser modules. Make CLI, TUI and API call shared Python services so edits,
privacy checks, discovery scope and result persistence stay aligned.

## Scope

- Extract Context/open/save, effective current-device folders and indexing.
- Extract add/edit/patch/classify/location/review/target and portable metadata workflows.
- Extract typed native operation preparation, preview/apply, endpoint checks and result recording.
- Reload policy before applying. Merge only operation results into fresh catalogue metadata;
  retry metadata conflicts a bounded number of times without replaying Git. Report completed
  Git work separately if recording fails.
- Retain all command names/options/defaults/exit semantics, --json, preview and --apply.
- Show effective folder rules, catalogue/device/source root in config show. Keep config add
  as legacy discovery-root registration; it does not create privacy rules.
- Keep web queue/cache/evidence and browser transport confinement. Reject action options
  that would otherwise be silently ignored, such as an alternate remote on fetch/update.
- Preserve native-only installation, compatibility modules and existing YAML/SQLite data.

## Verification

Use the captured full CLI contract, forwarding tests for every exposed option, native Git
fixtures, Textual flows, API policy/revision tests, wheel import smoke and frontend checks.
Use temporary data; no scan, fetch, publication or migration of the user's projects.

## Deferred

Cross-process queue submission, server authentication/device execution, new CLI feature
parity commands and schema changes are outside this refactor. Moving queue files alone
would not provide a global scheduler. Release as 0.5.1 if the change remains internal/fixes.
