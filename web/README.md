# Delta browser interface

React, Vite, Bun, React Router and checked-in shadcn source components. The optional Python API
shares Delta's catalogue/policy/native Git logic. See [the GUI guide](../docs/gui/usage.md).

```powershell
bun install --frozen-lockfile
bun run build
```

Built assets go to ../src/delta/web/static/ and are included by the Python wheel builder.
Bun is needed for development/build; the built application runs through `uv run --extra web delta gui`.

For hot reload, start `uv run --extra web delta gui --dev` at the repository root and `bun run dev`
here. Open http://127.0.0.1:5173. The proxy expects the API at port 8877.

`bun run format:check`, `bun run typecheck`, `bun test`, and `bun run build` verify the frontend.

Shared controls live in src/components/ui/. Project-specific compositions are in src/components/.
Use these controls rather than raw form/table/dialog elements. Theme tokens are centralized in
src/styles.css; appearance state lives in Settings. React Router owns page navigation and links
to project/tab details. Source files stay editable; new shadcn components can be added with
`bun x --bun shadcn@latest add COMPONENT`, followed by theme/accessibility/build review.
