import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from app.config import API, COOKIE, load
from app.db import DAY, OWNER, Problem, Repository, now
from app.main import create_app
from app.meeting import run_meeting
from app.recognition import recognize
from fastapi.testclient import TestClient

URL = "https://testserver"
EXAMPLE = "0123456789"


class MacStub:
    def __init__(self, outcome="invalid"):
        self.calls = []
        self.outcome = outcome

    async def status(self):
        return "ready"

    async def __call__(self, mode, number):
        self.calls.append(mode)
        assert number == EXAMPLE
        return self.outcome


@pytest.fixture
def settings(tmp_path):
    return load(tmp_path, ("testserver",), True)


@pytest.fixture
def db(settings):
    repo = Repository(settings)
    yield repo
    repo.engine.dispose()


@pytest.fixture
def client(settings):
    mac = MacStub()
    app = create_app(settings, mac)
    with (
        patch("app.recognition.classify", return_value="join"),
        TestClient(app, base_url=URL, headers={"origin": URL}) as c,
    ):
        c.mac = mac
        yield c


def auth(c, s):
    r = c.post(API + "/login", json={"code": s.invite})
    assert r.status_code == 200
    return r


def draft(c):
    r = c.post(API + "/tasks", json={"text": "请加入会议 " + EXAMPLE})
    assert r.status_code == 200
    assert r.json()["phase"] == "draft"
    return API + "/tasks/" + r.json()["id"]


def test_cookie_session_logout(client, settings):
    assert client.get(API + "/logs").status_code == 401
    r = auth(client, settings)
    for prop in ["secure", "httponly", "samesite=strict"]:
        assert prop in r.headers["set-cookie"].lower()
    old = client.cookies.get(COOKIE)
    auth(client, settings)
    with pytest.raises(Problem):
        client.app.state.db.owner(old)
    assert client.post(API + "/logout", json={}).is_success
    assert client.get(API + "/state").status_code == 401


def test_lockout(client):
    for _ in range(6):
        assert client.post(API + "/login", json={"code": "no"}).status_code == 401
    assert client.post(API + "/login", json={"code": "no"}).status_code == 429


@pytest.mark.parametrize(
    "headers",
    [
        {"origin": "https://elsewhere.invalid"},
        {"host": "foreign.invalid"},
        {"content-type": "text/html"},
    ],
)
def test_reject_untrusted(client, settings, headers):
    r = client.post(API + "/login", headers=headers, json={"code": settings.invite})
    assert r.status_code == 403 and r.json()["error"]["code"] == "ORIGIN"


def test_invalid_and_unknown(client, settings):
    auth(client, settings)
    for data in ({"text": ""}, {"text": "x" * 141}, {"secret": "not-for-output"}, {}):
        r = client.post(API + "/tasks", json=data)
        assert (
            r.status_code == 422 and list(r.json()) == ["error"] and "not-for-output" not in r.text
        )
    assert client.get(API + "/tasks/" + "0" * 32).status_code == 404
    assert client.post(API + "/tasks", json={"text": "x" * 3000}).status_code == 413


def test_modify_cancel_stale(client, settings):
    auth(client, settings)
    path = draft(client)
    assert client.post(API + "/tasks", json={"text": "加入会议 " + EXAMPLE}).status_code == 409
    assert client.post(path + "/cancel", json={}).is_success
    new = draft(client)
    assert new != path
    assert client.post(path + "/confirm", json={}).status_code == 409
    assert client.get(API + "/state").json()["task"]["id"] == new.split("/")[-1]
    assert not client.mac.calls


def test_nonce_confirmation_and_logs(client, settings):
    auth(client, settings)
    path = draft(client)
    assert not client.mac.calls
    r = client.post(path + "/confirm", json={})
    assert r.json()["phase"] == "running" and EXAMPLE not in r.text
    for _ in range(60):
        if client.get(path).json()["phase"] == "failed":
            break
        time.sleep(0.01)
    assert client.post(path + "/confirm", json={}).json()["reason"] == "invalid"
    assert client.mac.calls == ["join"]
    log = client.get(API + "/logs")
    assert EXAMPLE not in log.text and "无效" in log.text and log.json()["items"][0]["text"] is None


def test_logged_privacy_and_expiry(settings, db):
    t = db.create(OWNER, "请加入会议 " + EXAMPLE, EXAMPLE, "加入会议 ••••••", "rules")
    assert EXAMPLE.encode() not in (settings.folder / "meeting.sqlite3").read_bytes()
    assert db.current(OWNER, t.id).number == EXAMPLE
    assert db.current("stranger") is None
    with pytest.raises(Problem):
        db.current("stranger", t.id)
    db.update(OWNER, t.id, "failed", "busy")
    assert db.current(OWNER, t.id).phase == "draft"
    with db.write() as c:
        c.execute(db.tasks.update().values(created=now() - 1801))
    db.clean()
    assert db.logs(OWNER)[0].reason == "expired"
    with db.write() as c:
        c.execute(db.tasks.update().values(ended=now() - 7 * DAY))
    db.clean()
    assert db.logs(OWNER) == []
    with pytest.raises(Problem):
        db.current(OWNER, t.id)


def test_double_click(db, settings):
    sid = db.login(settings.invite, "client")
    t = db.create(OWNER, "text", EXAMPLE, "masked", "model")
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: db.decide(sid, t.id, "confirm")[1], range(8)))
    assert sum(results) == 1


def test_recover_never_dispatch_twice(settings):
    first = Repository(settings)
    sid = first.login(settings.invite, "phone")
    task = first.create(OWNER, "text", EXAMPLE, "masked", "model")
    first.engine.dispose()
    second = Repository(settings)
    assert second.current(OWNER).number == EXAMPLE
    second.decide(sid, task.id, "confirm")
    second.engine.dispose()
    third = Repository(settings)
    mac = MacStub("joined")
    asyncio.run(run_meeting(third, mac, task.id, True, 0.01))
    assert mac.calls == ["observe"] and third.current(OWNER, task.id).phase == "joined"
    assert third.current(OWNER, task.id).number is None
    third.engine.dispose()


@pytest.mark.parametrize(
    "reason",
    [
        "invalid",
        "not_started",
        "password",
        "logged_out",
        "waiting",
        "client_error",
        "media",
        "permission",
        "controls",
        "busy",
    ],
)
def test_no_false_success(settings, db, reason):
    sid = db.login(settings.invite, "phone")
    task = db.create(OWNER, "text", EXAMPLE, "masked", "rules")
    db.decide(sid, task.id, "confirm")
    mac = MacStub(reason)
    asyncio.run(run_meeting(db, mac, task.id))
    assert db.current(OWNER, task.id).phase == "failed"
    assert db.logs(OWNER)[0].reason == reason
    assert mac.calls == ["join"]


def test_observe_not_elapsed_time(db, settings):
    sid = db.login(settings.invite, "phone")
    t = db.create(OWNER, "text", EXAMPLE, "masked", "model")
    db.decide(sid, t.id, "confirm")
    responses = iter(["pending", "pending", "check", "pending", "joined"])
    calls = []

    async def mac(mode, num):
        calls.append(mode)
        return next(responses)

    asyncio.run(run_meeting(db, mac, t.id, False, 0.001))
    assert calls == ["join", "observe", "observe", "observe", "observe"]
    assert db.logs(OWNER)[0].phase == "joined"


def test_only_observe_can_mark_joined(db, settings):
    sid = db.login(settings.invite, "phone")
    t = db.create(OWNER, "text", EXAMPLE, "masked", "model")
    db.decide(sid, t.id, "confirm")
    asyncio.run(run_meeting(db, MacStub("joined"), t.id))
    assert db.current(OWNER, t.id).phase == "check"
    db.decide(sid, t.id, "cancel")
    assert db.logs(OWNER)[0].reason == "stopped"


def test_resume_waits_for_access_and_target_in_same_window(db, settings):
    sid = db.login(settings.invite, "phone")
    task = db.create(OWNER, "text", EXAMPLE, "masked", "model")
    db.decide(sid, task.id, "confirm")
    outcomes = iter(["permission", "room_check", "joined"])
    states = []

    async def observe(mode, number):
        assert mode == "observe" and number == EXAMPLE
        t = db.current(OWNER, task.id)
        states.append((t.phase, t.reason))
        return next(outcomes)

    asyncio.run(run_meeting(db, observe, task.id, resume=True, interval=0.001))
    assert states == [("running", ""), ("check", "check_permission"), ("check", "room_check")]
    assert db.logs(OWNER)[0].phase == "joined"
    assert db.current(OWNER) is None


def test_inconclusive_windows_keep_observing_without_redispatch(db, settings):
    sid = db.login(settings.invite, "phone")
    task = db.create(OWNER, "text", EXAMPLE, "masked", "model")
    db.decide(sid, task.id, "confirm")
    observations = []

    async def observe(mode, number):
        assert mode == "observe" and number == EXAMPLE
        observations.append(db.current(OWNER, task.id).phase)
        return "joined" if len(observations) == 7 else "pending"

    asyncio.run(run_meeting(db, observe, task.id, resume=True, interval=0.001))
    assert observations[-2:] == ["check", "check"]
    assert db.logs(OWNER)[0].phase == "joined"


@pytest.mark.parametrize(
    "text",
    [
        "加入会议 1234",
        "请加入会议 1234567890 123456789",
        "不要加入会议 123456789",
        "退出会议 123456789",
        "帮我订机票",
        "加入会议 123456789 密码abc",
        "创建会议 123456789",
        "请加入 123456789 https://fake.invalid",
        "加入会议 123456789，退出会议",
        "加入会议 11111111111",
    ],
)
def test_untrusted_text(settings, text):
    with patch("app.recognition.classify", return_value="join"), pytest.raises(Problem):
        recognize(settings, text)


def test_credential_not_sent_to_model(settings):
    with patch("app.recognition.classify") as classify:
        with pytest.raises(Problem):
            recognize(settings, "加入会议 123456789 账号 aaa")
        assert not classify.called


def test_extract_original(settings):
    with patch("app.recognition.classify", return_value="join") as f:
        n, summary, via = recognize(settings, "请进入会议 ０１２-３４５-６７８９")
        assert n == EXAMPLE and not any(c.isdigit() for c in summary)
        assert not any(c.isdigit() for c in f.call_args.args[1])
        assert via == "model"


@pytest.mark.parametrize("err", [httpx.ReadTimeout("timeout"), RuntimeError("init")])
def test_bounded_retries_and_rule_fallback(settings, err):
    with patch("app.recognition.httpx.Client", side_effect=err) as f:
        assert recognize(settings, "加入会议 123456789")[2] == "rules"
        assert f.call_count == 2


def test_schema_rejects_extra_field(settings):
    with patch("app.recognition.httpx.Client") as f:
        post = f.return_value.__enter__.return_value.post
        post.return_value.json.return_value = {
            "done": True,
            "model": settings.model,
            "message": {"content": '{"intent":"join","number":"000"}'},
            "prompt_eval_count": 22,
            "eval_count": 8,
        }
        with pytest.raises(Problem) as e:
            recognize(settings, "加入会议 123456789")
        assert post.call_count == 2 and e.value.status == 502


@pytest.mark.skipif(
    __import__("sys").platform != "darwin", reason="requires macOS accessibility frameworks"
)
def test_native_controls(tmp_path):
    import subprocess

    binary = tmp_path / "mac-fixture"
    source = Path(__file__).with_name("meeting_fixture.m")
    subprocess.run(
        [
            "clang",
            "-Wall",
            "-Wextra",
            "-fobjc-arc",
            "-framework",
            "AppKit",
            "-framework",
            "ApplicationServices",
            str(source),
            "-o",
            str(binary),
        ],
        check=True,
    )
    subprocess.run([str(binary)], check=True, timeout=10)


def test_session_survives_server_recreation(settings):
    mac = MacStub()
    with (
        patch("app.recognition.classify", return_value="join"),
        TestClient(create_app(settings, mac), base_url=URL, headers={"origin": URL}) as first,
    ):
        auth(first, settings)
        path = draft(first)
        cookies = first.cookies
    with TestClient(
        create_app(settings, mac), base_url=URL, headers={"origin": URL}, cookies=cookies
    ) as second:
        assert second.get(API + "/state").json()["task"]["number"] == EXAMPLE
        assert second.post(path + "/cancel", json={}).is_success
        assert second.get(API + "/logs").json()["items"][0]["reason"] == "cancelled"
    assert not mac.calls


def test_missing_config_keeps_existing_tasks_locked(settings, db):
    db.create(OWNER, "test", EXAMPLE, "masked", "model")
    (settings.folder / ".env").rename(settings.folder / ".env-backup")
    with pytest.raises(RuntimeError):
        load(settings.folder, isolated=True)
    assert not (settings.folder / ".env").exists()


def test_invite_is_not_forwarded(settings):
    with patch("app.recognition.classify") as model:
        with pytest.raises(Problem):
            recognize(settings, "加入会议 123456789 " + settings.invite.lower())
        model.assert_not_called()


@pytest.mark.parametrize(
    "text", ["请勿进入会议 123456789", "无需参加会议 123456789", "don't join meeting 123456789"]
)
def test_declining_meeting(settings, text):
    with patch("app.recognition.classify", return_value="join"), pytest.raises(Problem):
        recognize(settings, text)


def test_confirmation_cannot_substitute_number(client, settings):
    auth(client, settings)
    path = draft(client)
    response = client.post(path + "/confirm", json={"number": "987654321"})
    assert response.status_code == 422
    assert client.get(path).json()["number"] == EXAMPLE
    assert not client.mac.calls


def test_stale_session_cannot_submit_after_model_response(settings, db):
    sid = db.login(settings.invite, "phone")
    db.login(settings.invite, "another")
    with pytest.raises(Problem) as failed:
        db.create(OWNER, "text", EXAMPLE, "masked", "model", sid)
    assert failed.value.status == 401
    assert db.current(OWNER) is None


def test_confirm_expired_task_before_timer_cleanup(client, settings):
    auth(client, settings)
    path = draft(client)
    with patch("app.db.now", return_value=now() + 1801):
        assert client.post(path + "/confirm", json={}).status_code == 409
        assert client.get(API + "/state").json()["task"] is None
        assert client.get(API + "/logs").json()["items"][0]["reason"] == "expired"
    assert not client.mac.calls


@pytest.mark.parametrize(
    ("resume", "events", "expected"),
    [
        (False, ["submitted:17", "room_target:17", "room_target:17"], "joined"),
        (False, ["submitted:17", "room_target:17", "room_target:18", "waiting"], "failed"),
        (
            False,
            ["submitted:17", "room_target:17", "pending", "room_target:17", "password"],
            "failed",
        ),
        (
            False,
            [
                "submitted:17",
                "room_target:17",
                "detail_conflict",
                "room_target:17",
                "room_target:17",
                "invalid",
            ],
            "failed",
        ),
        (False, ["submitted:17", "detail_check", "detail_conflict", "joined"], "joined"),
        (True, ["room_target:17", "room_target:17", "waiting"], "failed"),
        (False, ["pending", "room_target:17", "room_target:17", "client_error"], "failed"),
    ],
)
def test_confirmed_result_evidence(db, settings, resume, events, expected):
    sid = db.login(settings.invite, "phone")
    task = db.create(OWNER, "text", EXAMPLE, "masked", "model")
    db.decide(sid, task.id, "confirm")
    calls = []

    async def step(mode, num):
        assert num == EXAMPLE
        calls.append(mode)
        return events[len(calls) - 1]

    asyncio.run(run_meeting(db, step, task.id, resume=resume, interval=0.001))
    assert calls == (["join"] if not resume else []) + ["observe"] * (len(events) - int(not resume))
    t = db.current(OWNER, task.id)
    assert t.phase == expected and t.ended and t.number is None and t.text is None
    assert db.logs(OWNER) == [t]


def test_temporary_error_during_click_only_rechecks(db, settings):
    sid = db.login(settings.invite, "phone")
    task = db.create(OWNER, "text", EXAMPLE, "masked", "model")
    db.decide(sid, task.id, "confirm")
    calls = []

    async def step(mode, num):
        calls.append(mode)
        if len(calls) <= 2:
            raise TimeoutError()
        return "joined"

    asyncio.run(run_meeting(db, step, task.id, interval=0.001))
    assert calls == ["join", "observe", "observe"]
    assert db.current(OWNER, task.id).phase == "joined"
