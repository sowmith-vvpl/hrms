"""
HRMS Backend - Main FastAPI Application Entry Point
Handles Organization Hierarchy & System Administration with JWT Authentication.

Also serves the built React SPA (`frontend/dist`) on the same origin whenever
present, eliminating cross-origin requests in single-server / Docker / LAN
deployments while keeping full CORS support for split-domain deployments.
"""

from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.gzip import GZipMiddleware

from app.api.routes import (
    annual_appraisals, assets, attendance, audit, auth, certificates, dashboard, departments, employees, exits,
    letters, lifecycle, org_hierarchy, permissions, permissions_v2, probation, recruitment, reports, teams,
)
from app.core.audit_middleware import AuditMiddleware
from app.core.config import settings
from app.core.database import Base, engine
from app.core.network_guard import NetworkAndCorsMiddleware
from app.core.security_headers import SecurityHeadersMiddleware
from app.services import audit_service
from app.services.async_task_service import AsyncTaskService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

FRONTEND_DIST_DIR = (Path(__file__).resolve().parents[1] / "frontend" / "dist").resolve()


def _warm_heavy_resources() -> None:
    """Prime S3 client, org faces, letter fonts and letterhead so the first real request is not the slow one."""
    try:
        from app.services import storage_service as storage
        if storage.s3_configured():
            storage._s3_client()
            logger.info("S3 client ready")
        from app.core.database import SessionLocal
        from app.models.employee import Employee

        db = SessionLocal()
        try:
            keys = [
                row.image_url
                for row in db.query(Employee.image_url)
                .filter(Employee.is_active.is_(True), Employee.image_url.isnot(None))
                .all()
            ]
            warmed = storage.warm_photo_keys(keys)
            logger.info(f"Org photo cache ready ({warmed} faces)")
        finally:
            db.close()
    except Exception as exc:
        logger.warning(f"S3 / org-photo warmup skipped: {type(exc).__name__}")
    try:
        from app.letters import fonts as letter_fonts
        from app.letters import renderer as letter_renderer
        letter_fonts.resolve_fonts()
        letter_fonts.resolve_family("Calibri")
        print_bg = letter_renderer.ASSET_DIR / "letterhead_print.jpg"
        if print_bg.is_file():
            letter_renderer._image(str(print_bg))
        elif (letter_renderer.ASSET_DIR / "letterhead.png").is_file():
            letter_renderer._image(str(letter_renderer.ASSET_DIR / "letterhead.png"))
        logger.info("Letter fonts and letterhead ready")
    except Exception as exc:
        logger.warning(f"Letter warmup skipped: {type(exc).__name__}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown events."""
    logger.info("HRMS Backend starting up...")
    
    # NOTE: Database initialization is now LAZY (happens on first request)
    # This prevents import-time crashes in serverless environments
    # See startup_middleware below
    
    # Start background services
    AsyncTaskService.start()
    logger.info("Async task service started")

    audit_service.start_session_sweeper()
    logger.info("Audit session sweeper started")

    import threading
    threading.Thread(target=_warm_heavy_resources, name="hrms-warmup", daemon=True).start()

    yield

    logger.info("HRMS Backend shutting down...")
    audit_service.stop_session_sweeper()
    AsyncTaskService.stop()
    logger.info("Async task service stopped")


app = FastAPI(
    title="HRMS Backend API",
    description="Human Resource Management System - Backend API",
    version="1.0.0",
    docs_url="/api/docs" if settings.ENABLE_DOCS else None,
    redoc_url="/api/redoc" if settings.ENABLE_DOCS else None,
    openapi_url="/api/openapi.json" if settings.ENABLE_DOCS else None,
    lifespan=lifespan,
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Never leak internal tracebacks or database errors to clients."""
    logger.error(f"Unhandled error on {request.method} {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


# Ensure database is initialized on first request (for serverless)
# This runs BEFORE every route handler, but initialize_database() is idempotent
# and only runs once due to _initialized flag, so it's cheap on subsequent requests
_db_initialized = False

@app.middleware("http")
async def startup_middleware(request: Request, call_next):
    """Ensure database is initialized on first request (for serverless environments)."""
    global _db_initialized
    
    if not _db_initialized:
        try:
            from app.core.startup import initialize_database
            # Idempotent: only runs once due to _initialized flag in startup.py
            initialize_database()
            _db_initialized = True
            logger.info("Database initialization complete (lazy init on first request)")
        except Exception as exc:
            logger.error(f"Database initialization failed on first request: {exc}", exc_info=True)
            # Don't crash - let the request handler deal with it
            # Return 503 if it's a critical DB error
            if "database" in str(exc).lower() or "connection" in str(exc).lower():
                return JSONResponse(
                    status_code=503,
                    content={
                        "status": "error",
                        "detail": "Database initialization failed",
                        "error": str(exc)[:200],  # Limit error message length
                    }
                )
    
    response = await call_next(request)
    return response


# Innermost -> outermost middleware order:
# NetworkAndCorsMiddleware is added LAST so it runs FIRST on every request and
# wraps every response (including 4xx / 429 / 500) with CORS headers.
app.add_middleware(AuditMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(NetworkAndCorsMiddleware)


@app.get("/api/health", tags=["Health"])
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


# API Routes (registered before SPA fallback so /api/* always routes to the API)
app.include_router(auth.router, tags=["Authentication"])
app.include_router(permissions.router, tags=["Permissions - v1 (Legacy)"])
app.include_router(permissions_v2.router, tags=["Permissions - v2 (Optimized)"])
app.include_router(org_hierarchy.router, prefix="/api/org-hierarchy", tags=["Organization Hierarchy"])
app.include_router(teams.router, prefix="/api/admin", tags=["Team Management"])
app.include_router(departments.router, prefix="/api/admin", tags=["Department Management"])
app.include_router(audit.router, prefix="/api/admin", tags=["Audit Logs"])
app.include_router(recruitment.router, prefix="/api", tags=["Recruitment & Walk-Ins"])
app.include_router(reports.router, prefix="/api", tags=["Daily HR Reports"])
app.include_router(employees.router, prefix="/api", tags=["Employee Directory"])
app.include_router(letters.router, prefix="/api", tags=["Letters"])
app.include_router(certificates.router, prefix="/api", tags=["Certificates"])
app.include_router(assets.router, prefix="/api", tags=["Assets"])
app.include_router(exits.router, prefix="/api", tags=["Resignations & Exit Interviews"])
app.include_router(dashboard.router, prefix="/api", tags=["Executive Dashboard"])
app.include_router(annual_appraisals.router, prefix="/api", tags=["Annual Appraisal"])
app.include_router(probation.router, prefix="/api", tags=["Probation & Onboarding"])
app.include_router(lifecycle.router, prefix="/api", tags=["Employee lifecycle"])
app.include_router(attendance.router, prefix="/api", tags=["Attendance"])


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa_or_root(full_path: str):
    """
    Serve built frontend assets (`frontend/dist`) on the same origin when available;
    otherwise return a lightweight JSON status at `/` and 404 elsewhere.
    """
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found")

    index_file = FRONTEND_DIST_DIR / "index.html"
    if not index_file.is_file():
        if not full_path:
            return {"status": "running", "service": "HRMS Backend API"}
        raise HTTPException(status_code=404, detail="Not found")

    if full_path:
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        # Prevent path traversal outside frontend/dist
        try:
            candidate.relative_to(FRONTEND_DIST_DIR)
        except ValueError:
            raise HTTPException(status_code=404, detail="Not found")
        if candidate.is_file():
            return FileResponse(candidate)

    return FileResponse(index_file)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        log_level="info",
    )
