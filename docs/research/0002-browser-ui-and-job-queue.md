# Browser UI, Git graphs and bounded jobs

Researched: 2026-10-11. Primary sources; no browser backend or load benchmark implemented yet.

## Existing Delta code

The catalogue, access policies, Git operations and persistence are Python modules shared by CLI/TUI.
There is no HTTP server, frontend package or shared operation queue.
TUI workers keep the interface responsive but do not establish a process-wide resource ceiling.

## Sources and conclusions

- [shadcn Vite installation](https://ui.shadcn.com/docs/installation/vite): React/TypeScript, Vite,
  Tailwind and selected component source can form a small frontend. Choose only the required components.
- [Vite backend integration](https://vite.dev/guide/backend-integration.html): build assets for a
  backend rather than requiring the development server as a production runtime.
- [FastAPI static files](https://fastapi.tiangolo.com/tutorial/static-files/): a Python backend can
  serve a built frontend. FastAPI is proposed as an optional web dependency; Node remains a build tool.
- [Git log](https://git-scm.com/docs/git-log): topology, parent hashes and bounded commit queries
  provide real history. Commits form a directed acyclic graph, potentially with several parents.
- [Mermaid GitGraph](https://mermaid.js.org/syntax/gitgraph.html): its branch/checkout/merge language
  builds a diagram from operations. It is useful for branching documentation. Translating arbitrary
  existing histories requires care; a renderer using actual commit-parent edges is preferable for
  the live history viewer. A Mermaid flowchart can also express those edges explicitly.
- [Mermaid configuration](https://mermaid.js.org/config/schema-docs/config.html): embedded diagrams
  have security and resource configuration. Repo-supplied text must not inject diagram commands.
- [Python 3.12 executors](https://docs.python.org/3.12/library/concurrent.futures.html): worker counts
  bound concurrency. Future cancellation does not stop an already running callable. Therefore
  queued cancellation, pause-after-current and subprocess timeouts need distinct UI semantics.
- [Codeberg Git access](https://docs.codeberg.org/git/clone-commit-via-cli/) and
  [Forgejo binary installation](https://forgejo.org/docs/latest/admin/installation/binary/):
  ordinary Git access uses repository URLs, including SSH/HTTPS. Transport does not require separate
  GitHub/Codeberg/Forgejo engines. Provider-specific browsing and hosted issue/PR features are separate.

## Resource conclusions

A finite queue, fixed worker count, per-host cooldown, bounded output and lazy page reads limit
Delta's own competing work. They do not guarantee a hard CPU/RAM cap for a Git process.
A single large clone can still be expensive. Measure representative workloads before choosing
higher defaults; reserve hard OS limits and large-clone policies for a later measured implementation.

Avoid automatic full-folder polling, eager histories for all projects, unbounded subprocess output
and immediate retries. Local refresh and remote fetch must remain separate.
All interfaces need the same job admission/policy checks before claiming shared-queue guarantees.

See [proposal 0003](../proposals/0003-browser-dashboard.md) and
[ADR 0004](../adr/0004-browser-ui-and-bounded-jobs.md).

## Theme and inventory observations

- [GitHub Primer theming](https://primer.style/product/getting-started/react/theming/) documents light,
  dark and dark-dimmed schemes. The mockup uses its own GitHub-inspired token palette, plus Delta slate;
  it does not add Primer as a second component framework beside planned shadcn components.
- Read-only immediate-folder inventory: GitHub 27 folders / 25 Git markers; Codeberg 8 / 2;
  Repos 42 / 30; non-git-code 8 / 1. Directory links were excluded. These are not validated or complete
  recursive repository counts. No project names or contents were collected for the mockup.
- The Git marker beneath non-git-code reinforces the need for an explicit privacy rule rather than
  inferring that non-Git locations are safe and Git-tracked locations should be published.
