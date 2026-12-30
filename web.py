"""The public demo: the dashboard and its calculations on one address, without the AI service.

Run on this computer:  python -m uvicorn web:app --port 8003
Vercel starts the same `app`.
"""
import sys
from pathlib import Path

from starlette.responses import FileResponse, JSONResponse, Response

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "backend" / "analytics-service"))

from app.main import app as analytics  # noqa: E402

MAX_BODY_BYTES = 4 * 1024 * 1024  # Vercel refuses requests over 4.5 MB
FRONTEND = ROOT / "frontend"
# Only these files are public.
PAGES = {
    "/": ("index.html", "text/html"),
    "/styles.css": ("styles.css", "text/css"),
    "/csv.js": ("csv.js", "text/javascript"),
    "/logic.js": ("logic.js", "text/javascript"),
    "/app.js": ("app.js", "text/javascript"),
}
API_PATHS = {"/api/analytics/diagnose", "/api/analytics/import-workbook"}
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; connect-src 'self'; img-src 'self' data:; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}




def respond(path: str, method: str) -> Response:
    if method not in {"GET", "HEAD"}:
        return JSONResponse({"detail": "Method not allowed."}, 405, HEADERS)
    if path == "/config.js":
        return Response("window.PORTFOLIO_DOCTOR = { hosted: true };\n", 200, {**HEADERS, "Cache-Control": "no-cache"}, "text/javascript")
    if path in PAGES:
        name, media_type = PAGES[path]
        return FileResponse(FRONTEND / name, headers={**HEADERS, "Cache-Control": "no-cache"}, media_type=media_type)
    return JSONResponse({"detail": "Not found."}, 404, HEADERS)


async def app(scope, receive, send):
    if scope["type"] != "http":
        return await analytics(scope, receive, send)
    if scope["path"] not in API_PATHS:
        return await respond(scope["path"], scope["method"])(scope, receive, send)

    too_large = JSONResponse({"detail": "This file or portfolio is over the 4 MB limit."}, 413, HEADERS)
    length = dict(scope["headers"]).get(b"content-length", b"0")
    if not length.isdigit() or int(length) > MAX_BODY_BYTES:
        return await too_large(scope, receive, send)

    # Read the body here, so a request that hides its size is still limited.
    body = bytearray()
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            return None
        body.extend(message.get("body", b""))
        if len(body) > MAX_BODY_BYTES:
            return await too_large(scope, receive, send)
        if not message.get("more_body"):
            break
    sent = False

    async def replay():
        nonlocal sent
        if sent:
            return await receive()
        sent = True
        return {"type": "http.request", "body": bytes(body), "more_body": False}

    async def send_private(message):
        if message["type"] == "http.response.start":
            extra = {**HEADERS, "Cache-Control": "no-store"}
            message["headers"] = [*message.get("headers", []), *((k.lower().encode(), v.encode()) for k, v in extra.items())]
        await send(message)

    await analytics(scope, replay, send_private)
