"""Quick meeting tests always use isolated storage and an offline Mac adapter."""

import asyncio
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from app.config import API, load
from app.creation import stable_home
from app.db import OWNER, Problem, Repository
from app.main import create_app
from app.meeting import Mac, run_meeting
from app.recognition import recognize
from fastapi.testclient import TestClient

BASE = "https://testserver"
SAMPLE = "001234567"
RESULT = "created:21:" + SAMPLE


@pytest.fixture
def settings(tmp_path):
    return load(tmp_path, ("testserver",), True)


@pytest.fixture
def store(settings):
    db = Repository(settings)
    token = db.login(settings.invite, "localhost")
    task = db.create(OWNER, "请创建会议", None, "创建腾讯会议", "model", token)
    yield db, token, task.id
    db.engine.dispose()


class Device:
    def __init__(self, *steps):
        self.trace = []
        self.steps = iter(steps)

    async def status(self):
        return "ready"

    async def __call__(self, mode, number):
        assert not number
        self.trace.append(mode)
        await asyncio.sleep(0)
        step = next(self.steps)
        if isinstance(step, Exception):
            raise step
        return step


def confirm(store):
    db, token, key = store
    t, send = db.decide(token, key, "confirm", personal_off=True)
    assert send and t.phase == "running" and t.kind == "create"


def run(store, device, resume=False):
    db, _, key = store
    asyncio.run(run_meeting(db, device, key, resume, 0.001))
    return db.current(OWNER, key)


@pytest.mark.parametrize(
    "text",
    [
        "不要创建会议",
        "取消建会",
        "创建会议 123456789",
        "明早创建会议",
        "预约会议",
        "开个会并发送邀请",
        "如何创建会议",
        "创建会议然后加入会议 123456789",
        "加入会议 123456789 并开个会",
        "创建会议 http://example.test",
        "发起会议并打开摄像头",
    ],
)
def test_refusal_even_if_model_wants_to_create(text, settings):
    with (
        patch("app.recognition.classify", return_value="create"),
        pytest.raises(Problem),
    ):
        recognize(settings, text)


@pytest.mark.parametrize(
    "text",
    ["请帮我创建一个腾讯会议", "快速会议", "现在开个会", "发起一场腾讯会议", "建会"],
)
def test_draft_only(settings, text):
    with patch("app.recognition.classify", return_value="create"):
        assert recognize(settings, text) == (None, "创建腾讯会议", "model")
    with patch("app.recognition.classify", return_value="join"), pytest.raises(Problem):
        recognize(settings, text)


def test_create_rule_fallback_limited(settings):
    with patch("app.recognition.classify", return_value=None):
        assert recognize(settings, "创建腾讯会议") == (None, "创建腾讯会议", "rules")
        with pytest.raises(Problem):
            recognize(settings, "开个会")


@pytest.mark.parametrize(
    ("samples", "want"),
    [
        (["create_home", "create_home", "ready", "ready"], None),
        (["ready", "create_home", "home", "home"], None),
        (["ready", "home", "ready"], "create_home"),
        (["create_home"] * 5, "create_home"),
        (["home", "create_busy"], "create_busy"),
        (["create_permission"], "create_permission"),
        (["ready", "create_media"], "create_media"),
        (["create_login"], "create_login"),
    ],
)
def test_read_only_stabilization(samples, want):
    with patch("app.creation.quick_native", side_effect=samples) as invoke:
        assert asyncio.run(stable_home(0, len(samples))) == want
        assert all(c.args == ("status",) for c in invoke.call_args_list)


@pytest.mark.parametrize("outcome", ["create_home", "create_unknown", "submitted:21"])
def test_never_repeats_native_action(outcome):
    with (
        patch("app.meeting.stable_home", return_value=None),
        patch("app.meeting.quick_native", return_value=outcome) as invoke,
    ):
        assert asyncio.run(Mac()("quick", "")) == outcome
        invoke.assert_called_once_with("quick")


def test_unstable_window_never_submitted():
    with (
        patch("app.meeting.stable_home", return_value="create_home"),
        patch("app.meeting.quick_native") as invoke,
    ):
        assert asyncio.run(Mac()("quick", "")) == "create_home"
        invoke.assert_not_called()


def test_cancel_before_confirmation(store):
    db, token, key = store
    no_op = Device()
    assert run(store, no_op).phase == "draft"
    with pytest.raises(Problem):
        db.decide(token, key, "confirm")
    assert db.decide(token, key, "cancel")[0].phase == "cancelled"
    with pytest.raises(Problem):
        db.decide(token, key, "confirm", personal_off=True)
    assert run(store, no_op).phase == "cancelled" and no_op.trace == []


@pytest.mark.parametrize(
    "reason",
    [
        "create_home",
        "create_permission",
        "create_media",
        "create_busy",
        "create_focus",
        "create_ocr",
        "create_capture",
        "create_login",
    ],
)
def test_guard_does_not_produce_a_meeting(store, reason):
    confirm(store)
    device = Device(reason)
    task = run(store, device)
    assert task.phase == "failed" and task.reason == reason and task.number is None
    if reason == "create_media":
        assert "未能确认" in task.message and "未点击建会" in task.message
    assert device.trace == ["quick"]


@pytest.mark.parametrize(
    ("steps", "reason"),
    [
        (["create_unknown"], "create_unknown"),
        ([TimeoutError()], "create_unknown"),
        (["submitted:21", "created:22:" + SAMPLE], "create_unknown"),
        (["submitted:21", "create_personal"], "create_personal"),
        (["submitted:21", "create_failed"], "create_failed"),
    ],
)
def test_unverified(store, steps, reason):
    confirm(store)
    device = Device(*steps)
    task = run(store, device)
    assert (
        task.reason == reason and task.phase in ("check", "failed") and not task.number
    )
    assert device.trace.count("quick") == 1


def test_concurrent_workers_dispatch_once(store):
    db, token, key = store
    confirm(store)
    assert not db.decide(token, key, "confirm", personal_off=True)[1]
    mac = Device(
        "submitted:21", RESULT, "create_check", "created:21:123456789", RESULT, RESULT
    )

    async def attempt():
        await asyncio.gather(
            *(run_meeting(db, mac, key, False, 0.001) for _ in range(3))
        )

    asyncio.run(attempt())
    assert db.current(OWNER, key).phase == "created"
    assert mac.trace == ["quick"] + ["verify"] * 5
    assert db.for_phone(token, key).number == SAMPLE
    assert SAMPLE not in repr(db.logs(OWNER))
    with db.engine.connect() as c:
        r = db._row(c, OWNER, key)
        assert r.payload is None and r.delivery and SAMPLE.encode() not in r.delivery
    db.acknowledge(token, key)
    db.acknowledge(token, key)
    assert not db.for_phone(token, key).number


@pytest.mark.parametrize("relogin", ["login", "logout", "expiry", "while_running"])
def test_only_original_live_session_may_view(store, settings, relogin):
    db, token, key = store
    confirm(store)
    if relogin == "while_running":
        token = db.login(settings.invite, "other")
    assert run(store, Device("submitted:21", RESULT, RESULT)).phase == "created"
    if relogin == "expiry":
        with patch("app.db.now", return_value=int(time.time()) + 601):
            assert not db.for_phone(token, key).number
            db.clean()
    if relogin in ("logout", "login"):
        if relogin == "logout":
            db.logout(token)
        new = db.login(settings.invite, "other")
        with pytest.raises(Problem):
            db.for_phone(token, key)
        token = new
    assert not db.for_phone(token, key).number
    with db.engine.connect() as c:
        assert db._row(c, OWNER, key).delivery is None


@pytest.mark.parametrize("stage", ["confirmed", "claimed", "observing", "expired"])
def test_restart_only_rechecks_known_dispatch(store, settings, stage):
    db, token, key = store
    confirm(store)
    if stage != "confirmed":
        assert db.claim_creation(key)
    if stage in ("observing", "expired"):
        assert db.remember_dispatch(key, "21")
    db.engine.dispose()
    db = Repository(settings)
    try:
        mac = Device(RESULT, RESULT)
        with patch(
            "app.creation.time.time",
            return_value=time.time() + (181 if stage == "expired" else 0),
        ):
            task = run((db, token, key), mac, True)
        if stage == "observing":
            assert task.phase == "created" and mac.trace == ["verify", "verify"]
            assert db.for_phone(token, key).number == SAMPLE
        else:
            assert task.phase == "check" and not mac.trace and not task.number
    finally:
        db.engine.dispose()


def test_api_checks_consent_receipts_and_privacy(settings):
    mac = Device("submitted:21", RESULT, RESULT)
    with (
        patch("app.recognition.classify", return_value="create"),
        TestClient(
            create_app(settings, mac), base_url=BASE, headers={"origin": BASE}
        ) as c,
    ):
        assert c.post(API + "/login", json={"code": settings.invite}).status_code == 200
        draft = c.post(API + "/tasks", json={"text": "帮我发起一个会议"}).json()
        assert (
            draft["kind"] == "create"
            and draft["phase"] == "draft"
            and draft["number"] is None
        )
        url = API + "/tasks/" + draft["id"]
        receipt = {"id": draft["id"], "phase": "created", "elapsed_ms": 321}
        assert c.post(API + "/displayed", json=receipt).status_code == 409
        for payload, status in [
            ({}, 409),
            ({"personal_off": False}, 409),
            ({"personal_off": 1}, 422),
            ({"personal_off": True, "number": SAMPLE}, 422),
        ]:
            assert c.post(url + "/confirm", json=payload).status_code == status
        assert not mac.trace
        for _ in range(2):
            assert (
                c.post(url + "/confirm", json={"personal_off": True}).status_code == 200
            )
        for _ in range(80):
            result = c.get(url).json()
            if result["phase"] == "created":
                break
            time.sleep(0.05)
        assert result["number"] == SAMPLE and mac.trace == ["quick", "verify", "verify"]
        assert (
            SAMPLE not in c.get(API + "/logs").text
            and SAMPLE not in c.get(API + "/state").text
        )
        assert c.post(API + "/displayed", json=receipt).status_code == 200
        assert c.get(url).json()["number"] is None


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS frameworks required")
def test_native_quick_meeting(tmp_path):
    binary = tmp_path / "quick-test"
    source = Path(__file__).with_name("quick_fixture.m")
    subprocess.run(
        [
            "clang",
            "-fobjc-arc",
            "-mmacosx-version-min=14.2",
            "-framework",
            "AppKit",
            "-framework",
            "ApplicationServices",
            "-framework",
            "ScreenCaptureKit",
            "-framework",
            "Vision",
            str(source),
            "-o",
            str(binary),
        ],
        check=True,
    )
    subprocess.run([str(binary)], check=True, timeout=10)
