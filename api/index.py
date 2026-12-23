"""
Vercel Serverless Handler for FastAPI + Backend
Handles path rewriting and provides comprehensive error diagnostics.
"""

import sys
import logging
import traceback
from pathlib import Path
from typing import Optional

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global error storage for diagnostics
_startup_error: Optional[str] = None
_startup_error_traceback: Optional[str] = None

# Add backend to sys.path FIRST
backend_path = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(backend_path))
logger.info(f"Added {backend_path} to sys.path")

# Try to import and setup the backend app with comprehensive error handling
try:
    logger.info("Importing FastAPI app from backend/main.py...")
    from main import app
    logger.info("Successfully imported FastAPI app")
    
    # Add middleware to handle Vercel's path rewriting
    # Vercel strips /api before routing here, so /api/auth/login becomes /auth/login
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.requests import Request
    
    class VercelPathMiddleware(BaseHTTPMiddleware):
        """Prepends /api to paths stripped by Vercel rewrite"""
        async def dispatch(self, request: Request, call_next):
            path = request.scope["path"]
            if path and not path.startswith("/api") and path != "/":
                request.scope["path"] = f"/api{path}"
                logger.debug(f"[VercelPath] Rewritten: {path} → /api{path}")
            response = await call_next(request)
            return response
    
    app.add_middleware(VercelPathMiddleware)
    logger.info("Vercel path middleware installed successfully")
    
except Exception as exc:
    # Capture error for diagnostics
    _startup_error = str(exc)
    _startup_error_traceback = traceback.format_exc()
    
    logger.error(f"Failed to import FastAPI app: {exc}", exc_info=True)
    
    # Create fallback diagnostic app
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    
    app = FastAPI(title="HRMS Backend - Startup Failed")
    
    @app.get("/")
    async def root():
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "detail": "Backend failed to initialize",
                "error": _startup_error,
            }
        )
    
    @app.get("/api/health")
    async def health():
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "detail": _startup_error,
                "traceback": _startup_error_traceback,
            }
        )
    
    @app.get("/api/debug/startup")
    async def debug():
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error_type": type(exc).__name__,
                "error_message": _startup_error,
                "full_traceback": _startup_error_traceback,
            }
        )

# Export app for Vercel Python runtime
__all__ = ["app"]
