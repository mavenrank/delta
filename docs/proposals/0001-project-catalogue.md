# Proposal 0001: One catalogue across existing folders

Status: accepted for implementation, 2026-10-11.

## Problem

A directory scanner cannot distinguish an owned project, a reference copy, an unpublished project,
an adopted project needing review, and a sensitive local project. A common bulk pull/push action
would apply the wrong behavior to these cases.

## Scope

- Add a persistent local catalogue with stable IDs, names, tags, notes and checkout locations.
- Represent ownership/kind, publication stage and sensitivity separately, using the five requested
  classifications as convenient presets plus an unclassified state.
- Index existing scan roots without moving files, initializing Git, fetching or guessing categories.
- Permit multiple locations for one project, with device-specific paths.
- Add CLI commands for listing/search, classification, locations, review and safe portable export.
- Integrate classifications and catalogue search into the TUI.
- Add reference URLs before they have a local copy; clone into an explicitly chosen source-library root.
- Separate selected-upstream fetching from clean fast-forward checkout updates.
- Apply one policy layer to all managed Git operations; deny network for sensitive/local/unclassified projects.
- Record adopted-project review checkpoints and explicit publication destinations/account labels.
- Prepare guided publishing with explicit targets; never include publication in an update-all action.
- Show possible duplicates as candidates, never automatically delete/merge matching clones.

## Acceptance criteria

1. Existing directories are indexed in place; unknown projects require classification.
2. All five cases have distinct allowed operations.
3. Sensitive entries and device paths are omitted from portable catalogue exports.
4. A failed status, dirty tree, detached HEAD, pin or diverged branch prevents checkout advancement.
5. Fetch uses a selected remote and preserves separate fetch/push endpoints.
6. Missing source copies can be cloned without overwriting an existing folder.
7. Review progress and publication plans persist and are visible.
8. CLI and TUI share models and policies; errors do not silently change classifications.
9. Tests use local temporary repositories and isolated configs.
10. Documentation and issue/remediation history describe implemented and outstanding scope honestly.

## Deferred integrations

Server hosting/Forgejo, automated scheduling, encrypted backup management, downloading releases,
automatic LFS/submodule/dependency management, account credential provisioning and a browser dashboard
remain separate follow-up work. The existing native TUI is the first interactive interface.
