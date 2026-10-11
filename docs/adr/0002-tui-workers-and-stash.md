# ADR 0002: Catalogue TUI and worker identities

Date: 2026-10-11. Status: accepted.
Proposal: [0002](../proposals/0002-interactive-catalogue.md).

## Decision

- Integrate useful saved stash behavior into the current interface rather than pop an older patch over it.
- Keep repository discovery separate from the full saved catalogue, which may include remote-only entries.
- Give scan and detail-worker messages an identity; ignore results from superseded work.
- Preserve selected checkout identity through sort/filter/render updates.
- Read catalogue metadata for local scanning without persisting an inventory automatically.
- Share catalogue models, store and operation policies with the CLI. Reload policies before any applied operation.
- Use explicit preview/run controls for source operations; publication remains a reviewed manual plan.
- Keep user-origin names, URLs and notes as plain text, never Rich markup.
- On narrow terminals, retain keyboard access to the full details and catalogue screens.
- Preserve the original stash for recovery; document which behavior was integrated.

## Consequences

Background activity does not block repository navigation, and stale refresh results do not pollute the view.
Catalogue actions require no browser, service, Docker or additional runtime dependency.
Theme, mouse and keyboard behavior are exercised through Textual tests.

## Primary references

- [Textual testing](https://textual.textualize.io/guide/testing/)
- [Textual workers](https://textual.textualize.io/guide/workers/)
- [Textual Select](https://textual.textualize.io/widgets/select/)
- [Textual DataTable](https://textual.textualize.io/widgets/data_table/)
