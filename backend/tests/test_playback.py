"""Offline movie contract. No external site, browser, meeting or model needed."""

import asyncio
import time
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import API, load
from app.db import OWNER, Repository, Problem
from app.main import create_app
from app.playback import (
    LICENSE,
    QUERY,
    NotFound,
    Playback,
    movie_source,
    run_playback,
    search,
    select_item,
)
from app.recognition import parse_command

URL = "https://testserver"
EXAMPLE = "搜索一部热门电影并播放相关视频"
ROW = {"identifier": "comedy", "title": "Example Film"}
META = dict(ROW, licenseurl=LICENSE, mediatype="movies")
FILE = {"name": "comedy.mp4", "length": "3200.04", "format": "h.264"}


@pytest.fixture
def settings(tmp_path):
    return load(tmp_path, ("testserver",), True)


@pytest.fixture
def store(settings):
    db = Repository(settings)
    token = db.login(settings.invite, "test")
    draft = db.create(
        OWNER, EXAMPLE, None, "播放热门电影相关视频", "model", token, kind="play"
    )
    yield db, token, draft.id
    db.engine.dispose()


class TestDevice:
    async def status(self):
        return "ready"

    async def __call__(self, *args):
        pytest.fail("播放不能调会议")


class Player:
    def __init__(self, reason="played"):
        self.reason = reason
        self.calls = 0

    async def play(self):
        self.calls += 1
        if self.reason == "played":
            return Playback(reason="played", title="Example Film", progress_ms=1500)
        if self.reason == "unexpected":
            raise RuntimeError("故障")
        return Playback(reason=self.reason)

    async def close(self):
        pass


@pytest.mark.parametrize(
    "text",
    [
        EXAMPLE,
        "我想看一部热门电影",
        "播放热门电影",
        "帮我找部热门电影然后播放",
        "放个热门电影吧",
        "请播放一部热播电影！",
    ],
)
def test_intent(settings, text):
    with patch("app.recognition.classify", return_value="play"):
        assert parse_command(settings, text) == (
            "play",
            None,
            "播放热门电影相关视频",
            "model",
        )


@pytest.mark.parametrize(
    "text",
    [
        "不要播放热门电影",
        "下载热门电影",
        "搜索热门电影",
        "播放热门电影吗？",
        "播放电影并购买会员",
        "播放热门电影再加入会议",
        "播放热门电影并创建会议",
        "播放热门电影 123456789",
        "以后再播放热门电影",
        "播放热门电影 https://example.com",
        "取消播放热门电影",
        "打开麦克风，播放热门电影",
        "播放热门电影;rm",
        "只推荐一部热门电影",
        "帮我创建一个会议",
    ],
)
def test_model_cannot_supply_external_action(settings, text):
    with patch("app.recognition.classify", return_value="play"), pytest.raises(Problem):
        parse_command(settings, text)


def test_rule_fallback_only_explicit(settings):
    with patch("app.recognition.classify", return_value=None):
        assert parse_command(settings, EXAMPLE)[-1] == "rules"
        with pytest.raises(Problem):
            parse_command(settings, "我想看一部热门电影")


@pytest.mark.parametrize(
    ("reason", "phase", "tip"),
    [
        ("played", "played", "已开始播放"),
        ("video_network", "failed", "网络或视频网站不可用"),
        ("video_empty", "failed", "没有找到相关视频"),
        ("video_stalled", "failed", "找到视频但没有开始播放"),
        ("video_browser", "failed", "无法打开"),
        ("unexpected", "failed", "服务中断"),
    ],
)
def test_movie_flow(settings, reason, phase, tip):
    player = Player(reason)
    app = create_app(settings, TestDevice(), player=player)
    with (
        patch("app.recognition.classify", return_value="play"),
        TestClient(app, base_url=URL, headers={"origin": URL}) as c,
    ):
        assert c.post(API + "/tasks", json={"text": EXAMPLE}).status_code == 401
        assert c.post(API + "/login", json={"code": settings.invite}).status_code == 200
        draft = c.post(API + "/tasks", json={"text": EXAMPLE}).json()
        assert (
            draft["kind"] == "play"
            and draft["phase"] == "draft"
            and not draft["number"]
        )
        url = API + "/tasks/" + draft["id"]
        assert c.post(url + "/confirm", json={}).status_code == 409
        assert (
            c.post(
                url + "/confirm", json={"personal_off": True, "confirm_play": True}
            ).status_code
            == 409
        )
        assert (
            c.post(
                url + "/confirm",
                json={"confirm_play": True, "url": "https://example.com"},
            ).status_code
            == 422
        )
        assert c.post(url + "/confirm", json={"confirm_play": "yes"}).status_code == 422
        assert player.calls == 0
        assert (
            c.post(url + "/confirm", json={"confirm_play": True}).json()["phase"]
            == "running"
        )
        for _ in range(40):
            task = c.get(url).json()
            if task["ended"]:
                break
            time.sleep(0.01)
        assert task["phase"] == phase and tip in task["message"]
        assert c.post(url + "/confirm", json={"confirm_play": True}).status_code == 200
        assert player.calls == 1
        history = c.get(API + "/logs").json()["items"]
        assert len(history) == 1 and not history[0]["text"] and not history[0]["number"]
        assert EXAMPLE not in str(history)
        assert history[0]["video_title"] == (
            "Example Film" if phase == "played" else None
        )
        assert history[0]["progress_ms"] == (1500 if phase == "played" else None)
        assert (
            c.post(
                API + "/displayed",
                json={"id": draft["id"], "phase": phase, "elapsed_ms": 41},
            ).status_code
            == 200
        )
        assert (
            c.post(
                API + "/displayed", json={"id": draft["id"], "phase": "joined"}
            ).status_code
            == 409
        )
        assert c.get(API + "/state").json()["task"] is None


def test_cancel_no_dispatch(store):
    db, token, key = store
    db.decide(token, key, "cancel")
    with pytest.raises(Problem):
        db.decide(token, key, "confirm", confirm_play=True)
    assert not db.claim_playback(key)
    assert db.logs(OWNER)[0].phase == "cancelled"


def test_other_actions_do_not_take_movie_consent(settings):
    db = Repository(settings)
    token = db.login(settings.invite, "test")
    for number in [None, "123456789"]:
        t = db.create(OWNER, "会议", number, "会议", "rules")
        with pytest.raises(Problem):
            db.decide(token, t.id, "confirm", confirm_play=True)
        assert not db.claim_playback(t.id)
        db.decide(token, t.id, "cancel")
    db.engine.dispose()


@pytest.mark.parametrize("claimed", [True, False])
def test_restart_does_not_replay(store, settings, claimed):
    db, token, key = store
    db.decide(token, key, "confirm", confirm_play=True)
    if claimed:
        assert db.claim_playback(key)
        assert not db.claim_playback(key)
    db.engine.dispose()
    player = Player()
    with TestClient(create_app(settings, TestDevice(), player=player)) as c:
        for _ in range(30):
            task = c.app.state.db.current(OWNER, key)
            if task.ended:
                break
            time.sleep(0.02)
        assert task.phase == "failed" and task.reason == "video_interrupted"
        assert not c.app.state.db.claim_playback(key)
        assert player.calls == 0


def test_claim_once_and_expire(store):
    db, token, key = store
    db.decide(token, key, "confirm", confirm_play=True)
    p = Player()

    async def run():
        await asyncio.gather(*(run_playback(db, p, key) for _ in range(3)))

    asyncio.run(run())
    assert p.calls == 1
    with patch("app.db.now", return_value=int(time.time()) + 7 * 86400 + 5):
        db.clean()
        assert not db.logs(OWNER)


@pytest.mark.parametrize(
    "bad",
    [
        "../other",
        "a?flag",
        "https://example.com",
        "/video.mp4",
        "abc#evil",
        "..",
        "预览",
        "foo_trailer",
    ],
)
def test_untrusted_identifiers(bad):
    with pytest.raises(NotFound):
        select_item({"response": {"numFound": 1, "docs": [dict(ROW, identifier=bad)]}})


@pytest.mark.parametrize(
    "bad",
    [
        dict(length="inf"),
        dict(length="12"),
        dict(private=True),
        dict(name="ad-preview.mp4"),
        dict(name="path/to/video.mp4"),
        dict(name="//example.com"),
        dict(name="a.exe"),
        dict(format="other"),
    ],
)
def test_reject_unplayable_media(bad):
    with pytest.raises(NotFound):
        movie_source("comedy", {"metadata": META, "files": [dict(FILE, **bad)]})


@pytest.mark.parametrize(
    "bad",
    [
        dict(title="ad preview"),
        dict(title="A https://example.com"),
        dict(title="abc123456789"),
        {"access-restricted-item": True},
        dict(identifier="different"),
        dict(licenseurl=""),
        dict(mediatype="audio"),
    ],
)
def test_reject_metadata(bad):
    with pytest.raises(NotFound):
        movie_source("comedy", {"metadata": dict(META, **bad), "files": [FILE]})


@pytest.mark.parametrize("ms", [None, 0, 300, 1199, True, 90000])
def test_play_requires_evidence(ms):
    with pytest.raises(ValidationError):
        Playback(reason="played", title="Test", progress_ms=ms)


@pytest.mark.parametrize("mode", ["ok", "empty", "unavailable", "invalid", "limit"])
def test_fixed_query_and_errors(mode):
    trace = []

    def server(req):
        assert req.url.host == "archive.org" and req.url.scheme == "https"
        trace.append(req.url.path)
        if len(trace) == 1:
            assert (
                req.url.params["q"] == QUERY
                and req.url.params["sort[]"] == "downloads desc"
            )
            if mode == "unavailable":
                return httpx.Response(503)
            if mode == "invalid":
                return httpx.Response(200, text="html")
            if mode == "limit":
                return httpx.Response(200, content=b"x" * 1048577)
            return httpx.Response(
                200,
                json={
                    "response": {
                        "numFound": 0 if mode == "empty" else 1,
                        "docs": [] if mode == "empty" else [ROW],
                    }
                },
            )
        return httpx.Response(200, json={"metadata": META, "files": [FILE]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(server)) as c:
            if mode == "ok":
                assert await search(c) == (
                    "Example Film",
                    "https://archive.org/download/comedy/comedy.mp4",
                )
            else:
                with pytest.raises(
                    {"empty": NotFound, "unavailable": httpx.HTTPStatusError}.get(
                        mode, ValueError
                    )
                ):
                    await search(c)

    asyncio.run(run())
    assert len(trace) == (2 if mode == "ok" else 1)
