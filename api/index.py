"""
Vercel Serverless Function - FastAPI Entrypoint
Imports and exports the FastAPI app from backend/main.py
This allows Vercel to route /api/* requests to FastAPI
"""

import sys
import logging
from pathlib import Path

# Configure logging for debugging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Add backend to Python path so imports work
backend_path = Path(__file__).parent.parent / "backend"
logger.info(f"[api/index.py] Adding to sys.path: {backend_path}")
sys.path.insert(0, str(backend_path))

# Log Python path for debugging
logger.info(f"[api/index.py] sys.path: {sys.path[:3]}")

try:
    # Import the FastAPI app
    logger.info("[api/index.py] Importing FastAPI app from main.py...")
    from main import app
    logger.info("[api/index.py] ✓ FastAPI app imported successfully")
    
    # Add a debug health endpoint for diagnostics
    @app.get("/api/debug/startup")
    async def debug_startup():
        """Debug endpoint to check startup state"""
        return {
            "status": "ok",
            "message": "API is running",
            "backend_path": str(backend_path),
            "python_version": sys.version,
        }
    
except Exception as exc:
    logger.error(f"[api/index.py] ✗ Failed to import FastAPI app: {exc}", exc_info=True)
    # Create a minimal error app for debugging
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    
    app = FastAPI()
    
    @app.get("/api/debug/startup")
    async def debug_startup():
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "message": f"Failed to initialize FastAPI: {str(exc)}",
                "error_type": type(exc).__name__,
                "traceback": str(exc),
            }
        )
    
    @app.get("/api/health")
    async def health():
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "message": f"Service unavailable: {str(exc)}",
            }
        )

# Vercel expects the app to be named 'app'
__all__ = ["app"]
