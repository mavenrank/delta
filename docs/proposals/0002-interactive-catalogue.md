# Proposal 0002: Interactive catalogue and completed stash

Status: accepted for implementation, 2026-10-11.

## Evidence and scope

The user explicitly authorized reviewing and finishing the saved split-panel/sorting stash after
the catalogue core was committed. The stash contains five tracked-file edits and two additional
modules (detail_panel.py and sorting.py) in its untracked-files parent.

Reuse its side-by-side selection/detail idea and sorting modes. Integrate the current catalogue
instead of applying the old patch wholesale. Retain health, paths and detailed Enter navigation.
Add explicit catalogue editing, source-operation previews, category filters and pending source entries.
Keep the original stash as a recoverable reference until the integration is verified.

## Design plan and critique

Subject: a personal repository collection with distinct ownership and privacy rules.
Audience: its owner working on a Windows terminal.
Job: find a project, understand its current state and perform the correct allowed action.

Palette: ink #142430, slate #223643, text #d9e2e7, focus #8bb7d2,
attention #d7b56d, restricted #d4868d.
Typography inherits the user's terminal monospace font. Bold section names, normal descriptive text
and aligned utility columns create the three roles; a terminal application cannot select web fonts.
Layout: a compact repository list with a details pane; narrow terminals retain the list and Enter details.
Signature: an explicit operation-policy line attached to the selected project. Its words carry the meaning;
color reinforces it. No decorative animation or unrelated dashboard metrics.

Wide:
    repository / category / branch / state  | project and device path
    searchable, sortable list              | allowed actions and publication stage
                                           | remotes, review, activity

Narrow:
    repository / category / branch / state
    Enter: full details
    catalogue: saved entries, including sources not downloaded yet

Critique: the stashed 68/32 split and synchronous activity calls lose useful information and can block
navigation. Use a balanced width, compact rows, preserved selection and asynchronous activity instead.
Keep remote direction and health visible in details rather than hiding them to fit a decorative layout.

## Verification

Use Textual's headless pilot for keyboard/mouse selection, sorting, editing, filtering during scans,
repeated refresh, pending sources, narrow screens and operation previews.
Use local temporary remotes for any applied source operation. Do not exercise real user repositories.
