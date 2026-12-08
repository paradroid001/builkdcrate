from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi import Request
from fastapi.templating import Jinja2Templates

from .projects import get_output_listing, get_project_snapshot
from .tooling import get_tool_snapshot


router = APIRouter(prefix="/dashboard", tags=["dashboard"])
templates = Jinja2Templates(directory=Path(__file__).with_name("templates"))


@router.get("/")
@router.get("/tools", include_in_schema=False)
def read_dashboard(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "snapshot": get_tool_snapshot(),
            "projects": get_project_snapshot(),
        },
    )


@router.get("/projects/{name}/outputs")
def read_project_outputs(request: Request, name: str, path: str = ""):
    listing = get_output_listing(name, path)
    if listing is None:
        listing = get_output_listing(name)
        if listing is None:
            return templates.TemplateResponse(
                request=request,
                name="output_browser.html",
                context={"project": name, "path": "", "entries": []},
            )
    return templates.TemplateResponse(
        request=request,
        name="output_browser.html",
        context={
            "project": name,
            "path": listing.path,
            "entries": listing.entries,
        },
    )


@router.get("/projects/{name}")
def read_project(request: Request, name: str):
    project = next(
        (
            item
            for item in get_project_snapshot().projects
            if item.name == name
        ),
        None,
    )
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return templates.TemplateResponse(
        request=request,
        name="project.html",
        context={"project": project},
    )
