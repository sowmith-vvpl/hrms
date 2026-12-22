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

# CRITICAL: Wrap ALL imports and app initialization in try/except
# If ANY error occurs during import or setup, we still export a valid FastAPI app
# that returns diagnostic info instead of crashing the serverless function
try:
    logger.info("[api/index.py] Starting import chain...")
    
    # Import the FastAPI app from backend/main.py
    logger.info("[api/index.py] Importing FastAPI app from main.py...")
    from main import app
    
    logger.info("[api/index.py] ✓ FastAPI app imported successfully")
    logger.info("[api/index.py] ✓ Vercel serverless function initialized")
    
except Exception as exc:
    # Capture error details for diagnostic endpoints
    _startup_error = str(exc)
    _startup_error_traceback = traceback.format_exc()
    
    logger.error(f"[api/index.py] ✗ CRITICAL: Failed to import FastAPI app", exc_info=True)
    logger.error(f"[api/index.py] Error message: {_startup_error}")
    logger.error(f"[api/index.py] Full traceback:\n{_startup_error_traceback}")
    
    # Create a minimal FastAPI app that serves diagnostic endpoints
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    
    logger.info("[api/index.py] Creating fallback diagnostic app")
    app = FastAPI(title="HRMS Backend (Startup Failed)")
    
    @app.get("/api/debug/startup")
    async def debug_startup():
        """Debug endpoint showing detailed startup error."""
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "message": "FastAPI failed to initialize",
                "error_type": type(exc).__name__,
                "error_message": _startup_error,
                "traceback": _startup_error_traceback,
            }
        )
    
    @app.get("/api/health")
    async def health():
        """Health check returning error status."""
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "service": "unavailable",
                "detail": f"Startup failed: {_startup_error}",
            }
        )
    
    @app.get("/")
    async def root():
        """Root endpoint showing error status."""
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "service": "HRMS Backend",
                "detail": "Service startup failed",
                "error": _startup_error,
            }
        )

# Export the app (always valid, either real or diagnostic fallback)
__all__ = ["app"]

