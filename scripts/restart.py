"""Loopback-only fixture with temporary data. Real product repository, no model or Mac access."""

import os
import secrets
import socket
import sys
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.config import load
from app.db import OWNER, Repository

folder = Path(os.environ["RESTART_CHECK_DIR"])
if not folder.is_dir():
    sys.exit(1)
s = load(folder, isolated=True)
portfile = folder / "ready"


class Entry(BaseModel):
    value: str = Field(min_length=1, max_length=100)


if sys.argv[1] == "start":
    db = Repository(s)
    quick = Repository(load(folder / "quick", isolated=True))
    film = Repository(load(folder / "film", isolated=True))
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/api/v1/health")
    def health() -> bool:
        return True

    @app.post("/test/{act}")
    def execute(act: str, entry: Entry, authorization: str = Header()) -> Entry:
        if not secrets.compare_digest(authorization, s.invite):
            raise HTTPException(403)
        if act == "write":
            item = db.create(OWNER, entry.value, "000000000", "重启校验", "rules")
            # A separate isolated store exercises the persisted creation claim.
            token = quick.login(quick.s.invite, "fixture")
            draft = quick.create(
                OWNER, "创建会议", None, "建会重启校验", "rules", token
            )
            assert quick.decide(token, draft.id, "confirm", personal_off=True)[1]
            assert quick.claim_creation(draft.id)
            assert quick.remember_dispatch(draft.id, "21")
            user = film.login(film.s.invite, "fixture")
            play = film.create(
                OWNER,
                "播放热门电影",
                None,
                "播放热门电影相关视频",
                "rules",
                user,
                kind="play",
            )
            assert film.decide(user, play.id, "confirm", confirm_play=True)[1]
            assert film.claim_playback(play.id)
            return Entry(value=item.id)
        if act == "read":
            restored = quick.current(OWNER)
            assert restored.kind == "create" and restored.phase == "observing"
            assert quick.creation_receipt(restored.id) == "21"
            assert not quick.claim_creation(restored.id)
            saved = film.current(OWNER)
            assert saved.kind == "play" and saved.phase == "running" and saved.confirmed
            assert not film.claim_playback(saved.id)
            from app.playback import Playback

            assert film.finish_playback(saved.id, Playback(reason="video_interrupted"))
            assert film.logs(OWNER)[0].reason == "video_interrupted"
            return Entry(value=db.current(OWNER, entry.value).text)
        raise HTTPException(404)

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    portfile.write_text(str(sock.getsockname()[1]))
    uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning")).run(
        sockets=[sock]
    )
else:
    res = httpx.post(
        "http://127.0.0.1:" + portfile.read_text() + "/test/" + sys.argv[1],
        json={"value": sys.argv[2]},
        headers={"authorization": s.invite},
        trust_env=False,
    )
    res.raise_for_status()
    print(res.json()["value"])
