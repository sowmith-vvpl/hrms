"""
Vercel Serverless Handler - FastAPI with path rewrites
"""
import sys
from pathlib import Path

backend_path = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(backend_path))

from main import app

# Mount the same app to handle BOTH /auth and /api/auth routes
# This works because Vercel strips /api, so /api/auth becomes /auth
# and local development keeps /api/auth
# We just need routes to exist at both paths

# Create a middleware that accepts both
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

class DualPathMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.scope["path"]
        # If path doesn't start with /api, prepend it for routing
        # This handles Vercel's stripped paths
        if not path.startswith("/api") and path and path != "/":
            request.scope["path"] = f"/api{path}"
        response = await call_next(request)
        return response

app.add_middleware(DualPathMiddleware)
