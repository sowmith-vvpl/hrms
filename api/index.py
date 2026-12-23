"""
Vercel Serverless ASGI Handler
Wraps the FastAPI backend app for Vercel Python runtime.

Vercel's /api/(.*) rewrite strips /api before routing here, so we need to restore it.
"""

import sys
import logging
import traceback
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Add backend to path
backend_path = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(backend_path))

logger.info(f"Added {backend_path} to sys.path")

try:
    logger.info("Importing backend FastAPI app...")
    from main import app
    logger.info("Successfully imported FastAPI app")
    
    # Wrap the app with ASGI middleware that fixes Vercel's path stripping
    from starlette.types import ASGIApp, Scope, Receive, Send
    
    class VercelASGIMiddleware:
        """
        ASGI middleware that prepends /api to paths stripped by Vercel rewrite.
        Vercel: /api/auth/login → /api/index.py (strips /api)
        Python receives: /auth/login
        We need: /api/auth/login (for backend routes)
        """
        
        def __init__(self, app: ASGIApp):
            self.app = app
        
        async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
            if scope["type"] == "http":
                path = scope.get("path", "")
                # Only prepend /api if path doesn't already have it
                if path and not path.startswith("/api"):
                    scope["path"] = f"/api{path}"
                    logger.debug(f"[VercelASGI] Rewritten: {path} → {scope['path']}")
            
            await self.app(scope, receive, send)
    
    # Wrap the app
    app = VercelASGIMiddleware(app)
    logger.info("Vercel ASGI middleware installed")
    
except Exception as exc:
    logger.error(f"Failed to load app: {exc}", exc_info=True)
    
    # Fallback diagnostic app
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    
    app_fallback = FastAPI()
    
    @app_fallback.get("/health")
    async def health():
        return JSONResponse({"error": str(exc)}, status_code=500)
    
    app = app_fallback
