"""FastAPI application entrypoint.

Concurrency note: route handlers are synchronous by design. FastAPI runs `def`
handlers in a worker thread pool, so a slow LLM call blocks one worker rather
than the event loop, and SQLAlchemy's synchronous session stays correct. This
keeps the data layer simple while remaining responsive under concurrent use.
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from .ai.llm import get_llm
from .api import assessments, assistant, auth, jobs, learners, meta, onboarding
from .config import configure_logging, get_settings
from .engine.skill_graph import reset_skill_graph
from .seed.seed import ensure_seeded

configure_logging()
logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    counts = ensure_seeded()
    reset_skill_graph()

    llm = get_llm()
    if llm.available:
        # One tiny round-trip at startup, so the UI never claims "AI-assisted"
        # while a bad key or a mistyped model id silently fails every call.
        ok, error = await run_in_threadpool(llm.verify)
        if ok:
            logger.info("AI layer verified: %s (%s)", llm.provider_label, llm.model)
        else:
            logger.warning(
                "AI layer configured but not working (%s) - falling back to the "
                "deterministic engine. Run `python -m app.ai.check` to diagnose.",
                error,
            )

    status = llm.status()
    logger.info(
        "%s v%s ready | catalog=%s | ai=%s",
        settings.app_name,
        settings.app_version,
        counts,
        status["mode"],
    )
    yield
    llm.close()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Personalised learning path recommender. Deterministic skill graph, gap "
        "analysis, recommendation and planning engines, with an LLM layer for "
        "natural-language understanding and explanation."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def timing_middleware(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Response-Time-ms"] = f"{elapsed_ms:.0f}"
    if elapsed_ms > 2000:
        logger.warning("Slow request: %s %s took %.0fms", request.method, request.url.path, elapsed_ms)
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    logger.info("Validation error on %s: %s", request.url.path, exc.errors())
    return JSONResponse(
        status_code=422,
        content={"detail": "The request body was not valid", "errors": exc.errors()[:5]},
    )


@app.exception_handler(SQLAlchemyError)
async def database_handler(request: Request, exc: SQLAlchemyError):
    logger.exception("Database error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "A database error occurred"})


@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on our side"})


app.include_router(meta.router)
app.include_router(auth.router)
app.include_router(onboarding.router)
app.include_router(learners.router)
app.include_router(assessments.router)
app.include_router(assistant.router)
app.include_router(jobs.router)


from pathlib import Path
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

# Check for production frontend build (e.g. in Docker container or built repo)
FRONTEND_DIRS = [
    Path(__file__).resolve().parent.parent / "dist",                       # backend/dist (container)
    Path(__file__).resolve().parent.parent.parent / "frontend" / "dist",  # frontend/dist (monorepo)
    Path("/app/dist"),                                                    # container root fallback
]
FRONTEND_DIR: Path | None = next(
    (d for d in FRONTEND_DIRS if d.is_dir() and (d / "index.html").is_file()), None
)

if FRONTEND_DIR is not None:
    assets_dir = FRONTEND_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path:
            file_path = FRONTEND_DIR / full_path
            if file_path.is_file() and not full_path.startswith("api/"):
                return FileResponse(file_path)
        return FileResponse(FRONTEND_DIR / "index.html")
else:
    @app.get("/", include_in_schema=False)
    def root():
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/api/health",
        }
