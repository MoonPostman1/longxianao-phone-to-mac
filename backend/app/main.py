import asyncio
import contextlib
from uuid import UUID

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from . import diagnostics
from .config import API, COOKIE, ROOT
from .db import OWNER, SESSION_SECONDS, Repository
from .meeting import Mac, run_meeting
from .monitor import Presence
from .recognition import parse_command
from .playback import MoviePlayer, run_playback
from .types import (
    Command,
    Confirmation,
    DisplayReceipt,
    Empty,
    Error,
    History,
    Login,
    Problem,
    Snapshot,
    Success,
    Task,
)

logger = diagnostics.for_module(__name__)


def problem(p):
    return JSONResponse(
        status_code=p.status, content={"error": {"code": p.code, "message": p.message}}
    )


def create_app(settings, mac=None, report=None, *, player=None):
    player = player if player is not None else MoviePlayer()
    device = mac or Mac()
    jobs = set()
    db = Repository(settings)

    def spawn(task, resume=False):
        work = (
            run_playback(db, player, task.id, resume)
            if task.kind == "play"
            else run_meeting(db, device, task.id, resume)
        )
        job = asyncio.create_task(work)
        jobs.add(job)
        job.add_done_callback(jobs.discard)

    async def cleanup():
        while True:
            await asyncio.sleep(60)
            db.clean()

    @contextlib.asynccontextmanager
    async def life(app):
        active = db.current(OWNER)
        if active and active.phase != "draft":
            spawn(active, True)
        house = asyncio.create_task(cleanup())
        try:
            yield
        finally:
            running = [house, *jobs]
            for job in running:
                job.cancel()
            await asyncio.gather(*running, return_exceptions=True)
            await player.close()
            db.engine.dispose()

    app = FastAPI(
        lifespan=life,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        responses={
            k: {"model": Error}
            for k in (401, 403, 404, 409, 413, 422, 429, 500, 502, 503)
        },
    )
    app.state.db = db
    app.state.device = device
    app.state.presence = Presence()
    gate = asyncio.Lock()

    @app.middleware("http")
    async def security(request, call_next):
        h = request.headers
        path = request.url.path
        host = h.get("host", "")
        expected = "https://" + host
        if path.startswith("/monitor"):
            return problem(Problem(404, "HTTP_ERROR", "请求的资源不可用。"))
        if host not in settings.hosts or (h.get("origin") and h["origin"] != expected):
            return problem(Problem(403, "ORIGIN", "仅允许从本机配对地址访问。"))
        if request.method not in ("GET", "HEAD"):
            if (
                h.get("origin") != expected
                or h.get("content-type", "").split(";")[0] != "application/json"
            ):
                return problem(Problem(403, "ORIGIN", "请从原页面重试。"))
            size = h.get("content-length", "")
            if not size.isdigit() or len(size) > 5 or int(size) > 2048:
                return problem(Problem(413, "SIZE", "仅支持短文字指令。"))
        try:
            if path.startswith(API + "/") and path not in (
                API + "/login",
                API + "/health",
            ):
                request.state.session = request.cookies.get(COOKIE)
                request.state.owner = db.owner(request.state.session)
            r = await call_next(request)
        except Problem as p:
            r = problem(p)
        except Exception:
            logger.exception("request_unavailable")
            r = problem(Problem(500, "INTERNAL", "服务暂时不可用，请稍后重试。"))
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        r.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        if path.startswith(API):
            r.headers["Cache-Control"] = "no-store"
        return r

    @app.exception_handler(Problem)
    async def handle(_, exc):
        return problem(exc)

    @app.exception_handler(RequestValidationError)
    async def bad_input(_, exc):
        return problem(Problem(422, "INVALID", "请检查输入格式和长度。"))

    @app.exception_handler(HTTPException)
    async def http_problem(_, exc):
        return problem(Problem(exc.status_code, "HTTP_ERROR", "请求的资源不可用。"))

    @app.get(API + "/health")
    async def health() -> Success:
        return Success()

    @app.post(API + "/login")
    async def login(data: Login, req: Request, response: Response) -> Success:
        session = db.login(data.code.get_secret_value(), req.client.host)
        response.set_cookie(
            COOKIE,
            session,
            httponly=True,
            secure=True,
            samesite="strict",
            max_age=SESSION_SECONDS,
            path=API,
        )
        return Success()

    @app.post(API + "/logout")
    async def logout(data: Empty, req: Request, response: Response) -> Success:
        db.logout(req.state.session)
        response.delete_cookie(
            COOKIE, path=API, secure=True, httponly=True, samesite="strict"
        )
        return Success()

    @app.post(API + "/heartbeat")
    async def heartbeat(data: Empty, req: Request) -> Success:
        app.state.presence.ping(req.state.session)
        return Success()

    @app.post(API + "/displayed")
    async def displayed(data: DisplayReceipt, req: Request) -> Success:
        # Receipts describe an existing terminal result. They cannot decide it.
        task = db.current(req.state.owner, data.id)
        if not task.ended or task.phase != data.phase:
            raise Problem(409, "STALE", "任务结果尚未确定或已更新。")
        if data.phase == "created":
            db.acknowledge(req.state.session, data.id)
        app.state.presence.displayed(req.state.session, data)
        return Success()

    @app.get(API + "/state")
    async def state(req: Request) -> Snapshot:
        status = await device.status()
        db.clean()
        return Snapshot(
            task=db.current(db.owner(req.state.session)),
            device=status,
            quick=vars(device).get("quick_state"),
        )

    @app.get(API + "/logs")
    async def logs(req: Request) -> History:
        return History(items=db.logs(req.state.owner))

    @app.post(API + "/tasks")
    async def tasks(data: Command, req: Request) -> Task:
        if gate.locked() or db.current(req.state.owner):
            raise Problem(409, "ACTIVE", "已有指令待处理，请先核对。")
        async with gate:
            kind, number, summary, via = await asyncio.to_thread(
                parse_command, settings, data.text, report
            )
            return db.create(
                req.state.owner,
                data.text,
                number,
                summary,
                via,
                req.state.session,
                kind=kind,
            )

    @app.get(API + "/tasks/{id}")
    async def get_one(req: Request, id: UUID) -> Task:
        return db.for_phone(req.state.session, id.hex)

    @app.post(API + "/tasks/{id}/confirm")
    async def confirm(req: Request, id: UUID, data: Confirmation) -> Task:
        task, dispatch = db.decide(
            req.state.session,
            id.hex,
            "confirm",
            personal_off=data.personal_off,
            confirm_play=data.confirm_play,
        )
        if dispatch:
            spawn(task)
        return task

    @app.post(API + "/tasks/{id}/cancel")
    async def cancel(req: Request, id: UUID, data: Empty) -> Task:
        return db.decide(req.state.session, id.hex, "cancel")[0]

    site = ROOT / "frontend" / ".next" / "site"
    if site.is_dir():
        app.mount("/", StaticFiles(directory=site, html=True))
    return app
