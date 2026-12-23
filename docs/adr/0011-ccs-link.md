# ADR 0011: Linking with CCS

Status: accepted, 2026-12-23

## Context

CCS (Conversational Chat Store, `ccs-web-opus5`) archives every agent chat from every provider and
machine. Delta knows the code: which project a folder belongs to, on which machine, and whether it is
pushed. The user wants the two to work together without merging them.

## Decision

- **Delta owns "which project does this folder belong to".** It publishes `GET /api/projects` and
  `delta projects --json` (the same body; the CLI works when the app isn't running). Each project lists
  `roots`: machine, path, `norm`, git, branch, dirty, ahead, behind, unpushed, T3 project, private.
- **CCS does the join.** It matches each chat's working folder to the longest root on the same machine
  and serves `GET /api/activity/by-project`. Delta shows that in the Chats tab. One match serves both
  apps, so CCS's badges and Delta's counts agree.
- **One path rule** (`bridge.norm`), mirrored in CCS: backslashes become `/`, a trailing `/` is
  dropped, and paths with a drive letter or UNC prefix are casefolded.
- **Loose coupling.** Each app calls the other's localhost API with a short timeout, keeps the last good
  answer, and shows less when the other is down. Neither reads the other's files or writes its data.
  Delta talks only to the CCS on its own machine; that hub already aggregates the other laptops.
- Reading `/api/projects` does not count as a window, so it doesn't keep `delta app` running.
- Private roots appear only in their own machine's Delta; CCS keeps them on that machine.
- Tests never contact a real CCS (`DELTA_CCS_URL` is empty in tests).
