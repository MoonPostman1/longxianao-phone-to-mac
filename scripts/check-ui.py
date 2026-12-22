"""Browser regression. Real model and UI, controlled Mac outcomes, never connects to a meeting."""

import asyncio
import ipaddress
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.meeting import Mac
from movie_checks import FailureChecks
from serve import (
    DATA,
    ROOT,
    LocalServer,
    certificates,
    create_app,
    create_monitor,
    load,
    run_services,
)


class SafeDevice(Mac):
    def __init__(self, fixture):
        super().__init__()
        self.fixture = fixture
        self.sent = []
        self.creations = 0
        self.observations = iter(["room_check", "room_target:17", "room_target:17"])

    async def status(self):
        state = await super().status()
        if self.fixture.is_file():
            value = self.fixture.read_text().strip()
            assert value in {"create_media", "home", "ready"}
            self.quick_state = value
        return state

    async def __call__(self, mode, number):
        if mode == "quick":
            assert not number
            self.creations += 1
            return "submitted:22"
        if mode == "verify":
            assert self.creations == 1 and not number
            return "created:22:098765432"
        if mode == "join":
            self.sent.append(number)
            return "submitted:17"
        return "waiting" if len(self.sent) == 1 else next(self.observations)


def check():
    os.chdir(ROOT)
    with tempfile.TemporaryDirectory(dir=DATA / "tmp") as path:
        tmp = Path(path)
        cert, key, _ = certificates(tmp / "cert", ipaddress.ip_address("127.0.0.1"))
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        settings = load(tmp, (f"127.0.0.1:{port}",), True)
        mac = SafeDevice(tmp / "quick-status")
        movies = FailureChecks()
        phone = create_app(settings, mac, player=movies)
        local = socket.socket()
        local.bind(("127.0.0.1", 0))
        local_port = local.getsockname()[1]
        monitor = LocalServer(
            uvicorn.Config(
                create_monitor(
                    phone.state, f"https://127.0.0.1:{port}", local_port, "DEMO"
                ),
                access_log=False,
                proxy_headers=False,
                log_level="warning",
            )
        )
        srv = uvicorn.Server(
            uvicorn.Config(
                phone,
                ssl_keyfile=str(key),
                ssl_certfile=str(cert),
                access_log=False,
                log_level="warning",
            )
        )

        def run():
            asyncio.run(run_services(srv, [sock], monitor, local))

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if srv.started and monitor.started:
                    break
                time.sleep(0.05)
            assert srv.started and monitor.started
            env = {
                **os.environ,
                "UI_DIR": path,
                "UI_PORT": str(port),
                "MONITOR_PORT": str(local_port),
            }
            subprocess.run(
                ["node", "scripts/check-ui.mjs"], env=env, timeout=250, check=True
            )
            assert mac.sent == ["0123456789"] * 2
            assert mac.creations == 1
            assert movies.actions == ["video_network", "video_empty", "video_stalled"]
            assert movies.triggers == [
                "connection_refused",
                "empty_search",
                "media_blocked",
            ]
            print(
                "B7–B10 条件实测", *movies.triggers, "三次确认，三次执行，无自动重试。"
            )
            print("隔离适配器收到两次入会、一次建会，均在确认后。")
        finally:
            srv.should_exit = True
            thread.join(5)


if __name__ == "__main__":
    check()
