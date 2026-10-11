from __future__ import annotations

import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator

from delta.application.projects import portable_yaml
from delta.catalogue.models import (
    REVIEW_ITEMS,
    BranchNote,
    Category,
    Publication,
    PublishTarget,
    UpdateMode,
)
from delta.web.service import Service


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddProject(Input):
    name: str = Field(min_length=1, max_length=200)
    category: Category = Category.UNCLASSIFIED
    upstream: str = Field(default="", max_length=2000)
    path: str = Field(default="", max_length=2000)
    machine: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=10000)
    tags: list[str] = Field(default_factory=list, max_length=30)


class Location(Input):
    path: str = Field(min_length=1, max_length=2000)
    machine: str = Field(default="", max_length=200)


class SourceRoot(Input):
    path: str = Field(min_length=1, max_length=2000)


class EditProject(Input):
    revision: str
    category: Category
    declassify: bool = False
    name: str = Field(min_length=1, max_length=200)
    upstream: str = ""
    upstream_remote: str = "origin"
    branch: str = ""
    pin: str = ""
    update: UpdateMode = UpdateMode.MANUAL
    publication: Publication = Publication.LOCAL
    tags: list[str] = Field(default_factory=list)
    notes: str = ""
    targets: list[PublishTarget] = Field(default_factory=list)
    review: dict[str, bool] = Field(
        default_factory=lambda: dict.fromkeys(REVIEW_ITEMS, False)
    )


class Folder(Input):
    path: str = Field(min_length=1, max_length=2000)
    label: str = Field(default="", max_length=200)
    privacy: Literal["standard", "local", "sensitive"] | None = None
    exclude_export: bool | None = None
    review_relax: bool = False


class Job(Input):
    action: Literal["refresh", "index", "fetch", "update", "check-remote", "clone"]
    project_id: str = ""
    path: str = ""
    remote: str = ""

    @model_validator(mode="after")
    def supported_options(self):
        if self.action == "index" and (self.project_id or self.path or self.remote):
            raise ValueError("index does not accept a project, checkout or remote")
        if self.action == "refresh":
            if self.remote:
                raise ValueError("refresh is local and does not accept a remote")
            if self.path and not self.project_id:
                raise ValueError("select a project for checkout refresh")
        elif self.action != "index":
            if not self.project_id:
                raise ValueError("select a project")
            if self.remote and self.action != "check-remote":
                raise ValueError(
                    "remote selection is only supported for check-remote; fetch/update use the saved upstream"
                )
        return self


class QueueSettings(Input):
    paused: bool | None = None
    host_delay: float | None = Field(default=None, ge=0, le=300)


class Note(Input):
    path: str
    name: str
    lifecycle: Literal["not-set", "active", "deprecated"]
    note: str = Field(default="", max_length=4000)


class HostMapping(Input):
    host: str = Field(min_length=1, max_length=200)
    base_url: str = Field(min_length=1, max_length=2000)


def create_app(
    config_path="", catalogue_override="", state_dir="", port=8877, dev_origin=""
):
    service = Service(config_path, catalogue_override, state_dir)
    token = secrets.token_urlsafe(32)
    origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    if dev_origin:
        origins.add(dev_origin)
    hosts = {urlsplit(o).netloc for o in origins}

    @asynccontextmanager
    async def lifespan(app):
        yield
        service.close()

    app = FastAPI(
        title="Delta local API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.service = service

    @app.middleware("http")
    async def local_session(request: Request, call_next):
        if request.headers.get("host") not in hosts:
            return JSONResponse({"detail": "unapproved host"}, 403)
        origin = request.headers.get("origin")
        if origin and origin not in origins:
            return JSONResponse({"detail": "unapproved origin"}, 403)
        if (
            request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}
            and origin not in origins
        ):
            return JSONResponse({"detail": "cross-site access denied"}, 403)
        if (
            request.headers.get("content-length", "0").isdigit()
            and int(request.headers.get("content-length", "0")) > 1048576
        ):
            return JSONResponse({"detail": "request too large"}, 413)
        if request.url.path.startswith("/api/") and request.url.path != "/api/session":
            if not secrets.compare_digest(
                request.headers.get("x-delta-session", ""), token
            ):
                return JSONResponse({"detail": "local session required"}, 403)
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            }
        )
        return response

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(OSError)
    async def filesystem_error(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.get("/api/session")
    def session():
        return {"token": token}

    @app.get("/api/projects")
    def projects():
        return service.listing()

    @app.post("/api/projects")
    def add(data: AddProject):
        return service.add_project(data)

    @app.put("/api/projects/{project_id}")
    def edit(project_id: str, data: EditProject):
        return service.edit_project(project_id, data)

    @app.get("/api/projects/{project_id}")
    def detail(project_id: str, path: str = "", remote: str = ""):
        return service.detail(project_id, path, remote)

    @app.put("/api/projects/{project_id}/branch")
    def branch(project_id: str, data: Note):
        return service.branch_note(
            project_id,
            data.path,
            data.name,
            BranchNote(lifecycle=data.lifecycle, note=data.note),
        )

    @app.post("/api/projects/{project_id}/locations")
    def location(project_id: str, data: Location):
        return service.add_location(project_id, data)

    @app.get("/api/source-root")
    def get_source_root():
        return {"source_root": service.context()[0].source_root}

    @app.put("/api/source-root")
    def source_root(data: SourceRoot):
        return service.source_root(data.path)

    @app.get("/api/projects/{project_id}/file")
    def file(project_id: str, relative: str, path: str = ""):
        return {"content": service.file(project_id, path, relative)}

    @app.post("/api/folders")
    def add_folder(data: Folder):
        return service.add_folder(data)

    @app.put("/api/folders/{rule_id}")
    def edit_folder(rule_id: str, data: Folder):
        return service.add_folder(data, rule_id)

    @app.post("/api/preview")
    def preview(data: Job):
        return service.preview(data)

    @app.get("/api/jobs")
    def jobs():
        return dict(jobs=service.state.jobs(), settings=service.queue.settings())

    @app.post("/api/jobs")
    def submit(data: Job):
        return service.submit(data)

    @app.delete("/api/jobs/{job_id}")
    def cancel(job_id: str):
        service.queue.cancel(job_id)
        return {"state": "cancelled"}

    @app.put("/api/queue")
    def queue_settings(data: QueueSettings):
        return service.queue.settings(data.paused, data.host_delay)

    @app.get("/api/export", response_class=PlainTextResponse)
    def export():
        return portable_yaml(service.application_context())

    @app.get("/api/host-mappings")
    def host_mappings():
        return service.state.get("host_mappings", {})

    @app.put("/api/host-mappings")
    def mapping(data: HostMapping):
        parsed = urlsplit(data.base_url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "use an HTTP(S) web base without credentials/query/fragment"
            )
        mappings = service.state.get("host_mappings", {})
        mappings[data.host] = data.base_url.rstrip("/")
        service.state.set("host_mappings", mappings)
        return mappings

    @app.get("/api/setup-prompt", response_class=PlainTextResponse)
    def setup_prompt():
        return (Path(__file__).parent / "setup-prompt.md").read_text(encoding="utf-8")

    assets = Path(__file__).parent / "static"
    if (assets / "assets").exists():
        app.mount("/assets", StaticFiles(directory=assets / "assets"), name="assets")

    @app.get("/")
    @app.get("/projects")
    @app.get("/sources")
    @app.get("/review")
    @app.get("/local")
    @app.get("/jobs")
    @app.get("/folders")
    @app.get("/docs")
    @app.get("/settings")
    def index():
        if not (assets / "index.html").exists():
            return PlainTextResponse(
                "Frontend not built. In web/: bun install --frozen-lockfile; bun run build",
                status_code=503,
            )
        return FileResponse(assets / "index.html")

    return app
