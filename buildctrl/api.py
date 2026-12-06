from fastapi import APIRouter

from .tooling import ToolSnapshot, get_tool_snapshot


router = APIRouter(prefix="/api", tags=["api"])


@router.get("/", response_model=ToolSnapshot)
@router.get("/tools", response_model=ToolSnapshot, include_in_schema=False)
def read_tools() -> ToolSnapshot:
    return get_tool_snapshot()
