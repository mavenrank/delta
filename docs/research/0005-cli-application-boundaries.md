# CLI, TUI and API application boundaries

Checked 2026-10-11 against Delta 0.5.0 source and read-only CLI help. This is repository
research; no external library behavior or user project inventory is inferred.

## Evidence

- CLI entry point is delta.cli:app. React uses HTTP /api; the API invokes web.Service,
  rather than executing CLI commands. The native CLI/TUI need no FastAPI dependencies.
- catalogue models, Store, access checks, operations and core.runtime are already shared.
- TUI imports catalogue.cli_context, a compatibility shim pointing into delta.cli.context.
  Importing it loads terminal command registration and Typer alongside shared context.
- CLI catalogue commands and web.Service duplicate add/edit/location/index orchestration.
  Effective scan roots are separately assembled by CLI scan/index, TUI workers and API.
- CLI/TUI load metadata before a Git operation and save the old Store afterwards. Store's
  revision guard refuses a changed catalogue. Git may already have succeeded when this
  save fails. The GUI reloads before merging timestamps, but the workflow is not shared.
- Browser form validation checks category/publication conflicts. CLI set --publication
  intentionally changes publication without accepting a category; preserve that explicit
  patch behavior. Full editors supplying both fields must reject contradictory choices.
- GUI Jobs uses a process-local dispatcher and SQLite history. CLI/TUI share native Git
  limits/common-store locks, but do not participate in GUI cooldown or job history.
- CLI --path permits an explicit clone destination. Browser clone paths are confined to
  registered roots/source_root. Preserve this transport constraint, not a silent change
  to the existing native command contract.

## Compatibility baseline

[CLI parameter contract](../../tests/fixtures/cli-contract-0.5.0.json) captures every command,
argument, long/short option, boolean pair, required/default/multiple/nargs and enum choices
using Typer's generated Click command tree. Keep the entry point and compatibility imports.
Verify actual adapter forwarding as well as this manifest; help success alone is insufficient.

## Direction

Extract framework-free application context, folders, project workflows and operation
requests/results. Keep domain rules/native Git in catalogue/core, HTTP/SQLite views in web,
and formatting/error translation in cli. Share workflow behavior; do not introduce an HTTP
requirement or global scheduler. Add temporary local-Git fixture regressions for option
forwarding, policy parity, stale forms and edits during applied operations.
