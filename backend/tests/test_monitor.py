from unittest.mock import AsyncMock, patch

import pytest
from app.config import API, COOKIE, load
from app.db import OWNER, digest, now
from app.main import create_app
from app.monitor import Presence, create_monitor
from fastapi.testclient import TestClient

LOCAL = "http://127.0.0.1:8444"
PHONE = "https://testserver"
PING = API + "/heartbeat"


@pytest.fixture
def pair(tmp_path):
    settings = load(tmp_path, ("testserver",), True)
    device = AsyncMock()
    device.status.return_value = "form"
    app = create_app(settings, device)
    board = create_monitor(app.state, PHONE, 8444, "public")
    with (
        patch("app.monitor.model_ready", new=AsyncMock(return_value=True)),
        TestClient(app, base_url=PHONE, headers={"origin": PHONE}) as phone,
        TestClient(board, base_url=LOCAL, client=("127.0.0.1", 50500)) as mac,
    ):
        yield phone, mac, settings
    device.assert_not_awaited()


def login(phone, settings):
    assert phone.post(API + "/login", json={"code": settings.invite}).is_success


def test_waiting_online_lost_and_recovered(pair):
    phone, mac, settings = pair
    assert mac.get("/status").json()["phone"] == "unpaired"
    assert phone.post(PING, json={}).status_code == 401
    login(phone, settings)
    before = mac.get("/status").json()
    assert before["phone"] == "waiting" and before["seen"] is None
    assert phone.post(PING, json={"at": 12345}).status_code == 422
    assert phone.post(PING, json={}, headers={"origin": "https://other"}).status_code == 403
    assert mac.get("/status").json()["phone"] == "waiting"
    assert phone.post(PING, json={}).is_success
    data = mac.get("/status").json()
    assert data["phone"] == "online" and data["login"] == before["login"]
    with patch("app.monitor.now", return_value=data["seen"] + 15):
        assert mac.get("/status").json()["phone"] == "online"
    with patch("app.monitor.now", return_value=data["seen"] + 16):
        assert mac.get("/status").json()["phone"] == "silent"
        assert phone.post(PING, json={}).is_success
        assert mac.get("/status").json()["phone"] == "online"
    with patch("app.monitor.now", return_value=data["login"] + 43200):
        assert mac.get("/status").json()["phone"] == "unpaired"


def test_relogin_restart_and_logout_invalidate_presence(pair):
    phone, mac, settings = pair
    login(phone, settings)
    assert phone.post(PING, json={}).is_success
    phone.app.state.presence = Presence()
    assert mac.get("/status").json()["phone"] == "waiting"
    assert phone.post(PING, json={}).is_success
    old = phone.cookies.get(COOKIE)
    login(phone, settings)
    assert mac.get("/status").json()["phone"] == "waiting"
    assert phone.post(PING, json={}, headers={"cookie": COOKIE + "=" + old}).status_code == 401
    assert phone.post(PING, json={}).is_success
    assert mac.get("/status").json()["phone"] == "online"
    assert phone.post(API + "/logout", json={}).is_success
    assert mac.get("/status").json()["phone"] == "unpaired"


def test_read_only_summary_never_reads_identity_or_instruction(pair):
    phone, mac, settings = pair
    login(phone, settings)
    assert phone.post(PING, json={}).is_success
    token = phone.cookies.get(COOKIE)
    db = phone.app.state.db
    task = db.create(OWNER, "private-command", "0123456789", "private-summary", "rules", token)
    with patch.object(db, "cipher") as cipher:
        cipher.decrypt.side_effect = AssertionError
        r = mac.get("/status")
        cipher.decrypt.assert_not_called()
        assert r.status_code == 200
        assert r.json()["current"] == {"phase": "draft", "at": task.created, "message": ""}
        assert r.json()["latest"] is None
        assert not any(
            value in r.text
            for value in [
                token,
                digest(token),
                settings.invite,
                task.id,
                "private-command",
                "private-summary",
                "0123456789",
            ]
        )
    assert phone.post(API + "/tasks/" + task.id + "/cancel", json={}).is_success
    r = mac.get("/status").json()
    assert r["current"] is None and r["latest"]["phase"] == "cancelled"
    with patch("app.monitor.now", return_value=now() + 7 * 86400 + 1):
        assert mac.get("/status").json()["latest"] is None


@pytest.mark.parametrize(
    "headers",
    [
        {"host": "localhost:8444"},
        {"origin": "https://testserver"},
        {"sec-fetch-site": "same-site"},
        {"sec-fetch-site": "cross-site"},
        {"origin": "null"},
    ],
)
def test_mac_forbids_bad_origin_or_host(pair, headers):
    _, mac, _ = pair
    for path in ("/status", "/pair.svg"):
        r = mac.get(path, headers=headers)
        assert r.status_code == 403 and r.json()["error"]["code"] == "LOCAL_ONLY"


def test_mac_forbids_non_loopback_even_with_forwarded_headers(pair):
    _, mac, _ = pair
    with TestClient(mac.app, base_url=LOCAL, client=("192.168.1.55", 3333)) as other:
        assert other.get("/status", headers={"x-forwarded-for": "127.0.0.1"}).status_code == 403


def test_no_control_or_login_from_mac_and_no_status_on_lan(pair):
    phone, mac, settings = pair
    for url in ("/monitor", "/monitor.html", "/pair.svg", "/status"):
        assert phone.get(url).status_code == 404
    for path in (API + "/logs", API + "/tasks", API + "/state"):
        assert mac.get(path).status_code == 404
        assert mac.post(path, json={}).status_code == 403
    assert mac.post(API + "/login", json={}).status_code == 403
    r = mac.get("/pair.svg")
    assert r.status_code == 200 and r.headers["content-type"] == "image/svg+xml"
    assert settings.invite not in r.text and r.headers["x-frame-options"] == "DENY"
    assert mac.get("/status").headers["cache-control"] == "no-store"


def test_display_receipt_does_not_set_result_or_leak_between_sessions(pair):
    phone, mac, settings = pair
    path = API + "/displayed"
    assert phone.post(path, json={}).status_code == 401
    login(phone, settings)
    db = phone.app.state.db
    token = phone.cookies.get(COOKIE)
    t = db.create(OWNER, "private-command", "0123456789", "private-summary", "model")
    receipt = {"id": t.id, "phase": "joined", "elapsed_ms": 90}
    assert phone.post(path, json=receipt).status_code == 409
    assert phone.post(path, json=dict(receipt, number="0123456789")).status_code == 422
    assert phone.post(path, json=dict(receipt, elapsed_ms=-1)).status_code == 422
    assert db.current(OWNER).phase == "draft"
    db.decide(token, t.id, "confirm")
    db.update(OWNER, t.id, "check", "room_check")
    assert phone.post(path, json=receipt).status_code == 409
    db.update(OWNER, t.id, "joined", "joined")
    assert mac.get("/status").json()["displayed"] is None
    assert phone.post(path, json=dict(receipt, phase="failed")).status_code == 409
    assert phone.post(path, json=receipt).is_success
    response = mac.get("/status")
    seen = response.json()["displayed"]
    assert seen["elapsed_ms"] == 90 and seen["at"] > 0
    assert t.id not in response.text and "0123456789" not in response.text
    assert phone.post(path, json=dict(receipt, elapsed_ms=None)).is_success
    assert mac.get("/status").json()["displayed"] == seen
    login(phone, settings)
    assert mac.get("/status").json()["displayed"] is None
    assert mac.get("/status").json()["latest"]["phase"] == "joined"


def test_no_traceback_or_payload_in_monitor_errors(pair, caplog):
    phone, mac, _ = pair
    with patch.object(
        phone.app.state.db, "monitor_rows", side_effect=ValueError("private-command")
    ):
        r = mac.get("/status")
    assert r.status_code == 503 and r.json()["error"]["code"] == "UNAVAILABLE"
    assert "monitor_unavailable (ValueError)" in caplog.text
    assert "private-command" not in caplog.text + r.text and "Traceback" not in caplog.text
