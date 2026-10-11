# Bun and the local browser application

Checked 2026-10-11. The installed Bun is 1.3.13 and uv is 0.12.3; neither global runtime is upgraded.
Use Bun's Vite workflow with --bun to run scripts, a frozen bun.lock and a TypeScript build check.
shadcn source components stay in the repository; Radix dialog/tabs provide focus and keyboard behavior.
FastAPI is an optional dependency so the native terminal distribution stays independently usable.

Sources: [Bun/Vite](https://bun.sh/guides/ecosystem/vite),
[Vite](https://vite.dev/guide/), [shadcn/Vite](https://ui.shadcn.com/docs/installation/vite),
[FastAPI](https://fastapi.tiangolo.com/tutorial/first-steps/),
[uv dependencies](https://docs.astral.sh/uv/concepts/projects/dependencies/),
[Git lazy fetching](https://git-scm.com/docs/git).

Every native Git reader now shares a subprocess budget and bounded UTF-8 output. GIT_NO_LAZY_FETCH=1
disables implicit promisor fetching during inspection; explicit managed fetch/clone remain deliberate.
Limits constrain Delta concurrency/output/timeouts, not total operating-system CPU/RAM.
