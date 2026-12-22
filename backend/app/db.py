import hashlib
import hmac
import json
import secrets
import time
import uuid
from contextlib import contextmanager

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet

from .config import ROOT
from .types import Problem, Task

OWNER = "operator"
DAY = 24 * 3600
SESSION_SECONDS = 12 * 3600
REASONS = {
    "played": "Mac 已开始播放，已核实画面更新和播放进度。",
    "video_network": "网络或视频网站不可用。请检查 Mac 网络，稍后手动重试。",
    "video_empty": "没有找到相关视频。可稍后重新搜索。",
    "video_stalled": "找到视频但没有开始播放。请检查 Mac 的播放窗口，再手动重试。",
    "video_browser": "无法打开 Mac 播放窗口，请检查 Chrome 后手动重试。",
    "video_interrupted": "服务中断，无法确认播放结果。请核对 Mac，系统不会自动重播。",
    "created": "Mac 已创建腾讯会议，会议号仅在本次手机结果页显示。",
    "create_busy": "腾讯会议已有会中窗口或正在进行的会议。请先在 Mac 核实，再手动重试。",
    "create_permission": "请在 Mac 为「龙虾脑建会助手」开启辅助功能和屏幕读取权限。",
    "create_capture": "未能读取腾讯会议主页。请检查建会助手的屏幕读取权限，并保持主页可见。",
    "create_ocr": "未识别到唯一的快速会议入口。请放大腾讯会议主窗口，在主页重试。",
    "create_focus": "建会前窗口发生变化或被遮挡。请保持腾讯会议主页可见再试。",
    "create_home": "未能确认唯一的快速会议入口。请打开腾讯会议主页并关闭其他弹窗，再手动重试。",
    "create_media": "未能确认入会麦克风和摄像头均已关闭，未点击建会。请在腾讯会议的常规设置中核对这两项，保留设置窗口。",
    "create_login": "请打开腾讯会议并登录，确认当前账号有创建会议权限。",
    "create_check": "会议可能已创建，未取到会议号，请核对 Mac。正在继续核对，不会再次创建。",
    "create_unknown": "无法确认刚才的操作是否完成。请在 Mac 核对结果，不会再次创建。",
    "create_personal": "检查到个人会议号，不能当作新会议号。请在 Mac 核对本次会议，不会再次创建。",
    "create_failed": "客户端提示创建失败。请在 Mac 核对账号权限和网络。",
    "invalid": "会议号无效，会议可能已结束或不存在。",
    "not_started": "会议尚未开始，请联系主持人确认时间。",
    "password": "会议需要密码。请在 Mac 上核对，不要在本页输入密码。",
    "logged_out": "腾讯会议未登录，请先在 Mac 上登录。",
    "waiting": "受等候室限制，尚未进入会议。请在 Mac 上核对等候状态。",
    "client_error": "腾讯会议客户端异常，请在 Mac 上检查应用和网络。",
    "missing": "未找到腾讯会议或本机入会助手，请在 Mac 上检查安装。",
    "permission": "请在 Mac 的辅助功能设置中允许「龙虾脑入会助手」，再手动重试。",
    "controls": "未能操作入会窗口。请在 Mac 的腾讯会议主页点「加入会议」，保持号码栏为空，再手动重试。",
    "media": "无法确认麦克风和摄像头均已关闭，已停止提交。",
    "busy": "检测到其他会议或不同的号码，请先在 Mac 上处理。",
    "check": "暂时无法确认入会结果。如果已入会，请在 Mac 打开当前会议的详情，系统不会重复提交。",
    "room_check": "已看到会中窗口。请在 Mac 打开当前会议的详情，让会议号和「已入会」同时可见。无需再次入会。",
    "detail_check": "看到了「已入会」，但还没读到完整会议号。请在 Mac 重新打开这场会议的详情，保留此页。",
    "detail_conflict": "会议详情中的号码或控件有冲突。请核对 Mac 上的会议，暂不重复入会。",
    "check_permission": "暂时无法读取会中状态。请在 Mac 核对「龙虾脑入会助手」的辅助功能授权，恢复后会继续核对原任务。",
    "joined": "已核对目标会议与会中控件。",
    "cancelled": "此次操作已取消，未提交指令。",
    "stopped": "已停止跟踪。请在 Mac 上核实，已发出的操作不会被撤回。",
    "expired": "确认已过期，请重新输入。",
}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def now():
    return int(time.time())


class Repository:
    def __init__(self, settings):
        self.s = settings
        self.cipher = Fernet(settings.secret)
        self.engine = sa.create_engine(
            sa.URL.create("sqlite", database=str(settings.folder / "meeting.sqlite3")),
            connect_args={"timeout": 5, "check_same_thread": False},
            hide_parameters=True,
        )

        @sa.event.listens_for(self.engine, "connect")
        def safety(c, _):
            c.execute("PRAGMA secure_delete=ON")

        cfg = Config()
        cfg.set_main_option("script_location", str(ROOT / "backend" / "alembic"))
        cfg.attributes["engine"] = self.engine
        command.upgrade(cfg, "head")
        schema = sa.MetaData()
        schema.reflect(bind=self.engine)
        self.tasks = schema.tables["tasks"]
        self.sessions = schema.tables["sessions"]
        self.attempts = schema.tables["attempts"]
        self.clean()

    @contextmanager
    def write(self):
        with self.engine.connect() as c:
            c.exec_driver_sql("BEGIN IMMEDIATE")
            yield c
            c.commit()

    def clean(self):
        t = self.tasks
        with self.write() as c:
            c.execute(t.delete().where(t.c.ended <= now() - 7 * DAY))
            c.execute(
                t.update()
                .where(t.c.valid_until <= now())
                .values(delivery=None, valid_until=None, recipient=None)
            )
            c.execute(
                t.update()
                .where(t.c.phase == "draft", t.c.created <= now() - 1800)
                .values(phase="cancelled", reason="expired", payload=None, ended=now())
            )
            c.execute(self.sessions.delete().where(self.sessions.c.expires <= now()))
            c.execute(self.attempts.delete().where(self.attempts.c.at < now() - 60))

    def login(self, code, source):
        a = self.attempts
        src = digest(source)
        with self.write() as c:
            c.execute(a.delete().where(a.c.at < now() - 60))
            if (
                c.scalar(
                    sa.select(sa.func.count()).select_from(a).where(a.c.source == src)
                )
                >= 6
            ):
                raise Problem(429, "RATE_LIMIT", "尝试次数过多，请稍后再试。")
            value = code.strip().upper().replace(" ", "")
            if hmac.compare_digest(value.encode(), self.s.invite.encode()):
                session = secrets.token_urlsafe(32)
                self.forget_results(c, OWNER)
                c.execute(
                    self.sessions.delete().where(self.sessions.c.owner_id == OWNER)
                )
                c.execute(
                    self.sessions.insert().values(
                        owner_id=OWNER,
                        digest=digest(session),
                        expires=now() + SESSION_SECONDS,
                    )
                )
                c.execute(a.delete().where(a.c.source == src))
                return session
            c.execute(a.insert().values(source=src, at=now()))
        raise Problem(401, "BAD_CODE", "邀请码不正确，请在 Mac 上重新核对。")

    def owner(self, session, conn=None):
        if not session:
            raise Problem(401, "SESSION", "请先登录。")
        if conn is None:
            with self.engine.connect() as c:
                return self.owner(session, c)
        s = self.sessions
        name = conn.scalar(
            sa.select(s.c.owner_id).where(
                s.c.digest == digest(session), s.c.expires > now()
            )
        )
        if not name:
            raise Problem(401, "SESSION", "登录已失效，请重新连接。")
        return name

    def forget_results(self, c, owner):
        t = self.tasks
        c.execute(
            t.update()
            .where(t.c.owner_id == owner, t.c.recipient.is_not(None))
            .values(delivery=None, valid_until=None, recipient=None)
        )

    def logout(self, session):
        with self.write() as c:
            self.forget_results(c, self.owner(session, c))
            c.execute(
                self.sessions.delete().where(self.sessions.c.digest == digest(session))
            )

    def monitor_rows(self, at):
        """Select metadata only. Never load task content or decrypt drafts for the Mac."""
        s, t = self.sessions.c, self.tasks.c
        rows = sa.select(t.id, t.kind, t.phase, t.reason, t.created, t.ended).where(
            t.owner_id == OWNER
        )
        with self.engine.connect() as c:
            session = c.execute(
                sa.select(s.digest, s.expires).where(
                    s.owner_id == OWNER, s.expires > at
                )
            ).first()
            current = c.execute(rows.where(t.ended.is_(None))).first()
            latest = c.execute(
                rows.where(t.ended > at - 7 * DAY)
                .order_by(t.ended.desc(), sa.literal_column("rowid DESC"))
                .limit(1)
            ).first()
        return session, current, latest

    def _view(self, row, private=False):
        if not row:
            return None
        data = dict(row._mapping)
        payload = data.pop("payload")
        data.pop("owner_id")
        for key in ("recipient", "delivery", "valid_until"):
            data.pop(key)
        if private and payload and row.phase == "draft":
            data.update(json.loads(self.cipher.decrypt(payload)))
        return Task(**data, message=REASONS.get(row.reason, ""))

    def _row(self, c, owner, id=None):
        t = self.tasks
        q = sa.select(t).where(t.c.owner_id == owner)
        q = q.where(t.c.id == id) if id else q.where(t.c.ended.is_(None))
        row = c.execute(q).first()
        if not row and id:
            raise Problem(404, "NOT_FOUND", "找不到该任务。")
        return row

    def current(self, owner, id=None):
        with self.engine.connect() as c:
            return self._view(self._row(c, owner, id), True)

    def logs(self, owner):
        t = self.tasks
        with self.engine.connect() as c:
            rows = c.execute(
                sa.select(t)
                .where(t.c.owner_id == owner, t.c.ended > now() - 7 * DAY)
                .order_by(
                    t.c.ended.desc(),
                    t.c.created.desc(),
                    sa.literal_column("rowid DESC"),
                )
            )
            return [self._view(r) for r in rows]

    def create(
        self, owner, text, number, summary, recognition, session=None, *, kind=None
    ):
        kind = kind or ("create" if number is None else "join")
        if kind not in ("join", "create", "play") or (kind == "join") != (
            number is not None
        ):
            raise Problem(422, "TYPE", "请重新核对指令类型。")
        t = self.tasks
        with self.write() as c:
            if session:
                self.owner(session, c)
            if self._row(c, owner):
                raise Problem(409, "ACTIVE", "有未结束的任务，请先处理。")
            id = uuid.uuid4().hex
            payload = self.cipher.encrypt(
                json.dumps({"text": text, "number": number}).encode()
            )
            c.execute(
                t.insert().values(
                    owner_id=owner,
                    id=id,
                    kind=kind,
                    phase="draft",
                    created=now(),
                    payload=payload,
                    summary=summary,
                    reason="",
                    recognition=recognition,
                )
            )
            return self._view(self._row(c, owner, id), True)

    def decide(self, session, id, action, *, personal_off=False, confirm_play=False):
        t = self.tasks
        with self.write() as c:
            owner = self.owner(session, c)
            row = self._row(c, owner, id)
            if action == "confirm":
                if row.confirmed:
                    return self._view(row), False
                if row.phase != "draft" or row.created <= now() - 1800:
                    raise Problem(409, "STALE", "这条指令已失效，请重新输入。")
                if (row.kind == "play") != confirm_play:
                    raise Problem(
                        409, "PREFLIGHT", "请刷新手机页面，核对本次操作后再确认。"
                    )
                vals = {"phase": "running", "confirmed": now()}
                if row.kind == "create":
                    if personal_off is not True:
                        raise Problem(409, "PREFLIGHT", "请先核对个人会议号已关闭。")
                    vals["recipient"] = digest(session)
                elif personal_off:
                    raise Problem(409, "STALE", "操作类型已变化，请重新核对。")
            else:
                if row.phase not in ("draft", "check", "observing"):
                    raise Problem(409, "STALE", "任务状态已改变，请刷新查看。")
                vals = {
                    "phase": "cancelled",
                    "recipient": None,
                    "reason": "cancelled" if row.phase == "draft" else "stopped",
                    "payload": None,
                    "ended": now(),
                }
            c.execute(
                t.update().where(t.c.id == id, t.c.owner_id == owner).values(**vals)
            )
            return self._view(self._row(c, owner, id)), action == "confirm"

    def prepare(self, owner, id, resume=False):
        # Commit the one allowed dispatch BEFORE crossing the macOS boundary.
        with self.write() as c:
            row = self._row(c, owner, id)
            if row.phase not in ("running", "observing", "check"):
                return None
            if not resume and row.phase != "running":
                return None
            return json.loads(self.cipher.decrypt(row.payload))["number"]

    def claim_playback(self, task_id):
        # Consume the confirmation atomically. A crash cannot cause another play.
        t = self.tasks
        with self.write() as c:
            return (
                c.execute(
                    t.update()
                    .where(
                        t.c.owner_id == OWNER,
                        t.c.id == task_id,
                        t.c.kind == "play",
                        t.c.phase == "running",
                        t.c.confirmed.is_not(None),
                        t.c.payload.is_not(None),
                    )
                    .values(payload=None)
                ).rowcount
                == 1
            )

    def finish_playback(self, task_id, result):
        t = self.tasks
        with self.write() as c:
            return (
                c.execute(
                    t.update()
                    .where(
                        t.c.owner_id == OWNER,
                        t.c.id == task_id,
                        t.c.kind == "play",
                        t.c.phase == "running",
                        t.c.confirmed.is_not(None),
                    )
                    .values(
                        phase="played" if result.reason == "played" else "failed",
                        reason=result.reason,
                        ended=now(),
                        payload=None,
                        video_title=result.title,
                        progress_ms=result.progress_ms,
                    )
                ).rowcount
                == 1
            )

    def claim_creation(self, task_id):
        # Attach exactly one worker to this confirmation. Consume the encrypted
        # draft before crossing the process boundary, even if the worker dies.
        t = self.tasks
        with self.write() as c:
            q = t.update().where(
                t.c.owner_id == OWNER,
                t.c.id == task_id,
                t.c.kind == "create",
                t.c.phase == "running",
                t.c.confirmed.is_not(None),
                t.c.payload.is_not(None),
            )
            return c.execute(q.values(payload=None)).rowcount == 1

    def remember_dispatch(self, task_id, pid):
        # A reboot with no receipt must never dispatch or infer creation from an old room.
        t = self.tasks
        receipt = self.cipher.encrypt(json.dumps({"pid": pid}).encode())
        with self.write() as c:
            q = t.update().where(
                t.c.owner_id == OWNER,
                t.c.id == task_id,
                t.c.kind == "create",
                t.c.phase == "running",
                t.c.payload.is_(None),
            )
            return c.execute(q.values(payload=receipt, phase="observing")).rowcount == 1

    def creation_receipt(self, task_id):
        with self.engine.connect() as c:
            row = self._row(c, OWNER, task_id)
            if row.kind != "create" or not row.payload or row.ended:
                return None
            return json.loads(self.cipher.decrypt(row.payload)).get("pid")

    def finish_creation(self, task_id, code):
        if len(code) != 9 or not code.isascii() or not code.isdecimal():
            raise ValueError("unexpected meeting number format")
        t = self.tasks
        with self.write() as c:
            row = self._row(c, OWNER, task_id)
            if row.kind != "create" or row.phase not in ("observing", "check"):
                return False
            if not row.payload or not json.loads(self.cipher.decrypt(row.payload)).get(
                "pid"
            ):
                return False
            valid = bool(
                row.recipient
                and c.scalar(
                    sa.select(sa.func.count())
                    .select_from(self.sessions)
                    .where(
                        self.sessions.c.digest == row.recipient,
                        self.sessions.c.expires > now(),
                    )
                )
            )
            c.execute(
                t.update()
                .where(t.c.id == task_id, t.c.owner_id == OWNER)
                .values(
                    phase="created",
                    reason="created",
                    ended=now(),
                    payload=None,
                    delivery=self.cipher.encrypt(code.encode("ascii"))
                    if valid
                    else None,
                    valid_until=now() + 600 if valid else None,
                    recipient=row.recipient if valid else None,
                )
            )
            return True

    def for_phone(self, session, task_id):
        with self.engine.connect() as c:
            row = self._row(c, self.owner(session, c), task_id)
            result = self._view(row, True)
            if (
                row.phase == "created"
                and row.delivery
                and row.valid_until > now()
                and row.recipient == digest(session)
            ):
                result.number = self.cipher.decrypt(row.delivery).decode("ascii")
            return result

    def acknowledge(self, session, task_id):
        t = self.tasks
        with self.write() as c:
            owner = self.owner(session, c)
            row = self._row(c, owner, task_id)
            if row.phase != "created" or row.recipient != digest(session):
                raise Problem(409, "STALE", "本次会议号不可用。")
            # Keep the recipient until expiry for idempotent delivery receipts.
            c.execute(
                t.update()
                .where(t.c.id == task_id, t.c.owner_id == owner)
                .values(delivery=None)
            )

    def update(self, owner, id, phase, reason=""):
        vals = {"phase": phase, "reason": reason}
        if phase in ("joined", "failed"):
            vals.update(payload=None, ended=now(), recipient=None)
        t = self.tasks
        with self.write() as c:
            q = t.update().where(
                t.c.id == id,
                t.c.owner_id == owner,
                t.c.phase.in_(["running", "observing", "check"]),
            )
            return c.execute(q.values(**vals)).rowcount == 1
