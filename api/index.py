"""
Vercel Serverless Function - FastAPI Entrypoint
Imports and exports the FastAPI app from backend/main.py
This allows Vercel to route /api/* requests to FastAPI

Wraps ALL initialization in try/except to ensure app always exports
a valid FastAPI instance, never crashing at import time.
"""

import sys
import logging
import traceback
from pathlib import Path
from typing import Optional

# Configure logging for debugging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Global error storage
_startup_error: Optional[str] = None
_startup_error_traceback: Optional[str] = None

# Add backend to Python path so imports work
backend_path = Path(__file__).parent.parent / "backend"
logger.info(f"[api/index.py] Adding to sys.path: {backend_path}")
sys.path.insert(0, str(backend_path))

# Log Python path for debugging
logger.info(f"[api/index.py] sys.path[0:2]: {sys.path[0:2]}")

# Create a minimal FastAPI app FIRST (before any backend imports)
# This ensures we always have a valid app instance for Vercel's Python runtime
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

app = FastAPI(
    title="HRMS Backend API",
    description="Human Resource Management System - Backend API",
    version="1.0.0",
)


# ASGI middleware to handle path prefix mismatch on Vercel
# Vercel rewrites /api/(.*) to /api/index.py, stripping /api from the path
# So we need to prepend /api back if it's missing but the route expects it
class PathPrefixMiddleware:
    """
    Middleware to prepend /api prefix to incoming requests if missing.
    This handles Vercel's path rewriting which strips /api before routing to api/index.py.
    """
    def __init__(self, app: ASGIApp):
        self.app = app
    
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            path = scope["path"]
            # If path doesn't start with /api and it's not a health/ping endpoint, prepend /api
            # Exception: /api/ping, /, /index.html, etc. should not be duplicated
            if not path.startswith("/api") and path not in ["/", "/ping", "/index.html"]:
                # Prepend /api to the path
                scope["path"] = f"/api{path}"
                logger.debug(f"[PathPrefixMiddleware] Rewritten path: {path} → {scope['path']}")
        
        await self.app(scope, receive, send)


# Add the path prefix middleware to the app
app.add_middleware(PathPrefixMiddleware)

# Add a minimal /api/ping endpoint that requires NO backend imports
# This allows us to test if Vercel's Python worker boots cleanly
@app.get("/api/ping")
async def ping():
    """Minimal health check - does not touch backend."""
    return {"ok": True, "service": "HRMS Backend"}


@app.get("/")
async def root():
    """Root endpoint."""
    return {"status": "running", "service": "HRMS Backend API"}


# CRITICAL: Wrap backend import and startup in try/except
# If ANY error occurs, app still has /api/ping and diagnostic endpoints
try:
    logger.info("[api/index.py] Starting backend import chain...")
    
    # Import the FastAPI app from backend/main.py
    logger.info("[api/index.py] Importing FastAPI app from main.py...")
    from main import app as backend_app
    
    logger.info("[api/index.py] ✓ Backend FastAPI app imported successfully")
    
    # Merge backend app routes into our app
    # (In Vercel, we keep the top-level app and merge routes)
    for route in backend_app.routes:
        app.routes.append(route)
    
    # Also merge middleware
    app.middleware_stack = backend_app.middleware_stack or app.middleware_stack
    
    # Copy lifespan if backend defined one
    if hasattr(backend_app, 'router') and hasattr(backend_app.router, 'lifespan'):
        app.router.lifespan = backend_app.router.lifespan
    
    logger.info("[api/index.py] ✓ Backend routes merged successfully")
    logger.info("[api/index.py] ✓ Vercel serverless function initialized")
    
except Exception as exc:
    # Capture error details for diagnostic endpoints
    _startup_error = str(exc)
    _startup_error_traceback = traceback.format_exc()
    
    logger.error(f"[api/index.py] ✗ CRITICAL: Failed to import backend app", exc_info=True)
    logger.error(f"[api/index.py] Error message: {_startup_error}")
    logger.error(f"[api/index.py] Full traceback:\n{_startup_error_traceback}")
    
    # app is already defined above with /api/ping endpoint
    # Just add diagnostic endpoints for this error case
    
    @app.get("/api/debug/startup")
    async def debug_startup():
        """Debug endpoint showing detailed startup error."""
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "message": "Backend FastAPI failed to initialize",
                "error_type": type(exc).__name__,
                "error_message": _startup_error,
                "traceback": _startup_error_traceback,
            }
        )
    
    @app.get("/api/health")
    async def health_check():
        """Health check returning error status."""
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "service": "unavailable",
                "detail": f"Backend startup failed: {_startup_error}",
            }
        )

# If backend import succeeded, the backend app already has these endpoints
# If it failed, we just defined them above as fallback
# Either way, Vercel's Python runtime will serve the app without crashing

# Export the app (always valid, either merged backend or minimal fallback)
__all__ = ["app"]
