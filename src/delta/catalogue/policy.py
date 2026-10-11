from __future__ import annotations

from delta.catalogue.models import Category, Kind, Project, Publication


def require(project: Project, operation: str) -> None:
    if project.category in {Category.SENSITIVE, Category.LOCAL, Category.UNCLASSIFIED}:
        raise ValueError(f"{project.category.value} projects permit local inspection only")
    if operation in {"clone", "update"} and project.kind != Kind.REFERENCE:
        raise ValueError(f"{operation} is limited to source-library reference projects")
    if operation == "publish":
        if project.kind not in {Kind.OWNED, Kind.ADOPTED}:
            raise ValueError("reference projects cannot be published as owned projects")
        if project.publication not in {Publication.READY, Publication.PUBLISHED}:
            raise ValueError("mark the project ready after review before preparing publication")
        if project.kind == Kind.ADOPTED and not all(project.review.values()):
            raise ValueError("adopted-project review is incomplete")
