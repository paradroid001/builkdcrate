from pathlib import Path

from fastapi import APIRouter
from fastapi import Request
from fastapi.templating import Jinja2Templates

from .tooling import get_tool_snapshot


router = APIRouter(prefix="/dashboard", tags=["dashboard"])
templates = Jinja2Templates(directory=Path(__file__).with_name("templates"))


@router.get("/")
@router.get("/tools", include_in_schema=False)
def read_dashboard(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"snapshot": get_tool_snapshot()},
    )
