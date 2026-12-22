"""Read-only Mac display. No control routes, task content or session credentials."""

import asyncio
import time
from contextlib import asynccontextmanager
from typing import Literal

import httpx
import qrcode
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from qrcode.image.svg import SvgPathImage
from starlette.exceptions import HTTPException

from . import diagnostics
from .config import ROOT
from .db import REASONS, SESSION_SECONDS, digest, now
from .types import Kind, Phase, QuickState, Snapshot, Strict

logger = diagnostics.for_module(__name__)


class Progress(Strict):
    kind: Kind = "join"
    phase: Phase
    message: str
    at: int

    @classmethod
    def read(cls, row):
        if row:
            return cls(
                kind=row.kind,
                phase=row.phase,
                message=REASONS.get(row.reason, ""),
                at=row.ended or row.created,
            )
        return None


class Display(Strict):
    at: int
    elapsed_ms: int | None


class Status(Strict):
    time: int
    address: str
    fingerprint: str
    phone: Literal["unpaired", "waiting", "online", "silent"]
    login: int | None
    seen: int | None
    device: str | None
    quick: QuickState | None = None
    model: str
    model_ready: bool | None
    current: Progress | None
    latest: Progress | None
    displayed: Display | None


class Presence:
    """A new login or process restart requires a fresh foreground signal."""

    def __init__(self):
        self.identity = None
        self.at = None
        self.receipt = None

    def displayed(self, token, data):
        key = (digest(token), data.id, data.phase)
        if self.receipt and self.receipt[0] == key:
            return
        self.receipt = key, Display(at=now(), elapsed_ms=data.elapsed_ms)

    def delivery(self, session, latest):
        if session and latest and self.receipt:
            key, display = self.receipt
            if key == (session.digest, latest.id, latest.phase):
                return display
        return None

    def ping(self, token):
        self.identity, self.at = digest(token), now()

    def read(self, session, at):
        if not session:
            return "unpaired", None, None
        login = session.expires - SESSION_SECONDS
        if session.digest != self.identity or self.at is None or self.at > at:
            return "waiting", login, None
        return ("online" if at - self.at <= 15 else "silent"), login, self.at


async def model_ready(settings):
    try:
        async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
            result = await client.get(settings.url + "/api/tags")
            result.raise_for_status()
            return any(
                item["name"] == settings.model for item in result.json()["models"]
            )
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return False


class Checks:
    """Probe on demand only. Slow accessibility checks must not block connection status."""

    def __init__(self, shared):
        self.shared = shared
        self.device = self.model = self.job = None
        self.next = 0.0

    async def run(self):
        try:
            self.device = Snapshot(
                device=await self.shared.device.status(), task=None
            ).device
        except Exception:
            logger.exception("meeting_status_unavailable")
            self.device = "unavailable"
        try:
            self.model = await model_ready(self.shared.db.s)
        except Exception:
            logger.exception("model_status_unavailable")
            self.model = False
        self.next = time.monotonic() + 8

    def refresh(self):
        if time.monotonic() >= self.next and (not self.job or self.job.done()):
            self.job = asyncio.create_task(self.run())


def create_monitor(shared, address, port, fingerprint):
    checks = Checks(shared)

    @asynccontextmanager
    async def lifespan(_):
        yield
        if checks.job:
            checks.job.cancel()
            await asyncio.gather(checks.job, return_exceptions=True)

    site = ROOT / "frontend" / ".next" / "site"
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    host = f"127.0.0.1:{port}"
    qr = qrcode.make(address, image_factory=SvgPathImage, border=4).to_string()

    def error(code, name, message):
        return JSONResponse(
            {"error": {"code": name, "message": message}}, status_code=code
        )

    @app.exception_handler(HTTPException)
    async def missing(_, exc):
        return error(exc.status_code, "HTTP_ERROR", "请求的资源不可用。")

    @app.middleware("http")
    async def local(request, call_next):
        headers = request.headers
        document = request.url.path in ("/", "/monitor", "/monitor.html")
        if (
            not request.client
            or request.client.host != "127.0.0.1"
            or headers.get("host") != host
            or request.method not in ("GET", "HEAD")
            or ("origin" in headers and headers["origin"] != "http://" + host)
            or (
                not document
                and headers.get("sec-fetch-site") not in (None, "none", "same-origin")
            )
        ):
            return error(403, "LOCAL_ONLY", "仅允许本机只读访问。")
        try:
            result = await call_next(request)
        except Exception:
            logger.exception("monitor_unavailable")
            result = error(503, "UNAVAILABLE", "暂时无法读取连接状态。")
        result.headers.update(
            {
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Cross-Origin-Resource-Policy": "same-origin",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            }
        )
        return result

    @app.get("/")
    @app.get("/monitor")
    @app.get("/monitor.html")
    async def dashboard():
        return FileResponse(site / "monitor.html", media_type="text/html")

    @app.get("/pair.svg")
    async def pair():
        return Response(qr, media_type="image/svg+xml")

    @app.get("/status", response_model_exclude_defaults=True)
    async def status() -> Status:
        at = now()
        session, current, latest = shared.db.monitor_rows(at)
        phone, login, seen = shared.presence.read(session, at)
        checks.refresh()
        return Status(
            time=at,
            address=address,
            fingerprint=fingerprint,
            phone=phone,
            login=login,
            seen=seen,
            device=checks.device,
            quick=vars(shared.device).get("quick_state"),
            model=shared.db.s.model,
            model_ready=checks.model,
            current=Progress.read(current),
            latest=Progress.read(latest),
            displayed=shared.presence.delivery(session, latest),
        )

    app.mount(
        "/_next/static", StaticFiles(directory=site / "_next/static", check_dir=False)
    )
    return app
