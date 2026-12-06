from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from .api import router as api_router
from .dashboard import router as dashboard_router

app = FastAPI(title="Buildcrate", version="0.1.0")
app.include_router(api_router)
app.include_router(dashboard_router)


@app.get("/", include_in_schema=False)
def read_root() -> RedirectResponse:
    return RedirectResponse(url="/dashboard/")