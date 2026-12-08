# Proposal 0005: Lean, project-first Delta

Date: 2026-12-08. Status: accepted (ADR 0007).
Values: [docs/values.md](../values.md).

## Problem

Delta 0.5.1 grew to about 17,000 lines in one day: a React/Vite/Bun/shadcn GUI, a FastAPI service,
a job queue, a shared application layer and a classification/publication policy engine.
It still could not answer the user's actual questions:

- What projects do I have, including ideas with no code yet?
- Which laptop has which copy, and which copy was updated last?
- What is dirty, unpushed or only on a remote?
- Which projects are active, paused, deprecated or archived?
- Which T3/agent threads worked on each project?

## Scope

1. **Project is the unit.** Checkouts sharing any normalized remote (e.g. GitHub + Codeberg mirrors)
   group into one project automatically. Repos with no remote group by folder name.
   `projects.yaml` adds metadata (status, description, tags, successor, notes, links) and ideas
   that have no code yet.
2. **One snapshot per machine.** `delta scan` writes `machines/<machine>.json` into a data folder.
   If that folder is synced (a Git repo via `delta sync`, Syncthing, Fleet), every laptop sees
   every other laptop's copies. No server, no daemon.
3. **T3 threads link automatically.** Read T3's state database read-only. A thread whose workspace
   or worktree is inside a checkout belongs to that project. Manual links cover the rest.
4. **Ideas.** `delta new` records an idea and warns about near-duplicate names first.
   `delta import-ideas` brings in the old `project_ideas` catalogue.
5. **Surfaces.** CLI first, a small Textual TUI, and `delta report`: one self-contained HTML file
   with search, filters, light/dark and a details drawer. No build step, no server.
6. **Git actions.** `fetch` and fast-forward-only `pull`, never for private projects or dirty/diverged copies.
7. **Private.** One flag (project `private: true` or a `private_folders` path). Private checkouts
   stay in the local cache and are left out of shared machine snapshots and network actions.

## Removed

React GUI, FastAPI, job queue/rate limiter, application layer, five-way ownership/publication
classification, adoption review, publication plans, declassification flows, folder-rule inheritance,
CLI contract fixtures, mockups and screenshots. Git history keeps all of it (branch
`feat/project-catalogue`, release 0.5.1).
