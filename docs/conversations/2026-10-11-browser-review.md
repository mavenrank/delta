# 2026-10-11: Browser review — settings, devices and project drawer

## User comments

1. Move all theme controls into Settings.
2. Show what exists on this device versus the remote, including branches with no local branch and
   locally retained deprecated branches. Prioritize owned projects.
3. Make the catalogue the main view and open tabbed project details in a drawer from the right.

The third comment mentions an annotation four whose content was not supplied. The concrete request
for a right-side detail drawer is clear and is implemented in the design without inventing that
missing annotation. This remains a mockup request, not authorization to operate on working projects.

## Work

Removed appearance selectors from the header; retained accessible theme/mode controls in Settings.
Replaced the permanent split detail panel with a full-width table and a modal project drawer.
Added Overview and Branches alongside existing History, Changes, Remotes, Docs and Skills tabs.
Added a This device column and an owned project registered only on another example machine.
Added local/cached/advertised branch fixtures, selected-remote views, checkout/worktree locations,
explicit lifecycle labels and retention notes. Remote listing runs through the simulated queue.
Fresh advertised names are separate from cached refs and fetched tip availability. Marking deprecated
does not delete a branch. Linked the Git research and [ADR 0005](../adr/0005-device-and-branch-evidence.md).

The native version stays 0.4.0. No native catalogue schema, real inventory, branch, remote or
authentication configuration is changed. No React/API backend is installed in this design pass.

## Verification

- GitHub dark and Delta slate light controls work in Settings; the header contains no theme selectors.
  Appearance remains selected after reload.
- Enter opens the drawer, arrow keys select tabs, and Escape returns focus to the originating row.
  Nested branch/lifecycle dialogs preserve literal notes, including angle brackets and ampersands.
- Remote-only filtering starts unknown until an explicit simulated listing. Origin lists four example
  branches; backup starts independently unknown and lists one after its own check. Origin also reveals
  a tip that is not fetched locally. Cached refs and local retained branches remain separate.
- The deprecated branch remains present after editing its retention note; its filter contains one row.
- A project registered only on another device shows no local branch inspection and a link-folder prompt.
- Sensitive Fetch/Pull/Check remote controls are disabled. A queued listing becomes blocked when the
  example project is reclassified local-only before execution.
- At 1082x531, the catalogue and navigation have no horizontal overflow. At 390x844, page and drawer
  widths remain 390px; wide branch data scrolls inside its table. Temporary viewport overrides reset.
- JavaScript syntax and Git whitespace checks pass. No browser console errors were observed after
  the final reload/checks. Screenshots are saved with the mockup; original design screenshots remain
  labelled as the initial pass.

An asynchronous visible-text wait timed out during verification; the next state inspection confirmed
that the simulated listing had completed. Subsequent origin/backup results were verified directly.
The native application source and 0.4.0 version remain unchanged; its 52-test suite was not rerun
for this mockup-only change. All operations above affect temporary examples, not real repositories.
