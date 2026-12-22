"""
Security Headers Middleware - pure ASGI middleware adding defensive HTTP headers.

Applied to every response:
- X-Content-Type-Options: nosniff
- X-Frame-Options: DENY
- Referrer-Policy: strict-origin-when-cross-origin
- Permissions-Policy: camera=(), microphone=(), geolocation=()
- Cache-Control: no-store on /api/* (prevents sensitive HR/audit payloads being cached)
- Strict-Transport-Security when running in production or over HTTPS
"""

from app.core.config import settings


class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path") or ""
        is_https = scope.get("scheme") == "https" or settings.IS_PRODUCTION

        async def send_wrapper(message):
            if message.get("type") == "http.response.start":
                raw_headers = list(message.get("headers") or [])
                existing = {k.decode("latin-1").lower() for k, _ in raw_headers}

                def add(name: bytes, value: bytes):
                    if name.decode("latin-1").lower() not in existing:
                        raw_headers.append((name, value))

                add(b"x-content-type-options", b"nosniff")
                add(b"x-frame-options", b"DENY")
                add(b"referrer-policy", b"strict-origin-when-cross-origin")
                add(b"permissions-policy", b"camera=(), microphone=(), geolocation=()")
                # Photos are private but safe to reuse for a few minutes. Other API JSON stays uncached.
                if path.startswith("/api/") and "/org-hierarchy/photos/" not in path:
                    add(b"cache-control", b"no-store")
                if is_https:
                    add(b"strict-transport-security", b"max-age=63072000; includeSubDomains")

                message = {**message, "headers": raw_headers}

            await send(message)

        await self.app(scope, receive, send_wrapper)
