"""
Vercel Serverless Handler
Directly serves the FastAPI backend without any path manipulation.

The key: Include all backend routes with BOTH /api and non-/api versions
OR configure the backend to mount at root when in Vercel mode.
"""

import sys
import os
from pathlib import Path

# Add backend to path
backend_path = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(backend_path))

# Signal to backend that we're running in Vercel (without /api prefix stripping)
os.environ["VERCEL_API_HANDLER"] = "true"

try:
    # Import and export the FastAPI app
    from main import app
    
except Exception as exc:
    # Fallback
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    
    app = FastAPI()
    
    @app.get("/")
    async def error():
        return JSONResponse({"error": str(exc)}, status_code=500)

# For Vercel - export as module-level callable
__all__ = ["app"]
