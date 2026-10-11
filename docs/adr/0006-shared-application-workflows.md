# ADR 0006: Shared application workflows

Date: 2026-10-11. Status: accepted.
Proposal: [0004](../proposals/0004-shared-application-services.md).

## Decision

Add src/delta/application/ with framework-free context, folders, projects and operations.
CLI/TUI/API are adapters; catalogue remains the domain/persistence layer and core.runtime
owns bounded native Git and cross-process common-store mutation locks. No application
module imports cli, tui, web, Typer, Textual or FastAPI.

Keep delta.cli:app and existing catalogue.cli* import shims. Shared Context/open/save
move out of cli.context; the latter retains only terminal error translation and re-exports.

Use typed operation requests with explicit action/path/remote/target semantics. Prepare
and apply share resolution/policy logic. Browser clone confinement is an explicit adapter
constraint; native --path retains its established arbitrary-destination behavior. Remote
selection is supported for advertised branch listing; fetch/update retain saved upstream.
Unsupported option/action combinations fail before native Git starts.

After Git, reload the catalogue and merge checkout timestamps/error fields (and the new
clone location) only. Retry revision/write-lock conflicts a finite number of times. Never
retry the Git command to fix a metadata write. Return a completed outcome plus a recording
warning if metadata cannot be persisted. Concurrent names, notes, classifications, review
and targets must survive. Stale user-edit forms remain rejected rather than auto-merged.

Project patches and full form edits share validation and persistence. An explicit CLI
publication patch retains its transition semantics; a full form specifying category and
stage rejects conflicts. Discovery roots are device-scoped and deduplicated in one resolver;
TUI may additionally inspect registered current-device copies.

GUI queue/cooldown/SQLite presentation state remain in web. Standalone commands do not
need a running server, write GUI queue history or obey its process-local cooldown. A future
optional queue client requires a separate accepted transport/security decision.

## Consequences

Application services are testable without UI frameworks or optional web dependencies.
There is no data migration or frontend architecture change. Compatibility and policy tests
must cover every adapter and command parameter; a CLI snapshot alone cannot verify behavior.
Metadata write warnings need truthful presentation without claiming completed Git was undone.

## Implementation outcome

Implemented in 0.5.1. Complete CLI contract and adapter forwarding pass fixture checks.
CLI, TUI-worker and queued API fetches preserve edits made during Git; bounded catalogue
retry never repeats Git, and removed registration/recording failure is reported honestly.
Full Python and installed-wheel native-only checks pass; the native environment has no
web dependencies. GUI queue/evidence remains separate as decided. See
[the option map](../cli/option-map.md) and [verification record](../conversations/2026-10-11-cli-refactor.md).
