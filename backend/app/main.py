"""FastAPI application and usage dataset lifecycle."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.routes import router
from .services.analytics import AnalyticsResult, calculate_analytics
from .services.data_cleaner import CleanedUsageData, clean_usage_data
from .services.data_loader import load_usage_data


DEFAULT_DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "service-usage.json"
FRONTEND_PATH = Path(__file__).resolve().parents[2] / "frontend"


def create_app(dataset_path: str | Path = DEFAULT_DATA_PATH) -> FastAPI:
    """Create an app; allowing a path override keeps lifecycle tests isolated."""

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        try:
            raw_records = load_usage_data(dataset_path)
        except FileNotFoundError:
            application.state.source_available = False
            application.state.cleaned_data = clean_usage_data([])
            application.state.analytics = None
        else:
            cleaned: CleanedUsageData = clean_usage_data(raw_records)
            analytics: AnalyticsResult = calculate_analytics(cleaned)
            application.state.source_available = True
            application.state.cleaned_data = cleaned
            application.state.analytics = analytics
        yield

    application = FastAPI(title="Service Usage API", lifespan=lifespan)
    application.include_router(router)
    application.mount("/static", StaticFiles(directory=FRONTEND_PATH), name="static")

    @application.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(FRONTEND_PATH / "index.html", media_type="text/html")

    return application


app = create_app()
