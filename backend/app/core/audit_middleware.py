"""
Audit Middleware - records every write request (POST/PUT/PATCH/DELETE) under /api.

Written as plain ASGI rather than BaseHTTPMiddleware so request and response
bodies stream through untouched; only a bounded copy is kept for the audit
entry, and the entry is written on a background thread after the response
has been sent.
"""

import time
from datetime import datetime

from starlette.concurrency import run_in_threadpool

from app.services import audit_service


class AuditMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        method = (scope.get("method") or "").upper()
        path = scope.get("path") or ""
        if method not in audit_service.WRITE_METHODS or not path.startswith("/api/"):
            await self.app(scope, receive, send)
            return

        try:
            rule, params = audit_service.match_route(method, path)
            headers = {
                k.decode("latin-1").lower(): v.decode("latin-1")
                for k, v in scope.get("headers") or []
            }
        except Exception:
            await self.app(scope, receive, send)
            return

        before = None
        if rule.entity_type and params:
            try:
                before = await run_in_threadpool(audit_service.snapshot_entity, rule.entity_type, params)
            except Exception:
                before = None

        limit = audit_service.MAX_CAPTURE_BYTES
        request_chunks, response_chunks = [], []
        sizes = {"request": 0, "response": 0}
        status = {"code": None}

        async def receive_wrapper():
            message = await receive()
            if message.get("type") == "http.request":
                body = message.get("body", b"")
                if body and sizes["request"] < limit:
                    request_chunks.append(body[: limit - sizes["request"]])
                sizes["request"] += len(body)
            return message

        async def send_wrapper(message):
            message_type = message.get("type")
            if message_type == "http.response.start":
                status["code"] = message.get("status")
            elif message_type == "http.response.body":
                body = message.get("body", b"")
                if body and sizes["response"] < limit:
                    response_chunks.append(body[: limit - sizes["response"]])
                sizes["response"] += len(body)
            await send(message)

        started_at = datetime.utcnow()
        started = time.perf_counter()
        try:
            await self.app(scope, receive_wrapper, send_wrapper)
        except Exception:
            if status["code"] is None:
                status["code"] = 500
            raise
        finally:
            try:
                authorization = headers.get("authorization", "")
                token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else None
                forwarded = headers.get("x-forwarded-for", "")
                client = scope.get("client")
                ip_address = forwarded.split(",")[0].strip() if forwarded else (client[0] if client else None)

                audit_service.record_async({
                    "rule": rule,
                    "params": params,
                    "method": method,
                    "path": path,
                    "status_code": status["code"],
                    "request_body": b"".join(request_chunks) if sizes["request"] <= limit else None,
                    "response_body": b"".join(response_chunks) if sizes["response"] <= limit else None,
                    "before": before,
                    "token": token,
                    "ip_address": ip_address,
                    "user_agent": headers.get("user-agent"),
                    "started_at": started_at,
                    "duration_ms": int((time.perf_counter() - started) * 1000),
                })
            except Exception:
                pass
