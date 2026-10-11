from __future__ import annotations

from typing import Optional

from delta import __version__


def render_header() -> str:
    return f" delta  -  repo manager v{__version__}"


def render_footer(
    repo_count: int,
    total_count: int,
    scan_time: float,
    error: Optional[str],
    filtering: bool,
    filter_text: str,
    adding: bool,
    add_text: str,
) -> str:
    parts = [f"{repo_count} repos"]
    if filter_text and not filtering:
        parts.append(f"filtered from {total_count}")
    if scan_time > 0:
        parts.append(f"scan: {scan_time:.3f}s")
    if error:
        parts.append(f"error: {error}")

    stats = "  -  ".join(parts)
    # Escape brackets so Rich doesn't parse them as markup
    keys = "  up/down/j/k navigate  r refresh  / filter  a add folder  q quit"

    result = f"  {stats}\n{keys}"

    if filtering:
        result += f"\n  / {filter_text}  (Enter to apply, Esc to cancel)"
    if adding:
        result += f"\n  add folder: {add_text}  (Enter to save, Esc to cancel)"

    return result


def render_scanning() -> str:
    return "  Scanning folders..."
