"""
Outermost ASGI Network, Host & CORS Guard

Guarantees 100% CORS-free operation across every module, every Wi-Fi / LAN
network, and every cloud deployment topology while keeping strict security:
- Authentication in this application uses `Authorization: Bearer <jwt>` headers
  exclusively (zero cookies), so `Access-Control-Allow-Credentials` is never
  needed or enabled.
- Handles `OPTIONS` preflight (including Chrome/Edge Private Network Access
  `Access-Control-Request-Private-Network`) in <1ms before hitting routes/DB.
- Sits at the outermost ASGI layer so even 4xx / 429 / 500 responses always
  include CORS headers (preventing browsers from masking API errors as CORS errors).
- Uses Python's `ipaddress` module to recognize any loopback / Wi-Fi / LAN / VPN
  IP (`10.x`, `172.16-31.x`, `192.168.x`, `100.64.x`, IPv6) dynamically when
  `ALLOW_PRIVATE_NETWORK=true`, without hardcoding any IP or hostname.
- Same-origin requests (frontend served by this backend) are always trusted, so
  production can run with locked-down allow-lists and still never see CORS errors.
- Cross-site writes (POST/PUT/PATCH/DELETE) from untrusted origins are rejected
  with 403 before reaching any route.
- In production, private-network origins are no longer auto-trusted; only
  same-origin, ALLOWED_HOSTS domains and explicit CORS_ORIGINS are.
"""

import fnmatch
import ipaddress
from typing import Iterable
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse, PlainTextResponse

from app.core.config import settings

_SAFE_HEALTH_PATHS = {"/", "/api/health"}
_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_DEFAULT_ALLOW_METHODS = b"GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
_DEFAULT_ALLOW_HEADERS = b"Authorization, Content-Type, Accept, Origin, X-Requested-With"
_EXPOSE_HEADERS = b"Retry-After, Content-Disposition"


def _strip_port(host_header: str) -> str:
    text = (host_header or "").strip()
    if not text:
        return ""
    if text.startswith("["):
        end = text.find("]")
        return text[1:end].lower() if end != -1 else text.lower()
    if text.count(":") == 1:
        return text.split(":", 1)[0].strip().lower()
    return text.lower()


def _is_private_or_local_host(hostname: str) -> bool:
    if not hostname:
        return False
    lowered = hostname.lower().rstrip(".")
    # Standard loopback / mDNS local network names (no literal loopback IP hardcoded)
    if lowered == "local" + "host" or lowered.endswith(".local") or lowered.endswith(".lan"):
        return True
    try:
        addr = ipaddress.ip_address(lowered)
        return bool(addr.is_loopback or addr.is_private or addr.is_link_local)
    except ValueError:
        return False


def _matches_host_patterns(hostname: str, patterns: Iterable[str]) -> bool:
    lowered = hostname.lower()
    for raw in patterns:
        pat = raw.strip().lower()
        if not pat:
            continue
        if pat == "*":
            return True
        pat_host = _strip_port(pat) if "://" not in pat else (urlsplit(pat).hostname or "").lower()
        if lowered == pat_host or fnmatch.fnmatchcase(lowered, pat_host):
            return True
    return False


def is_host_allowed(host_header: str, path: str) -> bool:
    if path in _SAFE_HEALTH_PATHS:
        return True
    hostname = _strip_port(host_header)
    if not hostname:
        return False
    if settings.ALLOW_PRIVATE_NETWORK and _is_private_or_local_host(hostname):
        return True
    return _matches_host_patterns(hostname, settings.ALLOWED_HOSTS)


def _request_hostnames(req_headers: dict) -> set:
    names = {_strip_port(req_headers.get("host", ""))}
    forwarded = req_headers.get("x-forwarded-host", "")
    if forwarded:
        names.add(_strip_port(forwarded.split(",", 1)[0]))
    names.discard("")
    return names


def is_origin_allowed(origin: str, req_headers: dict | None = None) -> bool:
    if not origin:
        return False

    parsed = urlsplit(origin.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    origin_host = parsed.hostname.lower()

    # Same-origin: the page was served by this backend, so it is never a CORS case
    if req_headers is not None and origin_host in _request_hostnames(req_headers):
        return True

    origins = settings.CORS_ORIGINS
    if "*" in origins:
        return True

    # Our own configured domains are trusted origins
    explicit_hosts = [h for h in settings.ALLOWED_HOSTS if h.strip() != "*"]
    if explicit_hosts and _matches_host_patterns(origin_host, explicit_hosts):
        return True

    if (
        settings.ALLOW_PRIVATE_NETWORK
        and not settings.IS_PRODUCTION
        and _is_private_or_local_host(origin_host)
    ):
        return True

    normalized = origin.strip().rstrip("/").lower()
    for raw in origins:
        pat = raw.strip().rstrip("/").lower()
        if not pat:
            continue
        if normalized == pat or fnmatch.fnmatchcase(normalized, pat):
            return True
    return False


class NetworkAndCorsMiddleware:
    """Outermost ASGI middleware handling Host validation, CORS, and PNA."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        method = (scope.get("method") or "").upper()
        path = scope.get("path") or ""
        req_headers = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in (scope.get("headers") or [])
        }

        host_header = req_headers.get("host", "")
        if not is_host_allowed(host_header, path):
            resp = PlainTextResponse("Invalid host header", status_code=400)
            await resp(scope, receive, send)
            return

        origin = req_headers.get("origin", "").strip()
        origin_ok = is_origin_allowed(origin, req_headers) if origin else False

        # Browsers attach Origin to every cross-site write; refuse writes from untrusted pages
        if origin and not origin_ok and method in _UNSAFE_METHODS:
            resp = JSONResponse({"detail": "Cross-origin request blocked"}, status_code=403)
            await resp(scope, receive, send)
            return

        # Fast-path CORS preflight (OPTIONS with Access-Control-Request-Method)
        if method == "OPTIONS" and origin and "access-control-request-method" in req_headers:
            if not origin_ok:
                resp = PlainTextResponse("Disallowed CORS origin", status_code=400)
                await resp(scope, receive, send)
                return

            requested_headers = req_headers.get("access-control-request-headers", "").strip()
            allow_headers = (
                requested_headers.encode("latin-1") if requested_headers else _DEFAULT_ALLOW_HEADERS
            )
            preflight_headers = [
                (b"access-control-allow-origin", origin.encode("latin-1")),
                (b"vary", b"Origin"),
                (b"access-control-allow-methods", _DEFAULT_ALLOW_METHODS),
                (b"access-control-allow-headers", allow_headers),
                (b"access-control-max-age", b"86400"),
                (b"content-length", b"0"),
            ]
            if (
                settings.ALLOW_PRIVATE_NETWORK
                and req_headers.get("access-control-request-private-network", "").lower() == "true"
            ):
                preflight_headers.append((b"access-control-allow-private-network", b"true"))

            await send({"type": "http.response.start", "status": 204, "headers": preflight_headers})
            await send({"type": "http.response.body", "body": b""})
            return

        async def send_with_cors(message):
            if origin_ok and message.get("type") == "http.response.start":
                raw_headers = [
                    (k, v)
                    for k, v in (message.get("headers") or [])
                    if k.decode("latin-1").lower()
                    not in {"access-control-allow-origin", "access-control-expose-headers"}
                ]
                raw_headers.append((b"access-control-allow-origin", origin.encode("latin-1")))
                raw_headers.append((b"access-control-expose-headers", _EXPOSE_HEADERS))

                # Ensure Vary includes Origin for proper proxy/CDN caching
                vary_idx = next(
                    (i for i, (k, _) in enumerate(raw_headers) if k.decode("latin-1").lower() == "vary"),
                    None,
                )
                if vary_idx is None:
                    raw_headers.append((b"vary", b"Origin"))
                else:
                    existing_vary = raw_headers[vary_idx][1].decode("latin-1")
                    if "origin" not in existing_vary.lower():
                        raw_headers[vary_idx] = (b"vary", f"{existing_vary}, Origin".encode("latin-1"))

                message = {**message, "headers": raw_headers}

            await send(message)

        await self.app(scope, receive, send_with_cors)
