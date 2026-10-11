from __future__ import annotations

from delta.catalogue.models import Category, Project


def policy_text(project: Project | None) -> str:
    category = project.category if project else Category.UNCLASSIFIED
    if category in {Category.SENSITIVE, Category.LOCAL, Category.UNCLASSIFIED}:
        return f"Local inspection only â€” {category.value}"
    if category == Category.REFERENCE:
        return "Source library â€” fetch and clean fast-forward updates"
    return "Owned work â€” fetch; publication needs an explicit reviewed target"


def project_text(project: Project | None) -> str:
    if not project:
        return "Unclassified. Press m to assign a category and save this project."
    lines = [
        f"Category: {project.category.value}   Stage: {project.publication.value}",
        f"Update-all: {project.update.value}",
        f"Tags: {', '.join(project.tags) or 'none'}",
    ]
    if project.upstream:
        lines.append(f"Upstream: {project.upstream}")
    if project.branch:
        lines.append(f"Source branch: {project.branch}")
    if project.pin:
        lines.append(f"Pinned version: {project.pin}")
    if project.notes:
        lines.extend(["", project.notes])
    if project.category == Category.ADOPTED:
        lines.extend(["", "Publication review:"])
        lines.extend(f"[{'x' if done else ' '}] {item}" for item, done in project.review.items())
    if project.targets:
        lines.extend(["", "Publication destinations:"])
        lines.extend(f"{t.name}: {t.account} / {t.remote} / {t.url}" for t in project.targets)
    return "\n".join(lines)
