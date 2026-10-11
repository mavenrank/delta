from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote, urlsplit


def _component(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", unquote(value)).strip(" .") or "repository"
    if value.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *[f"COM{i}" for i in range(1, 10)], *[f"LPT{i}" for i in range(1, 10)]}:
        value = "_" + value
    return value


def source_path(root: str, upstream: str, name: str) -> Path:
    parsed = urlsplit(upstream)
    if "://" in upstream:
        host, path = parsed.hostname or "local", parsed.path
    elif "@" in upstream and ":" in upstream:
        host, path = upstream.split(":", 1)
        host = host.rsplit("@", 1)[-1]
    else:
        host, path = "local", upstream.replace("\\", "/")
    parts = [_component(p) for p in path.strip("/").split("/") if p]
    if parts:
        parts[-1] = parts[-1].removesuffix(".git") or _component(name)
    if len(parts) < 2:
        parts = ["collection", *(parts or [_component(name)])]
    return Path(root).expanduser().absolute().joinpath(_component(host), *parts)
