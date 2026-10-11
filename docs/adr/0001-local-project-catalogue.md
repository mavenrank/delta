# ADR 0001: Local catalogue, native Git and explicit policies

Date: 2026-10-11. Status: accepted.
Proposal: [0001](../proposals/0001-project-catalogue.md).

## Context

Delta already provides a native Windows-compatible TUI/CLI and repository scanner.
The user needs several repository workflows, some of which must remain local.

## Decision

1. Store catalogue metadata as schema-versioned YAML beside Delta's configuration, outside the source
   repository by default. Missing files are read as empty without being created by inspection.
2. Use stable project IDs. Store each checkout's machine and path independently of upstream URLs.
   Matching URLs are duplicate hints, not proof that histories or worktrees are interchangeable.
3. Keep kind/ownership, publication, update preference and sensitivity independent.
   Convenient classifications set initial values; sensitivity overrides operation permissions.
4. Discovery is local and read-only. Network and working-tree mutations are explicit operations.
   Unclassified and local-only projects are denied managed remote operations.
5. Use a single policy and operation layer from every interface. Native Git performs fetching,
   validation and fast-forward updates. Do not implement commit/reset/rebase/force-push automation.
6. Keep upstream and publication targets separate. Account labels describe an intended identity;
   actual authentication stays in Git's SSH/credential configuration.
7. Exports omit sensitive projects and all device-specific paths. Export is a portable project list,
   not a live status report or automatic sync service.
8. Add review checkpoints and a publication plan. Creating hosted repositories or pushing real projects
   is a separately requested action, not a side effect of indexing or updating.
9. Save atomically and reject invalid schema or conflicting checkout assignments rather than guessing.

## Consequences

No Docker, database server, account connector or new runtime dependency is needed.
Machine-specific status remains local; a future server can host the same Git repositories.
Sensitive policy applies only to Delta's operations, not external applications.
YAML is approachable and portable; concurrent writers require conflict detection rather than blind replacement.
The browser dashboard and scheduled workers can reuse the same core later.
