# Research 0006: Reading T3 Code thread state

Date: 2026-12-08. Observed locally on Windows; T3's schema is internal and may change.

- Current state is in `~/.t3/userdata/statev2.sqlite` (WAL mode). `state.sqlite` is a stale
  pre-v2 store (last write 2026-08-30).
- `orchestration_v2_projection_threads(thread_id, project_id, title, created_at, updated_at,
  archived_at, deleted_at, payload_json)`; `payload_json` carries `worktreePath`, `branch`, `settledAt`.
- `projection_projects(project_id, title, workspace_root, deleted_at, archived_at, …)`.
- Linking rule: a thread belongs to the checkout whose path contains the thread's
  `worktreePath`, or otherwise its project's `workspace_root`. Threads in parent folders
  (e.g. the home directory) don't link.
- Opening with `file:…?mode=ro` reads the live WAL safely. `server-owner.sqlite` can be locked;
  Delta doesn't need it.
- T3 deep links are `t3-thread://v2/<environmentId>/<threadId>`. The environment ID isn't in the
  state tables, so it's an optional `t3_environment` config value.

Delta reads this database defensively: if it's missing, locked or the tables have changed, threads
are just omitted.
