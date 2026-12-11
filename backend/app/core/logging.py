"""Request ids, access logging and response hardening."""

import logging
import time
import uuid

from fastapi import Request
from fastapi.responses import JSONResponse

logger = logging.getLogger("changeguard.requests")
MAX_BODY_BYTES = 26 * 1024 * 1024  # webhook payloads can reach 25 MB
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "x-changeguard-csrf"
CSRF_EXEMPT = {"/api/v1/webhooks/github"}  # authenticated by HMAC instead


async def protect(request: Request, call_next):
    request_id = uuid.uuid4().hex[:12]
    started = time.perf_counter()
    # Without a length the size limit below could not be applied.
    if "transfer-encoding" in request.headers:
        return JSONResponse({"detail": "Send a Content-Length header."}, 411)
    length = request.headers.get("content-length", "0")
    if not length.isdigit() or int(length) > MAX_BODY_BYTES:
        return JSONResponse({"detail": "Request body is too large."}, 413)
    # A browser cannot add a custom header cross-origin without a CORS preflight,
    # and no origin is allowed, so this blocks cross-site form posts.
    if (
        request.method not in SAFE_METHODS
        and request.url.path not in CSRF_EXEMPT
        and CSRF_HEADER not in request.headers
    ):
        return JSONResponse({"detail": f"Missing {CSRF_HEADER} header."}, 403)
    response = await call_next(request)
    response.headers["x-request-id"] = request_id
    response.headers["x-content-type-options"] = "nosniff"
    response.headers["x-frame-options"] = "DENY"
    response.headers["referrer-policy"] = "no-referrer"
    response.headers["cache-control"] = "no-store"
    logger.info(
        "%s %s %s %s %.0fms", request_id, request.method, request.url.path,
        response.status_code, (time.perf_counter() - started) * 1000,
    )  # fmt: skip
    return response
