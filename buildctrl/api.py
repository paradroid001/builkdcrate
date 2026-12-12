from fastapi import APIRouter, HTTPException, Query, status

from .projects import (
    BuildJob,
    BuildHistory,
    BuildLog,
    BuildRequest,
    CreateProjectRequest,
    DirectoryListing,
    OutputListing,
    ProjectBuildOptions,
    ProjectStatus,
    ProjectSnapshot,
    UpdateProjectSourceRequest,
    create_project,
    get_directory_listing,
    get_build_log,
    get_output_listing,
    get_project_build_options,
    get_project_build_history,
    get_project_snapshot,
    remove_project,
    start_project_build,
    update_project_source,
)
from .tooling import ToolSnapshot, get_tool_snapshot


router = APIRouter(prefix="/api", tags=["api"])


@router.get("/", response_model=ToolSnapshot)
@router.get("/tools", response_model=ToolSnapshot, include_in_schema=False)
def read_tools() -> ToolSnapshot:
    return get_tool_snapshot()


@router.get("/projects", response_model=ProjectSnapshot)
def read_projects() -> ProjectSnapshot:
    return get_project_snapshot()


@router.get("/directories", response_model=DirectoryListing)
def read_directories(path: str = "/") -> DirectoryListing:
    try:
        return get_directory_listing(path)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/projects",
    response_model=ProjectStatus,
    status_code=status.HTTP_201_CREATED,
)
def add_project(request: CreateProjectRequest) -> ProjectStatus:
    try:
        return create_project(
            name=request.name,
            source_directory=request.source_directory,
        )
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/projects/{name}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(name: str) -> None:
    try:
        remove_project(name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/projects/{name}/source", response_model=ProjectStatus)
def change_project_source(
    name: str,
    request: UpdateProjectSourceRequest,
) -> ProjectStatus:
    try:
        return update_project_source(name, request.source_directory)
    except FileNotFoundError as exc:
        status_code = 404 if str(exc).startswith("Project ") else 400
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/projects/{name}/build",
    response_model=BuildJob,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_project_build(name: str, request: BuildRequest) -> BuildJob:
    options = get_project_build_options(name, request.kit, request.variant)
    if options is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if request.kit not in options.kits:
        raise HTTPException(status_code=400, detail="Requested kit is not available")
    if request.variant not in options.variants:
        raise HTTPException(status_code=400, detail="Requested variant is not available")
    if request.target not in options.targets:
        raise HTTPException(status_code=400, detail="Requested target is not available")
    job = start_project_build(
        name,
        request.kit,
        request.variant,
        request.target,
        request.run_tests,
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return job


@router.get("/logs/{build_id}", response_model=BuildLog)
@router.get("/builds/{build_id}/log", response_model=BuildLog, include_in_schema=False)
def read_build_log(
    build_id: str,
    offset: int = Query(default=0, ge=0),
) -> BuildLog:
    log = get_build_log(build_id, offset)
    if log is None:
        raise HTTPException(status_code=404, detail="Build job not found")
    return log


@router.get("/projects/{name}/options", response_model=ProjectBuildOptions)
def read_project_build_options(
    name: str,
    kit: str | None = None,
    variant: str | None = None,
) -> ProjectBuildOptions:
    options = get_project_build_options(name, kit, variant)
    if options is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return options


@router.get("/projects/{name}/history", response_model=BuildHistory)
def read_project_build_history(name: str) -> BuildHistory:
    history = get_project_build_history(name)
    if history is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return history


@router.get("/projects/{name}/outputs", response_model=OutputListing)
def read_project_outputs(name: str, path: str = "") -> OutputListing:
    listing = get_output_listing(name, path)
    if listing is None:
        raise HTTPException(status_code=404, detail="Output directory not found")
    return listing
