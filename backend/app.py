"""FastAPI app bootstrap, middleware setup, and frontend asset serving."""

from __future__ import annotations
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from psycopg import Error as PsycopgError

from backend.core.config import cors_origins
from backend.core.database import get_pool, initialize, open_pool, set_pool
from backend.routers import (
    auth,
    events,
    locations,
    products,
    reports,
    requests,
    stock,
    users,
)

logger = logging.getLogger(__name__)


# The FastAPI lifespan hook opens a database pool for the process and clears it on shutdown.
@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    pool = open_pool()
    try:
        initialize(pool)
        set_pool(pool)
        yield
    finally:
        set_pool(None)
        pool.close()


app = FastAPI(title="Stockroom API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH"],
    allow_headers=["Content-Type", "X-Setup-Token"],
)
FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="frontend-assets")


@app.get("/api/health")
def health() -> dict[str, str]:
    try:
        with get_pool().connection() as connection:
            connection.execute("SELECT 1")
    except PsycopgError as error:
        logger.exception("Database readiness check failed")
        raise HTTPException(status_code=503, detail="Database unavailable") from error
    return {"status": "ok"}


@app.get("/")
def frontend():
    index_file = FRONTEND_DIST / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=404, detail="Build the React frontend with npm run build")
    return FileResponse(index_file)


app.include_router(auth.router)
app.include_router(events.router)
app.include_router(products.router)
app.include_router(locations.router)
app.include_router(stock.router)
app.include_router(requests.router)
app.include_router(users.router)
app.include_router(reports.router)
