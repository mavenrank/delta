# Native Git and a local catalogue

Researched: 2026-10-11. Sources below are primary documentation.

## Initial implementation observed before changes

Delta discovers directories and uses native Git subprocesses for local status/history.
Its dependency set already includes YAML and Pydantic. No additional service is needed for a catalogue.
Existing scanning can suppress a valid parent Git repository when it contains several children.
Config loading currently writes a default file even for a missing config used by an inspection command.
Remote parsing currently combines fetch and push endpoints.

## Git behavior

- [git-fetch](https://git-scm.com/docs/git-fetch): fetching retrieves objects and refs.
  It does not integrate the fetched history into the current branch.
- [git-merge](https://git-scm.com/docs/git-merge): --ff-only allows advancement when a fast-forward
  is possible and refuses a merge requiring another history shape.
- [git-rev-parse](https://git-scm.com/docs/git-rev-parse): repository and worktree checks help
  validate Git markers. Merely finding a file named .git is insufficient validation.
- [git-remote](https://git-scm.com/docs/git-remote): fetch and push URLs are distinct.
  Account identity/credentials are managed by Git's existing SSH/credential configuration.
- [git-status](https://git-scm.com/docs/git-status): porcelain output is suited to machine checks.
  Dirty, detached, missing or failed status must prevent managed checkout updates.
- [git-clone](https://git-scm.com/docs/git-clone): ordinary clones provide local source and history.
  Submodule content, LFS objects, releases and build dependencies have separate behavior.

## Application conclusions

Use local YAML metadata, native Git and existing Textual/Typer interfaces.
Do not infer ownership or publication state from hosts/paths.
Before an operation, apply project policy; before updating a checkout, check actual Git state.
Use selected upstreams, avoid reset/rebase/force-push and do not publish in a bulk update.
Test operations with temporary file-system Git remotes so no network or real user repository is needed.
A source-library update is not a historical backup guarantee.

## Release workflow

- [SemVer](https://semver.org/spec/v2.0.0.html): distinguish new compatible functionality from fixes.
- [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/): keep a short type-prefixed
  subject and use additional context only when useful.

No resource benchmark or server installation was performed.

## Shared history and text handling

- [git-worktree](https://git-scm.com/docs/git-worktree): linked checkouts share the repository's objects
  and most refs. Delta therefore checks common Git-store identities, not only catalogue row labels.
- [Git pretty formats](https://git-scm.com/docs/pretty-formats): %x00 inserts a NUL byte. This separates
  log fields without treating pipes in commit subjects as delimiters. Git readers decode UTF-8 explicitly.
- Foreign-device paths are metadata rather than current-device filesystem arguments. Windows drive/UNC
  keys compare without case; POSIX absolute keys preserve case. Operations use current-device checkouts.

These conclusions are captured in [ADR 0003](../adr/0003-sensitive-git-stores-and-device-paths.md).
