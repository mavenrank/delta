from __future__ import annotations

from typing import Optional

from delta import __version__


def render_header() -> str:
    return f" delta  â€”  project catalogue v{__version__}"


def render_footer(repo_count: int, total_count: int, scan_time: float,
                  error: Optional[str], filtering: bool, filter_text: str,
                  adding: bool, add_text: str, sort_mode: str = "name",
                  category: str = "all") -> str:
    stats = f"{repo_count}/{total_count} repos  sort:{sort_mode}  category:{category}"
    if scan_time:
        stats += f"  scan:{scan_time:.2f}s"
    if error:
        stats += f"  error:{error}"
    keys = "j/k navigate  Enter details  s sort  g category  r refresh"
    keys2 = "/ search  a folder  m settings  c catalogue  q quit"
    lines = [stats, keys, keys2]
    if filtering:
        lines.append(f"Search: {filter_text}  (Enter to apply, Esc to clear)")
    if adding:
        lines.append(f"Folder: {add_text}  (Enter to save, Esc to cancel)")
    return "\n".join(lines)


def render_scanning() -> str:
    return "Scanning local folders..."
