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

React Router declarative navigation uses BrowserRouter/Routes, NavLink and URL search parameters;
the Python server explicitly serves each supported route for browser reloads.
Sources: [installation](https://reactrouter.com/start/declarative/installation),
[navigation](https://reactrouter.com/start/declarative/navigating).

Installed locked frontend versions: React/React DOM 19.3.0, Vite 8.3.4, TypeScript 7.0.2,
React Router DOM 7.18.4, Tailwind 4.3.3 and Radix UI 1.7.0. The generated shadcn components
are source files, not a separate runtime component package. See web/THIRD_PARTY.md for attribution.
Do not infer installed versions from the latest documentation version selector.

Measured production output in this build: about 424 kB JavaScript / 132 kB gzip, 54 kB CSS /
11 kB gzip. No claim about large catalogue load or a system-wide CPU/RAM limit follows from this.
