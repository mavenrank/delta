# What I want from Delta: values from my own words

Draft collected 2026-12-08 from my threads and earlier project-manager attempts.
Mark each item **keep**, **drop** or **later**. That marked list becomes the spec.

> **0.6.0 (2026-12-08)** implements 1.1–1.7, 2.1–2.4, 3.1, 3.3–3.4, 4.1–4.4, 4.6 and section 5 as defaults.
> 2.5 is reduced to one `private` flag. 2.6 (source library), 3.2 (accounts), 4.5 (commit graph) and
> 4.7 (docs/skills) are not built. The "In 0.5.1?" column describes the old version.

Sources:
- **[J]** Delta v0.2 in June/Aug (`37e9425`, the only version on GitHub/Codeberg)
- **[P]** `~/project_ideas`, the first attempt: an OpenCode project-manager agent with a Syncthing-synced catalogue
- **[T1]** Thread "Manage projects across remotes" (Oct 6–9)
- **[T2]** Thread "Manage projects across remotes (2)" (Oct 11), the redesign
- **[A]** Thread "Audit Delta across project repos" (Oct 15)
- **[M]** MacBook thread "Photo Archive Cleanup and Inventory" (Dec 6)
- **[N]** This thread (Dec 8)

---

## 1. Core: what Delta exists to answer

| # | Value | Source | In 0.5.1? |
|---|---|---|---|
| 1.1 | One place that lists **all** my projects, across the messy folders (Repos, GitHub, Codeberg, non-git-code) | T1 | Partly. Lists checkouts on this laptop only |
| 1.2 | Works **across my laptops** (Fjora, MacBook, Notebook14): which machine has which copy, and which was updated last | T1, N | No. Only a "device path" field and an import idea |
| 1.3 | For each project: **where is the code, what branches exist, which are only on a remote, what is dirty or unpushed** | J, T2, N | Yes, for local repos |
| 1.4 | **Which projects are active, parked, deprecated or archived** | P, M, N | No. Status only exists in `project_ideas` |
| 1.5 | **Spin up a new idea** as a project before any repo exists, with a duplicate check ("did I already start this?") | P, N | No |
| 1.6 | Link **T3/agent threads** to the project they worked on | A, N | No |
| 1.7 | So I **don't lose track** of things ("keep track of these things and heap them up") | M | No |

## 2. Project model

| # | Value | Source | In 0.5.1? |
|---|---|---|---|
| 2.1 | A **project** is the unit, not a repo. A project can have 0, 1 or many repos/checkouts (e.g. Grove split repos, Momentum's merged Tauri experiment, `ccs-web-opus5` as a checkout of CCS) | T1, A | Partly. Stable project IDs exist, but there are no multi-repo or lineage links |
| 2.2 | Status: concept / in-progress / done / archived / existing | P | No |
| 2.3 | Dependencies, "enables" and "successor of" (TuneVault → successor, Chamber → Tessera, Endless → TuneVault) | P, M | No |
| 2.4 | Future-enhancement notes per project | P | No |
| 2.5 | The **five categories**: (1) mine and public, (2) others' that I follow, (3) mine and local-only, (4) adopted and needing review before I publish, (5) sensitive, never leaves the machine. They are properties, **not folders** | T1 | Yes. This is where most of the redesign effort went |
| 2.6 | Source library: OSS apps whose code I want to keep and update | T1 | Partly. Catalogue support, no real library yet |

## 3. Remotes and accounts

| # | Value | Source | In 0.5.1? |
|---|---|---|---|
| 3.1 | Multiple remotes per repo: GitHub, Codeberg, later a home Forgejo | T1, T2 | Yes (display, fetch) |
| 3.2 | Multiple accounts (mavenrank, purpledogg-89, …) | T1 | No |
| 3.3 | Not tied only to GitHub (because of its LLM policy) | T1 | n/a |
| 3.4 | **Simple and native**: no Docker; Forgejo waits for the homelab | T1 | Yes |

## 4. Interface

| # | Value | Source | In 0.5.1? |
|---|---|---|---|
| 4.1 | Fast, at-a-glance table: branch, dirty, ahead/behind, remote, stale | J | Yes (TUI) |
| 4.2 | Enter → details: history, branches, diffs, stashes | J | Yes |
| 4.3 | Simple, minimal web UI, light/dark, themes in Settings | T2 | Yes, but heavy (React + Vite + Bun + shadcn + FastAPI) |
| 4.4 | Right-side tabbed drawer for project details | T2 | Yes |
| 4.5 | Commit graph | T2 | Yes |
| 4.6 | Pull/refresh buttons with a queue and rate limit, so it doesn't hog the machine | T2 | Yes (GUI only) |
| 4.7 | Show the project's docs, agent skills and "what developed", with links to sources | T2 | Partly |

## 5. Way of working (how I want Delta built)

| # | Value | Source |
|---|---|---|
| 5.1 | `docs/` with research, proposals and ADRs; conversation records | T2 |
| 5.2 | Small conventional commits (feat/fix/docs/chore), committed in batches | T2 |
| 5.3 | SemVer: `Changelog.txt` and `VERSION.txt` | T2 |
| 5.4 | `ISSUES.md` and `REMEDIATION.md` checklists | T2 |
| 5.5 | Read-only by default; never push or commit for me | T1, T2 |

---

## Where it went off track (my reading of the evidence)

- **It all happened in one day.** On Oct 11, 14 commits moved Delta from v0.3 to v0.5.1 and added about 16,800 lines across 169 files. None of it was merged or pushed.
- **"Show me my stuff" became "policy engine."** Most of the work went into ownership, publication review, sensitivity, folder-rule inheritance, declassification, a job queue and an API. It also produced three UIs on a shared application layer. Section 1 (what exists, where, in what state) got less attention than safety machinery.
- **The project/idea side never came in.** Status, ideas, dependencies, successors, spin-up and duplicate checks from `project_ideas` are missing. The Oct 15 audit said the same: *"Delta's biggest gap is understanding project work beyond Git state."*
- **It's still single-machine.** It can't see the MacBook or Notebook14, even though Fleet already reaches them.
- **Heavy stack for a personal tool**, and slow: a 70-entry refresh took about 21 s.

## Decisions to make

1. **Starting point:** go back to v0.2 (`37e9425`, the TUI) and add back only what I keep; trim 0.5.1; or start fresh in this new `.t3/projects/delta`.
2. **Unit:** project-first (an idea with 0..n repos) or repo-first.
3. **Main surface:** TUI, web page or something T3-native.
4. **Cross-device data:** Fleet, a git-synced catalogue file or Syncthing (as `project_ideas` used)?
5. **How much of the five-category safety system to keep** (2.5).
6. **Split with Fleet:** Fleet tracks machines, Delta tracks projects (proposed Dec 6).
