# CLI option mapping and shared workflows

The 0.5.0 command contract is retained in 0.5.1. All arguments, aliases, boolean pairs,
defaults, enum choices and required flags are captured in the [baseline](../../tests/fixtures/cli-contract-0.5.0.json).
Behavioral forwarding and local-Git regressions live in tests/test_cli_contract.py and tests/test_application.py.
Typer shell-completion installation is preserved and contract-checked; tests do not modify shell profiles.

Options stay in their existing positions: `delta scan --config PATH`, `delta gui --config PATH`,
`delta config show --config PATH`, and `delta catalogue --config PATH --catalogue FILE list`.

| Command | Arguments/options and defaults | Destination |
| --- | --- | --- |
| `delta` | `--install-completion` (default null)<br>`--show-completion` (default null) | Typer shell-completion facilities; no shared catalogue state |
| `delta catalogue` | `--config/-c` (default "")<br>`--catalogue` (default "") | application.context.open_context(config_path, catalogue override) |
| `delta catalogue add` | `name` (required)<br>`--category` (default "unclassified"; choices unclassified, public, reference, local, adopted, sensitive)<br>`--upstream` (default "")<br>`--path` (default "")<br>`--tags` (default "") | projects.add_project; tags split/trimmed, path belongs to current device |
| `delta catalogue classify` | `project` (required)<br>`category` (required; choices unclassified, public, reference, local, adopted, sensitive)<br>`--declassify/--no-declassify` (default false) | projects.classify_project; explicit sensitive declassification |
| `delta catalogue clone` | `project` (required)<br>`--path` (default "")<br>`--apply/--no-apply` (default false) | OperationRequest(clone, project, path) → run_operation(apply) |
| `delta catalogue duplicates` | No parameters | catalogue.store.duplicate_candidates; display only |
| `delta catalogue export` | `path` (required)<br>`--overwrite/--no-overwrite` (default false) | projects.export_projects(path, overwrite); portable privacy filtering |
| `delta catalogue fetch` | `project` (default null)<br>`--all` (default false)<br>`--path` (default "")<br>`--apply/--no-apply` (default false) | OperationRequest(fetch, selected project ID, path) → run_operation(apply); --all selects batch |
| `delta catalogue import` | `path` (required) | projects.import_projects(path); retain existing IDs |
| `delta catalogue index` | No parameters | folders.index_projects; shared configured/current-device roots |
| `delta catalogue list` | `--search/-s` (default "")<br>`--category` (default null; choices unclassified, public, reference, local, adopted, sensitive)<br>`--json` (default false) | projects.list_projects(search, category); text table or --json formatter |
| `delta catalogue location` | `project` (required)<br>`path` (required)<br>`--machine` (default "") | projects.add_location(project, path, machine); foreign path preservation |
| `delta catalogue publish-plan` | `project` (required)<br>`--target` (required)<br>`--path` (default "") | OperationRequest(publish-plan, project, path, target); display only |
| `delta catalogue review` | `project` (required)<br>`checkpoint` (required)<br>`--done/--pending` (default true) | projects.set_review(project, checkpoint, done) |
| `delta catalogue set` | `project` (required)<br>`--upstream` (default null)<br>`--remote` (default null)<br>`--branch` (default null)<br>`--pin` (default null)<br>`--update` (default null; choices manual, ff-only)<br>`--publication` (default null; choices local, planned, review, ready, published)<br>`--tags` (default null)<br>`--notes` (default null) | projects.edit_project; --remote maps to upstream_remote, optional None omitted, empty values clear |
| `delta catalogue show` | `project` (required) | Store.find(project) → YAML formatter |
| `delta catalogue target` | `project` (required)<br>`name` (required)<br>`--url` (required)<br>`--account` (required)<br>`--remote` (default "origin") | projects.set_target(project, name, url, account, remote); metadata only |
| `delta catalogue update` | `project` (default null)<br>`--all` (default false)<br>`--path` (default "")<br>`--apply/--no-apply` (default false) | OperationRequest(update, project ID, path) → run_operation(apply); --all requires ff-only opt-in |
| `delta config` | No parameters | Configuration command group |
| `delta config add` | `folder` (required)<br>`--config/-c` (default "") | config.load/add_folder/save; legacy discovery roots only |
| `delta config init` | `--config/-c` (default "") | config.save defaults only when the expanded path is absent |
| `delta config path` | `--config/-c` (default "") | config override or config.default_path |
| `delta config show` | `--config/-c` (default "") | open_context → effective folder roots/rules and resolved settings |
| `delta gui` | `--config/-c` (default "")<br>`--catalogue` (default "")<br>`--state-dir` (default "")<br>`--port` (default 8877)<br>`--dev/--no-dev` (default false)<br>`--open` (default false) | create_app(config, catalogue, state_dir, port, dev_origin); optional timer opens loopback URL |
| `delta scan` | `--config/-c` (default "")<br>`--detail/-d` (default false) | open_context → folders.discovery_roots → plain/detail native scanner |
| `delta tui` | `--config/-c` (default "") | config.load → DeltaApp; UI workers use shared application services |
| `delta version` | No parameters | delta.__version__ |

## Adapter-specific semantics

- `set --publication` is an explicit publication transition. Full GUI/TUI forms supplying category and stage together reject conflicting values.
- `--pin ""`, `--notes ""`, `--tags ""` and other supplied empty optional strings clear fields; omitted options leave fields untouched.
- Explicit native clone `--path` retains its existing behavior. GUI download destinations remain confined to source_root or registered roots.
- `config add` saves a legacy discovery root. Folder privacy/export rules are separate; `config show` now exposes effective rules and roots.
- `fetch` uses the saved upstream, changes no checked-out files, and defaults to preview. `update` remains a clean reference-only fast-forward operation.
- CLI/TUI/API reload policy before native operations. Result persistence merges timestamps/errors/new clone location into fresh metadata.
- A catalogue recording failure after Git returns shows completed work plus a warning. Applied CLI commands return exit 1 for that warning; no Git action is replayed.
- Catalogue validation/IO errors retain CLI error translation. Batch blocked outcomes return exit 1; malformed selection/options return exit 2.
- Standalone CLI/TUI keep their own process budgets and do not enter GUI Jobs/history or use its host cooldown. Common-store mutation locks remain shared.

## TUI and API mapping

| Interface input | Shared destination |
| --- | --- |
| TUI name/upstream/remote/branch/pin/stage/tags/notes/review/target fields | projects.validate_edit and shared save_project; category/declassify use the same full-form validation as API |
| TUI scan/index/action path, publication target | folders.discovery_roots(include_registered=True), index_projects and OperationRequest/run_operation |
| API AddProject name/category/upstream/path/machine/tags/notes | projects.add_project; machine applies to the supplied checkout path |
| API EditProject revision/category/declassify and editable metadata fields | projects.edit_project; stale revision and full-form conflicts rejected |
| API Location path/machine | projects.add_location; remote-device paths are metadata, not locally probed |
| API Folder path/label/privacy/exclude_export/review_relax | folders.save_folder; omitted edit restrictions retained, lowering requires explicit review |
| API source-root path | folders.set_source_root |
| API Job clone/fetch/update project_id/path | shared OperationRequest/run_operation; endpoint checked on execution |
| API Job check-remote project_id/path/remote | remote selects the advertised branch listing; saved upstream is unchanged |
| API Job index | folders.index_projects; project/path/remote fields are rejected |
| API Job refresh project_id/path | web local evidence refresh; path requires project_id, remote is rejected |
| API QueueSettings paused/host_delay, job cancellation | existing web.Queue; single worker/current queue limits retained |
| API branch Note path/name/lifecycle/note, HostMapping host/base_url, file relative/path, detail remote | existing confined web evidence/state adapters; not Git mutations |
| API export | projects.portable_yaml; same privacy filtering as CLI export |

[ADR 0006](../adr/0006-shared-application-workflows.md) records the boundaries. No catalogue data migration is required.
