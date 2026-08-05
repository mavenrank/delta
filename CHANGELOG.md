# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-08-05

### Added
- Detailed repository view opened with `Enter`
- Recent commit history with hashes, authors, timestamps, and refs
- Local and remote branch listing with tracking and ahead/behind details
- Staged and unstaged diff summaries and truncated diff output
- Stash listing in the repository detail view
- Remote URL conversion for browser-friendly repository and commit links
- Incremental scan updates while repository metadata is collected

### Changed
- Git metadata collection now runs concurrently across repositories
- Repository scanning uses batched TUI updates to reduce layout work
- Git models and operations were split into focused modules
- Container folders such as `GitHub` are no longer reported as repositories
- Related non-Git project folders such as `codestrata` are grouped together
- Duplicate repository names use a parent-qualified display name
- Status and repository columns use fixed-width formatting for alignment

### Fixed
- Reduced scan latency by consolidating status, branch, and tracking metadata
- Prevented the first streaming batch from rendering without configuration
- Kept detail and scanner modules below the project size guideline

## [0.2.0] - 2026-06-21

### Changed
- **Ported from Go to Python** (Textual + Typer + uv)
- Config format changed from JSON to YAML with pydantic validation
- CLI now uses Typer with subcommands: `delta tui`, `delta scan`, `delta config`
- TUI rebuilt with Textual DataTable (fixes alignment, scrolling, footer jumping)
- Config now supports column customization and stale threshold settings

### Added
- `delta config show` — display current configuration
- `delta config add <path>` — add a scan folder from CLI
- `delta config path` — show config file location
- `delta config init` — create a default config file
- `delta version` — show version
- `delta scan --detail` — scan with git details (branch, health, remote)
- YAML config with columns and stale sections
- Mouse/trackpad scroll support (built-in via Textual)
- Resizable columns (Textual DataTable)
- Fixed footer via CSS dock layout
- Duplicate repo name disambiguation with parent folder

### Removed
- Go implementation (main.go, internal/, go.mod, go.sum)
- JSON config format (replaced by YAML)
- Manual scroll range calculation (Textual handles natively)
- Manual column padding (Textual DataTable handles natively)

### Fixed
- Selected row no longer shifts alignment (Textual manages row rendering)
- Footer stays fixed at bottom (CSS dock layout)
- No more index out of range panic (Textual handles scrolling)
- Filter mode properly exits on Enter/Esc
- Ctrl/CapsLock no longer adds junk characters in filter mode

## [0.1.0] - 2026-06-20

### Added
- Project scaffold with Go module structure
- JSON config reader/writer for scan folders and settings
- Recursive folder scanner (finds `.git` directories at any depth)
- Non-git code folder detection
- Interactive folder-add prompt (handles quoted paths)
- `VERSION.txt`, `README.md`, `LICENSE` (MIT), `.gitignore`
- `CHANGELOG.md` and `ROADMAP.md` for tracking

[Unreleased]: https://codeberg.org/mavenrank/delta/compare/v0.3.0...HEAD
[0.3.0]: https://codeberg.org/mavenrank/delta/releases/tag/v0.3.0
[0.2.0]: https://codeberg.org/mavenrank/delta/releases/tag/v0.2.0
[0.1.0]: https://codeberg.org/mavenrank/delta/releases/tag/v0.1.0
